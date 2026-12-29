"""Shared pytest setup.

Exercise checks carry the `exercise` marker, so the engine can be tested alone:

    python -m pytest -q -m "not exercise"
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PENDING = "MISSION PENDING"


def pytest_configure(config):
    config.addinivalue_line("markers", "exercise: checks the player's own code")
    config.exercise = {"passed": 0, "failed": 0, "pending": 0, "expected": 0, "selected": True, "hash": None}


def pytest_collection_modifyitems(config, items):
    from aegis import progress

    config.exercise["hash"] = progress.file_hash()
    config.exercise["expected"] = sum(1 for item in items if item.get_closest_marker("exercise"))


def pytest_deselected(items):
    # A run of only some exercise checks must not complete a mission.
    if items:
        items[0].config.exercise["selected"] = False


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    report = (yield).get_result()
    if not item.get_closest_marker("exercise"):
        return
    counts = item.config.exercise
    if report.skipped and PENDING in str(report.longrepr):
        counts["pending"] += 1
    elif report.failed:
        counts["failed"] += 1
    elif report.when == "call" and report.passed:
        counts["passed"] += 1


def pytest_sessionfinish(session, exitstatus):
    config = session.config
    counts = config.exercise
    if config.option.collectonly or not counts["expected"]:
        return
    # A pending mission is not a pass, so do not report success to the shell.
    if counts["pending"] and exitstatus == 0:
        session.exitstatus = 1

    whole_file = counts["selected"] and not any("::" in str(arg) for arg in config.args)
    # Only a run where every check really ran and passed counts as a pass. Any
    # other kind of skip, or an early stop, matches none of these.
    if counts["failed"]:
        status = "failed"
    elif counts["pending"]:
        status = "pending"
    elif counts["passed"] == counts["expected"]:
        status = "passed"
    else:
        return

    from aegis import progress

    unchanged = progress.file_hash() == counts["hash"]  # not edited mid-run
    if whole_file and unchanged:
        progress.record_checks(
            "mission_01", status, counts["passed"], counts["expected"], counts["hash"]
        )


def pytest_terminal_summary(terminalreporter, config):
    if config.exercise["pending"]:
        terminalreporter.write_line(
            f"{PENDING}: scan_crosses in player/mission_01.py is not written yet. "
            "That is expected before your first attempt.",
            yellow=True,
        )
