"""The editor's suggestions: what can come after a dot, and what goes inside a call's brackets.

Jedi works out what each name is by reading the code. The player's code is never run here.
Without Jedi, which an update may not have installed yet, there are simply no suggestions.
"""

import ast
import builtins
import collections
import importlib
import inspect
import re
import sys
import threading
import warnings
from pathlib import Path

from .calls import CALLS

ROOT = Path(__file__).resolve().parent.parent
MOST = 800                  # suggestions in one list
LONGEST = 200_000           # characters of code to read
# Modules that lessons use. Their own list of names is tidier than Jedi's.
MODULES = set("""asyncio bisect collections copy csv dataclasses datetime decimal enum fractions functools heapq
    io itertools json math numpy operator pandas pathlib queue random re statistics string threading time typing""".split())
# Often used before they are imported. A forgotten import shouldn't hide what they can do.
FORGOTTEN = {
    **{name: f"from collections import {name}" for name in ("Counter", "OrderedDict", "defaultdict", "deque")},
    **{name: f"import {name}" for name in ("bisect", "heapq", "itertools", "json", "math", "random", "re", "statistics", "time")},
    "np": "import numpy as np", "pd": "import pandas as pd",
}
# Inputs without a type in the Desk's functions.
INPUTS = {"memory": "{}"}
# Jedi doesn't know what a defaultdict fills in, but it does follow a type written beside the name.
FILLS_IN = re.compile(r"^(\s*(?:self\.)?\w+)(\s*=\s*(?:collections\.)?defaultdict\(\s*(\w+)\s*\).*)$")
ARRAY_MAKERS = "arange|array|asarray|copy|diff|empty|full|linspace|log|maximum|minimum|ones|sort|sqrt|where|zeros"

_one_at_a_time = threading.Lock()      # Jedi can't be used from two threads at once
_tools = {}


def _jedi():
    """Jedi and its settings, loaded on first use because that takes half a second."""
    if not _tools:
        import jedi
        from jedi.api.environment import InterpreterEnvironment
        home = Path(sys.prefix) / "suggestions"
        home.mkdir(exist_ok=True)
        jedi.settings.cache_directory = str(home)
        paths = [path for path in sys.path if path and Path(path).resolve() != ROOT]
        _tools.update(jedi=jedi, environment=InterpreterEnvironment(),
                      project=jedi.Project(home, sys_path=paths, smart_sys_path=False))
    return _tools


def _script(code):
    tools = _jedi()
    return tools["jedi"].Script(code, environment=tools["environment"], project=tools["project"])


def names(code: str, line: int, column: int) -> dict:
    """What can go at this place. Lines count from 1, columns from 0, as in Jedi."""
    before = _before(code, line, column)
    if before is None:
        return {"items": []}
    dotted = before.rstrip().endswith(".")
    importing = re.match(r"\s*(from|import)\b", before) is not None
    with _reading() as ready:
        if not ready:
            return {"items": []}
        module = None

        def ask(script, line, column):
            nonlocal module
            found = script.complete(line, column)
            module = _module(script, line, column, before) if found else None
            return found
        lines = code.split("\n")
        if not before.strip() and not lines[line - 1].strip():      # Jedi forgets which function an empty line is in
            code, column = "\n".join([*lines[:line - 1], before + "()", *lines[line:]]), column + 1
        needs, found = _first(code, line, column, ask)
        if not found and dotted:
            found = _known_kind(code, before)
        items = _described(found, dotted, importing, module)
    return {"items": items, "needs": needs if items else []}


def call(code: str, line: int, column: int) -> dict:
    """The call whose brackets this place is in."""
    before = _before(code, line, column)
    if before is None:
        return {"call": None}
    with _reading() as ready:
        if not ready:
            return {"call": None}
        needs, found = _first(code, line, column, lambda script, line, column: script.get_signatures(line, column))
        if not found:
            return _real_call(code, line, before)
        own = _own_words(found[0].name, _owner(found[0]))
        text, about = own or (_signature(found[0]), _first_sentence(found[0].name, _help(found[0])))
    return {"call": text, "about": about, "needs": needs}


