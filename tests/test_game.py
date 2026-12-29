"""Checks for the learning game's rules, saving and web routes.

They use a throwaway topic in tests/fixtures/content whose tasks are trivial, such
as doubling a number, so that nothing here answers a real problem.
"""

import json
import shutil
import time

from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from aegis import clients, content, crosses, deals, desk, game, journal as journal_module, judge, league, maker, mastery, options, solutions, tape
from aegis.journal import Journal
from aegis.web import create_app

FIXTURES = Path(__file__).parent / "fixtures" / "content"
DOUBLE = "/api/code/first/double"
LEVEL = "/api/code/first/level"
RIGHT = "def double(n):\n    return n * 2\n"
LEVEL_CODE = ("class Level:\n    def __init__(self, size):\n        pass\n"
              "    def next(self, price):\n        return 10000.0\n")


class Clock:
    def __init__(self):
        self.day = date(2026, 12, 28)

    def __call__(self):
        return self.day


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def journal(tmp_path, clock):
    return Journal(tmp_path / "game", today=clock)


@pytest.fixture
def client(tmp_path, journal):
    app = create_app(progress_path=tmp_path / "progress.json", journal=journal, content_root=FIXTURES)
    return app.test_client()


def send(client, path, **body):
    reply = client.post(path, json=body)
    return reply.get_json()


# ---------- content ----------

def test_real_lesson_files_are_valid():
    assert content.problems() == []


def test_fixture_files_are_valid():
    assert content.problems(FIXTURES) == []


def test_unit_ids_cannot_reach_other_files(client):
    for name in ("..%2Ftree", "nope", "First"):
        assert client.get(f"/api/unit/{name}").status_code == 404


def test_answers_tests_and_followups_are_not_sent_early(client):
    text = client.get("/api/unit/first").get_data(as_text=True)
    assert "B it is" not in text and '"answer":' not in text
    assert "Secret" not in text and '"expected"' not in text


# ---------- map ----------

def units(client):
    return {unit["id"]: unit for unit in client.get("/api/game").get_json()["units"]}


def test_topics_open_once_the_ones_before_are_finished_or_known(client):
    # "second" also needs "later", which has no lessons yet and so blocks nothing.
    assert units(client)["first"]["status"] == "open"
    assert units(client)["second"]["status"] == "locked"
    assert units(client)["second"]["waiting_for"] == ["First topic"]
    assert units(client)["later"]["status"] == "planned"
    send(client, "/api/known", unit="first", known=True)
    assert units(client)["second"]["status"] == "open"
    send(client, "/api/known", unit="first", known=False)
    assert units(client)["second"]["status"] == "locked"


def test_marking_a_topic_known_earns_nothing(client):
    assert send(client, "/api/known", unit="first", known=True)["xp"] == 0


def test_ranks():
    assert game.rank_for(0)["title"] == "Intern"
    assert game.rank_for(149)["title"] == "Intern"
    assert game.rank_for(150)["title"] == "Desk analyst"
    assert game.rank_for(10**6)["next_title"] is None


def test_streak():
    today = date(2026, 12, 28)
    assert game.streak([], today) == 0
    assert game.streak(["2026-12-28", "2026-12-27", "2026-12-25"], today) == 2
    assert game.streak(["2026-12-27", "2026-12-26"], today) == 2
    assert game.streak(["2026-12-26"], today) == 0


# ---------- lessons and quizzes ----------

def test_finishing_a_lesson(client):
    assert send(client, "/api/unit/first/read/done")["ok"]
    state = client.get("/api/game").get_json()
    assert state["xp"] == game.XP["lesson"] and state["streak"] == 1


def test_a_quiz_or_problem_cannot_be_ticked_off(client):
    assert client.post("/api/unit/first/quiz/done", json={}).status_code == 400
    assert client.post("/api/unit/first/double/done", json={}).status_code == 400


def test_quiz_flow(client):
    path = "/api/unit/first/quiz/answer"
    wrong = send(client, path, question="a", choice=0)
    assert wrong["correct"] is False and "explain" not in wrong and "answer" not in wrong
    right = send(client, path, question="a", choice=1)
    assert right["correct"] and right["explain"] == "B it is."
    assert units(client)["first"]["finished"] == 0
    send(client, path, question="b", choice=0)
    assert units(client)["first"]["finished"] == 1
    assert client.get("/api/game").get_json()["xp"] == game.XP["quiz_later"] + game.XP["quiz_first_try"]


def test_answering_again_cannot_raise_a_quiz_score(client):
    path = "/api/unit/first/quiz/answer"
    send(client, path, question="a", reveal=True)
    again = send(client, path, question="a", choice=1)
    assert again["record"] == {"tries": 0, "correct": False, "settled": True}
    for bad in ({"question": "a", "choice": 9}, {"question": "a", "choice": True}, {"question": "z", "choice": 0}):
        assert client.post(path, json=bad).status_code == 400


# ---------- running code ----------

def test_starter_is_pending(client):
    starter = client.get(DOUBLE).get_json()["starter"]
    assert send(client, f"{DOUBLE}/run", code=starter)["result"]["status"] == "pending"
    assert client.get("/api/game").get_json()["xp"] == 0


def test_run_uses_samples_and_submit_uses_everything(client):
    assert send(client, f"{DOUBLE}/run", code=RIGHT)["result"]["total"] == 1
    reply = send(client, f"{DOUBLE}/submit", code=RIGHT)
    assert reply["result"]["passed"] and reply["result"]["total"] == 2
    assert reply["gained"] == game.XP["warmup"]
    assert reply["followups"] == ["Secret follow-up"]


@pytest.mark.parametrize("code, status, line", [
    ("def double(n)\n    pass\n", "syntax_error", 1),
    ("def other(n):\n    pass\n", "missing_function", None),
    ("x = 1\n1 / 0\n", "runtime_error", 2),
])
def test_code_that_cannot_load(client, code, status, line):
    result = send(client, f"{DOUBLE}/submit", code=code)["result"]
    assert (result["status"], result["line"], result["passed"]) == (status, line, False)


def test_wrong_answers_and_errors_are_shown_per_test(client):
    code = "def double(n):\n    print('hi', n)\n    return 1 / n\n"
    first, second = send(client, f"{DOUBLE}/submit", code=code)["result"]["results"]
    assert (first["status"], first["expected"], first["actual"]) == ("failed", "4", "0.5")
    assert first["printed"] == "hi 2\n"
    assert second["status"] == "error" and second["line"] == 3


def test_endless_loop_is_stopped(client):
    result = send(client, f"{DOUBLE}/run", code="def double(n):\n    while True:\n        pass\n")["result"]
    assert result["status"] == "timeout" and result["line"] in (2, 3)


def test_one_long_built_in_call_is_stopped_too(tmp_path):
    path = tmp_path / "answer.py"
    path.write_text("def total(n):\n    return sum(range(n))\n")
    started = time.perf_counter()
    result = judge.check(path, "total", [{"args": [10 ** 12], "expected": 0}], timeout=0.2)
    assert result["status"] == "timeout" and not result["passed"]
    assert time.perf_counter() - started < 5


def test_exact_answers_do_not_accept_true_for_one(tmp_path):
    path = tmp_path / "a.py"
    path.write_text("def f(x):\n    return True\n")
    case = {"name": "one", "args": [0], "expected": 1}
    assert not judge.check(path, "f", [case], tolerance=None)["passed"]


def test_tuples_count_as_lists_and_changed_inputs_are_noticed(tmp_path):
    path = tmp_path / "a.py"
    path.write_text("def f(x):\n    x.append(1)\n    return (1, (2,))\n")
    case = {"name": "one", "args": [[0]], "expected": [1, [2]]}
    assert judge.check(path, "f", [case])["passed"]
    assert not judge.check(path, "f", [case], inputs_unchanged=True)["passed"]


def test_new_lessons_never_lock_a_topic_already_started(journal):
    tree = {"units": [{"id": "early", "title": "Early", "track": "python", "start": "part"},
                      {"id": "late", "title": "Late", "track": "python", "requires": ["early"]}]}
    units = {name: {"id": name, "steps": [{"id": "read", "type": "lesson", "title": "Read"}]} for name in ("early", "late")}
    state = lambda saved: game.map_state(tree, units, saved)[1]
    assert state(journal.read())["status"] == "locked"
    tried = journal.change(lambda saved: saved["code"].setdefault("late/task", {"submits": 1}))
    assert state(tried)["status"] == "open" and state(tried)["started"]
    opened = journal.change(lambda saved: (saved["code"].clear(), saved.update(opened=["late"])))
    assert state(opened)["status"] == "open" and not state(opened)["started"]


def test_open_topics_are_remembered_without_counting_as_a_day_played(client, journal):
    client.get("/api/game")
    assert journal.read()["opened"] == ["first"] and journal.read()["days"] == []


# ---------- keeping the player's work ----------

def test_every_run_is_kept(client, journal):
    for number in (1, 2, 2, 3):
        send(client, f"{DOUBLE}/run", code=f"def double(n):\n    return {number}\n")
    assert journal.versions("first/double") == [1, 2, 3]
    assert "return 1" in client.get(f"{DOUBLE}/version/1").get_json()["code"]
    assert client.get(f"{DOUBLE}/version/9").status_code == 400


def test_draft_survives_a_restart(client, tmp_path, journal):
    send(client, f"{DOUBLE}/draft", code="# half done", based_on=None)
    fresh = Journal(journal.root)
    assert fresh.draft("first/double") == "# half done"


def test_a_second_window_cannot_lose_work(client, journal):
    send(client, f"{DOUBLE}/draft", code="# window one", based_on=None)
    send(client, f"{DOUBLE}/draft", code="# window two", based_on=None)
    assert journal.draft("first/double") == "# window two"
    assert journal.version_path("first/double", 1).read_text() == "# window one"


def test_starting_over_keeps_the_old_code(client, journal):
    send(client, f"{DOUBLE}/draft", code="# precious", based_on=None)
    reply = send(client, f"{DOUBLE}/blank")
    assert reply["code"] == reply["starter"]
    assert journal.version_path("first/double", 1).read_text() == "# precious"


def test_failing_later_keeps_the_pass(client):
    send(client, f"{DOUBLE}/submit", code=RIGHT)
    xp = client.get("/api/game").get_json()["xp"]
    reply = send(client, f"{DOUBLE}/submit", code="def double(n):\n    return 0\n")
    assert not reply["result"]["passed"]
    assert client.get("/api/game").get_json()["xp"] == xp


def test_solving_from_blank_pays_only_on_a_later_day(client, clock):
    base = game.XP["warmup"]
    send(client, f"{DOUBLE}/submit", code=RIGHT)
    send(client, f"{DOUBLE}/blank")
    assert send(client, f"{DOUBLE}/submit", code=RIGHT)["gained"] == 0
    clock.day = date(2026, 12, 30)
    assert send(client, f"{DOUBLE}/submit", code=RIGHT)["gained"] == 0   # not from blank
    send(client, f"{DOUBLE}/blank")
    assert send(client, f"{DOUBLE}/submit", code=RIGHT)["gained"] == round(base * 1.5) - base


def test_damaged_progress_is_set_aside(journal):
    journal.finish("first/read")
    (journal.root / "progress.json").write_text("{broken")
    assert journal.read()["done"] == {}
    assert len(list(journal.root.glob("progress.damaged-*.json"))) == 1


# ---------- desk ----------

DESK = {"size": 20, "seed": 42, "strategy": "house"}
SHORT_LIVED = """def decide(bid, ask, line, position):
    return 1 if line is None else 2
"""


def test_desk_shows_the_market_before_any_code_exists(client):
    reply = send(client, "/api/desk/run", **DESK, tool=None)
    assert len(reply["market"]["bids"]) == desk.TICKS
    assert reply["results"] == {} and reply["problem"] is None
    refused = client.post("/api/desk/run", json={**DESK, "tool": "average"})
    assert refused.status_code == 400 and "isn't built" in refused.get_json()["error"]


def test_solving_installs_a_tool_and_the_speed_trial_upgrades_it(client):
    assert client.post(f"{LEVEL}/speed", json={}).status_code == 400
    send(client, f"{LEVEL}/submit", code=LEVEL_CODE)
    before = send(client, "/api/desk/run", **DESK, tool="average")
    assert before["delay"] == 5 and set(before["line"]) == {10000.0}
    assert set(before["results"]) == {"1", "2", "4", "5"}
    assert send(client, f"{LEVEL}/speed")["result"]["passed"]
    after = send(client, "/api/desk/run", **DESK, tool="average")
    assert after["delay"] == 2 and after["results"] == before["results"]


def test_slow_code_fails_the_trial_but_keeps_the_pass(client):
    slow = LEVEL_CODE.replace("return", "sum(range(20000))\n        return")
    assert send(client, f"{LEVEL}/submit", code=slow)["result"]["passed"]
    assert send(client, f"{LEVEL}/speed")["result"]["status"] == "timeout"
    assert client.get("/api/game").get_json()["tools"][0]["delay"] == 5


def test_desk_reports_a_line_it_cannot_use(client):
    code = LEVEL_CODE.replace("return 10000.0", "return 10000.0 if price in (5, 9) else None")
    send(client, f"{LEVEL}/submit", code=code)
    problem = send(client, "/api/desk/run", **DESK, tool="average")["problem"]
    assert problem["part"] == "line" and "needs a number" in problem["message"]


def test_the_players_strategy_trades_and_is_kept(client, journal):
    mine = {**DESK, "strategy": "mine", "tool": None}
    reply = send(client, "/api/desk/run", **mine, code=SHORT_LIVED)
    assert reply["problem"] is None
    assert set(reply["results"]["5"]["mine"]["targets"]) == {1}
    assert journal.versions("desk/strategy") == [1] and reply["history"][-1]["market"] == 42
    send(client, f"{LEVEL}/submit", code=LEVEL_CODE)
    both = send(client, "/api/desk/run", **{**mine, "tool": "average"}, code=SHORT_LIVED)
    assert set(both["results"]["5"]) == {"house", "mine"}
    assert set(both["results"]["5"]["mine"]["targets"]) == {2}


@pytest.mark.parametrize("body, status, words", [
    ("raise NotImplementedError", "pending", None),
    ("return 9", "invalid_output", "from -3 to 3"),
    ("return True", "invalid_output", "whole number"),
    ("return 1 / 0", "runtime_error", "ZeroDivisionError"),
])
def test_a_broken_strategy_says_why(client, body, status, words):
    code = f"def decide(bid, ask, line, position):\n    {body}\n"
    problem = send(client, "/api/desk/run", **{**DESK, "strategy": "mine", "tool": None}, code=code)["problem"]
    assert (problem["status"], problem["part"], problem["line"]) == (status, "strategy", None if status == "invalid_output" else 2)
    assert words is None or words in problem["message"]


def test_strategy_never_sees_a_later_price(client):
    code = "seen = []\ndef decide(bid, ask, line, position):\n    seen.append(bid)\n    print(len(seen))\n    return 0\n"
    reply = send(client, "/api/desk/run", **{**DESK, "strategy": "mine", "tool": None}, code=code)
    assert reply["printed"].splitlines()[0] == "1"


def test_buying_and_holding_does_not_earn_the_bonus(client):
    mine = {**DESK, "strategy": "mine", "tool": None}
    reply = send(client, "/api/desk/markets", **mine, code=SHORT_LIVED)
    assert len(reply["rows"]) == 20 and reply["wins"] < game.STRATEGY_BONUS_WINS and reply["bonus"] == 0


