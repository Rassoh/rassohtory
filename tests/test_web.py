"""Checks for the terminal's web server.

Player-code problems come from small broken files in a temporary folder, never
from player/. The scripted orders used here are the brief's two public ones.
"""

import json

import pytest

from aegis.web import create_app


@pytest.fixture
def player_file(tmp_path):
    return tmp_path / "mission_01.py"


@pytest.fixture
def client(tmp_path, player_file):
    app = create_app(progress_path=tmp_path / "progress.json", player_file=player_file)
    return app.test_client()


def run(client, mode="demo", scenario="tutorial", **extra):
    return client.post("/api/run", json={"mode": mode, "scenario": scenario, **extra})


def test_page_opens_without_running_player_code(client, player_file):
    player_file.write_text("raise SystemExit('must not run')")
    page = client.get("/arbitrage")
    assert page.status_code == 200
    assert b"AEGIS QUANT" in page.data


def test_page_uses_only_local_files(client):
    assert b"https://" not in client.get("/arbitrage").data


def test_demo_earns_four_cents_at_zero_delay_and_nothing_at_one(client):
    runs = run(client).get_json()["runs"]
    assert runs["0"]["summary"]["net_pnl"] == 4
    assert runs["0"]["summary"]["filled"] == 2
    assert runs["1"]["summary"]["net_pnl"] == 0
    assert runs["1"]["summary"]["cancelled"] == 2


def test_demo_records_no_score_or_completion(client):
    saved = run(client).get_json()["progress"]
    assert saved["best_scores"] == {}
    assert saved["completed"] is False


def test_session_demo_shows_prices_without_orders(client):
    data = run(client, scenario="session").get_json()
    assert len(data["quotes"]) >= 300
    assert data["runs"]["0"]["orders"] == []
    assert data["runs"]["0"]["summary"]["fill_rate"] is None


def test_same_seed_gives_the_same_tape(client):
    first = run(client, scenario="session", seed=7).get_json()["quotes"]
    assert run(client, scenario="session", seed=7).get_json()["quotes"] == first
    assert run(client, scenario="session", seed=8).get_json()["quotes"] != first


@pytest.mark.parametrize("source, status", [
    (None, "missing_file"),
    ("def scan_crosses(quotes, fee)\n    pass\n", "syntax_error"),
    ("def scan_crosses(quotes, fee):\n    raise NotImplementedError\n", "pending"),
    ("def scan_crosses(quotes, fee):\n    return 'nonsense'\n", "invalid_output"),
    ("def scan_crosses(quotes, fee):\n    return 1 / 0\n", "runtime_error"),
])
def test_player_problem_is_reported_and_the_demo_still_works(client, player_file, source, status):
    if source is not None:
        player_file.write_text(source)
    data = run(client, mode="bot").get_json()
    assert data["ok"] is False
    assert data["error"]["status"] == status
    assert "runs" not in data   # demo results never stand in for the player's
    assert run(client).get_json()["ok"] is True
    if source is not None:
        assert player_file.read_text() == source


def test_saved_edits_apply_without_a_restart(client, player_file):
    player_file.write_text("def scan_crosses(quotes, fee):\n    raise NotImplementedError\n")
    assert run(client, mode="bot").get_json()["ok"] is False
    player_file.write_text("def scan_crosses(quotes, fee):\n    return []\n")
    data = run(client, mode="bot").get_json()
    assert data["ok"] is True
    assert data["mode"] == "bot"


@pytest.mark.parametrize("body", [
    {}, {"mode": "demo"}, {"mode": "other", "scenario": "tutorial"},
    {"mode": "demo", "scenario": "../secret"},
    {"mode": "demo", "scenario": "session", "seed": "42"},
    {"mode": "demo", "scenario": "session", "seed": -1},
    {"mode": "demo", "scenario": "session", "seed": True},
    [],
])
def test_bad_run_requests_are_refused(client, body):
    assert client.post("/api/run", json=body).status_code == 400


def test_delay_is_saved_and_checked(client):
    assert client.post("/api/delay", json={"delay": 5}).get_json()["last_delay"] == 5
    assert client.get("/api/progress").get_json()["last_delay"] == 5
    for bad in (3, -1, "1", True, None):
        assert client.post("/api/delay", json={"delay": bad}).status_code == 400


def test_other_sites_cannot_trigger_a_run(client):
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 403
    form = client.post("/api/run", data=json.dumps({"mode": "demo"}), content_type="text/plain")
    assert form.status_code == 415
