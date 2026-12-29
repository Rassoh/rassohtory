"""Web routes for the desk: practice, real trading days, results and upgrades."""

import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import partial
from random import Random
from statistics import fmean

from flask import jsonify

from . import clients, crosses, deals, desk, game, judge, league, maker, tape, track
from .deals_web import add_deal_routes
from .jobs import JOBS
from .refused import Refused

MAX_SEED = 2**31 - 1
MOST_REAL_DAYS = 5             # how many real days one click may trade
LOSS_LIMIT = 100               # what the risk guard stops at unless the player chooses, in cents
ROUND_SECONDS = 20             # how long a whole round of the player's code may run
RIVALS = {"quotes": maker.RIVALS, "crosses": crosses.RIVALS}      # firms that can take part in one of the desk's other jobs
ROUNDS_AFTER = 3               # real days before other firms take an interest
WINDOWS_AFTER = 5              # real days before the desk can try every window at once


# What the page may know about a market. Where the price is really heading isn't on the list.
SHOWN = ("seed", "day", "bids", "asks", "mids", "news", "legs", "tape", "side", "shares", "usual", "volumes", "average", "commission", "volatility", "quotes")


def add_desk_routes(pages, journal, *, content_root, overview, code_step, store, sent_code, body) -> None:
    """The helpers come from game_web.py, which owns the lessons and the player's code."""

    # ----- what the desk has -----

    def strategy_view(job="trade") -> dict:
        name, starter = JOBS[job]["code"], JOBS[job]["starter"]
        draft = journal.draft(name)
        return {"code": starter if draft is None else draft, "saved": draft, "starter": starter, "history": journal.history(name)}

    def job_named(name) -> dict:
        if name not in JOBS:
            raise Refused("The desk has no such job.")
        return JOBS[name]

    def built(state) -> dict[str, dict]:
        return {part["id"]: part for part in state["parts"] if part["installed"]}

    def missing_for(state) -> dict[str, str]:
        """Stocks the desk can't trade yet, and what each still needs."""
        missing = {}
        if "brz" not in state["owned"]:
            missing["BRZ"] = "a licence"
        if "filter" not in built(state):
            missing["CQX"] = "your duplicate filter"
        if "twins" not in state["owned"]:
            missing["DUO"] = "a pairs account"
        return missing

    def inputs_for(state, job="trade") -> dict[str, str | None]:
        """What the player's code may ask for by name, beyond what it always gets, and what each still needs."""
        book = None if "book" in state["owned"] else "the order book feed"
        news = None if "wire" in state["owned"] else "the newswire"
        if job != "trade":
            return {name: news if name == "news" else None for name in JOBS[job]["inputs"]}
        return {"time": None, "limit": None, "memory": None, "news": news, "book": book, "trades": None if "names" in state["owned"] else "trades with names",
                "pulled": book or (None if "pulled" in built(state) else "your pulled price from Training"),
                "stretch": None if "stretch" in built(state) else "your stretch from Training"}

    def limit_for(state) -> int:
        return desk.BIG_POSITION if "limit" in state["owned"] else desk.MAX_POSITION

    def met_kinds() -> list[str]:
        return track.met(journal.desk_days(), journal.read()["desk"].get("rounds", {}))

    def market_maker(job, state, crowded=False):
        """What builds a market for one of the desk's jobs. Trades with names are only there once they've been bought."""
        if job == "quotes":
            return partial(maker.make_market, busy=crowded)
        if job != "trade" or "names" not in state["owned"]:
            return JOBS[job]["market"]

        def make(*args, **kinds):
            market = desk.make_market(*args, **kinds)
            return {**market, "tape": tape.make_tape(market)}
        return make

    def is_deep(state) -> bool:
        """Whether orders trade against the shares really waiting in the book."""
        return bool({"limit", "book"} & set(state["owned"]))

    def setups_for(state, job) -> list[dict]:
        """The desks a result is compared with: slow or fast code, on each piece of hardware up to the next one."""
        hardware = [(False, False), (True, False)] + ([(True, True)] if "rack" in state["owned"] else [])
        if "extra_ms" in job:       # no line to wait for, so only the hardware makes a difference
            return [{"fast_code": False, "rack": rack, "link": link, "delay": job_delay(job, rack, link)} for rack, link in hardware]
        return [{"fast_code": fast, "rack": rack, "link": link,
                 "delay": desk.order_delay(fast_code=fast, rack=rack, link=link)}
                for fast in (False, True) for rack, link in hardware]

    def job_delay(job, rack, link) -> int:
        """How long orders take in a job that doesn't wait for a line."""
        return desk.order_delay(fast_code="extra_ms" in job, rack=rack, link=link) + job.get("extra_ms", 0)

    def installed_part(entry) -> dict:
        """Where the judge finds the player's code for one part of the desk."""
        _, step, name = code_step(entry["unit"], entry["step"])
        record = journal.read()["code"][name]
        # The fast version keeps its delay even if a later pass is slower.
        version = record.get("speed_version") or record["best_version"]
        return {"path": str(journal.version_path(name, version).resolve()), "entry": step["entry"]["name"]}

    def own_answer(state, part_id, *asks) -> dict:
        """What the player's own function says, or why it can't."""
        part = next(part for part in state["parts"] if part["id"] == part_id)
        shown = {name: part.get(name) for name in ("title", "installed", "unit", "step", "problem", "topic")}
        if part["installed"]:
            reply = judge.ask(installed_part(part), list(asks))
            shown.update(values=reply.get("values"), problem_with=None if reply["status"] == "ok" else reply["message"] or reply["status"])
        return shown

    @pages.get("/api/desk")
    def get_desk():
        """What the desk page needs before any of the player's code runs."""
        state = overview()
        missing, saved = missing_for(state), journal.read()
        products = [{"id": name, "about": item["about"], "owned": name not in missing, "need": missing.get(name),
                     "busy": bool(item.get("busy"))} for name, item in desk.PRODUCTS.items()]
        return jsonify(
            game=state, strategy=strategy_view(), margin=desk.MARGIN, limit=limit_for(state),
            orders={"most": desk.ORDERS, "window": desk.ORDER_WINDOW, "gap": desk.ORDER_GAP},
            products=products, inputs=inputs_for(state), levels=[away for away, _ in desk.BOOK_LEVELS], brokers=list(tape.BUSY),
            days=[{"id": name, **desk.DAYS[name]} for name in met_kinds()], **nav(state, saved),
            markets=len(desk.MORE_MARKETS if "cluster" in state["owned"] else desk.OTHER_MARKETS),
            loss_limit=saved["desk"].get("loss_limit", LOSS_LIMIT), seen=saved["desk"].get("seen", []),
            bonus={"credits": game.STRATEGY_BONUS, "wins": game.STRATEGY_BONUS_WINS,
                   "won": "strategy" in saved["bonuses"]})

    def check_owned(job, state) -> None:
        if job["upgrade"] and job["upgrade"] not in state["owned"]:
            title = next(item["title"] for item in state["upgrades"] if item["id"] == job["upgrade"])
            raise Refused(f"The desk doesn't have the {title} yet. See Upgrades.")
        if job.get("opens", "") not in {"", *built(state)}:
            raise Refused(f"This page needs your {game.DESK_PARTS[job['opens']]['title'].lower()} from Training first.")

    @pages.get("/api/desk/job/<name>")
    def get_job(name):
        """What the page of one of the desk's other jobs needs before any of the player's code runs."""
        job, state, saved = job_named(name), overview(), journal.read()
        if name == "trade":
            raise Refused("Trading has its own page.")
        check_owned(job, state)
        missing = missing_for(state)
        return jsonify(
            game=state, strategy=strategy_view(name), inputs=inputs_for(state, name), facts=job["facts"], kinds=job["kinds"],
            streets=[{"id": entry["id"], "title": entry["title"], "firms": {firm: league.FIRMS[firm]["title"] for firm in entry["firms"]}} for entry in league.ROUNDS
                     if entry.get("job") == name and not needs_of(entry, state, saved, ready=True)],
            uses=[part for part in state["parts"] if part["id"] in job["uses"]],
            products=[{"id": stock, "owned": stock not in missing, "need": missing.get(stock)} for stock in job["stocks"]],
            days=[{"id": kind, **desk.DAYS[kind]} for kind in met_kinds()], **nav(state, saved),
            markets=len(desk.MORE_MARKETS if "cluster" in state["owned"] else desk.OTHER_MARKETS), seen=saved["desk"].get("seen", []),
            bonus={"credits": game.STRATEGY_BONUS, "wins": game.STRATEGY_BONUS_WINS, "won": job["bonus"] in saved["bonuses"]})

    def rounds_open(days, saved) -> bool:
        return len(days) >= ROUNDS_AFTER or bool(saved["desk"].get("rounds"))

    def nav(state, saved) -> dict:
        """Which of the desk's pages have opened so far."""
        days, done = journal.desk_days(), {unit["id"] for unit in state["units"] if unit["status"] == "complete"}
        return {"days_traded": len(days), "rounds_open": rounds_open(days, saved), "windows_open": len(days) >= WINDOWS_AFTER,
                "deals_open": bool(days) and any(deal["needs"] in done for deal in deals.DEALS.values()) or bool(saved["desk"].get("deals"))}

    @pages.post("/api/desk/seen")
    def mark_intro_seen():
        """The player has read the card that introduces something new."""
        name = body().get("name")
        if not isinstance(name, str) or len(name) > 40:
            raise Refused("There is no such card.")
        saved = journal.change(lambda data: data["desk"].update(seen=sorted({*data["desk"].get("seen", []), name})), played=False)
        return jsonify(seen=saved["desk"]["seen"])

    @pages.post("/api/desk/buy")
    def buy_upgrade():
        wanted = body().get("upgrade")
        with journal.lock:     # two clicks must not pay twice
            item = next((item for item in overview()["upgrades"] if item["id"] == wanted), None)
            if item is None:
                raise Refused("There is no such upgrade.")
            if item["status"] == "owned":
                return jsonify(overview())
            if item["status"] != "open":
                raise Refused({"soon": "That upgrade is still being built.", "locked": f"{item['need']}.",
                               "short": "You don't have enough credits yet."}[item["status"]])
            bought = {"at": journal.today().isoformat(), "price": item["price"]}
            journal.change(lambda saved: saved["owned"].setdefault(wanted, bought))
            return jsonify(overview())

    # ----- the player's strategy -----

    @pages.post("/api/desk/draft", defaults={"job": "trade"})
    @pages.post("/api/desk/draft/<job>")
    def save_strategy_draft(job):
        journal.save_draft(job_named(job)["code"], sent_code(body()), body().get("based_on"))
        return jsonify(ok=True)

    @pages.get("/api/desk/version/<int:number>", defaults={"job": "trade"})
    @pages.get("/api/desk/version/<job>/<int:number>")
    def get_strategy_version(job, number):
        name = job_named(job)["code"]
        if number not in journal.versions(name):
            raise Refused("There is no such version.")
        return jsonify(code=journal.version_path(name, number).read_text(encoding="utf-8"))

    # ----- trading -----

    def desk_request(products=None):
        """Read the choices on the desk page into things the judge can run.

        A round brings its own `products`. Everywhere else, the player picks one.
        """
        data = body()
        size, tool_id, kind = data.get("size"), data.get("tool"), data.get("strategy")
        job_name = data.get("job", "trade")
        job, trading = job_named(job_name), job_name == "trade"
        if type(size) is not int or not 2 <= size <= 100:
            raise Refused("The window must be from 2 to 100 prices.")
        if kind not in job["kinds"]:
            raise Refused("Pick the house rule or your own strategy.")
        state, parts, tool = overview(), {}, None
        check_owned(job, state)
        products, missing = products or [data.get("product", "AXQ")], missing_for(state)
        for product in products:
            if product not in (desk.PRODUCTS if trading else job["stocks"]):
                raise Refused("There is no such stock.")
            if product in missing:
                raise Refused(f"{product} needs {missing[product]} first. See Upgrades.")
        if tool_id is not None:
            tool = next((item for item in state["tools"] if item["id"] == tool_id), None)
            if tool is None or not tool["installed"]:
                raise Refused("That line isn't built yet. Pass its problem in Training first.")
            parts["line"] = {**installed_part(tool), "init": [size]}
        version = None
        if kind == "mine":
            version = store(job["code"], data)
            parts[job["part"]] = {"path": str(journal.version_path(job["code"], version).resolve()), "entry": job["entry"]}
        most_loss = data.get("stop")
        if most_loss is not None and (type(most_loss) is not int or not 1 <= most_loss <= 100_000):
            raise Refused("Choose a loss of at least 1 cent.")
        if most_loss is not None and most_loss != journal.read()["desk"].get("loss_limit", LOSS_LIMIT):
            journal.change(lambda saved: saved["desk"].update(loss_limit=most_loss), played=False)
        used = {"fees": bool(data.get("fees", True)), "filter": "CQX" in products, "limiter": "CQX" in products,
                "pulled": kind == "mine" and "book" in state["owned"], "heavier": "book" in state["owned"], "stretch": kind == "mine", "risk": most_loss is not None}
        for name, part in built(state).items():
            if used.get(name) if trading else name in job["uses"]:
                parts[name] = installed_part(part)
        if job_name == "options" and "pricer" not in parts or kind == "plan" and "plan" not in parts:
            raise Refused(f"That needs your {'pricing formula' if job_name == 'options' else 'order plan'} from Training first.")
        firms = street(data.get("street"), job_name, state) if job_name in RIVALS and data.get("street") else []
        owned = state["owned"]
        delay = tool["delay"] if tool and "extra_ms" not in job else job_delay(job, "rack" in owned, "link" in owned)
        limit = maker.HOLD if job_name == "quotes" else limit_for(state)
        return {"kind": kind, "setups": setups_for(state, job) if job["timed"] else [], "timed": job["timed"], "product": products[0], "size": size, "tool": tool and tool["id"], "version": version, "state": state,
                "job": job_name, "code": job["code"], "make": market_maker(job_name, state, crowded=bool(firms)),
                "run": {"parts": parts, "delay": delay, "limit": limit, "deep": is_deep(state) and trading, "job": job_name, "size": size,
                        "inputs": inputs_for(state, job_name), "most_loss": most_loss or 0, "asks_up_to": limit, "firms": firms}}

    def street(round_id, job, state) -> list[str]:
        """The firms that work beside the desk on a practice day, once their round is open."""
        entry = next((entry for entry in league.ROUNDS if entry["id"] == round_id and entry.get("job") == job), None)
        if entry is None or needs_of(entry, state, journal.read(), ready=True):
            raise Refused("Those firms aren't there yet.")
        return entry["firms"]

    def what_went_wrong(ran) -> dict:
        return {name: ran.get(name) for name in ("status", "part", "message", "where", "line")}

    def show_run(asked, market, ran) -> dict:
        """One market and what the desk did in it, for the charts."""
        state, parts = asked["state"], asked["run"]["parts"]
        shown = {name: market[name] for name in SHOWN if name in market}
        if "book" in state["owned"] and "book" in market:
            shown["book"] = market["book"]
        reply = {"market": shown, "product": asked["product"], "size": asked["size"], "strategy": asked["kind"],
                 "delay": asked["run"]["delay"], "setups": asked["setups"], "parts": sorted(parts),
                 "one_feed_late": market.get("one_feed_late"), "tool": asked["tool"], "line": None, "screen": None,
                 "results": {}, "problem": None}
        if ran:
            if ran["status"] == "ok":
                reply.update(ran["answers"][-1])
            else:
                reply["problem"] = what_went_wrong(ran)
            reply["printed"] = ran["printed"]
        return reply

    def can_trade(asked) -> bool:
        return bool(asked["tool"]) or asked["kind"] == "mine" or asked["job"] != "trade"

    @pages.post("/api/desk/run")
    def run_desk():
        """Practice on any market, as often as the player likes. Nothing is recorded."""
        seed, day = body().get("seed"), body().get("day", "quiet")
        if type(seed) is not int or not 0 <= seed <= MAX_SEED:
            raise Refused("That market number isn't valid.")
        if day not in met_kinds():
            raise Refused("You haven't had a day like that yet.")
        asked = desk_request()
        market = asked["make"](seed, product=asked["product"], day=day)
        ran = None
        if can_trade(asked):
            delays = [setup["delay"] for setup in asked["setups"]]
            ran = judge.run_desk([market], delays=delays, **asked["run"])
        reply = show_run(asked, market, ran)
        if ran and asked["version"]:
            profit = reply["results"].get(str(asked["run"]["delay"]), {}).get("mine", {}).get("profit")
            journal.log(asked["code"], asked["version"], "desk", status=ran["status"], market=seed, profit=profit)
        journal.change(lambda saved: None)   # trading counts as playing today
        reply["history"] = journal.history(asked["code"])
        return jsonify(reply)

    @pages.post("/api/desk/day")
    def trade_real_days():
        """Trade the next real days. They're new to everyone, happen once and go on the record."""
        count = body().get("count", 1)
        if type(count) is not int or not 1 <= count <= MOST_REAL_DAYS:
            raise Refused(f"Trade from 1 to {MOST_REAL_DAYS} days at a time.")
        asked = desk_request()
        if not can_trade(asked):
            raise Refused("The desk needs a line or a strategy before it can trade a real day.")
        if asked["run"]["firms"]:
            raise Refused("Real days are for your desk alone. Rounds are where you meet other firms.")
        with journal.lock:      # two windows must not both trade day 7
            first = len(journal.desk_days()) + 1
            seeds = [secrets.randbelow(MAX_SEED) for _ in range(count)]
            kinds = [track.kind_of_day(first + at, Random(seed)) for at, seed in enumerate(seeds)]
            markets = [asked["make"](seed, product=asked["product"], day=kind) for seed, kind in zip(seeds, kinds)]
            delay = asked["run"]["delay"]
            ran = judge.run_desk(markets, delays=[setup["delay"] for setup in asked["setups"]], **asked["run"])
            reply = show_run(asked, markets[-1], ran)
            if ran["status"] != "ok":     # broken code never costs a day
                return jsonify({**reply, "history": journal.history(asked["code"])})
            results = [answer["results"][str(delay)][asked["kind"]] for answer in ran["answers"]]
            journal.add_days([{
                "day": first + at, "at": datetime.now().isoformat(timespec="seconds"), "product": asked["product"],
                "kind": kinds[at], "seed": seeds[at], "strategy": asked["kind"], "version": asked["version"],
                "tool": asked["tool"], "size": asked["size"], "delay": delay if asked["timed"] else None, "job": asked["job"],
                **{name: result.get(name, 0) for name in ("profit", "fees", "slippage", "trade_count")},
            } for at, result in enumerate(results)])
            days, before = journal.desk_days(), journal.read()["bonuses"]
            reached = [item for item in track.milestones(track.summary(days)["account"], before) if item["reached"] and not item["paid"]]

            def pay(saved):
                for item in reached:
                    saved["bonuses"][item["id"]] = {"at": journal.today().isoformat(), "credits": item["credits"]}
            journal.change(pay)
        return jsonify({**reply, "history": journal.history(asked["code"]), "real": days[-count:], "earned": reached, **nav(asked["state"], journal.read()),
                        "new_kinds": [{"id": day["kind"], **desk.DAYS[day["kind"]]} for day in days[-count:]
                                      if day["day"] == desk.DAYS[day["kind"]]["after"] + 1 > 1],
                        "days": [{"id": name, **desk.DAYS[name]} for name in met_kinds()]})

    @pages.get("/api/desk/results")
    def get_results():
        state, days = overview(), journal.desk_days()
        profits = [day["profit"] for day in days]
        summary = track.summary(days)
        reply = {"game": state, "days": days, **nav(state, journal.read()), "summary": summary, "kinds": {name: day["title"] for name, day in desk.DAYS.items()},
                 "milestones": track.milestones(summary["account"] if summary else [], journal.read()["bonuses"])}
        if days:
            # Worst fall is measured on the account, which starts with 100 dollars.
            reply["own"] = {"scorecard": own_answer(state, "scorecard", [profits]),
                            "fall": own_answer(state, "fall", [[10_000, *(10_000 + total for total in summary["account"])]])}
        return jsonify(reply)

    def details_of(asked) -> list[str]:
        """What sets this setup apart from another one, besides whose code trades."""
        state, run, found = asked["state"], asked["run"], []
        if asked["tool"]:
            title = next(item["title"] for item in state["tools"] if item["id"] == asked["tool"])
            found.append(f"{title.lower()} of {asked['size']}")
        if asked["timed"]:
            found.append(f"{run['delay']} ms")
        if asked["job"] == "trade" and "fees" in built(state) and "fees" not in run["parts"]:
            found.append("without fees")
        if run["most_loss"]:
            found.append(f"stops at {run['most_loss']}¢")
        return found

    @pages.post("/api/desk/markets")
    def run_many_markets():
        """The same setup on markets the player hasn't been tuning against."""
        asked, day = desk_request(), body().get("day", "quiet")
        if not can_trade(asked):
            raise Refused("The house rule needs one of your lines to trade around.")
        if day not in met_kinds():
            raise Refused("You haven't had a day like that yet.")
        seeds = desk.MORE_MARKETS if "cluster" in asked["state"]["owned"] else desk.OTHER_MARKETS
        markets = [asked["make"](seed, product=asked["product"], day=day) for seed in seeds]
        kind, delay = asked["kind"], asked["run"]["delay"]
        asked["run"]["parts"].pop("heavier", None)      # only the picture needs it
        ran = judge.run_desk(markets, delays=[delay], **asked["run"])
        if ran["status"] != "ok":
            return jsonify(problem=what_went_wrong(ran))
        rows = [{"seed": market["seed"], "profit": answer["results"][str(delay)][kind]["profit"]}
                for market, answer in zip(markets, ran["answers"])]
        wins, bonus = sum(row["profit"] > 0 for row in rows), 0
        # The bonus is judged on the same 20 markets with or without the cluster.
        if kind == "mine" and sum(row["profit"] > 0 for row in rows[:len(desk.OTHER_MARKETS)]) >= game.STRATEGY_BONUS_WINS:
            name = JOBS[asked["job"]]["bonus"]
            with journal.lock:
                if name not in journal.read()["bonuses"]:
                    bonus = game.STRATEGY_BONUS
                    journal.change(lambda saved: saved["bonuses"].setdefault(
                        name, {"at": journal.today().isoformat(), "credits": bonus}))
        return jsonify(rows=rows, delay=delay, strategy=kind, wins=wins, bonus=bonus, version=asked["version"], details=details_of(asked))

    @pages.post("/api/desk/windows")
    def try_every_window():
        """The same setup with other windows, on some markets and on others that were kept aside."""
        asked, day = desk_request(), body().get("day", "quiet")
        if len(journal.desk_days()) < WINDOWS_AFTER:
            raise Refused(f"Trade {WINDOWS_AFTER} real days first.")
        if asked["job"] != "trade" or not asked["tool"]:
            raise Refused("Only a line has a window. Pick one of yours first.")
        if day not in met_kinds():
            raise Refused("You haven't had a day like that yet.")
        seeds = [*desk.OTHER_MARKETS, *desk.ASIDE_MARKETS]
        markets = [asked["make"](seed, product=asked["product"], day=day) for seed in seeds]
        parts = {name: part for name, part in asked["run"]["parts"].items() if name != "heavier"}
        kind, delay = asked["kind"], asked["run"]["delay"]

        def trade(size) -> dict:
            line = {**parts["line"], "init": [size]}
            return judge.run_desk(markets, delays=[delay], **{**asked["run"], "size": size, "parts": {**parts, "line": line}})
        with ThreadPoolExecutor(4) as pool:
            runs = list(pool.map(trade, desk.WINDOWS))
        if broken := next((ran for ran in runs if ran["status"] != "ok"), None):
            return jsonify(problem=what_went_wrong(broken))
        rows, first = [], len(desk.OTHER_MARKETS)
        for size, ran in zip(desk.WINDOWS, runs):
            profits = [answer["results"][str(delay)][kind]["profit"] for answer in ran["answers"]]
            rows.append({"size": size, "tried": round(fmean(profits[:first])), "aside": round(fmean(profits[first:]))})
        return jsonify(rows=rows, each=first, version=asked["version"])

    # ----- rounds against other firms -----

    NEEDS = {"mine": "a strategy of your own", "quote": "prices of your own", "chase": "a rule of your own for gaps", "work": "code of your own for client orders", "clients": "the client desk", "scanner": "your gap scanner", "maker": "the market maker's licence",
             "brz": "the BRZ licence", "filter": "your duplicate filter", "fees": "your fee calculator",
             "limit": "the bigger position limit", "twins": "a pairs account", "wire": "the newswire", "names": "trades with names"}
    OWN_CODE = {"mine": "trade", "quote": "quotes", "chase": "crosses", "work": "clients"}      # needs that come with the player's own code for a job

    def needs_of(entry, state, saved, ready=False) -> list[str]:
        """What still stands between the player and a round. `ready` leaves out code of their own."""
        number = league.ROUNDS.index(entry)
        before = entry.get("after") or (league.ROUNDS[number - 1]["id"] if number else None)
        if before and not saved["desk"].get("rounds", {}).get(before, {}).get("won_at"):
            title = next(item["title"] for item in league.ROUNDS if item["id"] == before)
            return [f"a win in “{title}”"]
        has = {*state["owned"], *built(state)}
        for need, job in OWN_CODE.items():
            if ready or journal.draft(JOBS[job]["code"]) not in (None, JOBS[job]["starter"]):
                has.add(need)
        return [NEEDS[name] for name in entry["needs"] if name not in has]

    def facing(entry) -> dict:
        """Who the player is up against, and how quick they are at this job."""
        firms = {**RIVALS, "clients": clients.RIVALS}.get(entry.get("job"), league.FIRMS)
        return {name: {"title": league.FIRMS[name]["title"], "about": firms[name]["about"], "delay": firms[name].get("delay")} for name in entry["firms"]}

    @pages.get("/api/desk/rounds")
    def get_rounds():
        state, saved, days = overview(), journal.read(), journal.desk_days()
        if not rounds_open(days, saved):
            raise Refused(f"Trade {ROUNDS_AFTER} real days first. Then other firms take an interest.")
        played = saved["desk"].get("rounds", {})
        return jsonify(
            game=state, **nav(state, saved), strategies={job: strategy_view(job) for job in OWN_CODE.values()},
            kinds={name: day["title"] for name, day in desk.DAYS.items()},
            limits={"small": desk.MAX_POSITION, "big": desk.BIG_POSITION, "quotes": maker.HOLD, "crosses": crosses.SHARES},
            delay=desk.order_delay(fast_code=False, rack="rack" in state["owned"], link="link" in state["owned"]),
            rounds=[{**{name: entry.get(name) for name in ("id", "title", "products", "days", "place", "credits", "brief", "fees")},
                     "job": entry.get("job", "trade"), "firms": facing(entry), "own_only": bool({*OWN_CODE} & {*entry["needs"]}), "big": "limit" in entry["needs"], "missing": needs_of(entry, state, saved),
                     **{name: played.get(entry["id"], {}).get(name) for name in ("tries", "best", "won_at", "last")}} for entry in league.ROUNDS])

    @pages.post("/api/desk/round")
    def enter_round():
        entry = next((entry for entry in league.ROUNDS if entry["id"] == body().get("round")), None)
        if entry is None:
            raise Refused("There is no such round.")
        state, saved = overview(), journal.read()
        if not rounds_open(journal.desk_days(), saved):
            raise Refused(f"Trade {ROUNDS_AFTER} real days first.")
        missing = needs_of(entry, state, saved, ready=True)      # the code comes with this request
        if missing:
            raise Refused(f"This round needs {' and '.join(missing)} first.")
        asked = desk_request(entry["products"])
        job = entry.get("job", "trade")
        if asked["job"] != job:
            raise Refused(f"This round is for your {dict(quotes='prices', crosses='two exchanges', clients='client orders').get(job, 'strategy')}.")
        if {*OWN_CODE} & {*entry["needs"]} and asked["kind"] != "mine":
            raise Refused("Only your own code can enter this round.")
        if not can_trade(asked):
            raise Refused("The desk needs a line or a strategy before it can enter.")
        run, big = asked["run"], "limit" in entry["needs"]
        run["parts"].pop("heavier", None)
        if not entry.get("fees"):
            run["parts"].pop("fees", None)
        run.update(firms=entry["firms"], timeout=ROUND_SECONDS)
        if job == "trade":
            run.update(limit=desk.BIG_POSITION if big else desk.MAX_POSITION, deep=big)
        make = market_maker(job, state, crowded=True)
        # New days every time, so a round can't be learned by heart.
        days = [{"product": product, "kind": kind, "seed": secrets.randbelow(MAX_SEED)} for product in entry["products"] for kind in entry["days"]]
        ran = judge.run_desk([make(day["seed"], product=day["product"], day=day["kind"]) for day in days], delays=[], **run)
        if ran["status"] != "ok":
            return jsonify(problem=what_went_wrong(ran), printed=ran["printed"])
        results = [answer["results"][str(run["delay"])][asked["kind"]] for answer in ran["answers"]]
        yours = [result["profit"] for result in results]
        theirs = [result["rivals"] for result in results] if job in RIVALS else [answer["firms"] for answer in ran["answers"]]
        table = league.standings(yours, {name: [day[name] for day in theirs] for name in entry["firms"]})
        place = next(row["place"] for row in table if row["id"] == "you")
        won = place <= entry["place"]
        last = {"place": place, "table": table, "days": [{**day, "profit": profit} for day, profit in zip(days, yours)],
                "delay": run["delay"], "strategy": asked["kind"], "version": asked["version"], "size": asked["size"]}
        paid = {"credits": 0}

        def record(data):
            entry_record = data["desk"].setdefault("rounds", {}).setdefault(entry["id"], {"tries": 0, "best": place, "won_at": None})
            entry_record.update(tries=entry_record["tries"] + 1, best=min(place, entry_record["best"]), last=last)
            if won and not entry_record["won_at"]:
                entry_record["won_at"] = journal.today().isoformat()
            if won and f"round-{entry['id']}" not in data["bonuses"]:
                paid["credits"] = entry["credits"]
                data["bonuses"][f"round-{entry['id']}"] = {"at": journal.today().isoformat(), "credits": entry["credits"]}
        journal.change(record)
        if asked["version"]:
            journal.log(asked["code"], asked["version"], "round", status="ok", round=entry["title"], place=place, of=len(table))
        return jsonify(problem=None, printed=ran["printed"], won=won, credits=paid["credits"], **last)

    add_deal_routes(pages, journal, content_root=content_root, overview=overview, nav=nav, store=store, sent_code=sent_code, body=body)