def test_a_test_on_many_markets_says_which_setup_it_was(client):
    mine = {**DESK, "strategy": "mine", "tool": None, "code": SHORT_LIVED}
    first, second = send(client, "/api/desk/markets", **mine), send(client, "/api/desk/markets", **{**mine, "code": SHORT_LIVED + "\n"})
    assert (first["version"], second["version"]) == (1, 2) and first["details"] == ["5 ms"]
    # The same markets in the same order, so two setups can be compared market by market.
    assert [row["seed"] for row in first["rows"]] == [row["seed"] for row in second["rows"]]


def test_the_strategy_bonus_is_paid_once(client, monkeypatch):
    monkeypatch.setattr(game, "STRATEGY_BONUS_WINS", 0)
    mine = {**DESK, "strategy": "mine", "tool": None, "code": SHORT_LIVED}
    assert send(client, "/api/desk/markets", **mine)["bonus"] == game.STRATEGY_BONUS
    assert send(client, "/api/desk/markets", **mine)["bonus"] == 0
    state = client.get("/api/game").get_json()
    assert state["credits"] == game.STRATEGY_BONUS and state["xp"] == 0


# Stand-ins for the parts a player can write. None of them does the real job.
PARTS = {
    "fees": ("function", "flat", "def flat(shares, price):\n    return 2\n", {"args": [1, 100], "expected": 2}),
    "filter": ("class", "Odd", "class Odd:\n    def is_new(self, number):\n        return number % 2 == 1\n",
               {"init": [], "calls": [["is_new", [1], True]]}),
    "risk": ("class", "Brake", "class Brake:\n    def __init__(self, most_shares, most_loss):\n        self.most_loss = most_loss\n"
             "    def allowed(self, wanted, profit):\n        return 0 if profit <= -self.most_loss else wanted\n",
             {"init": [3, 100], "calls": [["allowed", [1, 0], 1]]}),
    "pulled": ("function", "pull", "def pull(bid, bid_size, ask, ask_size):\n    return float(bid)\n", {"args": [5, 1, 7, 1], "expected": 5}),
    "heavier": ("function", "lean", "def lean(buyers, sellers):\n    return 0.5\n", {"args": [1, 1], "expected": 0.5}),
    "scorecard": ("function", "score", "def score(profits):\n    return len(profits)\n", {"args": [[1, 2]], "expected": 2}),
    "stretch": ("class", "Gauge", "class Gauge:\n    def __init__(self, size):\n        self.size = size\n    def next(self, gap):\n        return gap + self.size\n",
                {"init": [3], "calls": [["next", [1], 4]]}),
    "plan": ("function", "split", "def split(shares, volumes):\n    return [shares] + [0] * (len(volumes) - 1)\n", {"args": [6, [1, 2]], "expected": [6, 0]}),
    "pricer": ("function", "worth", "def worth(price, strike, years, rate, volatility):\n    return max(0.0, price - strike)\n", {"args": [101, 100, 1, 0, 1], "expected": 1}),
    "scanner": ("function", "scan", "def scan(quotes, fee):\n    return [(2, 'AB', 3), (3, 'AB', 1), (4, 'BA', 9), (6, 'AB', 2)]\n",
                {"args": [[], 1], "expected": [[2, "AB", 3], [3, "AB", 1], [4, "BA", 9], [6, "AB", 2]]}),
    "limiter": ("class", "Slow", "class Slow:\n    def __init__(self, most, window):\n        self.window = window\n"
                "    def allow(self, time):\n        return time % self.window == 0\n",
                {"init": [10, 100], "calls": [["allow", [0], True]]}),
}


@pytest.fixture
def builder(tmp_path, journal):
    """A client whose first topic also holds a problem for each part of the desk."""
    root = tmp_path / "content"
    shutil.copytree(FIXTURES, root)
    path = root / "units" / "first.json"
    unit = json.loads(path.read_text())
    unit["steps"] += [
        {"id": f"part-{part}", "type": "code", "title": f"Part {part}", "minutes": 1, "difficulty": "easy", "stage": "production",
         "prompt": "For tests.", "desk": part, "entry": {"kind": kind, "name": name}, "optional": True,
         "starter": f"{name} = None\nraise NotImplementedError\n", "tests": [{"name": "one", "sample": True, **test}]}
        for part, (kind, name, _, test) in PARTS.items()]
    path.write_text(json.dumps(unit))
    assert content.problems(root) == []
    client = create_app(progress_path=tmp_path / "progress.json", journal=journal, content_root=root).test_client()
    send(client, f"{DOUBLE}/submit", code=RIGHT)
    send(client, f"{LEVEL}/submit", code=LEVEL_CODE)
    return client


@pytest.fixture
def paths(tmp_path, journal):
    """A client with two paths. Topic "second" is locked until "first" is done, and "later" isn't written."""
    root = tmp_path / "content"
    shutil.copytree(FIXTURES, root)
    tree = json.loads((root / "tree.json").read_text())
    tree["paths"] = [{"id": "far", "title": "Far", "about": "The long way.", "units": ["later", "second"]},
                     {"id": "near", "title": "Near", "about": "The short way.", "units": ["first", "second"]}]
    (root / "tree.json").write_text(json.dumps(tree))
    assert content.problems(root) == []
    return create_app(progress_path=tmp_path / "progress.json", journal=journal, content_root=root).test_client()


def test_a_path_leads_to_the_topic_that_opens_the_next_one(paths, journal):
    path = paths.get("/api/game").get_json()["path"]
    assert (path["id"], path["next"], path["opens"], path["after"]) == ("far", "first", "Second topic", [])
    assert (path["done"], path["total"]) == (0, 2) and [item["id"] for item in path["all"]] == ["far", "near"]
    assert paths.post("/api/known", json={"unit": "first", "known": True}).get_json()["path"]["next"] == "second"
    path = paths.post("/api/known", json={"unit": "second", "known": True}).get_json()["path"]
    assert path["next"] is None and path["done"] == 1


def test_the_player_can_change_path(paths, journal):
    path = paths.post("/api/path", json={"path": "near"}).get_json()["path"]
    assert (path["id"], path["next"], path["opens"], path["after"]) == ("near", "first", None, ["second"])
    assert paths.get("/api/game").get_json()["path"]["id"] == "near" and journal.read()["days"] == []
    for wrong in ("nowhere", None, ["near"]):
        assert paths.post("/api/path", json={"path": wrong}).status_code == 400
    journal.change(lambda saved: saved.update(path="gone"))      # an update took that path away
    assert paths.get("/api/game").get_json()["path"]["id"] == "far"


def test_a_game_without_paths_has_none(client):
    assert client.get("/api/game").get_json()["path"] is None


def test_mistakes_in_a_path_are_found(tmp_path):
    root = tmp_path / "content"
    shutil.copytree(FIXTURES, root)
    tree = json.loads((root / "tree.json").read_text())
    tree["paths"] = [{"id": "odd", "title": "Odd", "units": ["first", "nowhere", "first"]}]
    (root / "tree.json").write_text(json.dumps(tree))
    assert content.problems(root) == ["tree.json path 'odd': missing about", "tree.json path 'odd': unknown unit 'nowhere'",
                                      "tree.json path 'odd': a unit is listed twice"]


def install(client, part, code=None):
    reply = send(client, f"/api/code/first/part-{part}/submit", code=code or PARTS[part][2])
    assert reply["result"]["passed"]


def test_parts_show_whether_they_are_written_built_or_neither(builder, client):
    parts = client.get("/api/game").get_json()["parts"]
    assert {part["id"] for part in parts} == set(game.DESK_PARTS) and not any("unit" in part for part in parts)
    install(builder, "fees")
    state = builder.get("/api/game").get_json()
    assert {part["id"] for part in state["parts"] if "unit" in part} == set(PARTS)
    assert [part["id"] for part in state["parts"] if part["installed"]] == ["fees"]
    assert {"title": "Fee calculator", "got": True} in state["tracks"][0]["adds"]


def test_the_players_fees_come_off_every_trade(builder):
    before = send(builder, "/api/desk/run", **DESK, tool="average")["results"]["5"]["house"]
    install(builder, "fees")
    after = send(builder, "/api/desk/run", **DESK, tool="average")["results"]["5"]["house"]
    assert before["fees"] == 0 and after["fees"] == 2 * after["trade_count"] > 0
    assert after["profit"] == before["profit"] - after["fees"] == after["equity"][-1]
    assert send(builder, "/api/desk/run", **DESK, tool="average", fees=False)["results"]["5"]["house"] == before


def test_the_busy_stock_needs_the_filter(builder):
    busy = {**DESK, "tool": "average", "product": "CQX"}
    refused = builder.post("/api/desk/run", json=busy)
    assert refused.status_code == 400 and "duplicate filter" in refused.get_json()["error"]
    install(builder, "filter")
    reply = send(builder, "/api/desk/run", **busy)
    assert reply["problem"] is None and reply["parts"] == ["filter", "line"]
    assert all(shown % 2 == 0 for shown in reply["screen"])   # price 1 belongs to tick 0
    assert send(builder, "/api/desk/run", **DESK, tool="average")["screen"] is None
    assert len(send(builder, "/api/desk/markets", **busy)["rows"]) == 20


def test_the_limiter_replaces_the_desks_own_wait(builder):
    install(builder, "filter")
    flips = "def decide(bid, ask, line, position):\n    return 0 if position else 1\n"
    mine = {**DESK, "tool": None, "product": "CQX", "strategy": "mine", "code": flips}

    def sent():
        orders = send(builder, "/api/desk/run", **mine)["results"]["5"]["mine"]["trades"]
        return [trade["sent"] for trade in orders if "closed" not in trade["reason"]]
    assert sent()[:3] == [0, desk.ORDER_GAP, 2 * desk.ORDER_GAP]
    install(builder, "limiter")
    assert sent() == [0, desk.ORDER_WINDOW, 2 * desk.ORDER_WINDOW, 3 * desk.ORDER_WINDOW]


@pytest.mark.parametrize("part, wrong, words", [
    ("fees", "def flat(shares, price):\n    return 2 if price == 100 else -1\n", "whole number of cents"),
    ("filter", "class Odd:\n    def is_new(self, number):\n        return number == 1 or None\n", "True or False"),
    ("limiter", "class Slow:\n    def __init__(self, most, window):\n        pass\n"
     "    def allow(self, time):\n        return time == 0 or 1 / 0\n", "ZeroDivisionError"),
])
def test_a_broken_part_is_named(builder, part, wrong, words):
    install(builder, "filter")
    install(builder, part, wrong)
    flips = "def decide(bid, ask, line, position):\n    return 0 if position else 1\n"
    problem = send(builder, "/api/desk/run", **DESK | {"tool": None, "product": "CQX", "strategy": "mine", "code": flips})["problem"]
    assert problem["part"] == part and words in problem["message"]


def test_prices_on_two_feeds_all_arrive_in_order():
    busy = desk.make_market(42, product="CQX")
    numbers = [number for tick in busy["arrivals"] for number in tick]
    assert set(numbers) == set(range(1, desk.TICKS + 1)) and len(numbers) > 1.9 * desk.TICKS
    assert all(number <= tick + 1 for tick, arrived in enumerate(busy["arrivals"]) for number in arrived)
    firsts = list(dict.fromkeys(numbers))
    assert firsts == sorted(firsts)
    assert 0 < busy["one_feed_late"] < desk.TICKS
    assert "arrivals" not in desk.make_market(42)


def test_loading_numpy_and_pandas_is_not_timed(tmp_path):
    pytest.importorskip("pandas")
    path = tmp_path / "uses_pandas.py"
    path.write_text("import numpy as np\nimport pandas as pd\ndef double(n):\n    return n * 2\n")
    result = judge.check(path, "double", [{"args": [2], "expected": 4}], timeout=0.15)
    assert result["passed"], result["message"]


# ---------- costs and upgrades ----------

def test_hints_cost_xp_one_at_a_time(client):
    for step in ("read", "watch"):
        client.post(f"/api/unit/first/{step}/done", json={})
    earned = client.get("/api/game").get_json()["xp"]
    unit = client.get("/api/unit/first").get_json()
    assert "Fixture hint" not in str(unit)
    assert client.get(f"{DOUBLE}/hints").get_json()["given"] == []
    first = send(client, f"{DOUBLE}/hints", number=1)
    assert first["given"] == ["Fixture hint one"] and first["waiting"]
    send(client, f"{DOUBLE}/hints", number=1)     # a double click
    assert client.get("/api/game").get_json()["xp"] == earned - 5
    assert client.post(f"{DOUBLE}/hints", json={"number": 2}).status_code == 400
    send(client, f"{DOUBLE}/run", code=RIGHT)     # passing the samples isn't solving it
    assert len(send(client, f"{DOUBLE}/hints", number=2)["given"]) == 2
    state = client.get("/api/game").get_json()
    assert state["xp"] == earned - 15 and state["credits"] == earned


def test_a_hint_never_takes_xp_below_zero(client):
    send(client, f"{DOUBLE}/hints", number=1)
    assert client.get("/api/game").get_json()["xp"] == 0


def test_showing_an_answer_costs_xp_once(client):
    client.post("/api/unit/first/read/done", json={})
    question = next(step for step in client.get("/api/unit/first").get_json()["steps"] if step["type"] == "quiz")
    path = f"/api/unit/first/{question['id']}/answer"
    for _ in range(2):
        send(client, path, question=question["questions"][0]["id"], reveal=True)
    assert client.get("/api/game").get_json()["spent"] == game.ANSWER_COST


def test_progress_saved_by_the_first_version_still_loads(client, journal):
    old = {"done": {"first/double": "2026-12-28"}, "quiz": {}, "resources": {}, "known": [], "desk": {},
           "code": {"first/double": {"submits": 1}}, "days": ["2026-12-28"]}
    journal.root.mkdir(parents=True, exist_ok=True)
    (journal.root / "progress.json").write_text(json.dumps(old))
    state = client.get("/api/game").get_json()
    assert state["xp"] == state["credits"] == game.XP["warmup"]


@pytest.fixture
def shop(monkeypatch):
    items = [{**item, "needs": {"unit": "unwritten" if item["id"] == "wire" else "first", "step": "double"}, "price": 20,
              "opens": "second" if item["id"] == "rack" else "later"} for item in game.UPGRADES]
    monkeypatch.setattr(game, "UPGRADES", items)


def status(client, upgrade):
    return next(item["status"] for item in client.get("/api/game").get_json()["upgrades"] if item["id"] == upgrade)


def topic(client, name):
    return next(unit for unit in client.get("/api/game").get_json()["units"] if unit["id"] == name)


def test_learn_then_buy_then_benefit(client, shop):
    assert status(client, "rack") == "locked" and status(client, "wire") == "soon"
    assert client.post("/api/desk/buy", json={"upgrade": "rack"}).status_code == 400
    send(client, f"{DOUBLE}/submit", code=RIGHT)
    assert status(client, "rack") == "open" and status(client, "link") == "locked"    # the link goes on top of a rack
    xp = client.get("/api/game").get_json()["xp"]
    for _ in range(2):
        state = send(client, "/api/desk/buy", upgrade="rack")
    assert state["xp"] == xp and state["credits"] == xp - 20
    assert status(client, "brz") == "short"
    assert client.post("/api/desk/buy", json={"upgrade": "brz"}).status_code == 400
    assert send(client, "/api/desk/run", **DESK, tool=None)["delay"] == 4


