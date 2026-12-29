"""Loads and checks the lesson files in content/. See docs/LESSON_FORMAT.md.

    python -m aegis.content      check every file and list any problems
"""

import base64
import json
import re
import sys
import zlib
from pathlib import Path

CONTENT = Path(__file__).resolve().parent.parent / "content"
NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
SQL_NAME = re.compile(r"[a-z][a-z0-9_]*")
STEP_TYPES = ("resources", "lesson", "quiz", "code")
DIFFICULTIES = ("warmup", "easy", "medium", "hard")
STAGES = ("guided", "independent", "interview", "optimise", "production")
# Parts of the trading desk a problem can supply, and the kind of code each must be.
DESK = {"average": "class", "weighted": "class", "filter": "class", "limiter": "class", "risk": "class",
        "stretch": "class", "fees": "function", "pulled": "function", "heavier": "function", "plan": "function",
        "pricer": "function", "scanner": "function", "fall": "function", "scorecard": "function"}


class ContentError(Exception):
    pass


_kept: dict[Path, tuple] = {}     # what each file held when last read, so an unchanged one isn't parsed again


def _read(path: Path) -> dict:
    """A lesson file's contents. Shared between callers, so never change what this returns."""
    try:
        now = path.stat()
        stamp = (now.st_mtime_ns, now.st_size)
        if _kept.get(path, (None,))[0] != stamp:
            _kept[path] = stamp, json.loads(path.read_text(encoding="utf-8"))
        return _kept[path][1]
    except FileNotFoundError:
        raise ContentError(f"{path.name} is missing.")
    except ValueError as error:
        raise ContentError(f"{path.name} is not valid JSON: {error}")


def load_tree(root: Path = CONTENT) -> dict:
    return _read(root / "tree.json")


def load_unit(unit_id: str, root: Path = CONTENT) -> dict:
    # The id arrives from a URL, so never let it name a path elsewhere.
    if not NAME.fullmatch(unit_id):
        raise ContentError("There is no such unit.")
    return _read(root / "units" / f"{unit_id}.json")


def pack(solutions: dict) -> bytes:
    """Solutions are stored packed, so opening the file by accident spoils nothing."""
    return base64.b64encode(zlib.compress(json.dumps(solutions, ensure_ascii=False).encode("utf-8")))


def load_solutions(unit_id: str, root: Path = CONTENT) -> dict[str, list]:
    """Worked solutions by step id. Empty when none have been written for this unit."""
    if not NAME.fullmatch(unit_id):
        raise ContentError("There is no such unit.")
    path = root / "solutions" / f"{unit_id}.bin"
    try:
        return json.loads(zlib.decompress(base64.b64decode(path.read_bytes())))["steps"]
    except FileNotFoundError:
        return {}
    except (ValueError, KeyError, TypeError, zlib.error):
        raise ContentError(f"solutions/{path.name} is damaged.")


def variations(unit: dict, of: str | None = None) -> list[dict]:
    """Fresh versions of a topic's problems, kept outside its main list of steps."""
    return [step for step in unit.get("variations", []) if of in (None, step["of"])]


def code_steps(unit: dict) -> list[dict]:
    return [step for step in unit["steps"] if step["type"] == "code"] + variations(unit)


def find_step(unit: dict, step_id: str, kind: str | None = None) -> dict:
    for step in unit["steps"] + variations(unit):
        if step["id"] == step_id and kind in (None, step["type"]):
            return step
    raise ContentError("There is no such step.")


def problems_in_python(step: dict) -> list[str]:
    found = []
    if "raise NotImplementedError" not in step["starter"]:
        found.append(": the starter must stay unsolved")
    if "desk" in step and DESK.get(step["desk"]) != step["entry"].get("kind"):
        found.append(f": the desk has no {step['entry'].get('kind')} part called {step['desk']!r}")
    if step["entry"]["name"] not in step["starter"]:
        found.append(f": the starter does not define {step['entry']['name']}")
    for test in step["tests"] + step.get("speed", {}).get("tests", []):
        shape = {name.removesuffix("_py") for name in test}
        if not ("calls" in shape or "args" in shape and shape & {"expected", "raises"}):
            found.append(f" test {test.get('name', '?')}: needs args with expected or raises, or calls")
    return found


def problems_in_sql(step: dict) -> list[str]:
    """Table names and columns go into CREATE TABLE as they are, so they are checked here."""
    found = []
    if any(line.strip() and not line.startswith("--") for line in step["starter"].splitlines()):
        found.append(": the starter must stay unsolved, so only lines that start with --")
    if "speed" in step or "desk" in step:
        found.append(": SQL problems have no speed trial and no part on the desk")
    for test in step["tests"]:
        spot = f" test {test.get('name', '?')}"
        tables = test.get("tables", step.get("tables"))
        if not tables or not isinstance(test.get("expected"), list):
            found.append(f"{spot}: needs expected as a list of rows, and tables here or on the step")
            continue
        for name, table in tables.items():
            columns = table.get("columns", [])
            if not all(SQL_NAME.fullmatch(text) for text in (name, *((column.split() or [""])[0] for column in columns))):
                found.append(f"{spot}: table {name} needs columns like \"id INTEGER\", in plain names")
            if any(len(row) != len(columns) for row in table.get("rows", [])):
                found.append(f"{spot}: every row in {name} needs {len(columns)} values")
        if any(len(row) != len(step["returns"]) for row in test["expected"]):
            found.append(f"{spot}: every expected row needs {len(step['returns'])} values, as in \"returns\"")
    return found


