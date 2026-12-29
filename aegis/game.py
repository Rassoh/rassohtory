"""Game rules: what is finished, what is open, XP and rank.

Everything is worked out from the lesson files and the saved journal, so there is
no separate score that could drift from what the player has done.
"""

from datetime import date, timedelta

from . import content, desk, mastery

XP = {"lesson": 10, "resources": 10, "quiz_first_try": 10, "quiz_later": 4,
      "warmup": 25, "easy": 50, "medium": 90, "hard": 140}
SPEED_SHARE = 0.5     # extra XP for a passed speed trial
HINT_COSTS = (5, 10, 15)   # first, second and third hint on one problem
ANSWER_COST = 5            # showing a quiz answer
RETURN_SHARE = 0.5    # extra XP, once, for solving it again from blank on a later day
PEEK_SHARE = 0.2      # what it costs to reopen old code and solutions on a later day

RANKS = [(0, "Intern"), (150, "Desk analyst"), (400, "Junior trader"), (900, "Trader"),
         (1800, "Senior trader"), (3200, "Portfolio manager"), (5000, "Partner")]

DESK_TOOLS = {
    "average": {"title": "Moving average", "colour": "average"},
    "weighted": {"title": "Weighted average", "colour": "weighted"},
}

# Parts of the desk that aren't a line. `content` calls these production challenges.
DESK_PARTS = {
    "fees": {"title": "Fee calculator", "icon": "bank",
             "benefit": "Takes the exchange's fee off every trade, so you see the profit you'd really keep. You can switch it off to compare."},
    "filter": {"title": "Duplicate filter", "icon": "feed",
               "benefit": "Lets the desk listen to two price feeds at once and ignore the second copy. That opens CQX, a busy stock whose prices can arrive late."},
    "fall": {"title": "Worst fall", "icon": "line",
             "benefit": "Your own code measures the worst stretch your account has been through, on the Results page."},
    "scorecard": {"title": "Scorecard", "icon": "bank",
                  "benefit": "Your own code works out the Sharpe ratio of your real trading days: how much you make for each cent of ups and downs."},
    "risk": {"title": "Risk guard", "icon": "shield",
             "benefit": "Watches every decision. Once the day's loss reaches the amount you choose, it takes the desk out of the market until tomorrow."},
    "pulled": {"title": "Pulled price", "icon": "book",
               "benefit": "With the order book feed, your strategy can ask for `pulled`: the price your code says the book is leaning towards."},
    "heavier": {"title": "Book gauge", "icon": "book",
                "benefit": "With the order book feed, a gauge beside the book shows which side is heavier, worked out by your code."},
    "stretch": {"title": "Stretch gauge", "icon": "line",
                "benefit": "Your strategy can ask for `stretch`: how unusual the price is right now, worked out by your code from the last prices in the window. It suits DUO, the pair of linked stocks."},
    "plan": {"title": "Order plan", "icon": "clock",
             "benefit": "On the Clients page, your code splits each client's order over the day instead of the desk's even split."},
    "pricer": {"title": "Option pricer", "icon": "line",
               "benefit": "On the Options page, your formula says what every option is worth, so the desk can buy the cheap ones and sell the dear ones."},
    "scanner": {"title": "Gap scanner", "icon": "feed",
                "benefit": "Watches two exchanges at once and finds the moments when one sells for less than the other pays. It opens the page Two exchanges."},
    "limiter": {"title": "Order limiter", "icon": "clock",
                "benefit": f"The CQX exchange takes at most {desk.ORDERS} orders in any {desk.ORDER_WINDOW} ms. Without a limiter the desk waits {desk.ORDER_GAP} ms after every order. Yours sends each order as soon as the rule allows."},
}
ON_DESK = {**DESK_TOOLS, **DESK_PARTS}

