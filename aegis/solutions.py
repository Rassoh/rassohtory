"""Runs every worked solution against its problem's tests.

    python -m aegis.solutions                  all topics
    python -m aegis.solutions sliding-window   one topic

It reports what passed and never prints a solution. The game itself reads solutions
through content.load_solutions, and only for a problem the player has solved.
"""

import sys
import tempfile
from pathlib import Path

from . import content, judge


def check_unit(unit_id: str, root: Path = content.CONTENT) -> tuple[list[str], list[str]]:
    """What ran, and what is wrong."""
    unit, solutions = content.load_unit(unit_id, root), content.load_solutions(unit_id, root)
    wrong = content.problems_in_solutions(unit, solutions)
    if wrong:
        return [], wrong
    lines = []
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "solution.py"
        for step in content.code_steps(unit):
            if not solutions.get(step["id"]):
                lines.append(f"{step['id']}: no solutions yet")
            for number, approach in enumerate(solutions.get(step["id"], []), 1):
                where = f"{step['id']}, approach {number}"
                path.write_text(approach["code"], encoding="utf-8")
                result = judge.check_step(path, step, step["tests"], step.get("time_limit_s", 5))
                line = f"{where}: {result['passing']} of {result['total']} tests"
                if not result["passed"]:
                    wrong.append(f"{where}: {result['passing']} of {result['total']} tests. {result['message']}")
                if "speed" in step:
                    trial = step["speed"]
                    fast = judge.check_step(path, step, trial["tests"], trial.get("time_limit_s", 5))["passed"]
                    line += ", passes the speed trial" if fast else ", too slow for the speed trial"
                    if fast != approach["speed"]:
                        wrong.append(f"{where}: \"speed\" says {approach['speed']}, but the trial says {fast}")
                lines.append(line)
    return lines, wrong


def main(names: list[str]) -> int:
    names = names or [unit["id"] for unit in content.load_tree()["units"] if unit["status"] == "ready"]
    failed = False
    for name in names:
        lines, wrong = check_unit(name)
        print(f"\n{name}", *lines, *(f"WRONG  {text}" for text in wrong), sep="\n  ")
        failed = failed or bool(wrong)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
