"""Flask entry point: the learning game, plus the Crossed wires terminal.

Every trade result comes from aegis.engine. The browser only replays it.
"""

import os
import subprocess
import sys
import threading
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from . import content, engine, progress, runner, scenarios
from .game_web import create_blueprint
from .journal import Journal

ROOT = Path(__file__).resolve().parent.parent
MISSION = "mission_01"
CHECK_FILE = "tests/test_mission_01.py"
CHECK_TIMEOUT_SECONDS = 120
SCENARIOS = ("tutorial", "session")
MAX_SEED = 2**31 - 1
DEFAULT_DELAY = 1


def is_whole_number(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def run_checks(timeout: float = CHECK_TIMEOUT_SECONDS) -> str:
    """Run the fixed mission checks in a fresh Python process.

    The checks record their own result in progress.json, so running them here
    and running them in a VS Code terminal do the same thing.
    """
    command = [sys.executable, "-m", "pytest", "-q", "--color=no", CHECK_FILE]
    try:
        finished = subprocess.run(
            command, cwd=ROOT, capture_output=True, timeout=timeout,
            encoding="utf-8", errors="replace",
            env={**os.environ, "PYTHONUTF8": "1"},
        )
    except subprocess.TimeoutExpired:
        return (f"The checks were stopped after {timeout:g} seconds. "
                "Look for a loop that never ends.")
    return (finished.stdout + finished.stderr).strip()


def create_app(progress_path: Path | None = None,
               player_file: Path = runner.PLAYER_FILE,
               journal: Journal | None = None, content_root: Path = content.CONTENT,
               on_ping=lambda: None, on_quit=None, on_show=None) -> Flask:
    app = Flask(__name__, root_path=str(ROOT))
    app.register_blueprint(create_blueprint(journal or Journal(), content_root, on_ping))
    lock = threading.Lock()  # two requests must not save progress at once

    def progress_view() -> dict:
        saved = progress.load(progress_path)
        mission = saved["missions"].get(MISSION, {})
        status = mission.get("status")
        delay = saved["last_delay"]
        return {
            "completed": bool(mission.get("completed")),
            "status": status,
            "passed": mission.get("passed", 0),
            "total": mission.get("total", 0),
            "changed_since_pass": status == "passed"
                and mission.get("passed_hash") != progress.file_hash(player_file),
            "last_delay": delay if delay in engine.ALLOWED_DELAYS else DEFAULT_DELAY,
            "best_scores": saved["best_scores"],
            "file_exists": player_file.exists(),
        }

    def json_body() -> dict:
        body = request.get_json(silent=True)
        return body if isinstance(body, dict) else {}

    @app.before_request
    def local_requests_only():
        # Other web pages must not be able to trigger runs on this machine.
        if request.host.rsplit(":", 1)[0] not in ("127.0.0.1", "localhost"):
            return jsonify(error="This server only answers to 127.0.0.1."), 403
        if request.method == "POST" and not request.is_json:
            return jsonify(error="Send JSON."), 415

    @app.after_request
    def always_fresh(response):
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/arbitrage")
    def arbitrage():
        return render_template("arbitrage.html")

    @app.get("/api/hello")
    def hello():
        """Lets the launcher recognise a running copy of this same game."""
        return jsonify(app="aegis-quant", root=str(ROOT), window=on_show is not None)

    @app.post("/api/show")
    def show_window():
        if on_show is None:
            return jsonify(error="This copy runs in a browser."), 409
        on_show()
        return jsonify(ok=True)

    @app.post("/api/quit")
    def quit_app():
        if on_quit is None:
            return jsonify(error="This copy stops with its window or its Terminal."), 409
        on_quit()
        return jsonify(ok=True)

    @app.get("/api/progress")
    def get_progress():
        return jsonify(progress_view())

    @app.post("/api/delay")
    def set_delay():
        delay = json_body().get("delay")
        if not is_whole_number(delay) or delay not in engine.ALLOWED_DELAYS:
            return jsonify(error=f"Delay must be one of {engine.ALLOWED_DELAYS}."), 400
        with lock:
            progress.save_settings(delay=delay, path=progress_path)
        return jsonify(progress_view())

    @app.post("/api/run")
    def run():
        body = json_body()
        mode = body.get("mode")
        name = body.get("scenario")
        seed = body.get("seed", 42)
        if mode not in ("demo", "bot"):
            return jsonify(error="Mode must be demo or bot."), 400
        if name not in SCENARIOS:
            return jsonify(error=f"Scenario must be one of {SCENARIOS}."), 400
        if not is_whole_number(seed) or not 0 <= seed <= MAX_SEED:
            return jsonify(error=f"Seed must be a whole number from 0 to {MAX_SEED}."), 400

        scenario = scenarios.get_scenario(name, seed=seed)
        if mode == "bot":
            result = runner.run_live(scenario.quotes, scenario.fee, path=player_file)
            if not result.ok:
                # Report the problem. Never fall back to the scripted orders.
                return jsonify(ok=False, error=result.to_dict())
            signals = result.signals
        else:
            # The script only knows the four tutorial rows.
            signals = scenarios.DEMO_SIGNALS if name == "tutorial" else []

        # One set of signals, one tape, every delay. This keeps comparisons fair.
        runs = {
            delay: engine.simulate(scenario.quotes, signals, delay=delay, fee=scenario.fee)
            for delay in engine.ALLOWED_DELAYS
        }
        with lock:
            if mode == "bot":
                for delay, outcome in runs.items():
                    key = f"{name}, seed {seed}" if name == "session" else name
                    progress.record_score(
                        f"{key}, {delay} ms", outcome["summary"]["net_pnl"], path=progress_path)
            if name == "session":
                progress.save_settings(seed=seed, path=progress_path)
        return jsonify(
            ok=True, mode=mode, scenario=name, seed=seed, fee=scenario.fee,
            quotes=scenario.quotes,
            runs={str(delay): outcome for delay, outcome in runs.items()},
            progress=progress_view(),
        )

    @app.post("/api/check")
    def check():
        output = run_checks()
        return jsonify(output=output, progress=progress_view())

    return app