def test_an_upgrade_opens_its_topic(client, shop):
    assert topic(client, "second")["upgrade"] == "Server rack"
    send(client, f"{DOUBLE}/submit", code=RIGHT)
    send(client, "/api/desk/buy", upgrade="rack")
    assert topic(client, "second")["upgrade"] is None


def test_the_second_stock_needs_its_licence(client, shop):
    assert client.post("/api/desk/run", json={**DESK, "tool": None, "product": "BRZ"}).status_code == 400
    send(client, f"{DOUBLE}/submit", code=RIGHT)
    send(client, "/api/desk/buy", upgrade="brz")
    reply = send(client, "/api/desk/run", **DESK, tool=None, product="BRZ")
    assert reply["market"]["bids"] == desk.make_market(42, product="BRZ")["bids"]


def test_walkthrough_example_is_what_the_desk_would_do():
    path = Path(__file__).parent.parent / "static" / "desk-example.json"
    example = json.loads(path.read_text(encoding="utf-8"))
    market = example["market"]
    assert all(bid + 1 == mid == ask - 1 for bid, mid, ask in zip(market["bids"], market["mids"], market["asks"]))
    for setup in example["setups"]:
        assert setup["delay"] == desk.order_delay(fast_code=setup["fast_code"], rack=setup["rack"])
        real = desk.trade(market, example["line"], delay=setup["delay"])
        assert example["results"][str(setup["delay"])]["house"] == json.loads(json.dumps(real))
    assert example["delay"] == desk.order_delay(fast_code=False, rack=False)
    # The walkthrough tells the story of exactly one trade, bought then sold at a profit.
    trades = example["results"][str(example["delay"])]["house"]["trades"]
    assert [trade["side"] for trade in trades] == ["buy", "sell"]


def test_market_is_repeatable_and_sane():
    first = desk.make_market(42)
    assert first == desk.make_market(42) != desk.make_market(43)
    assert len(first["bids"]) == desk.TICKS
    assert all(bid < ask for bid, ask in zip(first["bids"], first["asks"]))


def market(*quotes):
    return {"bids": [bid for bid, _ in quotes], "asks": [ask for _, ask in quotes]}


def test_desk_trades_worked_by_hand():
    # Line at 100. Ask 97 at tick 0 is 3 under, so buy. Bid 100 at tick 2, so sell.
    tape = market((95, 97), (96, 98), (100, 102), (101, 103), (100, 102))
    now = desk.trade(tape, [100.0] * 5, delay=0)
    assert [(t["side"], t["tick"], t["price"]) for t in now["trades"]] == [("buy", 0, 97), ("sell", 2, 100)]
    assert now["profit"] == 3
    late = desk.trade(tape, [100.0] * 5, delay=1)
    assert [(t["side"], t["tick"], t["price"]) for t in late["trades"]] == [("buy", 1, 98), ("sell", 3, 101)]
    assert late["profit"] == 3


def test_desk_goes_flat_at_the_close():
    tape = market((95, 97), (90, 92), (90, 92))
    result = desk.trade(tape, [100.0] * 3, delay=0)
    assert result["trades"][-1]["position"] == 0
    assert result["profit"] == 90 - 97 == result["equity"][-1]


def test_slippage_is_the_price_change_while_the_order_travels():
    result = desk.execute(market((95, 97), (96, 99), (99, 101), (94, 96), (94, 96)), [1, 1, 0, 0, 0], delay=1)
    # Saw 97 and paid 99, then saw 99 and got 94.
    assert [trade["slippage"] for trade in result["trades"]] == [2, 5]
    assert result["slippage"] == 7 and result["profit"] == 94 - 99


def test_desk_does_nothing_near_the_line():
    result = desk.trade(market(*[(99, 101)] * 10), [100.0] * 10, delay=1)
    assert result["trades"] == [] and result["profit"] == 0


# ---------- kinds of day, the order book and real days ----------

MINE = {**DESK, "strategy": "mine", "tool": None}


def own(journal, *upgrades):
    journal.change(lambda saved: saved["owned"].update({name: {"at": "2026-12-28", "price": 0} for name in upgrades}))


def deciding(body, extra=""):
    return f"def decide(bid, ask, line, position{extra}):\n    {body}\n"


def test_each_kind_of_day_is_repeatable_and_different():
    for name in desk.DAYS:
        first = desk.make_market(7, day=name)
        assert first == desk.make_market(7, day=name)
        assert all(bid < ask for bid, ask in zip(first["bids"], first["asks"]))
        assert bool(first["news"]) == (name == "news")
        assert name == "quiet" or first["mids"] != desk.make_market(7)["mids"]


def test_news_moves_the_price_for_good_after_the_headline():
    for seed in range(20):
        day = desk.make_market(seed, day="news")
        at, way = day["news"][-1]
        before, after = day["values"][at], day["values"][at + desk.NEWS_LEAD + 1]
        assert (after > before + 5) if way == "up" else (after < before - 5)


def test_a_deep_order_takes_the_next_price_when_the_best_runs_out():
    tape = {**market(*[(100, 102)] * 4), "book": [[[2, 1, 1], [2, 3, 1]]] * 4}
    deep = desk.execute(tape, [8, 8, 8, 8], delay=0, deep=True)
    assert [(trade["shares"], trade["price"]) for trade in deep["trades"][:4]] == [(2, 102), (3, 103), (1, 105), (2, 108)]
    assert [(trade["shares"], trade["price"]) for trade in deep["trades"][4:]] == [(2, 100), (1, 99), (1, 97), (4, 94)]
    assert deep["profit"] == deep["equity"][-1] == 200 + 99 + 97 + 4 * 94 - (204 + 309 + 105 + 216)
    assert [trade["price"] for trade in desk.execute(tape, [8] * 4, delay=0)["trades"]] == [102, 100]


def test_a_small_desk_never_uses_up_the_best_price(client):
    reply = send(client, "/api/desk/run", **MINE, code=deciding("return 3 if position < 3 else -3"))
    assert {trade["shares"] for trade in reply["results"]["5"]["mine"]["trades"]} <= {3, 6}
    assert "book" not in reply["market"]


def test_the_bigger_limit_and_the_book_come_with_their_upgrades(client, journal):
    ten = {**MINE, "code": deciding("return 10")}
    assert "from -3 to 3" in send(client, "/api/desk/run", **ten)["problem"]["message"]
    own(journal, "limit", "book")
    reply = send(client, "/api/desk/run", **ten)
    assert reply["problem"] is None and len(reply["market"]["book"]) == desk.TICKS
    bought = [trade for trade in reply["results"]["5"]["mine"]["trades"] if trade["side"] == "buy"]
    assert sum(trade["shares"] for trade in bought) == 10 and len(bought) > 1


def test_a_strategy_gets_only_the_extra_inputs_it_asks_for(client, journal):
    code = deciding("memory['last'] = max(time, memory.get('last', -1) + 1)\n    print(time, memory['last'], other)\n    return 0", ", time, memory, other=5")
    printed = send(client, "/api/desk/run", **MINE, code=code)["printed"].splitlines()
    assert printed[:2] == ["0 0 5", "1 1 5"]
    problem = send(client, "/api/desk/run", **MINE, code=deciding("return 0", ", book"))["problem"]
    assert problem["status"] == "missing_input" and "order book feed" in problem["message"]
    message = send(client, "/api/desk/run", **MINE, code=deciding("return 0", ", tomorrow"))["problem"]["message"]
    assert "nothing by that name" in message and all(name in message for name in ("time", "limit", "memory")) and "book" not in message
    own(journal, "book", "wire")
    code = deciding("book['bids'].clear()\n    print(len(book['asks']), book['asks'][0][0] == ask, news)\n    return 0", ", book, news")
    assert set(send(client, "/api/desk/run", **MINE, code=code)["printed"].splitlines()) == {"3 True None"}


def test_what_a_strategy_remembers_is_gone_the_next_day(client):
    code = "seen = []\n" + deciding("seen.append(bid)\n    memory.setdefault('n', 0)\n    memory['n'] += 1\n    return 9 if len(seen) > 400 or memory['n'] > 400 else 0", ", memory")
    assert send(client, "/api/desk/markets", **MINE, code=code)["wins"] == 0


def test_trades_with_names_come_with_their_upgrade(client, journal):
    asks = {**MINE, "code": deciding("print(trades)\n    trades.clear()\n    return 0", ", trades")}
    reply = send(client, "/api/desk/run", **asks)
    assert "trades with names" in reply["problem"]["message"] and "tape" not in reply["market"]
    own(journal, "names")
    reply = send(client, "/api/desk/run", **asks)
    shown, day = reply["market"]["tape"], desk.make_market(MINE["seed"])
    assert reply["problem"] is None and shown == tape.make_tape(day) and len(shown) == desk.TICKS
    assert reply["printed"].splitlines()[:9] == [str([tuple(trade) for trade in trades]) for trades in shown[:9]]
    assert {trade[0] for trades in shown for trade in trades} == set(client.get("/api/desk").get_json()["brokers"])
    assert all(price == day["asks" if side == "buy" else "bids"][tick] for tick, trades in enumerate(shown) for _, side, _, price in trades)


def test_parts_that_read_the_book(builder, journal):
    install(builder, "pulled")
    install(builder, "heavier")
    asks = {**MINE, "code": deciding("return int(pulled != bid)", ", pulled")}
    assert "order book feed" in send(builder, "/api/desk/run", **asks)["problem"]["message"]
    own(journal, "book")
    reply = send(builder, "/api/desk/run", **asks)
    assert reply["problem"] is None and set(reply["results"]["5"]["mine"]["targets"]) == {0}
    assert reply["gauge"] == [0.5] * desk.TICKS


def test_the_risk_guard_gets_the_real_loss(builder):
    churn = {**MINE, "code": deciding("return -3 if position > 0 else 3")}     # pays the spread on every tick
    free = send(builder, "/api/desk/run", **churn)["results"]["5"]["mine"]
    install(builder, "risk")
    assert send(builder, "/api/desk/run", **churn)["results"]["5"]["mine"] == free       # no loss chosen, so no guard
    held = send(builder, "/api/desk/run", **churn, stop=50)["results"]["5"]["mine"]
    assert free["profit"] < held["profit"] < -50
    assert any("risk guard" in trade["reason"] for trade in held["trades"])
    assert builder.get("/api/desk").get_json()["loss_limit"] == 50


def test_real_days_go_on_the_record_once(client, journal):
    mine = {**MINE, "code": SHORT_LIVED}
    assert client.post("/api/desk/day", json={**DESK, "tool": None}).status_code == 400
    first = send(client, "/api/desk/day", **mine)
    second = send(client, "/api/desk/day", **mine, count=4)
    days = journal.desk_days()
    assert [day["day"] for day in days] == [1, 2, 3, 4, 5] and {day["kind"] for day in days} == {"quiet"}
    assert first["real"] == days[:1] and second["real"] == days[1:]
    assert first["results"]["5"]["mine"]["profit"] == days[0]["profit"]
    assert first["market"]["bids"] == desk.make_market(days[0]["seed"])["bids"]
    assert len({day["seed"] for day in days}) == 5
    for count in (0, 6, True, "2"):
        assert client.post("/api/desk/day", json={**mine, "count": count}).status_code == 400


def test_broken_code_never_costs_a_real_day(client, journal):
    reply = send(client, "/api/desk/day", **MINE, code=deciding("return 1 / 0"))
    assert reply["problem"]["status"] == "runtime_error" and "real" not in reply
    assert journal.desk_days() == [] and client.get("/api/desk/results").get_json()["summary"] is None


def test_new_kinds_of_day_arrive_one_at_a_time(client, journal):
    mine = {**MINE, "code": SHORT_LIVED}
    assert client.post("/api/desk/run", json={**mine, "day": "trend"}).status_code == 400
    fresh = {}
    for number in range(1, 17):
        for kind in send(client, "/api/desk/day", **mine)["new_kinds"]:
            fresh[kind["id"]] = number
    assert fresh == {"trend": 6, "news": 11, "storm": 16}
    kinds = [day["kind"] for day in journal.desk_days()]
    assert set(kinds[:5]) == {"quiet"} and "news" not in kinds[:10] and "storm" not in kinds[:15]
    assert send(client, "/api/desk/run", **mine, day="trend")["market"]["day"] == "trend"


def test_results_add_up_and_use_the_players_code(builder, journal):
    journal.add_days([{"day": number, "kind": "quiet", "product": "AXQ", "version": None, "profit": profit, "fees": 1}
                      for number, profit in enumerate((30, -10, 0, 50, 60), 1)])
    reply = builder.get("/api/desk/results").get_json()
    summary = reply["summary"]
    assert summary["account"] == [30, 20, 20, 70, 130] and summary["average"] == 26
    assert (summary["won"], summary["best"], summary["worst"], summary["run"], summary["running"]) == (3, 60, -10, 2, 2)
    assert reply["own"]["scorecard"]["installed"] is False and "values" not in reply["own"]["scorecard"]
    install(builder, "scorecard")
    assert builder.get("/api/desk/results").get_json()["own"]["scorecard"]["values"] == [5]
    install(builder, "scorecard", PARTS["scorecard"][2].replace("len(profits)", "2 if len(profits) == 2 else 1 / 0"))
    assert "ZeroDivisionError" in builder.get("/api/desk/results").get_json()["own"]["scorecard"]["problem_with"]


def test_account_goals_pay_once(client, journal):
    before = client.get("/api/game").get_json()["credits"]
    journal.add_days([{"day": 1, "kind": "quiet", "product": "AXQ", "version": None, "profit": 500, "fees": 0}])
    earned = [item["goal"] for item in send(client, "/api/desk/day", **MINE, code=deciding("return 0"))["earned"]]
    assert earned == [100, 300]
    assert send(client, "/api/desk/day", **MINE, code=deciding("return 0"))["earned"] == []
    assert client.get("/api/game").get_json()["credits"] == before + 75


def traded(journal, days=3):
    journal.add_days([{"day": day, "kind": "quiet", "product": "AXQ", "version": None, "profit": 0, "fees": 0} for day in range(1, days + 1)])


def test_a_ladder_of_rounds_that_can_all_be_reached():
    assert len({entry["id"] for entry in league.ROUNDS}) == len(league.ROUNDS)
    for entry in league.ROUNDS:
        assert set(entry["firms"]) <= set(league.FIRMS) and set(entry["products"]) <= set(desk.PRODUCTS) and set(entry["days"]) <= set(desk.DAYS)
        assert 1 <= entry["place"] <= len(entry["firms"])
        assert entry.get("after") in (None, *(before["id"] for before in league.ROUNDS[:league.ROUNDS.index(entry)]))
    assert [entry["id"] for entry in league.ROUNDS if entry["place"] == 1] == ["aegis-cup"]


def test_firms_repeat_themselves_and_respect_the_limit(monkeypatch):
    day = desk.make_market(3)
    assert league.compete(day, league.FIRMS["ferry"], limit=3) == league.compete(day, league.FIRMS["ferry"], limit=3)
    assert league.compete(day, league.FIRMS["ferry"], limit=3) != league.compete(day, league.FIRMS["clock"], limit=3)
    held = []
    original = desk.Account.aim
    monkeypatch.setattr(desk.Account, "aim", lambda self, tick, target, reason: (held.append(target), original(self, tick, target, reason))[1])
    for firm in league.FIRMS.values():
        league.compete(day, firm, limit=10, deep=False)
    assert min(held) >= -10 and max(held) <= 10