# Things to buy for the desk. Every XP earned in Training also pays one credit.
# Buying spends credits, never XP, so it can't lower a rank. `needs` is what has to
# be learned first. `opens` is the topic that stays closed until this is bought.
UPGRADES = [
    {"id": "brz", "title": "BRZ market licence", "price": 100, "icon": "feed",
     "needs": {"unit": "sliding-window", "step": "moving-average"}, "opens": "quotes-and-spreads",
     "benefit": "Trade a second stock, BRZ. It jumps further than AXQ, but costs more to get in and out of."},
    {"id": "rack", "title": "Server rack", "price": 200, "icon": "rack",
     "needs": {"unit": "sliding-window"}, "opens": "numpy-and-pandas",
     "benefit": "Puts the desk beside the exchange, so every order arrives 1 ms sooner. Slow code still adds its own 3 ms."},
    {"id": "names", "title": "Trades with names", "price": 250, "icon": "book",
     "needs": {"unit": "dicts-and-sets"}, "opens": None,
     "benefit": "Shows every trade that other people make, and which broker it came through. Your strategy can ask for `trades` and decide whose are worth following."},
    {"id": "cluster", "title": "Test cluster", "price": 250, "icon": "rack",
     "needs": {"unit": "threads-and-races"}, "opens": None,
     "benefit": "Tests your setup on 100 other markets instead of 20, so you can tell a small improvement from luck."},
    {"id": "wire", "title": "Newswire", "price": 300, "icon": "feed",
     "needs": {"unit": "event-loops"}, "opens": None,
     "benefit": f"Your strategy can ask for `news`. On news days a headline comes out {desk.NEWS_LEAD} ms before the price moves, which only a fast desk can use fully."},
    {"id": "twins", "title": "Pairs account", "price": 350, "icon": "feed",
     "needs": {"unit": "mean-reversion"}, "opens": None,
     "benefit": "Trade DUO, the gap between two linked stocks. It hardly cares whether the whole market goes up or down, only whether the two drift apart."},
    {"id": "limit", "title": "Bigger position limit", "price": 400, "icon": "bank",
     "needs": {"unit": "profit-and-positions"}, "opens": "risk-limits",
     "benefit": f"Lets your strategy hold up to {desk.BIG_POSITION} shares either way instead of {desk.MAX_POSITION}. Good and bad calls both count for more, and a large order can use up the shares waiting at the best price."},
    {"id": "book", "title": "Order book feed", "price": 600, "icon": "book",
     "needs": {"unit": "order-book"}, "opens": "market-making",
     "benefit": "Shows the shares waiting at the three best prices on each side. Your strategy can ask for `book` and read it too."},
    {"id": "maker", "title": "Market maker's licence", "price": 500, "icon": "bank",
     "needs": {"unit": "market-making"}, "opens": "inventory",
     "benefit": "Opens a new page on the Desk. Instead of paying the gap between bid and ask, you set your own two prices and customers come to you."},
    {"id": "clients", "title": "Client desk", "price": 300, "icon": "bank",
     "needs": {"unit": "execution-algorithms"}, "opens": None,
     "benefit": "Clients hand you orders that are too big to trade in one go. You promise them the day's average price, and keep a fee and whatever you do better."},
    {"id": "options", "title": "Options desk", "price": 600, "icon": "line",
     "needs": {"unit": "greeks-and-hedging"}, "opens": None,
     "benefit": "Trade options that other firms have priced wrongly, using your own formula, and hedge them with shares."},
    {"id": "link", "title": "Microwave link", "price": 700, "icon": "feed", "after": "rack",
     "needs": {"unit": "networks"}, "opens": "latency-arbitrage",
     "benefit": "Sends orders through the air instead of a cable. The trip to the exchange drops from 1 ms to less than one. Slow code still adds its own 3 ms."},
]
STRATEGY_BONUS = 200         # credits, once for each kind of code on the desk that holds up
STRATEGY_BONUS_WINS = 15     # profitable markets needed out of 20


def key(unit_id: str, step_id: str) -> str:
    return f"{unit_id}/{step_id}"


def practice(code: dict, today: str) -> dict:
    """Whether a solved problem is open, due to go blank, or being tried afresh.

    Passing opens the hints, the solutions and every old version. The first time the
    problem is opened on a later day it goes blank and all of that closes, until it is
    passed again or the player pays to peek. `code` is the saved record for one problem.
    """
    opened = code.get("opened_on") or code.get("passed_at")
    fresh = bool(opened) and code.get("reset_on", "") > opened
    return {"open": bool(opened) and not fresh, "fresh": fresh,
            "due": bool(opened) and not fresh and today > opened}


def peek_cost(step: dict) -> int:
    return round(XP[step["difficulty"]] * PEEK_SHARE)


def code_xp(step: dict, *, speed: bool, again: bool) -> int:
    return round(XP[step["difficulty"]] * (1 + SPEED_SHARE * speed + RETURN_SHARE * again))


def events_of(name: str, saved: dict) -> list[dict]:
    bought = saved["hints"].get(name, {}).get("count", 0)
    return mastery.events_of(saved["code"].get(name, {}), bought)


def solved_alone(name: str, saved: dict) -> bool:
    return any(event["event"] == "pass" and event["how"] == "alone" for event in events_of(name, saved))


