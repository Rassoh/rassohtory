"""Runs the player's saved code in a fresh local process.

    run_live(tape, fee)      one call per snapshot, for the playable session
    run_batch(quotes, fee)   one call with the whole list, for exercise tests

Each call starts a new Python process, so saved edits always apply. Neither
function raises for a mistake in the player's code: check `result.ok`.

This protects the game from accidents such as endless loops. It is not a
security sandbox, and it only ever runs the fixed file below.
"""

import json
import os
import signal
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from aegis.clock import KILLED, WINDOWS

ROOT = Path(__file__).resolve().parent.parent
PLAYER_FILE = ROOT / "player" / "mission_01.py"
FUNCTION = "scan_crosses"
TIMEOUT_SECONDS = 5.0
GRACE_SECONDS = 5.0  # extra time for the process to start and report back

TITLES = {
    "ok": "Your code ran",
    "pending": "Mission pending",
    "syntax_error": "Python could not read your file",
    "missing_file": "Your mission file is missing",
    "missing_function": "Your function is missing",
    "runtime_error": "Your code raised an error",
    "invalid_output": "Your function returned something unexpected",
    "timeout": "Your code ran out of time",
    "crashed": "Your code stopped without an answer",
}


@dataclass
class RunResult:
    status: str
    message: str = ""
    file: str | None = None
    line: int | None = None
    snapshot: int | None = None  # where a live run stopped, if it did
    # Live: (time, direction, reported_edge). Batch: exactly what was returned.
    signals: list[tuple[int, str, int]] = field(default_factory=list)
    input_changed: bool = False
    printed: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "ok"

    @property
    def title(self) -> str:
        return TITLES[self.status]

    def to_dict(self) -> dict:
        return {**asdict(self), "ok": self.ok, "title": self.title}

    def describe(self) -> str:
        """Everything the player needs to know, as plain text."""
        where = self.file or ""
        if where and self.line:
            where += f", line {self.line}"
        return "\n".join(part for part in (self.title, where, self.message) if part)


def run_live(tape, fee, *, path=PLAYER_FILE, timeout=TIMEOUT_SECONDS) -> RunResult:
    return _run("live", tape, fee, path, timeout)


def run_batch(quotes, fee, *, path=PLAYER_FILE, timeout=TIMEOUT_SECONDS) -> RunResult:
    return _run("batch", quotes, fee, path, timeout)


def _run(mode, quotes, fee, path, timeout) -> RunResult:
    path = Path(path).resolve()
    shown = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
    request = json.dumps({
        "mode": mode,
        "path": str(path),
        "function": FUNCTION,
        "quotes": quotes,
        "fee": fee,
        "timeout": timeout,
    })
    process = subprocess.Popen(
        [sys.executable, "-X", "utf8", "-m", "aegis._player_worker"],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        start_new_session=True,  # lets us stop anything the player's code starts
    )
    try:
        output, errors = process.communicate(request, timeout=timeout + GRACE_SECONDS)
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

    status = reply["status"]
    message = reply.get("message", "")
    if status == "pending":
        message = f"{FUNCTION} still raises NotImplementedError. Replace that line with your solution, save, and run again."
    elif status == "timeout":
        message = f"{FUNCTION} was stopped after {timeout:g} seconds. Check for a loop that never ends."
    elif status == "missing_file":
        message += f" The game expects your code in {shown}."
    elif status == "crashed":
        message = "The Python process ended before returning a result. " + message
    snapshot = reply.get("snapshot")
    if snapshot is not None and status in ("runtime_error", "invalid_output", "timeout"):
        message += f"\nThis happened at snapshot {snapshot}: {tuple(quotes[snapshot])}, fee {fee}."

    return RunResult(
        status=status,
        message=message.strip(),
        file=shown,
        line=reply.get("line"),
        snapshot=snapshot if status != "ok" else None,
        signals=[tuple(item) for item in reply.get("value", [])],
        input_changed=reply.get("input_changed", False),
        printed=reply.get("printed", ""),
    )


def _stop(process):
    """End a worker, and anything that the player's code started."""
    if WINDOWS:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
        process.kill()
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.communicate()