def problems_in_unit(unit: dict) -> list[str]:
    found = []

    def need(thing, where, *names):
        for name in names:
            if name not in thing:
                found.append(f"{where}: missing \"{name}\"")
        return all(name in thing for name in names)

    if not need(unit, "unit", "id", "title", "goal", "steps"):
        return found
    seen = set()
    extra = unit.get("variations", [])
    problems_here = {step.get("id") for step in unit["steps"] if step.get("type") == "code"}
    for step in extra:
        if step.get("type") != "code" or step.get("of") not in problems_here:
            found.append(f"variation {step.get('id', '?')}: needs type \"code\" and \"of\", the problem it varies")
    for name in unit.get("proof", []):
        if name not in problems_here | {step.get("id") for step in extra}:
            found.append(f"proof: there is no problem called {name}")
    for number, step in enumerate(unit["steps"] + extra):
        where = f"step {number} ({step.get('id', '?')})"
        if not need(step, where, "id", "type", "title"):
            continue
        if not NAME.fullmatch(step["id"]):
            found.append(f"{where}: ids use a-z, 0-9 and single dashes")
        if step["id"] in seen:
            found.append(f"{where}: this id is used twice")
        seen.add(step["id"])
        if step["type"] not in STEP_TYPES:
            found.append(f"{where}: unknown type {step['type']!r}")
        elif step["type"] == "resources":
            for item in step.get("items", []):
                if need(item, where, "kind", "title", "url") and not item["url"].startswith("https://"):
                    found.append(f"{where}: links must start with https://")
        elif step["type"] == "lesson":
            for block in step.get("blocks", []):
                if "md" not in block and block.get("visual", {}).get("kind") != "array":
                    found.append(f"{where}: a block needs md or an array visual")
        elif step["type"] == "quiz":
            for question in step.get("questions", []):
                spot = f"{where} question {question.get('id', '?')}"
                if need(question, spot, "id", "prompt", "options", "answer", "explain"):
                    if not 0 <= question["answer"] < len(question["options"]):
                        found.append(f"{spot}: answer is not one of the options")
        else:
            sql = step.get("language") == "sql"
            if not need(step, where, "difficulty", "prompt", "starter", "returns" if sql else "entry", "tests"):
                continue
            if step["difficulty"] not in DIFFICULTIES:
                found.append(f"{where}: unknown difficulty {step['difficulty']!r}")
            if step.get("stage", "guided") not in STAGES:
                found.append(f"{where}: unknown stage {step['stage']!r}")
            if sql:
                found += [f"{where}{text}" for text in problems_in_sql(step)]
            else:
                found += [f"{where}{text}" for text in problems_in_python(step)]
            hints = step.get("hints", [])
            if len(hints) > 3 or not all(isinstance(hint, str) and hint for hint in hints):
                found.append(f"{where}: hints should be up to 3 pieces of text")
            if not any(test.get("sample") for test in step["tests"]):
                found.append(f"{where}: no sample tests, so Run would have nothing to do")
    return found


def problems_in_solutions(unit: dict, solutions: dict) -> list[str]:
    found = []
    steps = {step["id"]: step for step in code_steps(unit)}
    for step_id, approaches in solutions.items():
        if step_id not in steps:
            found.append(f"solutions for {step_id}: there is no such problem")
            continue
        for number, approach in enumerate(approaches, 1):
            where = f"solutions for {step_id}, approach {number}"
            missing = [name for name in ("title", "intuition", "steps", "code", "time", "space", "speed")
                       if name not in approach]
            if missing:
                found.append(f"{where}: missing {', '.join(missing)}")
            elif (approach["speed"] is None) != ("speed" not in steps[step_id]):
                found.append(f"{where}: \"speed\" is true or false only when there is a speed trial")
    return found


def problems(root: Path = CONTENT) -> list[str]:
    found = []
    try:
        tree = load_tree(root)
    except ContentError as error:
        return [str(error)]
    ids = {unit["id"] for unit in tree["units"]}
    tracks = {track["id"] for track in tree["tracks"]}
    for path in tree.get("paths", []):
        missing = [name for name in ("id", "title", "about", "units") if not path.get(name)]
        if missing:
            found.append(f"tree.json path {path.get('id', '?')!r}: missing {', '.join(missing)}")
        found += [f"tree.json path {path.get('id', '?')!r}: unknown unit {name!r}" for name in path.get("units", []) if name not in ids]
        if len(set(path.get("units", []))) != len(path.get("units", [])):
            found.append(f"tree.json path {path.get('id', '?')!r}: a unit is listed twice")
    for unit in tree["units"]:
        if unit["track"] not in tracks:
            found.append(f"tree.json {unit['id']}: unknown track {unit['track']!r}")
        for required in unit.get("requires", []):
            if required not in ids:
                found.append(f"tree.json {unit['id']}: requires unknown unit {required!r}")
        if unit["status"] == "ready":
            try:
                lessons = load_unit(unit["id"], root)
                broken = problems_in_unit(lessons)
                found += [f"{unit['id']}.json {text}" for text in broken]
                if not broken:
                    found += [f"{unit['id']}: {text}" for text in
                              problems_in_solutions(lessons, load_solutions(unit["id"], root))]
            except ContentError as error:
                found.append(str(error))
    return found


if __name__ == "__main__":
    issues = problems()
    print("\n".join(issues) or "Every lesson file looks right.")
    sys.exit(1 if issues else 0)