def _real_call(code, line, before):
    """For calls such as np.sqrt( that have no signature in the source."""
    asked = re.search(r"([\w.]+)\.(\w+)\([^()]*$", before)
    if not asked:
        return {"call": None}
    place = asked.end(1) + 1
    _needs, module = _first(code, line, place, lambda script, line, column: _module(script, line, column, before[:place]))
    real = getattr(module, asked[2], None) if module else None
    if not callable(real):
        return {"call": None}
    return {"call": _real_signature(asked[2], real), "about": _first_sentence(asked[2], inspect.getdoc(real) or ""), "needs": []}


class _reading:
    """One reader at a time, and no error reaches the player: they just get no suggestions."""

    def __enter__(self):
        _one_at_a_time.acquire()
        self.quiet = warnings.catch_warnings()
        self.quiet.__enter__()
        warnings.simplefilter("ignore")
        try:
            _jedi()
        except Exception:       # not installed, or nowhere to keep its files
            return False
        return True

    def __exit__(self, kind, error, _trace):
        self.quiet.__exit__(None, None, None)
        _one_at_a_time.release()
        return False


def _before(code, line, column):
    """The text of the line up to the cursor, or None if there is no such place."""
    lines = code.split("\n")
    if len(code) > LONGEST or not 1 <= line <= len(lines) or not 0 <= column <= len(lines[line - 1]):
        return None
    return lines[line - 1][:column]


def _first(code, line, column, ask):
    """Ask about the code as it is, then as if a forgotten import were there."""
    lines = code.split("\n")
    code = "\n".join(text if number == line else FILLS_IN.sub(r"\1: dict[object, \3]\2", text)
                     for number, text in enumerate(lines, start=1))
    script = _script(code)
    found = _asked(ask, script, line, column)
    if found:
        return [], found
    missing = _missing(code, script)
    if missing:
        with_them = _script("; ".join(FORGOTTEN[name] for name in missing) + "\n" + code)
        found = _asked(ask, with_them, line + 1, column)
        if found:
            return [FORGOTTEN[name] for name in missing], found
    return [], []


def _asked(ask, script, line, column):
    try:
        return ask(script, line, column)
    except Exception:       # Jedi trips over some half-written code
        return []


def _missing(code, script):
    """Names from FORGOTTEN that the code uses without ever having made them."""
    text = re.sub(r"#.*", "", code)
    used = [name for name, line in FORGOTTEN.items()
            if re.search(rf"(?<![\w.]){name}\b" + ("" if line.startswith("from") else r"\s*\."), text)]
    if not used:
        return []
    made = {item.name for item in _asked(lambda script, *_: script.get_names(all_scopes=True), script, 0, 0)}
    return [name for name in used if name not in made]


def _module(script, line, column, before):
    """The module from MODULES that these suggestions come from, if they do."""
    named = re.match(r"\s*from\s+(\w+)\s+import\b", before)
    if named:
        name = named[1]
    elif re.search(r"\w\.$", before):
        kinds = _asked(lambda script, *place: script.infer(*place), script, line, column - 1)
        name = kinds[0].full_name if kinds and kinds[0].type == "module" else None
    else:
        return None
    return importlib.import_module(name) if name in MODULES else None


def _known_kind(code, before):
    """A few names Jedi can't place: the Desk's `memory`, and arrays that NumPy made."""
    name = re.search(r"(?<![\w.)\]])([A-Za-z_]\w*)\s*\.\s*$", before)
    if not name:
        return []
    name = name[1]
    if name in INPUTS:
        return _asked(lambda script, line, column: script.complete(line, column), _script(f"{INPUTS[name]}."), 1, len(INPUTS[name]) + 1)
    if re.search(rf"^\s*{name}\s*(?::[^=\n]+)?=\s*(?:np|numpy)\.(?:{ARRAY_MAKERS})\(", code, re.M):
        import numpy
        reader = _jedi()["jedi"].Interpreter("array.", [{"array": numpy.zeros(1)}])
        return _asked(lambda script, line, column: script.complete(line, column), reader, 1, 6)
    return []