def test_a_tie_goes_to_the_player():
    table = league.standings([4, -1], {"plane": [5, 5], "teacup": [3, 0]})
    assert [(row["id"], row["total"], row["place"]) for row in table] == [("plane", 10, 1), ("you", 3, 2), ("teacup", 3, 3)]


def test_rounds_open_after_three_real_days_and_in_order(builder, journal):
    first = {"round": "first-week", **DESK}
    assert builder.get("/api/desk/rounds").status_code == 400 and builder.post("/api/desk/round", json=first).status_code == 400
    traded(journal)
    rounds = builder.get("/api/desk/rounds").get_json()["rounds"]
    assert rounds[0]["missing"] == [] and "First week" in rounds[1]["missing"][0]
    assert builder.post("/api/desk/round", json={**MINE, "round": "own-idea", "code": SHORT_LIVED}).status_code == 400
    assert builder.post("/api/desk/round", json={**MINE, "round": "nowhere", "code": SHORT_LIVED}).status_code == 400
    journal.change(lambda saved: saved["desk"].update(rounds={"first-week": {"tries": 1, "best": 1, "won_at": "2026-12-28"}}))
    assert builder.post("/api/desk/round", json={**DESK, "round": "own-idea"}).status_code == 400         # the house rule can't enter
    assert send(builder, "/api/desk/round", **MINE, round="own-idea", code=SHORT_LIVED)["problem"] is None


def test_winning_a_round_pays_once_and_every_try_is_kept(client, journal, monkeypatch):
    traded(journal)
    before = client.get("/api/game").get_json()["credits"]
    entry = {**MINE, "round": "first-week", "code": deciding("return 0")}
    monkeypatch.setattr(league, "standings", lambda yours, others: [{"id": "you", "place": place}])
    place = 3
    lost = send(client, "/api/desk/round", **entry)
    assert (lost["won"], lost["credits"], lost["place"]) == (False, 0, 3)
    place = 1
    won = send(client, "/api/desk/round", **entry)
    assert (won["won"], won["credits"]) == (True, 50) and send(client, "/api/desk/round", **entry)["credits"] == 0
    kept = client.get("/api/desk/rounds").get_json()["rounds"][0]
    assert (kept["tries"], kept["best"], kept["last"]["place"]) == (3, 1, 1)
    assert client.get("/api/game").get_json()["credits"] == before + 50
    assert [day["seed"] for day in lost["days"]] != [day["seed"] for day in won["days"]]


def test_broken_code_never_counts_as_a_try(client, journal):
    traded(journal)
    reply = send(client, "/api/desk/round", **MINE, round="first-week", code=deciding("return 1 / 0"))
    assert reply["problem"]["status"] == "runtime_error"
    assert client.get("/api/desk/rounds").get_json()["rounds"][0]["tries"] is None


def test_a_round_cuts_targets_to_its_own_limit(client, journal):
    traded(journal)
    own(journal, "limit")
    code = deciding("print(limit, position)\n    return 10 if time < 200 else -10", ", time, limit")
    reply = send(client, "/api/desk/round", **MINE, round="first-week", code=code)
    assert reply["problem"] is None
    limits, held = zip(*((int(part) for part in line.split()) for line in reply["printed"].splitlines() if len(line.split()) == 2))
    assert set(limits) == {3} and max(held) == 3


# ---------- two linked stocks ----------

def test_a_pair_is_the_gap_between_two_stocks_and_pays_fees_on_both():
    day = desk.make_market(4, product="DUO")
    first, second = day["legs"]["prices"]
    assert all(abs(a - b - middle) <= 0.5 for a, b, middle in zip(first, second, day["mids"]))
    charged = []
    result = desk.execute(day, [2] * desk.TICKS, delay=0, fee=lambda shares, price: charged.append((shares, price)) or 7)
    assert charged == [(2, first[0] + second[0]), (2, first[-1] + second[-1])] and result["fees"] == 14


def test_the_pair_needs_its_account(client, journal):
    ask = {**MINE, "product": "DUO", "code": SHORT_LIVED}
    assert "pairs account" in client.post("/api/desk/run", json=ask).get_json()["error"]
    own(journal, "twins")
    assert send(client, "/api/desk/run", **ask)["market"]["legs"]["names"] == ["KOA", "KOB"]


def test_stretch_sees_every_price_once_and_only_if_asked(builder):
    code = PARTS["stretch"][2]
    asks = {**MINE, "size": 7, "code": deciding("print(stretch, (bid + ask) / 2)\n    return 0", ", stretch")}
    assert "your stretch from Training" in send(builder, "/api/desk/run", **asks)["problem"]["message"]
    install(builder, "stretch")
    rows = [line.split() for line in send(builder, "/api/desk/run", **asks)["printed"].splitlines() if len(line.split()) == 2]
    assert rows and all(float(answer) == float(middle) + 7 for answer, middle in rows)
    install(builder, "stretch", code.replace("return gap", "return 1 / 0 if gap > 100 else gap"))
    problem = send(builder, "/api/desk/run", **asks)["problem"]
    assert (problem["status"], problem["part"]) == ("runtime_error", "stretch")
    assert send(builder, "/api/desk/run", **{**asks, "code": SHORT_LIVED})["problem"] is None


# ---------- making a market ----------

def stall(mids, customers=(), fast=(), half=5):
    """A tiny market. `customers` maps a tick to [wants to buy, how far they'd go, shares]."""
    return {"mids": mids, "bids": [mid - half for mid in mids], "asks": [mid + half for mid in mids], "house": 3,
            "customers": [dict(customers).get(tick) for tick in range(len(mids))], "fast": [tick in fast for tick in range(len(mids))]}


def test_customers_pay_the_edge_worked_by_hand():
    # Sells 2 at 103, buys 1 back at 97 a cent later, and closes the last share at the others' ask.
    day = stall([100, 100, 101, 101], {0: [True, 4, 2], 1: [False, 3, 1]})
    result = maker.run(day, lambda tick, position, bid, ask: (97, 103), delay=0)
    assert [(trade["side"], trade["shares"], trade["price"], trade["who"]) for trade in result["trades"]] == [
        ("sell", 2, 103, "customers"), ("buy", 1, 97, "customers"), ("buy", 1, 106, "close")]
    assert result["profit"] == 206 - 97 - 106 == 3
    assert result["split"] == {"customers": 9, "faster": 0, "moves": -1, "crossed": 0, "close": -5}
    assert result["count"] == {"you": 2, "others": 0, "left": 0}


def test_customers_choose_the_best_price_or_leave():
    day = stall([100] * 5, {0: [True, 2, 1], 1: [True, 9, 1], 2: [True, 9, 1]})
    asks = iter([103, 105, None, None, None])      # too dear for the first, no better than the others for the second
    result = maker.run(day, lambda tick, position, bid, ask: (None, next(asks)), delay=0)
    assert result["trades"] == [] and result["count"] == {"you": 0, "others": 2, "left": 1}


def test_faster_firms_trade_with_a_price_that_is_out_of_date():
    day = stall([100, 110, 110, 110, 110, 110], fast=range(6))
    def follow(tick, position, bid, ask):
        return day["mids"][tick] - 3, day["mids"][tick] + 3
    quick, slow = maker.run(day, follow, delay=0), maker.run(day, follow, delay=2)
    assert quick["trades"] == [] and slow["split"]["faster"] == 2 * (103 - 110)
    assert [(trade["tick"], trade["who"]) for trade in slow["trades"]] == [(2, "faster"), (5, "close")]
    assert slow["quotes"][:3] == [[None, None], [None, None], [97, 103]]


def test_a_price_sent_across_the_gap_trades_at_the_other_firms_price():
    result = maker.run(stall([100] * 4), lambda tick, position, bid, ask: (105 if tick == 0 else None, None), delay=1)
    assert [(trade["tick"], trade["side"], trade["price"], trade["who"]) for trade in result["trades"]] == [(1, "buy", 105, "crossed"), (3, "sell", 95, "close")]


def test_a_day_of_quotes_adds_up_and_keeps_to_the_limit():
    for stock in maker.STOCKS:
        for name in desk.DAYS:
            day = maker.make_market(5, stock, name)
            assert day == maker.make_market(5, stock, name) and bool(day["news"]) == (name == "news")
            for delay in (0, 5):
                result = maker.run(day, maker.house_quotes(day), delay=delay)
                assert sum(result["split"].values()) == result["profit"] == result["equity"][-1]
                assert max(map(abs, result["positions"])) <= maker.HOLD and result["positions"][-1] == 0
                assert sum(result["count"].values()) == sum(bool(item) for item in day["customers"][:-1])


QUOTES = {"job": "quotes", "product": "AXQ", "size": 20, "tool": None, "strategy": "mine", "seed": 5}


def quoting(body, extra=""):
    return f"def quote(bid, ask, line, position{extra}):\n    {body}\n"


def test_making_a_market_needs_the_licence(client, journal):
    house = {**QUOTES, "strategy": "house"}
    assert client.get("/api/desk/job/quotes").status_code == client.post("/api/desk/run", json=house).status_code == 400
    own(journal, "maker")
    info = client.get("/api/desk/job/quotes").get_json()
    assert info["strategy"]["saved"] is None and [item["owned"] for item in info["products"]] == [True, False]
    reply = send(client, "/api/desk/run", **house)
    assert reply["problem"] is None and set(reply["results"]["5"]) == {"house"}
    assert client.post("/api/desk/run", json={**house, "product": "CQX"}).status_code == 400


def test_the_best_price_in_the_street_gets_the_customer(monkeypatch):
    monkeypatch.setattr(maker, "RIVALS", {"near": {"delay": 0, "most": 10}, "full": {"delay": 0, "most": 10}})
    prices = {"near": (98, 102), "full": (97, 103)}
    monkeypatch.setattr(maker, "rival_quotes", lambda market, name: lambda tick, position, bid, ask: prices[name])
    seen = []

    def yours(tick, position, bid, ask):
        seen.append((bid, ask))
        return (99, 104) if tick < 2 else (96, 101)
    # Wants to buy, then to sell, then to buy, and each would go 4 cents from the middle.
    day = stall([100] * 5, {0: [True, 4, 1], 1: [False, 4, 1], 2: [True, 4, 1]})
    result = maker.run(day, yours, delay=0, rivals=["near", "full"])
    assert [(trade["side"], trade["price"], trade["who"]) for trade in result["trades"]] == [("buy", 99, "customers"), ("sell", 101, "customers")]
    assert set(seen) == {(98, 102)} and result["others"][0] == [98] * 5 and result["count"] == {"you": 2, "others": 1, "left": 0}
    assert result["profit"] == 2 and result["rivals"] == {"near": 102 - 105, "full": 0}


def test_the_best_bid_is_always_below_the_best_ask():
    slow, fast = maker.Stand(None, 6), maker.Stand(None, 1)
    slow.bid, slow.ask, fast.bid, fast.ask = 99, 105, 90, 96      # the price fell, and slow hasn't noticed
    assert maker.best_on_show(0, stall([94]), [slow, fast]) == (90, 96)
    slow.bid, slow.ask, fast.bid, fast.ask = 90, 96, 99, 105      # and here it rose
    assert maker.best_on_show(0, stall([101]), [slow, fast]) == (99, 105)
    slow.bid, slow.ask, fast.bid, fast.ask = 100, None, None, 100
    assert maker.best_on_show(0, stall([100]), [slow, fast]) in [(95, 100), (100, 105)]
    for day in ("quiet", "news", "storm"):
        for seed in range(10):
            market = maker.make_market(seed, "AXQ", day, busy=True)
            result = maker.run(market, lambda tick, position, bid, ask: (bid - 1, ask + 1), delay=5, rivals=list(maker.RIVALS))
            assert all(bid < ask for bid, ask in zip(*result["others"]))


def test_reaching_across_trades_with_the_firm_that_shows_the_price(monkeypatch):
    monkeypatch.setattr(maker, "RIVALS", {"near": {"delay": 0, "most": 10}})
    monkeypatch.setattr(maker, "rival_quotes", lambda market, name: lambda tick, position, bid, ask: (98, 102) if tick == 0 else (None, None))
    result = maker.run(stall([100] * 3), lambda tick, position, bid, ask: (ask if tick == 0 else None, None), delay=0, rivals=["near"])
    assert [(trade["side"], trade["shares"], trade["price"], trade["who"]) for trade in result["trades"]] == [("buy", 2, 102, "crossed"), ("sell", 2, 95, "close")]
    assert result["profit"] == 2 * (95 - 102) and result["rivals"] == {"near": 2 * (102 - 105)}


def test_a_round_for_quotes_waits_for_the_licence_and_keeps_its_own_code(client, journal):
    own(journal, "maker")
    house = {**QUOTES, "strategy": "house", "street": "own-stall"}
    assert client.post("/api/desk/run", json=house).status_code == 400
    journal.change(lambda saved: saved["desk"].update(rounds={"own-idea": {"tries": 1, "best": 1, "won_at": "2026-12-28", "last": {"days": []}}}))
    assert [street["id"] for street in client.get("/api/desk/job/quotes").get_json()["streets"]] == ["own-stall"]
    reply = send(client, "/api/desk/run", **house)
    result = reply["results"][str(reply["delay"])]["house"]
    assert set(result["rivals"]) == {"plane", "teacup", "lantern"} and len(result["others"][1]) == maker.TICKS
    assert client.post("/api/desk/day", json=house).status_code == 400
    code = quoting("return bid - 1, ask + 1")
    entry = lambda: next(item for item in client.get("/api/desk/rounds").get_json()["rounds"] if item["id"] == "own-stall")
    assert entry()["missing"] == ["prices of your own"] and entry()["job"] == "quotes" and entry()["firms"]["plane"]["delay"] == maker.RIVALS["plane"]["delay"]
    assert client.post("/api/desk/round", json={**house, "round": "own-stall"}).status_code == 400
    assert client.post("/api/desk/round", json={**MINE, "code": SHORT_LIVED, "round": "own-stall"}).status_code == 400
    reply = send(client, "/api/desk/round", **{**QUOTES, "code": code}, round="own-stall")
    assert reply["problem"] is None and len(reply["table"]) == 4 and [len(row["days"]) for row in reply["table"]] == [4] * 4
    assert journal.history("desk/quotes")[-1]["event"] == "round" and entry()["missing"] == [] and entry()["tries"] == 1


def test_the_players_quotes_are_kept_apart_from_the_strategy(client, journal):
    own(journal, "maker")
    code = quoting("return bid + 2, ask - 2")
    reply = send(client, "/api/desk/run", **QUOTES, code=code)
    assert reply["problem"] is None and reply["results"]["5"]["mine"]["trades"]
    assert journal.versions("desk/quotes") == [1] and journal.versions("desk/strategy") == []
    assert client.get("/api/desk/version/quotes/1").get_json()["code"] == code
    assert send(client, "/api/desk/draft/quotes", code="x", based_on=code) == {"ok": True}
    assert client.get("/api/desk").get_json()["strategy"]["saved"] is None
    assert client.post("/api/desk/draft/nowhere", json={"code": "x"}).status_code == 400


@pytest.mark.parametrize("answer", ["bid", "(ask, bid)", "(bid, bid)", "(bid + 0.5, ask)", "(True, ask)", "(bid, ask, 1)", "(-5, ask)"])
def test_quotes_must_be_two_whole_prices(client, journal, answer):
    own(journal, "maker")
    problem = send(client, "/api/desk/run", **QUOTES, code=quoting(f"return {answer}"))["problem"]
    assert (problem["status"], problem["part"]) == ("invalid_output", "quotes") and "at 0 ms" in problem["where"]


