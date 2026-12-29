"""What the editor suggests after a dot and inside a call's brackets."""

import pytest

from aegis import suggest
from aegis.calls import CALLS
from aegis.web import create_app

pytest.importorskip("jedi")


def place(code):
    """The code, line and column at the | in it."""
    before = code[:code.index("|")]
    return code.replace("|", "", 1), before.count("\n") + 1, len(before) - (before.rfind("\n") + 1)


def names(code):
    return [item["name"] for item in suggest.names(*place(code))["items"]]


def call(code):
    return suggest.call(*place(code))["call"]


QUEUE = "from collections import deque\nqueue = deque()\n"


def test_a_deque_offers_its_own_calls_in_plain_words():
    found = {item["name"]: item for item in suggest.names(*place(QUEUE + "queue.|\n"))["items"]}
    assert found["appendleft"]["call"] == "appendleft(x)" and found["appendleft"]["about"] == "Add x at the left end."
    assert found["append"]["takes"] and found["popleft"]["runs"] and not found["popleft"]["takes"]
    assert not found["maxlen"]["runs"]
    assert not any(name.startswith("_") for name in found)


@pytest.mark.parametrize("code, expected", [
    ("def f(prices: list[int]):\n    prices.|\n    return 1\n", "append"),
    ("def f(orders: list[list[str]]):\n    for order in orders:\n        order.|\n", "sort"),
    ("def f(books: dict[str, list[int]]):\n    for name, sizes in books.items():\n        name.|\n", "upper"),
    ("class Desk:\n    def __init__(self):\n        self.seen = set()\n    def add(self, x):\n        self.seen.|\n", "discard"),
    ("from collections import defaultdict\ngroups = defaultdict(list)\ngroups['a'].|\n", "append"),
    ("import numpy as np\nprices = np.array([1, 2])\nprices.|\n", "cumsum"),
    ("def decide(bid, ask, memory):\n    memory.|\n", "setdefault"),
    ("'a b'.|", "split"),
    ("from collections import |", "deque"),
    ("import heapq\nheapq.|", "heappush"),
    ("def f(prices):\n    total = 0\n    |\n    return total\n", "total"),
])
def test_what_a_name_is_comes_from_the_code_around_it(code, expected):
    assert expected in names(code)


def test_the_players_own_calls_show_their_own_words():
    code = "class Desk:\n    def __init__(self):\n        self._orders = []\n    def add(self, name, size=1):\n        '''Keep an order. More.'''\n        self.|\n"
    found = {item["name"]: item for item in suggest.names(*place(code))["items"]}
    assert (found["add"]["call"], found["add"]["about"]) == ("add(name, size=1)", "Keep an order.")
    assert "_orders" in found and "__init__" not in found


def test_a_forgotten_import_is_pointed_out():
    answer = suggest.names(*place("def f(prices):\n    queue = deque()\n    queue.|\n"))
    assert "popleft" in [item["name"] for item in answer["items"]]
    assert answer["needs"] == ["from collections import deque"]
    assert suggest.names(*place(QUEUE + "queue.|"))["needs"] == []
    assert names("def f(heapq):\n    heapq.|") == []       # their own name, not the module


@pytest.mark.parametrize("code, expected", [
    (QUEUE + "queue.append(|)\n", "append(x)"), ("sorted([3, 1], |)", "sorted(items, key=None, reverse=False)"),
    ("def cost(shares, price=100):\n    pass\ncost(|)", "cost(shares, price=100)"),
    ("import numpy as np\nnp.sqrt(|)", "sqrt(x)"), ("def f(|):\n    pass", None), ("(|)", None), ("unknown.thing(|)", None),
])
def test_the_call_around_the_cursor(code, expected):
    assert call(code) == expected


def test_reading_code_never_runs_it(tmp_path):
    mark = tmp_path / "ran"
    code = f"from collections import deque\nopen({str(mark)!r}, 'w').write('x')\nqueue = deque()\nqueue.|\n"
    assert "append" in names(code)
    assert not mark.exists()


def test_the_games_own_files_are_not_offered():
    assert names("import aegis\naegis.|") == [] and names("from aegis import |") == []


def test_plain_words_match_what_python_has():
    import bisect, collections, heapq, math, random      # noqa: E401
    real = {"list": list, "deque": collections.deque, "dict": dict, "Counter": collections.Counter, "set": set, "tuple": tuple,
            "str": str, "heapq": heapq, "bisect": bisect, "math": math, "random": random, "builtins": __builtins__, "collections": collections}
    for kind, thing in real.items():
        have = set(thing) if isinstance(thing, dict) else set(dir(thing))
        assert set(CALLS[kind]) <= have, kind
        assert all(text.split("(")[0] == name and len(about) < 100 for name, (text, about) in CALLS[kind].items()), kind


def test_the_page_can_ask(tmp_path, monkeypatch):
    client = create_app(progress_path=tmp_path / "progress.json").test_client()
    code, line, column = place(QUEUE + "queue.|\n")
    ask = lambda **body: client.post("/api/suggest", json=body)
    assert "append" in [item["name"] for item in ask(want="names", code=code, line=line, column=column).get_json()["items"]]
    assert ask(want="names", code=code, line=99, column=0).get_json() == {"items": []}
    assert ask(want="names", code=code, line="1", column=0).status_code == 400
    # An update may not have installed Jedi yet. The editor still has to work.
    monkeypatch.setattr(suggest, "_jedi", lambda: (_ for _ in ()).throw(ImportError("jedi")))
    assert ask(want="names", code=code, line=line, column=column).get_json() == {"items": []}
    assert ask(want="call", code=code, line=line, column=column).get_json() == {"call": None}
