"""Tests for the process that runs the player's code.

The small player files here are written to a temporary folder. They return
fixed values and never contain a scanner.
"""

import sys
import time

import pytest

from aegis.runner import run_batch, run_live

TAPE = [(100, 102, 101, 103), (100, 101, 105, 106), (105, 106, 100, 101)]


@pytest.fixture
def player(tmp_path):
    path = tmp_path / "mission_01.py"

    def write(body, header="def scan_crosses(quotes, fee):\n"):
        path.write_text(header + body, encoding="utf-8")
        return path

    return write


def test_unwritten_function_is_pending(player):
    result = run_live(TAPE, 1, path=player("    raise NotImplementedError\n"))
    assert result.status == "pending"
    assert not result.ok
    assert result.signals == []
    assert result.line == 2


def test_syntax_error_names_file_and_line(player):
    path = player("    x = 1\n    if x\n        pass\n")
    result = run_live(TAPE, 1, path=path)
    assert result.status == "syntax_error"
    assert result.line == 3
    assert result.file.endswith("mission_01.py")
    assert "line 3" in result.describe()


def test_missing_file(tmp_path):
    result = run_live(TAPE, 1, path=tmp_path / "gone.py")
    assert result.status == "missing_file"
    assert "gone.py" in result.message


def test_missing_function(player):
    result = run_live(TAPE, 1, path=player("    return []\n", "def scan(quotes, fee):\n"))
    assert result.status == "missing_function"
    assert "scan_crosses" in result.message


def test_endless_loop_times_out_and_names_line(player):
    started = time.monotonic()
    result = run_live(TAPE, 1, path=player("    while True:\n        pass\n"), timeout=0.5)
    assert result.status == "timeout"
    assert result.line in (2, 3)
    assert "0.5 seconds" in result.message
    assert "snapshot 0" in result.message
    assert time.monotonic() - started < 10


def test_loop_that_swallows_exceptions_still_times_out(player):
    body = "    while True:\n        try:\n            x = 1\n        except BaseException:\n            pass\n"
    assert run_live(TAPE, 1, path=player(body), timeout=0.5).status == "timeout"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such timer to block")
def test_blocked_timer_is_stopped_from_outside(player):
    body = (
        "    import signal\n"
        "    signal.signal(signal.SIGALRM, signal.SIG_IGN)\n"
        "    while True:\n        pass\n"
    )
    assert run_live(TAPE, 1, path=player(body), timeout=0.3).status == "timeout"


def test_runtime_error_names_line_and_snapshot(player):
    body = "    if quotes[0][0] == 105:\n        return 1 // 0\n    return []\n"
    result = run_live(TAPE, 1, path=player(body))
    assert result.status == "runtime_error"
    assert "ZeroDivisionError" in result.message
    assert "snapshot 2" in result.message
    assert result.line == 3


@pytest.mark.parametrize("body", ["    import sys; sys.exit()\n", "    return input()\n"])
def test_exit_and_input_are_reported(player, body):
    assert run_live(TAPE, 1, path=player(body)).status == "runtime_error"


def test_hard_exit_is_reported(player):
    assert run_live(TAPE, 1, path=player("    import os; os._exit(3)\n")).status == "crashed"


@pytest.mark.parametrize(
    "returned",
    [
        "None",
        "()",
        "[[0, 'AB', 1]]",
        "[(0, 'AB')]",
        "[(1, 'AB', 1)]",
        "[(-1, 'AB', 1)]",
        "[(True, 'AB', 1)]",
        "[(0, 'ab', 1)]",
        "[(0, ['AB'], 1)]",
        "[(0, 'AB', 1.0)]",
        "[(0, 'AB', 1), (0, 'AB', 1)]",
    ],
)
def test_bad_output_is_rejected_not_corrected(player, returned):
    result = run_live(TAPE, 1, path=player(f"    return {returned}\n"))
    assert result.status == "invalid_output"
    assert result.signals == []


def test_live_mode_sends_one_row_and_restores_global_time(player):
    # Always answering "row 0" shows that the adapter supplies the real time.
    body = "    assert len(quotes) == 1\n    return [(0, 'AB', 999)]\n"
    result = run_live(TAPE, 1, path=player(body))
    assert result.ok
    assert result.signals == [(0, "AB", 999), (1, "AB", 999), (2, "AB", 999)]


def test_batch_mode_sends_everything_once(player):
    body = "    print('rows', len(quotes))\n    return [(2, 'BA', 7)]\n"
    result = run_batch(TAPE, 1, path=player(body))
    assert result.signals == [(2, "BA", 7)]
    assert result.printed == "rows 3\n"
    assert not result.input_changed


def test_batch_mode_notices_changed_input(player):
    assert run_batch(TAPE, 1, path=player("    quotes.clear()\n    return []\n")).input_changed


def test_saved_edits_apply_on_the_next_run(player):
    assert run_batch(TAPE, 1, path=player("    return [(0, 'AB', 1)]\n")).signals == [(0, "AB", 1)]
    # Same length and same second as before, which can fool cached bytecode.
    assert run_batch(TAPE, 1, path=player("    return [(1, 'BA', 2)]\n")).signals == [(1, "BA", 2)]


def test_heavy_printing_is_capped(player):
    result = run_batch(TAPE, 1, path=player("    print('x' * 1_000_000)\n    return []\n"))
    assert result.ok
    assert len(result.printed) < 21_000


def test_empty_tape_runs(player):
    result = run_live([], 1, path=player("    return []\n"))
    assert result.ok
    assert result.signals == []