def problem_mastery(unit: dict, step: dict, saved: dict) -> dict:
    name = key(unit["id"], step["id"])
    varied = [event for other in content.variations(unit, step["id"])
              for event in events_of(key(unit["id"], other["id"]), saved)]
    return mastery.replay(events_of(name, saved), varied, tried=bool(saved["code"].get(name, {}).get("submits")))


def stage_of(step: dict) -> str:
    if step["type"] != "code":
        return "theory"
    return step.get("stage") or ("guided" if step["difficulty"] == "warmup" else "independent")


STAGES = ("theory", *content.STAGES)


def stage_counts(steps: list[dict], states: list[dict]) -> list[dict]:
    """How far through each kind of work a topic is. Leaves out kinds it doesn't have."""
    counts = {name: [0, 0] for name in STAGES}
    for step, state in zip(steps, states):
        counts[stage_of(step)][0] += state["done"]
        counts[stage_of(step)][1] += 1
        if "speed" in step:
            counts["optimise"][0] += state["speed"]
            counts["optimise"][1] += 1
        if step.get("desk") in ON_DESK and stage_of(step) != "production":
            counts["production"][0] += state["done"]
            counts["production"][1] += 1
    return [{"id": name, "done": done, "total": total} for name, (done, total) in counts.items() if total]


def step_state(unit_id: str, step: dict, saved: dict) -> dict:
    """What the player has done on one step, and the XP it earned."""
    name = key(unit_id, step["id"])
    done = name in saved["done"]
    state = {"id": step["id"], "type": step["type"], "title": step["title"],
             "minutes": step.get("minutes"), "optional": bool(step.get("optional")),
             "done": done, "xp": 0, "worth": 0}
    if step["type"] in ("lesson", "resources"):
        state["worth"] = XP[step["type"]]
        state["xp"] = state["worth"] if done else 0
    elif step["type"] == "quiz":
        answers = saved["quiz"].get(name, {})
        state["worth"] = XP["quiz_first_try"] * len(step["questions"])
        state["xp"] = sum(
            (XP["quiz_first_try"] if answer["tries"] == 1 else XP["quiz_later"])
            for answer in answers.values() if answer.get("correct"))
        state["answers"] = answers
    else:
        code = saved["code"].get(name, {})
        base = XP[step["difficulty"]]
        state.update(
            difficulty=step["difficulty"], has_speed="speed" in step, desk=step.get("desk"),
            speed=bool(code.get("speed_at")), again=bool(code.get("again_at")),
            passed_at=code.get("passed_at"), tries=code.get("submits", 0))
        extra = SPEED_SHARE * ("speed" in step) + RETURN_SHARE
        state["worth"] = round(base * (1 + extra))
        if done:
            state["xp"] = code_xp(step, speed=state["speed"], again=state["again"])
    return state


def unit_state(unit: dict, saved: dict) -> dict:
    steps = [step_state(unit["id"], step, saved) for step in unit["steps"]]
    varied = [{**step_state(unit["id"], step, saved), "of": step["of"], "blocked_by": None,
               "mastery": {**problem_mastery(unit, step, saved), "due": None}}    # reviews are for the main problem
              for step in content.variations(unit)]
    for step, state in zip(unit["steps"], steps):
        if step["type"] == "code":
            state["mastery"] = problem_mastery(unit, step, saved)
    titles = {step["id"]: step["title"] for step in content.code_steps(unit)}
    proof = [{"id": name, "title": titles[name], "alone": solved_alone(key(unit["id"], name), saved)}
             for name in unit.get("proof", [])]
    proven = bool(proof) and all(item["alone"] for item in proof)
    # Coding problems open in order, except the ones that prove the topic.
    # Reading, videos and quizzes are always open.
    blocked_by = None
    free = {item["id"] for item in proof}
    for step in steps:
        held = step["type"] == "code" and not step["done"] and not proven and step["id"] not in free
        step["blocked_by"] = blocked_by if held else None
        if step["type"] == "code" and not step["optional"] and not step["done"] and not blocked_by:
            blocked_by = step["title"]
    needed = [step for step in steps if not step["optional"]]
    finished = sum(step["done"] for step in needed)
    following = next((step for step in needed if not step["done"]), None)
    problems = [step["mastery"]["level"] for step in steps if "mastery" in step]
    return {"steps": steps, "variations": varied, "finished": finished, "needed": len(needed),
            "complete": proven or (bool(needed) and finished == len(needed)),
            "proof": proof, "proven": proven, "stages": stage_counts(unit["steps"], steps),
            "mastered": problems.count("mastered"), "problems": len(problems),
            "next": following["id"] if following else None,
            "xp": sum(step["xp"] for step in steps + varied)}


