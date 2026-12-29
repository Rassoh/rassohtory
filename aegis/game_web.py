"""Web routes for the learning game: map, lessons and editor. The desk's are in desk_web.py."""

from flask import Blueprint, jsonify, render_template, request

from datetime import datetime

from . import content, desk, game, judge, suggest
from .desk_web import add_desk_routes
from .journal import Journal
from .refused import Refused

MAX_CODE = 200_000


def create_blueprint(journal: Journal, content_root=content.CONTENT, on_ping=lambda: None) -> Blueprint:
    pages = Blueprint("game", __name__)

    # ----- helpers -----

    def body() -> dict:
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    def load_units(tree):
        units, broken = {}, []
        for entry in tree["units"]:
            if entry["status"] != "ready":
                continue
            try:
                units[entry["id"]] = content.load_unit(entry["id"], content_root)
            except content.ContentError as error:
                broken.append(str(error))   # one bad file must not close the game
        return units, broken

    def overview() -> dict:
        saved = journal.read()
        tree = content.load_tree(content_root)
        units, broken = load_units(tree)
        entries = game.map_state(tree, units, saved)
        fresh = [entry["id"] for entry in entries
                 if entry["status"] == "open" and not entry["known"] and entry["id"] not in saved["opened"]]
        if fresh:
            journal.change(lambda data: data.update(opened=sorted({*data["opened"], *fresh})), played=False)
        earned = sum(game.unit_state(unit, saved)["xp"] for unit in units.values())
        spent = sum(item["cost"] for item in saved["spent"])
        xp = max(0, earned - spent)
        paid = sum(item["price"] for item in saved["owned"].values())
        credits = earned + sum(item["credits"] for item in saved["bonuses"].values()) - paid
        rack, link = "rack" in saved["owned"], "link" in saved["owned"]
        tools = []
        for unit_id, unit in units.items():
            for step in unit["steps"]:
                if step["type"] == "code" and step.get("desk") in game.DESK_TOOLS:
                    code = saved["code"].get(game.key(unit_id, step["id"]), {})
                    tools.append({
                        "id": step["desk"], **game.DESK_TOOLS[step["desk"]],
                        "unit": unit_id, "step": step["id"], "problem": step["title"],
                        "installed": bool(code.get("best_version")),
                        "fast": bool(code.get("speed_at")),
                        "delay": desk.order_delay(fast_code=bool(code.get("speed_at")), rack=rack, link=link),
                    })
        parts = {name: {"id": name, **item, "installed": False} for name, item in game.DESK_PARTS.items()}
        for unit_id, unit in units.items():
            for step in unit["steps"]:
                if step["type"] == "code" and step.get("desk") in parts:
                    code = saved["code"].get(game.key(unit_id, step["id"]), {})
                    parts[step["desk"]].update(unit=unit_id, step=step["id"], problem=step["title"], topic=unit["title"],
                                               installed=bool(code.get("best_version")))
        today = journal.today().isoformat()
        return {"tracks": game.trees(tree, units, entries, saved), "units": entries,
                "path": game.path_state(tree, entries, saved),
                "today": today, "reviews": game.reviews(units, saved, today),
                "xp": xp, "earned": earned, "spent": spent,
                "counts": game.count_work(units, saved),
                "rank": game.rank_for(xp), "streak": game.streak(saved["days"], journal.today()),
                "credits": credits, "upgrades": game.upgrade_state(tree, units, saved, credits),
                "tools": tools, "owned": sorted(saved["owned"]), "parts": list(parts.values()), "broken": broken}

    def code_step(unit_id, step_id) -> tuple[dict, dict, str]:
        unit = content.load_unit(unit_id, content_root)
        return unit, content.find_step(unit, step_id, "code"), game.key(unit_id, step_id)

    def sent_code(data) -> str:
        code = data.get("code")
        if not isinstance(code, str) or len(code) > MAX_CODE:
            raise Refused("The code was missing or far too long, so nothing was saved.")
        return code

    def store(name, data) -> int:
        """Save what was sent before running it, so a crash can't lose it."""
        code = sent_code(data)
        journal.save_draft(name, code, data.get("based_on"))
        return journal.keep_version(name, code)

    def judge_step(step, name, version, tests, limit) -> dict:
        return judge.check_step(journal.version_path(name, version), step, tests, limit)

    def practice(name, saved) -> dict:
        return game.practice(saved["code"].get(name, {}), journal.today().isoformat())

    def record(saved, name, event, **details):
        """Add to a problem's history of tries, which its mastery is worked out from."""
        code = saved["code"].setdefault(name, {})
        code["events"] = game.events_of(name, saved) + ([] if event is None else [
            {"event": event, **details, "day": journal.today().isoformat(),
             "at": datetime.now().isoformat(timespec="milliseconds")}])

    def is_shut(name, version, saved) -> bool:
        """Old versions stay shut while a solved problem is being tried afresh."""
        return practice(name, saved)["fresh"] and version <= saved["code"][name].get("reset_version", 0)

    def history(name, saved=None) -> list[dict]:
        saved = saved or journal.read()
        return [{**entry, "shut": is_shut(name, entry["version"], saved)}
                for entry in journal.history(name)]

    @pages.errorhandler(content.ContentError)
    def bad_content(error):
        return jsonify(error=str(error)), 404

    @pages.errorhandler(Refused)
    def refused(error):
        return jsonify(error=str(error)), 400

    # ----- pages and progress -----

    @pages.get("/")
    def home():
        return render_template("game.html")

    @pages.post("/api/ping")
    def ping():
        on_ping()
        return jsonify(ok=True)

    @pages.post("/api/suggest")
    def suggestions():
        data = body()
        code, line, column = data.get("code"), data.get("line"), data.get("column")
        if not isinstance(code, str) or type(line) is not int or type(column) is not int:
            raise Refused("Send the code, a line and a column.")
        return jsonify((suggest.call if data.get("want") == "call" else suggest.names)(code, line, column))

    @pages.get("/api/game")
    def get_game():
        return jsonify(overview())

    @pages.post("/api/known")
    def set_known():
        data = body()
        unit_id, known = data.get("unit"), data.get("known")
        tree = content.load_tree(content_root)["units"]
        if unit_id not in {unit["id"] for unit in tree}:
            raise Refused("There is no such topic.")
        after = {unit["id"] for unit in tree if unit_id in unit.get("requires", [])}

        def edit(saved):
            others = [item for item in saved["known"] if item != unit_id]
            saved["known"] = others + [unit_id] if known else others
            if not known:    # let the topics after it be judged afresh
                saved["opened"] = [item for item in saved["opened"] if item not in after]
        journal.change(edit)
        return jsonify(overview())

    @pages.post("/api/path")
    def choose_path():
        chosen = body().get("path")
        if chosen not in [path["id"] for path in content.load_tree(content_root).get("paths", [])]:
            raise Refused("There is no such path.")
        journal.change(lambda saved: saved.update(path=chosen), played=False)
        return jsonify(overview())

    @pages.get("/api/unit/<unit_id>")
    def get_unit(unit_id):
        unit = content.load_unit(unit_id, content_root)
        saved = journal.read()
        state = game.unit_state(unit, saved)
        def show(step, status) -> dict:
            shown = {name: value for name, value in step.items()
                     if name not in ("tests", "speed", "followups", "related", "questions", "hints", "tables")}
            if step["type"] == "quiz":
                # The answer stays on the server until the question is answered.
                shown["questions"] = []
                for question in step["questions"]:
                    settled = status["answers"].get(question["id"], {}).get("settled")
                    hidden = () if settled else ("answer", "explain")
                    shown["questions"].append(
                        {name: value for name, value in question.items() if name not in hidden})
            if step["type"] == "resources":
                shown["seen"] = saved["resources"].get(game.key(unit_id, step["id"]), [])
            if step["type"] == "code":
                shown["test_count"] = len(step["tests"])
                if step.get("language") == "sql":
                    first = next(test for test in step["tests"] if test.get("sample"))
                    tables = first.get("tables") or step["tables"]
                    shown["sample"] = {"tables": [{"name": name, **table} for name, table in tables.items()],
                                       "rows": first["expected"]}
                shown["hint_count"] = len(step.get("hints", []))
                shown["speed_title"] = step.get("speed", {}).get("title")
                now = practice(game.key(unit_id, step["id"]), saved)
                if now["open"] and not now["due"]:   # some of these links solve the problem
                    shown["followups"] = step.get("followups", [])
                    shown["related"] = step.get("related", [])
            return {**shown, "state": status}

        # A variation appears once its problem is solved, or if it's part of the proof.
        solved = {status["id"] for status in state["steps"] if status["done"]}
        early = {item["id"] for item in state["proof"]}
        return jsonify(id=unit["id"], title=unit["title"], goal=unit["goal"], today=journal.today().isoformat(),
                       steps=[show(*pair) for pair in zip(unit["steps"], state["steps"])],
                       variations=[show(step, status) for step, status in zip(content.variations(unit), state["variations"])
                                   if step["of"] in solved or step["id"] in early],
                       **{name: state[name] for name in ("finished", "needed", "complete", "next", "proof", "proven",
                                                         "stages", "mastered", "problems")})

    @pages.post("/api/unit/<unit_id>/<step_id>/done")
    def finish_step(unit_id, step_id):
        step = content.find_step(content.load_unit(unit_id, content_root), step_id)
        if step["type"] not in ("lesson", "resources"):
            raise Refused("This step is finished by answering it.")
        journal.finish(game.key(unit_id, step_id))
        return jsonify(ok=True)

    @pages.post("/api/unit/<unit_id>/<step_id>/seen")
    def mark_seen(unit_id, step_id):
        step = content.find_step(content.load_unit(unit_id, content_root), step_id, "resources")
        item, seen = body().get("item"), body().get("seen")
        if type(item) is not int or not 0 <= item < len(step["items"]):
            raise Refused("There is no such link.")

        def edit(saved):
            current = set(saved["resources"].get(game.key(unit_id, step_id), []))
            current = current | {item} if seen else current - {item}
            saved["resources"][game.key(unit_id, step_id)] = sorted(current)
        journal.change(edit)
        return jsonify(ok=True)

    @pages.post("/api/unit/<unit_id>/<step_id>/answer")
    def answer(unit_id, step_id):
        step = content.find_step(content.load_unit(unit_id, content_root), step_id, "quiz")
        data = body()
        question = next((q for q in step["questions"] if q["id"] == data.get("question")), None)
        choice, reveal = data.get("choice"), data.get("reveal") is True
        if question is None:
            raise Refused("There is no such question.")
        if not reveal and (type(choice) is not int or not 0 <= choice < len(question["options"])):
            raise Refused("Pick one of the options.")
        name = game.key(unit_id, step_id)
        correct = not reveal and choice == question["answer"]

        def edit(saved):
            answers = saved["quiz"].setdefault(name, {})
            record = answers.setdefault(question["id"], {"tries": 0, "correct": False, "settled": False})
            if not record["settled"]:
                record["tries"] += not reveal
                record["correct"] = correct
                record["settled"] = correct or reveal
            if all(answers.get(q["id"], {}).get("settled") for q in step["questions"]):
                saved["done"].setdefault(name, journal.today().isoformat())

        def edit_and_charge(saved):
            before = saved["quiz"].get(name, {}).get(question["id"], {}).get("settled")
            edit(saved)
            if reveal and not before:
                saved["spent"].append({"for": f"{name}/{question['id']}", "cost": game.ANSWER_COST})
        record = journal.change(edit_and_charge)["quiz"][name][question["id"]]
        reply = {"correct": correct, "record": record}
        if record["settled"]:
            reply.update(answer=question["answer"], explain=question["explain"])
        return jsonify(reply)

    # ----- code -----

    @pages.get("/api/code/<unit_id>/<step_id>")
    def get_code(unit_id, step_id):
        _, step, name = code_step(unit_id, step_id)
        draft = journal.draft(name)
        saved = journal.read()
        now = practice(name, saved)
        code, bonus = saved["code"].get(name, {}), 0      # what solving it again would add
        if not code.get("again_at"):
            fast = bool(code.get("speed_at"))
            bonus = game.code_xp(step, speed=fast, again=True) - game.code_xp(step, speed=fast, again=False)
        return jsonify(code=step["starter"] if draft is None else draft, saved=draft,
                       starter=step["starter"], history=history(name, saved),
                       due=now["due"], fresh=now["fresh"], bonus=bonus)

    def hint_view(step, name, saved) -> dict:
        """The hints already bought, and what the next one costs. All free once it's solved."""
        hints = step.get("hints", [])
        if practice(name, saved)["open"]:
            return {"given": hints, "total": len(hints), "waiting": False, "cost": None, "free": True}
        used = saved["hints"].get(name, {"count": 0, "attempts": 0})
        more = used["count"] < len(hints)
        waiting = more and used["count"] > 0 and attempts(name) <= used["attempts"]
        return {"given": hints[:used["count"]], "total": len(hints), "waiting": waiting,
                "cost": game.HINT_COSTS[used["count"]] if more else None}

    def attempts(name) -> int:
        return sum(entry.get("event") in ("run", "submit") for entry in journal.history(name))

    @pages.get("/api/code/<unit_id>/<step_id>/hints")
    def get_hints(unit_id, step_id):
        _, step, name = code_step(unit_id, step_id)
        return jsonify(hint_view(step, name, journal.read()))

    @pages.post("/api/code/<unit_id>/<step_id>/hints")
    def buy_hint(unit_id, step_id):
        _, step, name = code_step(unit_id, step_id)
        # The page says which hint it is buying, so a double click pays only once.
        wanted = body().get("number")
        with journal.lock:
            view = hint_view(step, name, journal.read())
            if view["cost"] is None or wanted != len(view["given"]) + 1:
                return jsonify(view)
            if view["waiting"]:
                raise Refused("Run or submit another attempt first, then the next hint opens.")

            def edit(saved):
                saved["hints"][name] = {"count": wanted, "attempts": attempts(name)}
                saved["spent"].append({"for": f"{name}/hint-{wanted}", "cost": view["cost"]})
            return jsonify(hint_view(step, name, journal.change(edit)))

    def solutions_view(unit_id, step, name, saved) -> dict:
        """Solutions leave the server only while the problem is open."""
        now = practice(name, saved)
        if not now["open"]:
            return {"open": False, "fresh": now["fresh"], "cost": game.peek_cost(step)}
        number, yours = saved["code"][name].get("best_version"), None
        if number in journal.versions(name):
            yours = {"version": number, "code": journal.version_path(name, number).read_text(encoding="utf-8")}
        return {"open": True, "yours": yours,
                "approaches": content.load_solutions(unit_id, content_root).get(step["id"], [])}

    @pages.get("/api/code/<unit_id>/<step_id>/solutions")
    def get_solutions(unit_id, step_id):
        _, step, name = code_step(unit_id, step_id)
        return jsonify(solutions_view(unit_id, step, name, journal.read()))

    @pages.post("/api/code/<unit_id>/<step_id>/peek")
    def peek(unit_id, step_id):
        """Pay to reopen a problem solved on an earlier day, until it next goes blank."""
        _, step, name = code_step(unit_id, step_id)
        with journal.lock:
            now = practice(name, journal.read())
            if not now["open"] and not now["fresh"]:
                raise Refused("Solutions open once you've passed every test.")

            def edit(saved):
                record(saved, name, "peek")
                saved["code"][name]["opened_on"] = journal.today().isoformat()
                saved["spent"].append({"for": f"{name}/peek", "cost": game.peek_cost(step)})
            # A double click finds the problem already open, so it pays only once.
            saved = journal.change(edit) if now["fresh"] else journal.read()
            return jsonify({**solutions_view(unit_id, step, name, saved), "history": history(name, saved)})

    @pages.post("/api/code/<unit_id>/<step_id>/draft")
    def save_draft(unit_id, step_id):
        _, _, name = code_step(unit_id, step_id)
        journal.save_draft(name, sent_code(body()), body().get("based_on"))
        return jsonify(ok=True)

    @pages.get("/api/code/<unit_id>/<step_id>/version/<int:number>")
    def get_version(unit_id, step_id, number):
        _, _, name = code_step(unit_id, step_id)
        if number not in journal.versions(name):
            raise Refused("There is no such version.")
        if is_shut(name, number, journal.read()):
            raise Refused("Your older versions open again when you pass this, or when you peek.")
        return jsonify(code=journal.version_path(name, number).read_text(encoding="utf-8"))

    @pages.post("/api/code/<unit_id>/<step_id>/run")
    def run_samples(unit_id, step_id):
        _, step, name = code_step(unit_id, step_id)
        version = store(name, body())
        samples = [test for test in step["tests"] if test.get("sample")]
        result = judge_step(step, name, version, samples, step.get("time_limit_s", 5))
        journal.log(name, version, "run", status=result["status"],
                    passing=result["passing"], total=result["total"])
        return jsonify(result=result, history=history(name))

    @pages.post("/api/code/<unit_id>/<step_id>/submit")
    def submit(unit_id, step_id):
        _, step, name = code_step(unit_id, step_id)
        before = overview()
        version = store(name, body())
        result = judge_step(step, name, version, step["tests"], step.get("time_limit_s", 5))
        journal.log(name, version, "submit", status=result["status"],
                    passing=result["passing"], total=result["total"])

        def edit(saved):
            code = saved["code"].setdefault(name, {})
            today = journal.today().isoformat()
            code["submits"] = code.get("submits", 0) + 1
            if not result["passed"]:
                return
            now = game.practice(code, today)
            if now["fresh"] or "passed_at" not in code:
                helped = saved["hints"].get(name, {}).get("count", 0)
                record(saved, name, "pass", how="hints" if helped else "alone")
            code.setdefault("passed_at", today)
            code["best_version"] = version
            if now["fresh"]:
                code.setdefault("again_at", today)
            if not now["due"]:      # old code left open overnight doesn't put off going blank
                code["opened_on"] = today
            saved["done"].setdefault(name, today)
        journal.change(edit)

        reply = {"result": result, "history": history(name)}
        if result["passed"]:
            after = overview()
            reply.update(
                gained=after["earned"] - before["earned"], rank=after["rank"],
                promoted=after["rank"]["number"] > before["rank"]["number"],
                followups=step.get("followups", []), related=step.get("related", []),
                speed="speed" in step)
        return jsonify(reply)

    @pages.post("/api/code/<unit_id>/<step_id>/speed")
    def speed_trial(unit_id, step_id):
        _, step, name = code_step(unit_id, step_id)
        code = journal.read()["code"].get(name, {})
        if "speed" not in step or not code.get("best_version"):
            raise Refused("Pass every test first, then try the speed trial.")
        version = code["best_version"]
        before = overview()
        result = judge_step(step, name, version, step["speed"]["tests"],
                            step["speed"].get("time_limit_s", 5))
        journal.log(name, version, "speed", status=result["status"],
                    passing=result["passing"], total=result["total"])
        if result["passed"]:
            def edit(saved):
                record = saved["code"][name]
                record.setdefault("speed_at", journal.today().isoformat())
                record["speed_version"] = version
            journal.change(edit)
        after = overview()
        return jsonify(result=result, seconds=result.get("seconds"), limit=step["speed"].get("time_limit_s", 5),
                       gained=after["earned"] - before["earned"], rank=after["rank"],
                       promoted=after["rank"]["number"] > before["rank"]["number"],
                       history=history(name))

    @pages.post("/api/code/<unit_id>/<step_id>/blank")
    def start_blank(unit_id, step_id):
        """Put the starter back in the editor. The old code stays in history.

        On a later day than the pass, this also closes the hints, solutions and old
        versions. The page asks for it when it opens a problem that is `due`. What the
        pass earned, and the version the Desk runs, are never touched.
        """
        _, step, name = code_step(unit_id, step_id)
        current = journal.draft(name)
        if current is not None and current != step["starter"]:
            journal.log(name, journal.keep_version(name, current), "replaced")
        journal.save_draft(name, step["starter"], current)

        def edit(saved):
            if practice(name, saved)["due"]:
                record(saved, name, None)     # before the hint count is cleared below
                saved["code"][name].update(reset_on=journal.today().isoformat(),
                                           reset_version=max(journal.versions(name), default=0))
                saved["hints"].pop(name, None)
        journal.change(edit)
        return get_code(unit_id, step_id)

    add_desk_routes(pages, journal, content_root=content_root, overview=overview, code_step=code_step, store=store, sent_code=sent_code, body=body)
    return pages
