"""Runs the player's function inside a throwaway process.

Started by aegis/runner.py with `python -m aegis._player_worker`. It reads one
JSON request on stdin and writes one JSON reply. Do not import this elsewhere.
"""

import io
import json
import os
import sys
import traceback
import types

from aegis.clock import set_clock, watch, with_room

PRINT_LIMIT = 20_000  # characters of print() output to keep


class CappedOutput(io.TextIOBase):
    """Keeps the first part of what the player prints and drops the rest."""

    def __init__(self):
        self.parts = []
        self.size = 0
        self.dropped = False

    def writable(self):
        return True

    def write(self, text):
        room = PRINT_LIMIT - self.size
        if len(text) > room:
            self.dropped = True
        kept = text[:room]
        if kept:
            self.parts.append(kept)
            self.size += len(kept)
        return len(text)

    def text(self):
        return "".join(self.parts) + ("\n[more output not shown]" if self.dropped else "")


class PlayerProblem(Exception):
    """Something to report to the player, with a status the UI understands."""

    def __init__(self, status, message, line=None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.line = line


def line_in(path, tb):
    """Last line of the player's file that appears in a traceback."""
    lines = [f.lineno for f in traceback.extract_tb(tb) if f.filename == path]
    return lines[-1] if lines else None


def load_function(path, name):
    # Compiling the text ourselves avoids Python's cached bytecode, which can
    # miss an edit saved within the same second as the previous run.
    try:
        with open(path, "rb") as handle:
            source = handle.read()
    except OSError as error:
        raise PlayerProblem("missing_file", f"Could not read the file: {error.strerror}.")
    try:
        code = compile(source, path, "exec", dont_inherit=True)
    except SyntaxError as error:
        message = f"{type(error).__name__}: {error.msg}"
        if error.text:
            message += f"\n    {error.text.strip()}"
        raise PlayerProblem("syntax_error", message, error.lineno)
    except ValueError as error:
        raise PlayerProblem("syntax_error", f"Python could not read the file: {error}")

    module = types.ModuleType("player.mission")
    module.__file__ = path
    sys.modules[module.__name__] = module
    exec(code, module.__dict__)
    function = getattr(module, name, None)
    if not callable(function):
        raise PlayerProblem(
            "missing_function",
            f"There is no function called {name} in the file. Check its name and spelling.",
        )
    return function


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def show(value):
    text = repr(value)
    return text if len(text) <= 80 else text[:77] + "..."


def check_output(value, row_count, name):
    """Check the shape of an answer. This never judges whether it is right."""

    def bad(message):
        return PlayerProblem("invalid_output", message)

    if not isinstance(value, list):
        raise bad(f"{name} should return a list, but it returned {show(value)} ({type(value).__name__}).")
    seen = set()
    for position, item in enumerate(value):
        where = f"Item {position} of the returned list is {show(item)}"
        if not isinstance(item, tuple) or len(item) != 3:
            raise bad(f"{where}. Each item should be a tuple of (row_index, direction, net_edge_cents).")
        row, direction, edge = item
        if not is_int(row):
            raise bad(f"{where}. Its row index should be an int, not {type(row).__name__}.")
        if not 0 <= row < row_count:
            raise bad(f"{where}. Its row index is outside the {row_count} row(s) you were given.")
        if not isinstance(direction, str) or direction not in ("AB", "BA"):
            raise bad(f'{where}. Its direction should be "AB" or "BA".')
        if not is_int(edge):
            raise bad(f"{where}. Its net edge should be an int of cents, not {type(edge).__name__}.")
        if (row, direction) in seen:
            raise bad(f"{where}. That row and direction were already in the list.")
        seen.add((row, direction))
    return value


def run(request, path, name):
    function = load_function(path, name)
    quotes = [tuple(row) for row in request["quotes"]]
    fee = request["fee"]
    if request["mode"] == "batch":
        original = list(quotes)
        value = check_output(function(quotes, fee), len(original), name)
        return {"value": value, "input_changed": quotes != original}

    # Live adapter: one row at a time, so the player never sees the future.
    signals = []
    for t, quote in enumerate(quotes):
        request["snapshot"] = t
        for _, direction, edge in check_output(function([quote], fee), 1, name):
            signals.append((t, direction, edge))
    return {"value": signals, "input_changed": False}


def main():
    request = json.load(sys.stdin)
    path, name = request["path"], request["function"]

    # Keep a private channel for the reply, so print() cannot corrupt it.
    reply_fd = os.dup(1)
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    printed = CappedOutput()
    sys.stdout = sys.stderr = printed

    def reply(**fields):
        fields.setdefault("snapshot", request.get("snapshot"))
        data = json.dumps({"printed": printed.text(), **fields}).encode()
        while data:
            data = data[os.write(reply_fd, data):]
        os._exit(0)

    def on_timeout(frame):
        line = None
        while frame:
            if frame.f_code.co_filename == path:
                line = frame.f_lineno
                break
            frame = frame.f_back
        reply(status="timeout", message="", line=line)

    watch(on_timeout)
    set_clock(request["timeout"])

    try:
        result = run(request, path, name)
    except PlayerProblem as problem:
        outcome = {"status": problem.status, "message": problem.message, "line": problem.line}
    except NotImplementedError as error:
        outcome = {"status": "pending", "message": "", "line": line_in(path, error.__traceback__)}
    except BaseException as error:  # includes sys.exit() in the player's file
        text = "".join(traceback.format_exception_only(error)).strip()
        outcome = {"status": "runtime_error", "message": text, "line": line_in(path, error.__traceback__)}
    else:
        outcome = {"status": "ok", "message": "", "line": None, **result}
    set_clock(0)
    reply(**outcome)


if __name__ == "__main__":
    with_room(main)