def reviews(units: dict[str, dict], saved: dict, today: str) -> dict:
    """Problems to come back to today, longest overdue first, and what is coming up."""
    due, ahead = [], []
    for unit in units.values():
        states = unit_state(unit, saved)
        for step in states["steps"]:
            state = step.get("mastery")
            if not state or not state["due"]:
                continue
            # One the player hasn't solved yet, if there is one.
            varied = [item["id"] for item in sorted(states["variations"], key=lambda item: item["done"]) if item["of"] == step["id"]]
            entry = {"unit": unit["id"], "topic": unit["title"], "step": step["id"], "title": step["title"],
                     "variation": varied[0] if varied else None, **state}
            (due if state["due"] <= today else ahead).append(entry)
    due.sort(key=lambda entry: entry["due"])
    next_day = min((entry["due"] for entry in ahead), default=None)
    return {"due": due, "next_day": next_day, "next_count": sum(entry["due"] == next_day for entry in ahead)}


def trees(tree: dict, units: dict[str, dict], entries: list[dict], saved: dict) -> list[dict]:
    """The skill trees, the role each leads to, and what it adds to the Desk today."""
    result = []
    for track in tree["tracks"]:
        here = [entry for entry in entries if entry["track"] == track["id"]]
        ids = {entry["id"] for entry in here}
        adds = [{"title": ON_DESK[step["desk"]]["title"], "got": key(name, step["id"]) in saved["done"]}
                for name, unit in units.items() if name in ids
                for step in unit["steps"] if step.get("desk") in ON_DESK]
        adds += [{"title": item["title"], "got": item["id"] in saved["owned"]}
                 for item in UPGRADES if item["needs"]["unit"] in ids]
        done = sum(entry["status"] == "complete" for entry in here)
        result.append({**track, "topics": len(here), "written": sum(entry["status"] != "planned" for entry in here),
                       "done": done, "mastered": sum(entry["mastered"] for entry in here),
                       "problems": sum(entry["problems"] for entry in here),
                       "adds": adds, "earned": bool(here) and done == len(here)})
    return result


def map_state(tree: dict, units: dict[str, dict], saved: dict) -> list[dict]:
    """One entry per unit on the learning map, with why it is closed if it is."""
    states = {unit_id: unit_state(unit, saved) for unit_id, unit in units.items()}
    titles = {unit["id"]: unit["title"] for unit in tree["units"]}
    known = set(saved["known"])
    ready = {unit["id"] for unit in tree["units"] if unit["id"] in units}
    gates = {item["opens"]: item for item in UPGRADES if item["opens"] and item["id"] not in saved["owned"]}
    starts = {unit["id"]: unit.get("start", "new") for unit in tree["units"]}

    # A topic counts as started once anything in it was read, answered or run.
    started = {name.split("/")[0] for kind in ("done", "quiz", "resources", "code") for name in saved[kind]}

    def satisfied(unit_id):
        # A topic that isn't built yet, or that the player likely knows, blocks nothing.
        return (unit_id in known or unit_id not in ready
                or starts[unit_id] == "review" or states[unit_id]["complete"])

    result = []
    for unit in tree["units"]:
        state = states.get(unit["id"])
        waiting = [titles[item] for item in unit.get("requires", []) if not satisfied(item)]
        gate = gates.get(unit["id"])
        if unit["id"] in started | known | set(saved["opened"]):
            waiting, gate = [], None    # new lessons or upgrades never close an open topic
        elif unit.get("stays_open"):
            waiting = []                # but an upgrade still has to be bought
        if state is None:
            status = "planned"
        elif state["complete"]:
            status = "complete"
        elif waiting or gate:
            status = "locked"
        else:
            status = "open"
        entry = {name: unit.get(name) for name in
                 ("id", "track", "title", "summary", "requires", "start", "topics", "practice", "unlocks")}
        entry.update(status=status, started=unit["id"] in started, waiting_for=waiting, upgrade=gate and gate["title"], known=unit["id"] in known,
                     finished=state["finished"] if state else 0,
                     needed=state["needed"] if state else 0,
                     next=state["next"] if state else None,
                     proof=state["proof"] if state else [], proven=bool(state and state["proven"]),
                     stages=state["stages"] if state else [],
                     mastered=state["mastered"] if state else 0, problems=state["problems"] if state else 0)
        result.append(entry)
    return result