def test_quotes_can_ask_for_more_and_start_each_day_afresh(client, journal):
    own(journal, "maker")
    code = "seen = []\n" + quoting("seen.append(time)\n    memory['n'] = memory.get('n', 0) + 1\n    print(time, limit, len(seen), memory['n'])\n    return None, None", ", time, limit, memory")
    printed = [line.split() for line in send(client, "/api/desk/run", **QUOTES, code=code)["printed"].splitlines() if len(line.split()) == 4 and line.replace(" ", "").isdigit()]
    assert printed[0] == ["0", "10", "1", "1"] and all(int(row[2]) == int(row[3]) == int(row[0]) + 1 for row in printed)
    problem = send(client, "/api/desk/run", **QUOTES, code=quoting("return None, None", ", book"))["problem"]
    assert problem["status"] == "missing_input" and "quote asks for book" in problem["message"]


def test_a_real_day_of_quotes_goes_on_the_same_record(client, journal):
    own(journal, "maker")
    mine = {**QUOTES, "code": quoting("return bid + 2, ask - 2")}
    send(client, "/api/desk/day", **mine, count=2)
    send(client, "/api/desk/day", **MINE, code=SHORT_LIVED)
    assert [day["job"] for day in journal.desk_days()] == ["quotes", "quotes", "trade"]
    assert [item["name"] for item in client.get("/api/desk/results").get_json()["summary"]["versions"]] == ["quotes 1", "1"]
    assert client.post("/api/desk/round", json={**mine, "round": "first-week"}).status_code == 400


def test_quotes_have_their_own_bonus(client, journal, monkeypatch):
    own(journal, "maker")
    monkeypatch.setattr(game, "STRATEGY_BONUS_WINS", 0)
    code = quoting("return bid + 2, ask - 2")
    assert [send(client, "/api/desk/markets", **QUOTES, code=code)["bonus"] for _ in range(2)] == [game.STRATEGY_BONUS, 0]
    assert send(client, "/api/desk/markets", **MINE, code=SHORT_LIVED)["bonus"] == game.STRATEGY_BONUS


def test_a_client_order_worked_by_hand():
    # Buys 30 in the first minute, pushing the price up by 10 * 30 / 60 = 5, and 10 in the last one.
    last = clients.MINUTES - 1
    volumes = [60] + [0] * (last - 1) + [20]
    mids = [100] * last + [104]
    market = {"side": "buy", "shares": 40, "volumes": volumes, "mids": mids, "bids": [mid - 1 for mid in mids], "asks": [mid + 1 for mid in mids],
              "average": 101.0, "push": 10, "commission": 3}
    result = clients.run(market, lambda minute, left, price: 0 if minute else 30)
    assert [(trade["tick"], trade["shares"], trade["price"], trade["pushed"]) for trade in result["trades"]] == [(0, 30, 106, 5), (last, 10, 110, 5)]
    assert result["profit"] == 40 * 3 + 40 * 101 - (30 * 106 + 10 * 110) == -120
    assert result["split"] == {"fee": 120, "push": -200, "gap": -40, "timing": 0}
    selling = clients.run({**market, "side": "sell"}, lambda minute, left, price: 0 if minute else 30)
    assert [trade["price"] for trade in selling["trades"]] == [94, 98] and sum(selling["split"].values()) == selling["profit"]


def test_every_client_order_is_finished_and_adds_up():
    for stock in clients.STOCKS:
        for name in desk.DAYS:
            day = clients.make_market(5, stock, name)
            assert day == clients.make_market(5, stock, name) and len(day["volumes"]) == len(day["mids"]) == clients.MINUTES
            for wanted in (lambda minute, left, price: clients.evenly(day)[minute], lambda minute, left, price: 0):
                result = clients.run(day, wanted)
                assert sum(result["parts"]) == sum(trade["shares"] for trade in result["trades"]) == day["shares"]
                assert sum(result["split"].values()) == result["profit"]


CLIENTS = {"job": "clients", "product": "AXQ", "size": 20, "tool": None, "seed": 5}


def working(body, extra=""):
    return f"def work(left, minute, price, volumes{extra}):\n    {body}\n"


def test_client_orders_use_the_plan_from_training(builder, journal):
    assert builder.get("/api/desk/job/clients").status_code == 400
    own(journal, "clients")
    house = send(builder, "/api/desk/run", **CLIENTS, strategy="house")
    assert set(house["results"][str(house["delay"])]) == {"house"}
    assert builder.post("/api/desk/run", json={**CLIENTS, "strategy": "plan"}).status_code == 400
    assert builder.get("/api/desk/job/clients").get_json()["uses"][0]["installed"] is False
    install(builder, "plan")
    assert builder.get("/api/desk/job/clients").get_json()["uses"][0]["installed"] is True
    reply = send(builder, "/api/desk/run", **CLIENTS, strategy="plan")
    assert reply["results"][str(reply["delay"])]["plan"]["parts"] == [reply["market"]["shares"]] + [0] * (clients.MINUTES - 1)
    install(builder, "plan", PARTS["plan"][2].replace("return [shares]", "return [shares - (len(volumes) > 5)]"))
    problem = send(builder, "/api/desk/run", **CLIENTS, strategy="plan")["problem"]
    assert (problem["status"], problem["part"]) == ("invalid_output", "plan") and "add up to" in problem["message"]


@pytest.mark.parametrize("answer", ["left + 1", "-1", "0.5", "True", "None"])
def test_the_players_own_order_code_trades_whole_shares(client, journal, answer):
    own(journal, "clients")
    problem = send(client, "/api/desk/run", **CLIENTS, strategy="mine", code=working(f"return {answer}"))["problem"]
    assert (problem["status"], problem["part"]) == ("invalid_output", "work") and "in minute 0" in problem["where"]


def test_order_code_only_knows_what_has_happened_so_far(client, journal):
    own(journal, "clients", "wire")
    code = working("print(minute, average, len(volumes), shares)\n    return 1", ", average, shares, side, memory, news")
    reply = send(client, "/api/desk/run", **CLIENTS, strategy="mine", code=code)
    assert reply["problem"] is None, reply
    rows = [line.split() for line in reply["printed"].splitlines()][:clients.MINUTES]
    mids, sizes = reply["market"]["mids"], reply["market"]["volumes"]
    assert float(rows[0][1]) == mids[0] and float(rows[2][1]) == pytest.approx((mids[0] * sizes[0] + mids[1] * sizes[1]) / (sizes[0] + sizes[1]))
    assert reply["results"][str(reply["delay"])]["mine"]["parts"][:-1] == [1] * (clients.MINUTES - 1)


def test_an_options_day_worked_by_hand():
    # One call bought for 40 and worth 60, on a share that goes from 100.00 to 101.00.
    offers = [{"strike": 100.0, "bid": 30, "ask": 40, "fair": 60, "lots": 1, "price": 40}, {"strike": 101.0, "bid": 1, "ask": 2, "fair": 1, "lots": 0, "price": None}]
    market, book = {"mids": [10000, 10050, 10100]}, {"offers": offers, "worths": [60, 80, 100], "needed": [-0.5, -0.8]}
    still = options.run(market, book, options.no_hedge)
    assert still["trades"] == [] and still["equity"] == [20, 40, 60] and still["split"] == {"found": 20, "costs": 0, "chance": 40}
    hedged = options.run(market, book, lambda step, needed, holding: -1)
    assert [(trade["side"], trade["shares"], trade["price"]) for trade in hedged["trades"]] == [("sell", 1, 10000 - options.HALF)]
    assert hedged["profit"] == 60 - 100 - 2 * options.HALF == sum(hedged["split"].values()) and hedged["positions"] == [-1, -1, 0]


def test_the_options_desk_needs_the_players_formula(builder, journal):
    own(journal, "options")
    day = {"job": "options", "product": "AXQ", "size": 20, "tool": None, "seed": 5}
    assert builder.get("/api/desk/job/options").get_json()["uses"][0]["installed"] is False
    assert builder.post("/api/desk/run", json={**day, "strategy": "house"}).status_code == 400
    install(builder, "pricer")
    reply = send(builder, "/api/desk/run", **day, strategy="none")
    ways = reply["results"][str(reply["delay"])]
    assert set(ways) == {"house", "none"} and ways["none"]["trades"] == [] and "path" not in reply["market"]
    opened = reply["market"]["mids"][0] / 100
    assert [offer["fair"] for offer in reply["offers"]] == [pytest.approx(100 * max(0, opened - offer["strike"])) for offer in reply["offers"]]
    code = "def hedge(needed, holding, price, left, step):\n    return round(needed)\n"
    ways = send(builder, "/api/desk/run", **day, strategy="mine", code=code)["results"][str(reply["delay"])]
    assert ways["mine"]["positions"] == ways["house"]["positions"]
    problem = send(builder, "/api/desk/run", **day, strategy="mine", code=code.replace("round(needed)", "0.5"))["problem"]
    assert (problem["status"], problem["part"]) == ("invalid_output", "hedge") and "whole number of shares" in problem["message"]
    install(builder, "pricer", PARTS["pricer"][2].replace("return max", "return -1 if price > 105 or volatility < 1 else max"))
    problem = send(builder, "/api/desk/run", **day, strategy="house")["problem"]
    assert (problem["status"], problem["part"]) == ("invalid_output", "pricer")


def test_every_job_goes_on_the_same_record(builder, journal):
    own(journal, "clients", "options")
    install(builder, "plan")
    install(builder, "pricer")
    both = {"product": "AXQ", "size": 20, "tool": None}
    for name, way in (("clients", "house"), ("clients", "plan"), ("options", "none")):
        send(builder, "/api/desk/day", **both, job=name, strategy=way, count=1)
    send(builder, "/api/desk/day", **both, job="clients", strategy="mine", code=working("return 1"), count=1)
    record = builder.get("/api/desk/results").get_json()
    assert [day["delay"] for day in journal.desk_days()] == [None] * 4
    assert sorted(item["name"] for item in record["summary"]["versions"]) == ["clients 1", "clients house", "clients plan", "options none"]


def test_cards_that_introduce_something_are_shown_once(client):
    assert client.get("/api/desk").get_json()["seen"] == []
    send(client, "/api/desk/seen", name="book")
    assert send(client, "/api/desk/seen", name="book")["seen"] == client.get("/api/desk").get_json()["seen"] == ["book"]


def test_the_cluster_tests_on_more_markets_but_the_bonus_stays_fair(client, journal, monkeypatch):
    own(journal, "cluster")
    monkeypatch.setattr(game, "STRATEGY_BONUS_WINS", 21)
    reply = send(client, "/api/desk/markets", **MINE, code=deciding("return 1"))
    assert len(reply["rows"]) == 100 and reply["wins"] > 21 and reply["bonus"] == 0


def test_other_firms_trade_the_whole_order_and_repeat_themselves(monkeypatch):
    market, done, original = clients.make_market(7), [], clients.run
    monkeypatch.setattr(clients, "run", lambda *args: done.append(original(*args)) or done[-1])
    first = {name: clients.rival(market, name) for name in clients.RIVALS}
    assert set(first) == set(league.FIRMS) and first == {name: clients.rival(market, name) for name in clients.RIVALS}
    assert len(set(first.values())) > 1 and all(sum(day["parts"]) == market["shares"] and min(day["parts"]) >= 0 for day in done)


def test_a_round_for_client_orders_compares_every_firm_with_the_same_order(builder, journal):
    entry = {**CLIENTS, "round": "same-order", "strategy": "mine", "code": working("return left if minute == 3 else 0")}
    traded(journal)
    journal.change(lambda saved: saved["desk"].update(rounds={"first-week": {"tries": 1, "best": 1, "won_at": "2026-12-28", "last": {"days": []}}}))
    assert "the client desk" in builder.post("/api/desk/round", json=entry).get_json()["error"]
    own(journal, "clients")
    assert builder.post("/api/desk/round", json={**entry, "strategy": "house"}).status_code == 400
    reply = send(builder, "/api/desk/round", **entry)
    theirs = {row["id"]: row["days"] for row in reply["table"]}
    markets = [clients.make_market(day["seed"], product=day["product"], day=day["kind"]) for day in reply["days"]]
    assert theirs["lantern"] == [clients.rival(market, "lantern") for market in markets] and set(theirs) == {"plane", "teacup", "lantern", "you"}
    assert theirs["you"] == [clients.run(market, lambda minute, left, price: left if minute == 3 else 0)["profit"] for market in markets]


def test_every_window_is_tried_on_two_sets_of_markets(client, journal, monkeypatch):
    monkeypatch.setattr(desk, "WINDOWS", (5, 40))
    send(client, f"{LEVEL}/submit", code=LEVEL_CODE)
    line = {**DESK, "tool": "average"}
    assert client.post("/api/desk/windows", json=line).status_code == 400
    journal.add_days([{"day": day, "kind": "quiet", "product": "AXQ", "version": None, "profit": 0, "fees": 0} for day in range(1, 6)])
    assert client.get("/api/desk").get_json()["windows_open"] is True
    reply = send(client, "/api/desk/windows", **line)
    assert [row["size"] for row in reply["rows"]] == [5, 40] and reply["each"] == 20
    # The first number has to be what the ordinary test finds with that window.
    rows = send(client, "/api/desk/markets", **{**line, "size": 40})["rows"]
    assert reply["rows"][1]["tried"] == round(sum(row["profit"] for row in rows) / 20)
    assert send(client, "/api/desk/windows", **{**line, "strategy": "mine"}, code=deciding("return 1 / 0"))["problem"]["status"] == "runtime_error"
    assert "Pick one of yours" in client.post("/api/desk/windows", json={**line, "tool": None}).get_json()["error"]


# ---------- side deals ----------

@pytest.mark.parametrize("name", deals.DEALS)
def test_the_packed_reference_answers_make_what_is_written_down(name):
    approaches, theirs = content.load_solutions(deals.SOLUTIONS)[name], deals.reference()[name]
    assert len(theirs) == deals.VERSIONS and list(deals.DEALS[name]["rules"].make(3)) == list(deals.DEALS[name]["rules"].make(3))
    scores = []
    for approach in approaches:
        space = {}
        exec(approach["code"], space)
        scores.append(deals.score(name, deals.play(name, space[deals.DEALS[name]["rules"].entry]), theirs))
        assert not {"title", "intuition", "steps", "code", "time", "space", "speed"} - set(approach)
    # The last one is the reference. The others have to be good enough to open it, luck included.
    assert scores[-1] == 100 and min(scores) > deals.DEALS[name]["scores"][1] - (name in ("price", "changers", "battery"))


