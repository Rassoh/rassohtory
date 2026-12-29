"""Web routes for side deals: answering one by hand, and letting code answer them all."""

from flask import jsonify

from . import deals, judge
from .content import load_solutions
from .refused import Refused


MOST_ANSWERS = 200      # far more than any deal asks for


def folder(name: str) -> str:
    """Where the player's code for a deal is saved."""
    return f"desk/deal-{name}"


def short(value) -> str:
    text = repr(value)
    return text if len(text) <= 90 else text[:80] + " …"


def add_deal_routes(pages, journal, *, content_root, overview, nav, store, sent_code, body) -> None:
    """The helpers come from game_web.py and desk_web.py."""

    def tried(saved, name) -> dict:
        return {"hand": 0, "best": None, **saved["desk"].get("deals", {}).get(name, {})}

    def deal_named(name, state=None) -> dict:
        if name not in deals.DEALS:
            raise Refused("There is no such deal.")
        deal = deals.DEALS[name]
        if state is None:
            state = overview()
        topic = topic_of(state, deal)
        if topic["status"] != "complete" and not tried(journal.read(), name)["hand"]:
            raise Refused(f"This deal opens when you finish “{topic['title']}” in Training.")
        return deal

    def topic_of(state, deal) -> dict:
        return next((unit for unit in state["units"] if unit["id"] == deal["needs"]), {"status": "planned", "title": deal["needs"]})

    def version_of(number) -> int:
        if type(number) is not int or not 0 <= number < deals.VERSIONS:
            raise Refused("There is no such version.")
        return number

    def wrong(name, deal, answers, at, why, number) -> dict:
        """What to say about an answer the deal can't use."""
        rules = deals.DEALS[name]["rules"]
        args = ", ".join(short(value) for value in deals.question(rules, deal, answers[:at]))
        return {"status": "invalid_output", "part": "deal", "line": None, "where": f"on version {number}, {rules.entry}({args})",
                "message": f"it returned {short(answers[at])}. {why}"}

    @pages.get("/api/desk/deals")
    def get_deals():
        state, saved = overview(), journal.read()
        facts = nav(state, saved)
        if not facts["deals_open"]:
            raise Refused("Nobody has offered you a side deal yet. They start after your first real day.")
        shown = []
        for name, deal in deals.DEALS.items():
            topic, record = topic_of(state, deal), tried(saved, name)
            shown.append({"id": name, "title": deal["title"], "short": deal["short"], "credits": deal["credits"], "scores": deal["scores"],
                          "open": topic["status"] == "complete" or record["hand"] > 0, "topic": topic["title"], "unit": deal["needs"], **record})
        return jsonify(game=state, seen=saved["desk"].get("seen", []), deals=shown, versions=deals.VERSIONS, **facts)

    @pages.get("/api/desk/deal/<name>")
    def get_deal(name):
        deal, saved = deal_named(name), journal.read()
        draft, starter = journal.draft(folder(name)), deal["rules"].starter
        record = tried(saved, name)
        # The worked answers open once the player's own code does as well as they do.
        done = (record["best"] or 0) >= deal["scores"][1]
        return jsonify(code=starter if draft is None else draft, saved=draft, starter=starter, history=journal.history(folder(name)),
                       approaches=load_solutions(deals.SOLUTIONS, content_root).get(name, []) if done else None, **record)

    @pages.get("/api/desk/deal/<name>/<int:number>")
    def get_deal_version(name, number):
        version = deal_named(name)["rules"].make(version_of(number))
        return jsonify({key: value for key, value in version.items() if key != "hidden"})

    @pages.post("/api/desk/deal/<name>/hand")
    def answer_by_hand(name):
        rules, number, answers = deal_named(name)["rules"], version_of(body().get("number")), body().get("answers")
        version = rules.make(number)
        if not isinstance(answers, list) or len(answers) > MOST_ANSWERS:
            raise Refused("That isn't an answer to this deal.")
        if problem := deals.first_problem(rules, version, answers):
            raise Refused(problem[1])
        if deals.question(rules, version, answers) is not None or answers and deals.question(rules, version, answers[:-1]) is None:
            raise Refused("That isn't an answer to this deal.")
        journal.change(lambda data: data["desk"].setdefault("deals", {}).update({name: {**tried(data, name), "hand": tried(data, name)["hand"] + 1}}))
        return jsonify(yours=rules.settle(version, answers), reference=deals.reference(content_root)[name][number])

    @pages.post("/api/desk/deal/<name>/draft")
    def save_deal_draft(name):
        deal_named(name)
        journal.save_draft(folder(name), sent_code(body()), body().get("based_on"))
        return jsonify(ok=True)

    @pages.get("/api/desk/deal/<name>/version/<int:number>")
    def get_deal_code(name, number):
        deal_named(name)
        if number not in journal.versions(folder(name)):
            raise Refused("There is no such version.")
        return jsonify(code=journal.version_path(folder(name), number).read_text(encoding="utf-8"))

    @pages.post("/api/desk/deal/<name>/test")
    def test_deal_code(name):
        """Let the player's function answer every version, and compare it with the reference answer."""
        deal = deal_named(name)
        rules = deal["rules"]
        kept = store(folder(name), body())
        versions = [rules.make(number) for number in range(deals.VERSIONS)]
        ran = judge.answer_deal({"path": str(journal.version_path(folder(name), kept).resolve()), "entry": rules.entry}, name, deals.VERSIONS)
        problem, yours = None, []
        if ran["status"] == "ok":
            for number, (version, answers) in enumerate(zip(versions, ran["values"])):
                if bad := deals.first_problem(rules, version, answers):
                    problem = wrong(name, version, answers, *bad, number)
                    break
                yours.append(rules.settle(version, answers))
        else:
            problem = {"part": "deal", "where": None, **{key: ran.get(key) for key in ("status", "message", "line")}}
        if problem:
            journal.log(folder(name), kept, "deal", status=problem["status"])
            return jsonify(problem=problem, printed=ran["printed"], history=journal.history(folder(name)))
        theirs = deals.reference(content_root)[name]
        score, earned = deals.score(name, yours, theirs), []

        def record(data):
            data["desk"].setdefault("deals", {})[name] = {**tried(data, name), "best": max(score, tried(data, name)["best"] or 0)}
            for level, (needed, credits) in enumerate(zip(deal["scores"], deal["credits"])):
                if score >= needed and f"deal-{name}-{level}" not in data["bonuses"]:
                    data["bonuses"][f"deal-{name}-{level}"] = {"at": journal.today().isoformat(), "credits": credits}
                    earned.append(credits)
        journal.change(record)
        journal.log(folder(name), kept, "deal", status="ok", score=score)
        # Where the player's code fell furthest behind is the best place to look next.
        behind = sorted(range(deals.VERSIONS), key=lambda number: yours[number] - theirs[number])[:3]
        return jsonify(problem=None, printed=ran["printed"], score=score, credits=sum(earned), history=journal.history(folder(name)),
                       average=sum(yours) / len(yours), reference=sum(theirs) / len(theirs),
                       behind=[{"number": number, "yours": yours[number], "reference": theirs[number]} for number in behind if yours[number] < theirs[number]])
