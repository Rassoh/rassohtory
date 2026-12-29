"""Runs saved answers in a fresh local process and reports what happened.

    check(path, entry, cases)      results for each test case
    run_desk(markets, ...)         what the player's code does on the trading desk

A mistake in the player's code never raises here: look at `status`.
"""

import json
import subprocess
import sys
from pathlib import Path

from aegis.clock import KILLED
from aegis.runner import ROOT, _stop

TIMEOUT_SECONDS = 5.0
GRACE_SECONDS = 10.0   # start-up and building big inputs, which the player isn't timed on

MESSAGES = {
    "pending": "This still raises NotImplementedError. Replace that line with your own code.",
    "timeout": "Your code was stopped because it ran out of time.",
    "crashed": "The Python process ended before returning a result.",
}


def _run(request: dict, timeout: float, worker: str = "_judge_worker") -> dict:
    process = subprocess.Popen(
        [sys.executable, "-X", "utf8", "-m", f"aegis.{worker}"],
        cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace", start_new_session=True,
    )
    try:
        output, errors = process.communicate(
            json.dumps({**request, "timeout": timeout}), timeout=timeout + GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        _stop(process)
        reply = {"status": "timeout"}
    else:
        try:
            reply = json.loads(output)
        except ValueError:
            if process.returncode == KILLED:
                reply = {"status": "timeout"}
            else:
                reply = {"status": "crashed", "message": errors.strip()[-500:]}
    reply.setdefault("results", [])
    reply.setdefault("printed", "")
    reply.setdefault("line", None)
    if not reply.get("message"):
        reply["message"] = MESSAGES.get(reply["status"], "")
    return reply


def check(path: Path, entry: str, cases: list[dict], *, tolerance=1e-6,
          inputs_unchanged=False, timeout=TIMEOUT_SECONDS) -> dict:
    return _count(_run({"path": str(Path(path).resolve()), "entry": entry, "cases": cases,
                        "tolerance": tolerance,
                        "inputs_unchanged": inputs_unchanged}, timeout), cases)


def _count(reply: dict, cases: list[dict]) -> dict:
    passed = sum(1 for result in reply["results"] if result["status"] == "passed")
    return {**reply, "passing": passed, "total": len(cases),
            "passed": reply["status"] == "ok" and passed == len(cases) > 0}


def check_step(path: Path, step: dict, tests: list[dict], timeout=TIMEOUT_SECONDS) -> dict:
    """check(), with the rules a problem's lesson file sets."""
    if step.get("language") == "sql":
        return _count(_run({"path": str(Path(path).resolve()), "cases": tests, "tables": step.get("tables", {}),
                            "returns": step["returns"]}, timeout, "_sql_worker"), tests)
    return check(path, step["entry"]["name"], tests,
                 tolerance=1e-6 if step.get("compare") == "close" else None,
                 inputs_unchanged=bool(step.get("check_inputs_unchanged")), timeout=timeout)


def ask(code: dict, asks: list[list], timeout=TIMEOUT_SECONDS) -> dict:
    """Call one of the player's functions, {"path", "entry"}, once per list of arguments."""
    return _run({"path": code["path"], "entry": code["entry"], "asks": asks}, timeout)


def answer_deal(code: dict, deal: str, versions: int, timeout=TIMEOUT_SECONDS) -> dict:
    """Let one of the player's functions answer that many versions of a side deal."""
    return _run({"path": code["path"], "entry": code["entry"], "deal": deal, "versions": versions}, timeout)


def run_desk(markets: list[dict], parts: dict[str, dict], *, delay: int, delays: list[int], limit: int,
             size: int = 20, deep=False, inputs: dict | None = None, most_loss: int = 0, asks_up_to: int = 0, firms: list[str] = (),
             job: str = "trade", timeout=2 * TIMEOUT_SECONDS) -> dict:
    """Trade each market with the player's parts.

    `parts` can hold "filter", "line", "strategy", "risk", "limiter", "fees", "pulled" and
    "stretch". Each is {"path", "entry"}, and the line also has "init". `size` is how many
    prices anything that looks back should use. `inputs` says which extra
    inputs the strategy may ask for: None if ready, or what is needed first. `firms`
    trade the same markets, see league.py. The desk's other jobs have markets of their
    own, from maker.py, clients.py and options.py. See trade_markets in the worker.
    """
    names = ("bids", "asks", "mids", "arrivals", "book", "news", "legs", "tape") + (("values", "usual", "seed") if firms else ())
    prices = [{name: market[name] for name in names if name in market} for market in markets] if job == "trade" else markets
    return _run({"markets": prices, "parts": parts, "delay": delay, "delays": sorted({delay, *delays}), "limit": limit,
                 "size": size, "deep": deep, "inputs": inputs or {}, "most_loss": most_loss,
                 "asks_up_to": asks_up_to, "firms": list(firms), "job": job}, timeout)