def test_deals_are_settled_as_worked_by_hand():
    settle = {name: deal["rules"].settle for name, deal in deals.DEALS.items()}
    assert settle["price"]({"hidden": [10] * 300 + [20] * 300, "resale": 25}, [15]) == 30 * 10
    rates = {"dollars": {"stamps": 2.0}, "stamps": {"dollars": 0.6}}
    assert settle["changers"]({"rates": rates}, [["dollars", "stamps", "dollars"]]) == 200 and settle["changers"]({"rates": rates}, [["dollars"]]) == 0
    # The total is 20. She buys at 24, sells at 17, stays away, then buys at 19.
    assert settle["cards"]({"cards": [2, 3, 4, 5, 6], "guesses": [30, 10, 20, 25]}, [[20, 24], [17, 21], [18, 22], [15, 19]]) == 4 + 3 - 1
    assert [settle["offers"]({"offers": [5, 9, 7]}, answers) for answers in ([False, True], [False, False], [True, True])] == [9, 7, 5]
    assert settle["stakes"]({"bets": [[1.0, 1.0]] * 3}, [1, 1, 1]) == 3 and settle["stakes"]({"bets": [[0.5, 3]]}, [0]) == 0
    # Half the days want 10 loaves and half want 30. Of 20 baked, 15 are sold on average.
    assert settle["loaves"]({"hidden": [10] * 200 + [30] * 200, "cost": 2, "price": 5, "leftover": 1}, [20]) == 15 * 5 + 5 * 1 - 20 * 2
    assert settle["battery"]({"prices": [10, -5, 40], "wear": 2}, [[1, 1, -2]]) == -10 + 5 + 2 * 38
    assert settle["cafe"]({"hidden": [90, 110]}, [100]) == 60 - 3 * 10
    assert settle["hands"]({"moves": ["rock", "rock", "paper", "scissors"]}, ["paper", "scissors", "paper", "rock"]) == 1 - 1 + 0 + 1
    two = {"size": [2, 2], "shared": [0, 0], "skill": 1 / 252 ** 0.5}
    alone, apart, same = (settle["teams"]({"hidden": {**two, "shared": link}}, [parts]) for link, parts in (([0, 0], [1, 0]), ([0, 0], [0.5, 0.5]), ([1, 1], [0.5, 0.5])))
    assert alone == same == 1 and apart == round(2 ** 0.5, 3)
    # The jar holds 90 to 110 and the other buyer bids exactly what it holds, give or take 10. At 80 nobody ever wins.
    assert settle["bids"]({"guess": 100, "spread": 10, "cuts": [0]}, [80]) == 0 and settle["bids"]({"guess": 100, "spread": 10, "cuts": [100]}, [90]) == 10
    assert settle["pitches"]({"hidden": [10, 20, 30, 40, 50]}, [0, 4, 4]) == 110
    assert settle["drops"]({"pays": 100, "climb": 5, "phone": 30, "breaks": 7, "floors": 10}, [5, 8, 6, 7]) == 100 - 4 * 5 - 2 * 30
    assert settle["hall"]({"bookings": [[8, 10, 50], [9, 12, 90], [10, 11, 20]]}, [[0, 2]]) == 70
    # The first owner waits 3 hours at $5 and the second 4 hours at $10.
    assert settle["repairs"]({"jobs": [[1, 10], [3, 5]]}, [[1, 0]]) == -(3 * 5 + 4 * 10)
    assert settle["rounds"]({"rounds": [10, 20, 25], "drivers": 2}, [[0, 0, 1]]) == -30 * 2
    # Town 1 is connected through town 2. Town 3 has a cable, but it leads nowhere.
    towns = {"rents": [0, 50, 10, 99, 99], "cables": [[1, 2, 5], [0, 2, 20], [3, 4, 30]]}
    assert settle["cables"](towns, [[0, 1, 2]]) == 60 - 55 and settle["cables"](towns, [[]]) == 0
    bag = {"draws": [10, 0, 6, 0, 20]}
    assert [settle["bag"](bag, answers) for answers in ([False], [True] * 3 + [False], [True] * 4)] == [0, 11, 0]
    assert settle["flats"]({"hidden": 500}, [470.5]) == 70.5 and settle["flats"]({"hidden": 500}, [9000]) == -100


def test_some_deals_ask_as_they_go():
    drops, deal = deals.DEALS["drops"]["rules"], {"floors": 10, "phone": 30, "climb": 5, "breaks": 4}
    assert deals.question(drops, deal, []) == [0, 10, 30, 5] and deals.question(drops, deal, [6, 2]) == [2, 6, 30, 5]
    assert deals.question(drops, deal, [6, 2, 3, 4]) is None and deals.first_problem(drops, deal, [6, 7]) == (1, "It should be a floor from 1 to 5.")
    bag, coins = deals.DEALS["bag"]["rules"], {"draws": [10, 0, 6, 0, 20]}
    assert deals.question(bag, coins, []) == [[6, 10, 20], 2, 0] and deals.question(bag, coins, [True, True]) == [[6, 20], 1, 5]
    assert deals.question(bag, coins, [True, False]) is deals.question(bag, coins, [True] * 4) is None
    assert deals.question(deals.DEALS["pitches"]["rules"], {"sales": [[7, 8], [1, 2]]}, [1, 0]) == [[(1, 1), (0, 8)], 58]
    # Whatever the function does to its inputs, the deal stays as it was.
    offers, version = deals.DEALS["offers"]["rules"], deals.DEALS["offers"]["rules"].make(0)
    assert deals.answer_version(deals.DEALS["price"]["rules"], {"past": [3, 1], "resale": 5}, lambda past, resale: past.clear() or 1) == [1]
    assert len(deals.answer_version(offers, version, lambda *args: False)) == len(offers.asks(version))


def test_a_booking_needs_time_to_clean_before_it():
    hall, deal = deals.DEALS["hall"]["rules"], {"bookings": [[8, 10, 50], [10, 11, 20], [11, 12, 30]], "clean": 1}
    assert hall.check(deal, 0, [2, 0]) is None and hall.check({**deal, "clean": 0}, 0, [0, 1, 2]) is None
    assert "Bookings 0 and 1" in hall.check(deal, 0, [1, 0]) and "different positions" in hall.check(deal, 0, [1, 1])


def test_a_battery_plan_has_to_fit_the_battery():
    rules, deal = deals.DEALS["battery"]["rules"], {"size": 3, "rate": 2}
    day = lambda *first: list(first) + [0] * (24 - len(first))
    assert rules.check(deal, 0, day(2, 1, -2)) is None
    assert "more than 2 at once" in rules.check(deal, 0, day(3)) and "would hold 4" in rules.check(deal, 0, day(2, 2))
    assert "would hold -1" in rules.check(deal, 0, day(1, -2)) and "24 whole numbers" in rules.check(deal, 0, [0.5] * 24)


@pytest.fixture
def dealer(tmp_path, journal, monkeypatch):
    """A client whose first topic, not finished yet, is the one that every deal asks for."""
    root = tmp_path / "content"
    shutil.copytree(FIXTURES, root)
    (root / "solutions").mkdir(exist_ok=True)
    for name in ("deals.json", f"solutions/{deals.SOLUTIONS}.bin"):
        shutil.copy(content.CONTENT / name, root / name)
    monkeypatch.setattr(deals, "DEALS", {name: {**deal, "needs": "first"} for name, deal in deals.DEALS.items()})
    return create_app(progress_path=tmp_path / "progress.json", journal=journal, content_root=root).test_client()


def finish_first(client, journal):
    unit = client.get("/api/unit/first").get_json()
    journal.change(lambda saved: saved["done"].update({f"first/{step['id']}": "2026-12-28" for step in unit["steps"]}))


def test_side_deals_open_after_a_real_day_and_a_topic(dealer, journal):
    assert dealer.get("/api/desk/deals").status_code == 400
    journal.add_days([{"day": 1, "product": "AXQ", "kind": "quiet", "seed": 1, "strategy": "house", "version": None, "profit": 5, "fees": 0}])
    assert dealer.get("/api/desk").get_json()["deals_open"] is False
    finish_first(dealer, journal)
    assert dealer.get("/api/desk").get_json()["deals_open"] is True
    assert all(deal["open"] and deal["best"] is None for deal in dealer.get("/api/desk/deals").get_json()["deals"])
    assert dealer.get("/api/desk/deal/nothing").status_code == dealer.get(f"/api/desk/deal/price/{deals.VERSIONS}").status_code == 400


def test_a_deal_by_hand_keeps_this_years_prices_to_itself(dealer, journal):
    assert dealer.get("/api/desk/deal/price").status_code == 400
    finish_first(dealer, journal)
    assert set(dealer.get("/api/desk/deal/price/4").get_json()) == {"past", "resale"}
    reply = send(dealer, "/api/desk/deal/price/hand", number=4, answers=[1])
    assert reply == {"yours": 0, "reference": deals.reference()["price"][4]}
    assert dealer.post("/api/desk/deal/price/hand", json={"number": 4, "answers": [1, 2]}).status_code == 400
    assert "whole number of dollars" in dealer.post("/api/desk/deal/price/hand", json={"number": 4, "answers": [1.5]}).get_json()["error"]
    assert next(deal for deal in dealer.get("/api/desk/deals").get_json()["deals"] if deal["id"] == "price")["hand"] == 1


def test_code_answers_every_version_and_is_paid_once(dealer, journal, monkeypatch):
    finish_first(dealer, journal)
    monkeypatch.setitem(deals.DEALS["offers"], "scores", (50, 99))
    half = "def accept(offer, left, low, high):\n    return True\n"
    reply = send(dealer, "/api/desk/deal/offers/test", code=half)
    assert 50 <= reply["score"] < 99 and reply["credits"] == 50 and len(reply["behind"]) == 3
    assert reply["behind"][0]["yours"] < reply["behind"][0]["reference"]
    assert send(dealer, "/api/desk/deal/offers/test", code=half)["credits"] == 0
    assert dealer.get("/api/desk/deal/offers").get_json()["approaches"] is None
    best = content.load_solutions(deals.SOLUTIONS)["offers"][0]["code"]
    assert (reply := send(dealer, "/api/desk/deal/offers/test", code=best))["score"] == 100 and reply["credits"] == 100 and reply["behind"] == []
    assert send(dealer, "/api/desk/deal/offers/test", code=half)["credits"] == 0
    opened = dealer.get("/api/desk/deal/offers").get_json()
    assert opened["best"] == 100 and opened["approaches"][0]["code"] == best and [item["score"] for item in opened["history"] if item["event"] == "deal"][2] == 100
    assert dealer.get("/api/desk/deal/offers/version/1").get_json()["code"] == half
    assert send(dealer, "/api/desk/deal/offers/draft", code="x", based_on=half) == {"ok": True}


@pytest.mark.parametrize("name, body, status, words", [
    ("price", "return resale / 7", "invalid_output", "whole number of dollars"), ("changers", "return ['dollars', 'stamps']", "invalid_output", "start and end"),
    ("changers", "return ['dollars', 'stamps'] * 4 + ['dollars']", "invalid_output", "there's time for"), ("cards", "return 10, 20", "invalid_output", "more than 4 apart"),
    ("offers", "return 1", "invalid_output", "True or False"), ("stakes", "return 1.1", "invalid_output", "from 0 to 1"), ("stakes", "return 1 / 0", "runtime_error", "ZeroDivisionError"),
    ("pitches", "return 5", "invalid_output", "from 0 to 4"), ("drops", "return safe + 1 if safe else broken", "invalid_output", "a floor from"), ("hall", "return [0, 0]", "invalid_output", "different positions"),
    ("rounds", "return []", "invalid_output", "numbers from 0 to"), ("bag", "return won < 5 or 'no'", "invalid_output", "True or False"), ("repairs", "return [1]", "invalid_output", "once"),
    ("stakes", "return float('nan')", "runtime_error", ""), ("price", "raise NotImplementedError", "pending", "")])
def test_an_answer_a_deal_cannot_use_is_explained(dealer, journal, name, body, status, words):
    finish_first(dealer, journal)
    head = next(line for line in deals.DEALS[name]["rules"].starter.splitlines() if line.startswith("def"))
    problem = send(dealer, f"/api/desk/deal/{name}/test", code=f"{head}\n    {body}\n")["problem"]
    assert problem["status"] == status and words in (problem["message"] or "")


def test_a_changed_lesson_file_is_read_again(tmp_path):
    shutil.copytree(FIXTURES, tmp_path / "content")
    path = tmp_path / "content" / "units" / "first.json"
    assert content.load_unit("first", tmp_path / "content") is content.load_unit("first", tmp_path / "content")
    path.write_text(path.read_text().replace('"title": "', '"title": "New ', 1))
    assert content.load_unit("first", tmp_path / "content")["title"].startswith("New ")


# ---------- SQL and async problems ----------

PETS = {"pets": {"columns": ["name TEXT", "age INTEGER", "weight REAL"], "rows": [["Rex", 3, 9.5], ["Ivy", 3, None]]}}
SQL_STEP = {"id": "pets", "type": "code", "title": "Pets", "language": "sql", "difficulty": "easy", "prompt": "Pets",
            "starter": "-- Your query\n", "returns": ["name", "age"], "tables": PETS,
            "tests": [{"name": "any order", "sample": True, "expected": [["Ivy", 3], ["Rex", 3]]},
                      {"name": "one pet", "ordered": True, "expected": [["Tom", 5]],
                       "tables": {"pets": {**PETS["pets"], "rows": [["Tom", 5, 1.0]]}}}]}


@pytest.fixture
def ask_sql(tmp_path):
    def ask(query, step=SQL_STEP, timeout=2):
        (tmp_path / "query.py").write_text(query)
        return judge.check_step(tmp_path / "query.py", step, step["tests"], timeout)
    return ask


def test_sql_answers_are_compared_by_row(ask_sql):
    assert ask_sql("SELECT name, age FROM pets")["passed"]
    assert ask_sql("-- a comment; with one\nselect name, age from pets;\n")["passed"]
    wrong = ask_sql("SELECT name, age + 1 FROM pets")["results"][0]
    assert wrong["status"] == "failed" and wrong["actual"]["rows"] == [["Rex", 4], ["Ivy", 4]]
    assert wrong["tables"][0]["columns"] == ["name", "age", "weight"] and wrong["tables"][0]["rows"][1] == ["Ivy", 3, None]
    assert "3 columns" in ask_sql("SELECT * FROM pets")["results"][0]["message"]
    twice = {**SQL_STEP, "tests": [{"name": "twice", "expected": [["Rex", 3], ["Rex", 3]]}]}
    assert not ask_sql("SELECT name, age FROM pets", twice)["passed"]


def test_sql_order_counts_only_when_asked(ask_sql):
    ordered = {**SQL_STEP, "tests": [{**SQL_STEP["tests"][0], "ordered": True}]}
    assert ask_sql("SELECT name, age FROM pets ORDER BY name", ordered)["passed"]
    assert "not in the order" in ask_sql("SELECT name, age FROM pets ORDER BY name DESC", ordered)["results"][0]["message"]


def test_sql_decimals_may_differ_slightly_but_whole_numbers_may_not(ask_sql):
    step = {**SQL_STEP, "returns": ["n"], "tests": [{"name": "n", "expected": [[0.3], [1000000000]]}]}
    assert ask_sql("SELECT 0.1 + 0.2 UNION ALL SELECT 1000000000", step)["passed"]
    assert not ask_sql("SELECT 0.3 UNION ALL SELECT 1000000001", step)["passed"]


@pytest.mark.parametrize("query, status, words", [
    ("-- Your query\n", "pending", "no query yet"),
    ("SELECT name\nFROM pats", "sql_error", "no such table: pats"),
    ("DELETE FROM pets", "sql_error", "can't change the tables"),
    ("SELECT 1; SELECT 2", "sql_error", "one query"),
    ("WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n) SELECT COUNT(*) FROM n", "timeout", "out of time"),
    ("WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n) SELECT x FROM n", "sql_error", "more than"),
])
def test_sql_mistakes_are_explained(ask_sql, query, status, words):
    result = ask_sql(query, timeout=0.3)
    assert result["status"] == status and words in result["message"] and not result["passed"]
    assert result["line"] == (2 if "pats" in query else None)