def _described(found, dotted, importing, module):
    owners = [_owner(item) for item in found]
    known = collections.Counter(owner for owner in owners if owner in CALLS)
    usual = known.most_common(1)[0][0] if known else None      # for the ones it shares with other kinds
    public = getattr(module, "__all__", None)
    items = []
    pairs = list(zip(found, owners))
    if not dotted:      # the player's own names first, and errors and other classes last
        pairs.sort(key=lambda pair: (pair[0].module_name != "__main__", pair[0].name[0].isupper()))
    for item, owner in pairs:
        if item.name.startswith("__") or (item.name.startswith("_") and item.module_name != "__main__"):
            continue
        if public and item.name not in public or not public and item.type == "module" and dotted and not importing:
            continue        # something the module only uses itself
        if not dotted and item.type == "class" and item.module_name == "builtins" and not hasattr(builtins, item.name):
            continue
        if (ROOT / "aegis") in (item.module_path or ROOT).parents:
            continue        # the game's own files aren't for the player to use
        own = _own_words(item.name, owner if owner in CALLS else usual if dotted else None)
        real = getattr(module, item.name, None) if item.type in ("statement", "module") else None
        if own:
            text, about = own
        elif callable(real):
            text, about = _real_signature(item.name, real), _first_sentence(item.name, inspect.getdoc(real) or "")
        elif item.type in ("function", "class"):
            text, about = _signature(item), _first_sentence(item.name, _help(item))
        else:
            text, about = item.name, ""
        runs = text != item.name and not importing
        items.append({"name": item.name, "call": text, "about": about, "kind": item.type,
                      "runs": runs, "takes": runs and not text.endswith("()")})
        if len(items) == MOST:
            break
    return items


def _owner(item):
    """What a call belongs to: "list" for builtins.list.append, "heapq" for heapq.heappush."""
    parts = (item.full_name or "").split(".")
    return parts[-2] if len(parts) > 1 else ""


def _own_words(name, owner):
    return CALLS.get(owner, {}).get(name)


def _signature(item):
    """The call as someone would type it: names and defaults, without types."""
    signatures = [item] if hasattr(item, "bracket_start") else _asked(lambda thing, *_: thing.get_signatures(), item, 0, 0)
    if not signatures:
        return f"{item.name}()"
    parts, named_only = [], False
    for parameter in signatures[0].params:
        text = parameter.to_string()
        if text in ("*", "/"):
            continue
        name = parameter.name.lstrip("_") or parameter.name
        if parameter.kind.name in ("VAR_POSITIONAL", "VAR_KEYWORD"):
            name = ("*" if parameter.kind.name == "VAR_POSITIONAL" else "**") + name
        default = _default(text)
        parts.append(f"{name}={default}" if default else name)
    return f"{item.name}({', '.join(parts)})"


def _real_signature(name, thing):
    try:
        parts = [str(part.replace(annotation=part.empty)) for part in inspect.signature(thing).parameters.values()
                 if type(thing).__name__ != "ufunc" or part.kind is part.POSITIONAL_ONLY]      # NumPy adds seven options to each
    except (TypeError, ValueError):
        parts = ["…"]
    return f"{name}({', '.join(parts)})"


def _default(text):
    """The default in "size: int=5", if there is one."""
    try:
        found = ast.parse(f"def f({text}): pass").body[0].args
    except SyntaxError:
        return ""
    defaults = [value for value in (*found.defaults, *found.kw_defaults) if value is not None]
    return ast.unparse(defaults[0]) if defaults else ""


def _help(item):
    try:
        return item.docstring(raw=True)
    except Exception:
        return ""


def _first_sentence(name, text):
    paragraphs = [" ".join(part.split()) for part in text.strip().split("\n\n")]
    if re.match(rf"(\w+\.)?{re.escape(name)}\(|[\w.]+\(.*\)$", paragraphs[0]):      # help that starts with the call itself
        paragraphs = paragraphs[1:] or [""]
    sentence = re.split(r"(?<=[.!?])\s", paragraphs[0])[0]
    return sentence if len(sentence) <= 160 else sentence[:157].rstrip() + "…"