def path_state(tree: dict, entries: list[dict], saved: dict) -> dict | None:
    """The path the player follows: topics from any tree in a recommended order, and which one is next."""
    paths = tree.get("paths", [])
    if not paths:
        return None
    path = next((item for item in paths if item["id"] == saved["path"]), paths[0])
    by_id = {entry["id"]: entry for entry in entries}
    settled = lambda entry: entry["known"] or entry["status"] == "complete"

    def way_in(entry, seen=()):
        """The topic itself if it's open. If not, the first open one of those that it waits for."""
        if entry["status"] == "open":
            return entry
        before = [by_id[name] for name in entry["requires"] or [] if name not in seen and by_id[name]["title"] in entry["waiting_for"]]
        return next(filter(None, (way_in(item, (*seen, entry["id"])) for item in before)), None)

    topics = [by_id[name] for name in path["units"] if name in by_id]
    left = [topic for topic in topics if not settled(topic) and topic["status"] != "planned"]
    first, following = next(((topic, start) for topic in left if (start := way_in(topic))), (None, None))
    return {"id": path["id"], "title": path["title"],
            "done": sum(map(settled, topics)), "total": len(topics), "units": path["units"],
            "next": following and following["id"], "opens": first["title"] if first is not following else None,
            "after": [topic["id"] for topic in left if topic not in (first, following)][:3],
            "all": [{name: item[name] for name in ("id", "title", "about")} for item in paths]}


def upgrade_state(tree: dict, units: dict[str, dict], saved: dict, credits: int) -> list[dict]:
    """The shop: what is owned, what can be bought, and what is missing if not."""
    titles = {unit["id"]: unit["title"] for unit in tree["units"]}
    shop = []
    for item in UPGRADES:
        unit_id, step_id = item["needs"]["unit"], item["needs"].get("step")
        unit = units.get(unit_id)
        step = next((step for step in unit["steps"] if step["id"] == step_id), None) if unit and step_id else None
        learned = False
        if step:
            learned = key(unit_id, step_id) in saved["done"]
        elif unit and not step_id:
            learned = unit_state(unit, saved)["complete"]
        before = next((other["title"] for other in UPGRADES if other["id"] == item.get("after")
                       and other["id"] not in saved["owned"]), None)
        owned = item["id"] in saved["owned"]
        ready = unit is not None and (step is not None or not step_id)
        status = ("owned" if owned else "soon" if not ready else "locked" if not learned or before
                  else "short" if credits < item["price"] else "open")
        shop.append({**item, "status": status, "learned": learned,
                     "need": f"Buy the {before} first" if learned and before else f"Pass “{step['title']}” first" if step
                     else f"Finish the topic “{titles.get(unit_id, unit_id)}” first",
                     "opens_title": titles.get(item["opens"]), "opens_ready": item["opens"] in units})
    return shop


def count_work(units: dict[str, dict], saved: dict) -> dict:
    """Totals across every topic with lessons, for the progress card."""
    counts = {name: {"done": 0, "total": 0} for name in ("lessons", "questions", "problems", "mastered")}
    for unit_id, unit in units.items():
        for step in unit["steps"]:
            name = key(unit_id, step["id"])
            if step["type"] == "quiz":
                answers = saved["quiz"].get(name, {})
                counts["questions"]["total"] += len(step["questions"])
                counts["questions"]["done"] += sum(bool(item.get("settled")) for item in answers.values())
            else:
                group = counts["problems" if step["type"] == "code" else "lessons"]
                group["total"] += 1
                group["done"] += name in saved["done"]
                if step["type"] == "code":
                    counts["mastered"]["total"] += 1
                    counts["mastered"]["done"] += problem_mastery(unit, step, saved)["level"] == "mastered"
    return counts


def rank_for(xp: int) -> dict:
    current = max(index for index, (floor, _) in enumerate(RANKS) if xp >= floor)
    floor, title = RANKS[current]
    following = RANKS[current + 1] if current + 1 < len(RANKS) else None
    return {"title": title, "floor": floor, "number": current + 1,
            "next_title": following[1] if following else None,
            "next_at": following[0] if following else None}


def streak(days: list[str], today: date) -> int:
    """Days in a row up to today. Yesterday still counts until today is over."""
    played = set(days)
    day = today if today.isoformat() in played else today - timedelta(days=1)
    count = 0
    while day.isoformat() in played:
        count += 1
        day -= timedelta(days=1)
    return count