def test_sql_problems_are_checked_and_shown(journal, tmp_path):
    root = tmp_path / "content"
    shutil.copytree(FIXTURES, root)
    unit = json.loads((root / "units" / "first.json").read_text())
    unit["steps"].append(SQL_STEP)
    assert content.problems_in_unit(unit) == []
    (root / "units" / "first.json").write_text(json.dumps(unit))
    client = create_app(progress_path=tmp_path / "progress.json", journal=journal, content_root=root).test_client()
    shown = client.get("/api/unit/first").get_json()["steps"][-1]
    assert shown["sample"] == {"tables": [{"name": "pets", **PETS["pets"]}], "rows": [["Ivy", 3], ["Rex", 3]]}
    assert "tests" not in shown and "tables" not in shown
    reply = client.post("/api/code/first/pets/run", json={"code": "SELECT name, age FROM pets", "based_on": None}).get_json()
    assert reply["result"]["passed"]
    broken = {**SQL_STEP, "starter": "SELECT 1", "returns": ["name"], "speed": {}, "tables": {"pets; x": PETS["pets"]}}
    assert len(content.problems_in_sql(broken)) == 5


def test_async_answers_are_awaited(tmp_path):
    path = tmp_path / "answer.py"
    path.write_text("import asyncio\nasync def double(n):\n    await asyncio.sleep(0)\n    return n * 2\n")
    assert judge.check(path, "double", [{"args": [4], "expected": 8}])["passed"]
    path.write_text("import asyncio\nasync def double(n):\n    await asyncio.Event().wait()\n")
    assert judge.check(path, "double", [{"args": [4], "expected": 8}], timeout=0.3)["status"] == "timeout"


# ---------- app ----------

def test_launcher_can_recognise_the_game(client):
    hello = client.get("/api/hello").get_json()
    assert hello["app"] == "aegis-quant" and hello["window"] is False
    assert client.post("/api/quit", json={}).status_code == client.post("/api/show", json={}).status_code == 409


# ---------- solutions, and starting blank on a later day ----------

WRONG = "def double(n):\n    return 0\n"
APPROACH = {"title": "Fixture way", "intuition": "Fixture idea", "steps": ["Fixture step"], "code": RIGHT,
            "time": "`O(1)`", "space": "`O(1)`", "speed": None}


@pytest.fixture
def solved_root(tmp_path):
    root = tmp_path / "content"
    shutil.copytree(FIXTURES, root)
    (root / "solutions").mkdir()
    packed = content.pack({"unit": "first", "steps": {"double": [APPROACH, {**APPROACH, "title": "Other way"}]}})
    (root / "solutions" / "first.bin").write_bytes(packed)
    return root


@pytest.fixture
def player(tmp_path, journal, solved_root):
    return create_app(progress_path=tmp_path / "progress.json", journal=journal,
                      content_root=solved_root).test_client()


def look(client, what=""):
    return client.get(f"{DOUBLE}{what}").get_json()


def come_back(client, clock, day):
    """Open the problem on another day, the way the page does."""
    clock.day = date(2026, 12, day)
    return send(client, f"{DOUBLE}/blank") if look(client)["due"] else look(client)


def test_every_worked_solution_file_has_the_right_shape(solved_root):
    assert content.problems(solved_root) == []
    lines, wrong = solutions.check_unit("first", solved_root)
    assert wrong == [] and lines[0] == "double, approach 1: 2 of 2 tests"
    bad = content.pack({"unit": "first", "steps": {"nope": [], "double": [{**APPROACH, "speed": True}, {}]}})
    (solved_root / "solutions" / "first.bin").write_bytes(bad)
    assert len(content.problems(solved_root)) == 3


def test_a_wrong_solution_is_reported_without_printing_it(solved_root):
    packed = content.pack({"unit": "first", "steps": {"double": [{**APPROACH, "code": WRONG}]}})
    (solved_root / "solutions" / "first.bin").write_bytes(packed)
    lines, wrong = solutions.check_unit("first", solved_root)
    assert len(wrong) == 1 and "return" not in str(lines + wrong)


def test_packed_solutions_are_not_readable(solved_root):
    raw = (solved_root / "solutions" / "first.bin").read_bytes()
    assert b"Fixture" not in raw and b"def " not in raw


def test_solutions_stay_on_the_server_until_a_pass(player):
    send(player, f"{DOUBLE}/run", code=WRONG)
    send(player, f"{DOUBLE}/submit", code=WRONG)
    assert look(player, "/solutions") == {"open": False, "fresh": False, "cost": 5}
    assert player.post(f"{DOUBLE}/peek", json={}).status_code == 400
    assert "Fixture way" not in player.get("/api/unit/first").get_data(as_text=True)


def test_a_pass_opens_solutions_and_hints_for_free(player):
    send(player, f"{DOUBLE}/submit", code=RIGHT)
    xp = player.get("/api/game").get_json()["xp"]
    view = look(player, "/solutions")
    assert [item["title"] for item in view["approaches"]] == ["Fixture way", "Other way"]
    assert view["yours"] == {"version": 1, "code": RIGHT}
    assert len(look(player, "/hints")["given"]) == 2
    send(player, f"{DOUBLE}/submit", code=WRONG)      # a later mistake the same day changes nothing
    send(player, f"{DOUBLE}/blank")
    assert look(player, "/solutions")["yours"]["code"] == RIGHT
    assert player.get("/api/game").get_json()["xp"] == xp


def test_a_problem_solved_before_this_existed_is_open(player, journal):
    journal.save_draft("first/double", RIGHT, None)
    journal.keep_version("first/double", RIGHT)
    journal.change(lambda saved: saved["code"].update(
        {"first/double": {"submits": 3, "passed_at": "2026-12-28", "best_version": 1}}))
    assert look(player, "/solutions")["open"] and not look(player)["due"]


def test_a_missing_solution_file_is_not_an_error(client):
    send(client, f"{DOUBLE}/submit", code=RIGHT)
    assert look(client, "/solutions")["approaches"] == []


def test_a_later_day_starts_blank_and_keeps_everything_earned(player, clock, journal):
    send(player, f"{DOUBLE}/submit", code=RIGHT)
    before = player.get("/api/game").get_json()
    page = come_back(player, clock, 29)
    assert page["code"] == page["starter"] and page["fresh"] and not page["due"]
    assert look(player, "/solutions") == {"open": False, "fresh": True, "cost": 5}
    assert look(player, "/hints")["given"] == []
    assert "Secret" not in player.get("/api/unit/first").get_data(as_text=True)
    assert [entry["shut"] for entry in page["history"]] == [True] * len(page["history"])
    assert player.get(f"{DOUBLE}/version/1").status_code == 400
    after = player.get("/api/game").get_json()
    assert {name: after[name] for name in ("xp", "credits", "units")} == {name: before[name] for name in ("xp", "credits", "units")}
    assert journal.version_path("first/double", 1).read_text() == RIGHT
    assert journal.read()["code"]["first/double"]["best_version"] == 1


def test_unfinished_work_never_goes_blank(player, clock):
    send(player, f"{DOUBLE}/submit", code=WRONG)
    assert come_back(player, clock, 29)["code"] == WRONG          # not solved yet
    send(player, f"{DOUBLE}/submit", code=RIGHT)
    come_back(player, clock, 30)
    send(player, f"{DOUBLE}/run", code=WRONG)
    page = come_back(player, clock, 31)                           # a second try, half done
    assert page["code"] == WRONG and page["fresh"]
    assert [entry["shut"] for entry in page["history"]][-1] is False
    assert player.get(f"{DOUBLE}/version/{page['history'][-1]['version']}").status_code == 200


def test_passing_again_opens_everything_and_pays_once(player, clock):
    base = game.XP["warmup"]
    send(player, f"{DOUBLE}/submit", code=RIGHT)
    bonus = come_back(player, clock, 29)["bonus"]
    assert send(player, f"{DOUBLE}/submit", code=RIGHT)["gained"] == bonus == round(base * 1.5) - base
    assert look(player, "/solutions")["open"] and player.get(f"{DOUBLE}/version/1").status_code == 200
    page = come_back(player, clock, 30)
    assert page["fresh"] and page["bonus"] == 0
    assert send(player, f"{DOUBLE}/submit", code=RIGHT)["gained"] == 0


def test_peeking_costs_xp_once_and_gives_up_the_bonus_for_that_day(player, clock):
    send(player, f"{DOUBLE}/submit", code=RIGHT)
    xp = player.get("/api/game").get_json()["xp"]
    come_back(player, clock, 29)
    for _ in range(2):                                            # a double click
        view = send(player, f"{DOUBLE}/peek")
        assert view["open"] and view["yours"]["code"] == RIGHT and len(view["approaches"]) == 2
    state = player.get("/api/game").get_json()
    assert state["xp"] == xp - 5 and state["credits"] == xp
    assert len(look(player, "/hints")["given"]) == 2
    assert send(player, f"{DOUBLE}/submit", code=RIGHT)["gained"] == 0
    assert come_back(player, clock, 30)["fresh"]
    assert send(player, f"{DOUBLE}/submit", code=RIGHT)["gained"] > 0


def test_hints_are_charged_again_on_a_fresh_try(player, clock):
    send(player, f"{DOUBLE}/hints", number=1)
    send(player, f"{DOUBLE}/submit", code=RIGHT)
    come_back(player, clock, 29)
    view = look(player, "/hints")
    assert view["given"] == [] and view["cost"] == 5 and not view["waiting"]


def test_a_page_left_open_overnight_is_not_cut_off(player, clock):
    send(player, f"{DOUBLE}/submit", code=RIGHT)
    clock.day = date(2026, 12, 29)
    assert look(player, "/solutions")["open"]
    assert send(player, f"{DOUBLE}/submit", code=RIGHT)["gained"] == 0    # the old code, not a fresh try
    assert come_back(player, clock, 29)["fresh"]


def test_a_day_lasts_until_four_in_the_morning(monkeypatch):
    class Late(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 29, *cls.time)
    monkeypatch.setattr(journal_module, "datetime", Late)
    Late.time = (3, 59)
    assert journal_module.local_day() == date(2026, 12, 28)
    Late.time = (4, 0)
    assert journal_module.local_day() == date(2026, 12, 29)


# ---------- mastery and reviews ----------

def tries(*items, hour=10):
    """Shorthand for a problem's events: ("alone", 1) is a pass alone on day 1."""
    events = []
    for order, (what, day) in enumerate(items):
        when = (date(2026, 1, 1) + timedelta(days=day)).isoformat()
        kind = {"event": "peek"} if what == "peek" else {"event": "pass", "how": what}
        events.append({**kind, "day": when, "at": f"{when}T{hour}:00:{order:02}"})
    return events


def state_of(events, variations=()):
    state = mastery.replay(events, variations)
    due = state["due"] and (date.fromisoformat(state["due"]) - date(2026, 1, 1)).days
    return state["level"], state["reviews"], due


def test_reviews_come_after_1_3_7_14_and_30_days():
    days, events = [0, 1, 4, 11, 25, 55], []
    for number, day in enumerate(days):
        events = tries(*[("alone", item) for item in days[: number + 1]])
        following = days[number + 1] if number < 5 else None
        assert state_of(events) == ("solved" if number == 0 else "mastered", number, following)


def test_a_late_review_counts_from_the_day_it_was_done():
    assert state_of(tries(("alone", 0), ("alone", 9))) == ("mastered", 1, 12)


def test_an_early_replay_is_not_a_review():
    assert state_of(tries(("alone", 0), ("alone", 1), ("alone", 2))) == ("mastered", 1, 4)


def test_hints_keep_a_problem_unmastered_until_two_more_goes_alone():
    assert state_of(tries(("hints", 0))) == ("helped", 0, 1)
    assert state_of(tries(("hints", 0), ("alone", 1))) == ("solved", 1, 4)
    assert state_of(tries(("hints", 0), ("alone", 1), ("alone", 4))) == ("mastered", 2, 11)
    assert state_of(tries(("alone", 0), ("alone", 1), ("hints", 4))) == ("helped", 1, 7)


def test_a_peek_needs_a_variation_solved_alone_afterwards():
    peeked = tries(("alone", 0), ("alone", 1), ("peek", 4), ("alone", 5), ("alone", 8))
    assert state_of(peeked) == ("variation", 2, 15)
    assert state_of(peeked, tries(("alone", 2)))[0] == "variation"      # solved before the peek
    assert state_of(peeked, tries(("hints", 9)))[0] == "variation"
    assert state_of(peeked, tries(("alone", 9)))[0] == "mastered"
    assert state_of(tries(("alone", 0), ("peek", 1)), tries(("alone", 1), hour=11))[0] == "solved"


def test_a_variation_alone_counts_as_a_review():
    assert state_of(tries(("alone", 0)), tries(("alone", 1))) == ("mastered", 1, 4)
    assert state_of([], tries(("alone", 1))) == ("new", 0, None)


def extend(root, **fields):
    path = root / "units" / "first.json"
    unit = json.loads(path.read_text())
    unit.update(fields)
    path.write_text(json.dumps(unit))
    return unit


@pytest.fixture
def varied(player, solved_root):
    unit = json.loads((solved_root / "units" / "first.json").read_text())
    double = next(step for step in unit["steps"] if step["id"] == "double")
    extend(solved_root, variations=[{**double, "id": "double-again", "title": "Double again", "of": "double"}])
    return player


def double_state(client):
    unit = client.get("/api/unit/first").get_json()
    return next(step["state"]["mastery"] for step in unit["steps"] if step["id"] == "double")


def test_how_a_problem_was_solved_is_recorded(varied, clock, journal):
    assert double_state(varied)["level"] == "new"
    send(varied, f"{DOUBLE}/submit", code=WRONG)
    assert double_state(varied)["level"] == "trying"
    send(varied, f"{DOUBLE}/hints", number=1)
    send(varied, f"{DOUBLE}/submit", code=RIGHT)
    send(varied, f"{DOUBLE}/submit", code=RIGHT)                  # the same day is one try
    assert double_state(varied)["level"] == "helped" and len(journal.read()["code"]["first/double"]["events"]) == 1
    assert varied.get("/api/game").get_json()["reviews"]["next_day"] == "2026-12-29"
    come_back(varied, clock, 29)
    assert [item["step"] for item in varied.get("/api/game").get_json()["reviews"]["due"]] == ["double"]
    send(varied, f"{DOUBLE}/submit", code=RIGHT)
    assert (double_state(varied)["level"], double_state(varied)["due"]) == ("solved", "2027-01-01")
    assert varied.get("/api/game").get_json()["reviews"]["due"] == []


def test_a_peek_asks_for_a_variation(varied, clock):
    assert varied.get("/api/unit/first").get_json()["variations"] == []      # nothing to vary yet
    send(varied, f"{DOUBLE}/submit", code=RIGHT)
    look(varied, "/solutions")                                   # free, and never counts against anyone
    assert double_state(varied)["level"] == "solved"
    come_back(varied, clock, 29)
    send(varied, f"{DOUBLE}/peek")
    send(varied, f"{DOUBLE}/submit", code=RIGHT)
    assert double_state(varied)["level"] == "variation"
    before = varied.get("/api/unit/first").get_json()
    assert [item["id"] for item in before["variations"]] == ["double-again"]
    reply = send(varied, "/api/code/first/double-again/submit", code=RIGHT)
    assert reply["result"]["passed"] and reply["gained"] == game.XP["warmup"]
    after = varied.get("/api/unit/first").get_json()
    assert double_state(varied)["level"] == "solved" and after["needed"] == before["needed"]


def test_old_passes_count_once_and_only_as_far_as_the_records_go(player, journal):
    old = {"submits": 25, "passed_at": "2026-12-28", "again_at": "2026-12-28", "best_version": 1}
    journal.change(lambda saved: (saved["code"].update({"first/double": old}), saved["done"].update({"first/double": "2026-12-28"})))
    assert double_state(player)["level"] == "solved"
    journal.change(lambda saved: saved["hints"].update({"first/double": {"count": 1, "attempts": 0}}))
    assert double_state(player)["level"] == "helped"


def test_proving_a_topic_needs_every_listed_problem_alone(player, solved_root, clock):
    extend(solved_root, proof=["double", "level"])
    level = next(step for step in player.get("/api/unit/first").get_json()["steps"] if step["id"] == "level")
    assert level["state"]["blocked_by"] is None                  # open without the ones before it
    send(player, f"{DOUBLE}/hints", number=1)
    send(player, f"{DOUBLE}/submit", code=RIGHT)
    send(player, f"{LEVEL}/submit", code=LEVEL_CODE)
    assert not player.get("/api/unit/first").get_json()["proven"]
    come_back(player, clock, 29)
    send(player, f"{DOUBLE}/submit", code=RIGHT)
    topics = units(player)
    assert topics["first"]["proven"] and topics["first"]["status"] == "complete"
    assert topics["first"]["finished"] < topics["first"]["needed"] and topics["second"]["status"] == "open"


def test_stages_and_skill_trees_count_real_work(player):
    send(player, f"{DOUBLE}/submit", code=RIGHT)
    stages = {item["id"]: (item["done"], item["total"]) for item in units(player)["first"]["stages"]}
    assert stages == {"theory": (0, 3), "guided": (1, 1), "independent": (0, 1), "optimise": (0, 1), "production": (0, 1)}
    tree = player.get("/api/game").get_json()["tracks"][0]
    assert (tree["topics"], tree["written"], tree["done"]) == (2, 1, 0) and not tree["earned"]
    assert {"title": "Moving average", "got": False} in tree["adds"]


def test_stays_open_keeps_a_topic_open_before_its_prerequisites(journal):
    tree = {"units": [{"id": "early", "title": "Early", "track": "python", "start": "new"},
                      {"id": "late", "title": "Late", "track": "python", "requires": ["early"], "stays_open": True}]}
    lessons = {name: {"id": name, "steps": [{"id": "read", "type": "lesson", "title": "Read"}]} for name in ("early", "late")}
    assert game.map_state(tree, lessons, journal.read())[1]["status"] == "open"


def test_stays_open_does_not_skip_an_upgrade(journal):
    name = next(item["opens"] for item in game.UPGRADES if item["id"] == "brz")
    tree = {"units": [{"id": name, "title": "Gated", "track": "markets", "stays_open": True}]}
    lessons = {name: {"id": name, "steps": [{"id": "read", "type": "lesson", "title": "Read"}]}}
    assert game.map_state(tree, lessons, journal.read())[0]["status"] == "locked"
    journal.change(lambda saved: saved["owned"].update(brz={"at": "2026-12-28", "price": 100}))
    assert game.map_state(tree, lessons, journal.read())[0]["status"] == "open"


def test_mistakes_in_variations_and_proofs_are_reported(solved_root):
    unit = json.loads((solved_root / "units" / "first.json").read_text())
    double = next(step for step in unit["steps"] if step["id"] == "double")
    extend(solved_root, proof=["nope"], variations=[{**double, "of": "quiz", "stage": "later"}])
    text = " ".join(content.problems(solved_root))
    assert "no problem called nope" in text and "used twice" in text and "unknown stage" in text and "the problem it varies" in text


# ---------- tests that ask for an error, or for part of a stream ----------

def test_a_result_shows_functions_by_name_and_what_a_file_holds(tmp_path):
    path = tmp_path / "answer.py"
    path.write_text("def f(*inputs):\n    return 0\n")
    made = "(lambda f: (f.write_text('one\\ntwo\\n'), str(f))[1])(__import__('pathlib').Path(__import__('tempfile').gettempdir()) / 'aegis-test-1.txt')"
    missing = "__import__('tempfile').gettempdir() + '/aegis-test-none.txt'"
    named = "type('F', (), {'__call__': lambda self, n: n, '__repr__': lambda self: 'the same'})()"
    cases = [{"args_py": f"[{made}, 'one']", "expected": 1}, {"args_py": f"[{missing}]", "expected": 1},
             {"args_py": f"[[str.strip, int, {named}], max]", "expected": 1}]
    calls = [item["call"] for item in judge.check(path, "f", cases)["results"]]
    assert calls == ["f('.../aegis-test-1.txt', 'one')\n\naegis-test-1.txt holds:\none\ntwo",
                     "f('.../aegis-test-none.txt')\n\naegis-test-none.txt doesn't exist yet",
                     "f([str.strip, int, <the same>], max)"]


def test_a_scripted_model_replies_in_order_and_the_result_lists_its_replies(tmp_path):
    path = tmp_path / "answer.py"
    path.write_text("def ask(model, messages, times):\n    out = []\n    for _ in range(times):\n        try:\n"
                    "            out.append(model(messages))\n        except TimeoutError:\n            out.append('late')\n    return out\n")
    model = "scripted('hold', TimeoutError('slow'), lambda sent: len(sent), {'tool': 'price'})"
    cases = [{"args_py": f"[{model}, ['a', 'b'], 4]", "expected": ["hold", "late", 2, {"tool": "price"}]},
             {"args_py": "[scripted('hold'), [], 2]", "expected": []}]
    good, over = judge.check(path, "ask", cases, inputs_unchanged=True)["results"]
    assert good["status"] == "passed", good
    assert good["call"] == ("ask(model, ['a', 'b'], 4)\n\nmodel replies:\n1. 'hold'\n2. raises TimeoutError('slow')\n"
                            "3. depends on what it's sent\n4. {'tool': 'price'}")
    assert over["status"] == "error" and "The model was called 2 times, but this test only has 1 reply." in over["message"]


def test_a_test_can_ask_for_an_error(tmp_path):
    path = tmp_path / "answer.py"
    path.write_text("class Bad(ValueError):\n    pass\ndef f(n):\n    if n < 0:\n        raise Bad('no')\n    return n\n")
    cases = [{"args": [-1], "raises": "ValueError"}, {"args": [1], "raises": "ValueError"}, {"args": [-1], "raises": "KeyError"}]
    results = judge.check(path, "f", cases)["results"]
    assert [item["status"] for item in results] == ["passed", "failed", "error"]
    assert (results[1]["expected"], results[1]["actual"]) == ("raises ValueError", "1")


def test_a_class_test_can_ask_for_an_error_part_way(tmp_path):
    path = tmp_path / "answer.py"
    path.write_text("class A:\n    def __init__(self, n):\n        if n < 0:\n            raise ValueError\n        self.n = n\n"
                    "    def take(self, k):\n        if k > self.n:\n            raise ValueError\n        self.n -= k\n        return self.n\n")
    cases = [{"init": [5], "calls": [["take", [2], 3], ["take", [9], None, "ValueError"], ["take", [1], 2]]},
             {"init": [-1], "calls": [], "raises": "ValueError"},
             {"init": [5], "calls": [["take", [1], None, "ValueError"]]}]
    assert [item["status"] for item in judge.check(path, "A", cases)["results"]] == ["passed", "passed", "failed"]


def test_a_test_can_take_the_first_items_of_a_stream(tmp_path):
    path = tmp_path / "answer.py"
    path.write_text("def f(n):\n    while True:\n        yield n\n        n += 1\ndef g(n):\n    return None\n")
    assert judge.check(path, "f", [{"args": [3], "collect": 4, "expected": [3, 4, 5, 6]}])["passed"]
    assert judge.check(path, "g", [{"args": [3], "collect": 4, "expected": [3]}])["results"][0]["actual"] == "None"


def test_two_orders_worked_by_hand():
    calm, gap = (100, 102, 100, 102), (100, 102, 108, 110)
    gaps = crosses.gaps_in([(1, "AB", 4), (2, "AB", 4), (4, "AB", 4)])
    assert [(gap["at"], len(gap["edges"])) for gap in gaps] == [(1, 2), (4, 1)]
    market = {"quotes": [calm, gap, gap, calm, gap]}
    at_once = crosses.choose(gaps, lambda tick, gap, age: True)
    assert at_once == [(0, 1), (1, 4)]
    first, second = crosses.run(market, gaps, at_once, delay=1)["goes"]
    assert (first["got"], first["buy"], first["sell"], first["profit"]) == ("both", 102, 108, crosses.SHARES * 4)
    assert second["got"] == "late" and second["profit"] == 0                     # the market closed first
    # Two ms later B pays 100 again. The desk has bought on A for 102 and has to sell for 100.
    slow = crosses.run(market, gaps, at_once, delay=2)
    assert (slow["goes"][0]["got"], slow["goes"][0]["closed"], slow["profit"]) == ("one", 100, crosses.SHARES * -4)
    assert slow["split"] == {"both": 0, "one": slow["profit"]} and slow["equity"][-1] == slow["profit"]
    waited = crosses.choose(gaps, lambda tick, gap, age: age == 1)
    assert waited == [(0, 2)] and crosses.run(market, gaps, waited, delay=0)["count"] == {"both": 1, "one": 0, "none": 0, "late": 0, "beaten": 0, "left": 1}


def test_both_exchanges_are_repeatable_and_never_crossed_with_themselves():
    for stock in crosses.STOCKS:
        for name in desk.DAYS:
            day = crosses.make_market(5, stock, name)
            assert day == crosses.make_market(5, stock, name) and len(day["quotes"]) == len(day["mids"]) == crosses.TICKS
            assert all(a_bid < a_ask and b_bid < b_ask for a_bid, a_ask, b_bid, b_ask in day["quotes"])
            assert bool(day["news"]) == (name == "news")


CROSSES = {"job": "crosses", "product": "AXQ", "size": 20, "tool": None, "seed": 5}


def chasing(body, extra=""):
    return f"def chase(quote, direction, edge, age{extra}):\n    {body}\n"


def test_two_exchanges_need_the_players_scanner(builder, journal):
    assert builder.get("/api/desk/job/crosses").status_code == 400
    assert builder.post("/api/desk/run", json={**CROSSES, "strategy": "house"}).status_code == 400
    install(builder, "scanner")
    assert builder.get("/api/desk/job/crosses").get_json()["uses"][0]["installed"] is True
    reply = send(builder, "/api/desk/run", **CROSSES, strategy="house")
    assert reply["delay"] == 3 and [setup["delay"] for setup in reply["setups"]] == [3, 2]
    assert reply["gaps"] == [{"at": 2, "direction": "AB", "edge": 3, "lasted": 2}, {"at": 4, "direction": "BA", "edge": 9, "lasted": 1},
                             {"at": 6, "direction": "AB", "edge": 2, "lasted": 1}]
    assert [go["tick"] for go in reply["results"]["3"]["house"]["goes"]] == [2, 4, 6]
    own(journal, "rack", "link")
    assert send(builder, "/api/desk/run", **CROSSES, strategy="house")["delay"] == 1
    install(builder, "scanner", PARTS["scanner"][2].replace("return", "if quotes:\n        return [(999, 'AB', 1)]\n    return"))
    problem = send(builder, "/api/desk/run", **CROSSES, strategy="house")["problem"]
    assert (problem["status"], problem["part"]) == ("invalid_output", "scanner")


def test_the_players_code_is_asked_about_a_gap_until_it_says_yes(builder, journal):
    install(builder, "scanner")
    code = chasing("print(time, direction, edge, age, len(history), history[-1] == quote)\n    return age == 1 or direction == 'BA'", ", history, time")
    reply = send(builder, "/api/desk/run", **CROSSES, strategy="mine", code=code)
    assert reply["problem"] is None, reply
    assert [line.split() for line in reply["printed"].splitlines()] == [
        ["2", "AB", "3", "0", "3", "True"], ["3", "AB", "1", "1", "4", "True"], ["4", "BA", "9", "0", "5", "True"], ["6", "AB", "2", "0", "7", "True"]]
    assert [go["tick"] for go in reply["results"]["3"]["mine"]["goes"]] == [3, 4]
    problem = send(builder, "/api/desk/run", **CROSSES, strategy="mine", code=chasing("return edge"))["problem"]
    assert (problem["status"], problem["part"]) == ("invalid_output", "chase") and "at 2 ms" in problem["where"]
    send(builder, "/api/desk/day", **CROSSES, strategy="mine", code=code, count=1)
    assert [(day["job"], day["delay"]) for day in journal.desk_days()] == [("crosses", 3)]


def test_the_ticket_asks_the_same_as_the_first_challenge():
    """Every case of tests/test_mission_01.py is in the lesson file, and nothing gives an answer away."""
    unit = content.load_unit("crossed-markets")
    [step] = content.code_steps(unit)
    assert step["desk"] == "scanner" and "hints" not in step and content.load_solutions("crossed-markets") == {}
    cases = {repr(eval(test["args_py"])): eval(test["expected_py"]) for test in step["tests"]}      # our own files
    source = (content.CONTENT.parent / "tests" / "test_mission_01.py").read_text()
    for quotes, fee, expected in (([(1000, 1003, 1010, 1012)], 2, [(0, "AB", 3)]), ([(300, 301, 308, 309)], 3, [(0, "AB", 1)])):
        assert repr(quotes) in source and cases[repr([quotes, fee])] == expected


def test_the_first_to_arrive_gets_the_shares():
    def go(arrives, got="both"):
        return {"gap": 0, "arrives": arrives, "got": got, "buy": 1, "sell": 2, "profit": 5}
    everyone = {"you": [go(4)], "ferry": [go(3)], "clock": [go(2, "one")]}
    crosses.first_come(everyone)
    assert [everyone[name][0]["got"] for name in ("you", "ferry", "clock")] == ["beaten", "both", "one"]
    assert everyone["you"][0]["profit"] == 0 and everyone["ferry"][0]["profit"] == 5
    tie = {"you": [go(3)], "ferry": [go(3)]}
    crosses.first_come(tie)
    assert tie["you"][0]["got"] == "both" and tie["ferry"][0]["got"] == "beaten"


def test_firms_race_the_player_only_once_their_round_is_open(builder, journal):
    install(builder, "scanner")
    code = chasing("return True")
    race = {**CROSSES, "strategy": "mine", "code": code, "street": "first-across"}
    assert builder.post("/api/desk/run", json=race).status_code == 400
    journal.change(lambda saved: saved["desk"].update(rounds={"first-week": {"tries": 1, "best": 1, "won_at": "2026-12-28", "last": {"days": []}}}))
    reply = send(builder, "/api/desk/run", **race)
    assert set(reply["results"]["3"]["mine"]["rivals"]) == {"plane", "teacup", "lantern"} <= set(crosses.RIVALS)
    assert "rivals" not in send(builder, "/api/desk/run", **{**race, "street": None})["results"]["3"]["mine"]
    assert builder.post("/api/desk/day", json={**race, "count": 1}).status_code == 400          # real days are for the desk alone
    result = send(builder, "/api/desk/round", round="first-across", job="crosses", strategy="mine", tool=None, size=20, code=code)
    assert result["problem"] is None and len(result["table"]) == 4 and len(result["days"]) == 4
    assert builder.post("/api/desk/round", json={**MINE, "round": "first-across", "code": SHORT_LIVED}).status_code == 400
