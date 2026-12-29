"""Local progress, kept in progress.json. The file appears on first save.

Resetting it never touches the player's code.
"""

import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROGRESS_FILE = ROOT / "progress.json"
PLAYER_FILE = ROOT / "player" / "mission_01.py"


def file_hash(path=None) -> str | None:
    """Identify a saved version of the player's file, or None if it is missing."""
    try:
        return hashlib.sha256(Path(path or PLAYER_FILE).read_bytes()).hexdigest()
    except OSError:
        return None


def _blank() -> dict:
    return {"missions": {}, "last_seed": None, "last_delay": None, "best_scores": {}}


def load(path=None) -> dict:
    """Return saved progress, or a blank record if there is none yet."""
    path = Path(path or PROGRESS_FILE)
    data = _blank()
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return data
    except ValueError:
        # Keep the damaged file for inspection and start again.
        os.replace(path, path.with_suffix(".damaged.json"))
        return data
    if isinstance(saved, dict):
        data.update(saved)
    return data


def _save(data, path):
    path = Path(path or PROGRESS_FILE)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def record_checks(mission: str, status: str, passed: int, total: int, checked_hash: str | None, path=None):
    """Save the latest exercise check. Completing a mission is permanent.

    `checked_hash` is the version just tested. `passed_hash` is the last version
    that passed, so compare it with file_hash() to spot later edits.
    """
    data = load(path)
    entry = data["missions"].setdefault(mission, {"completed": False, "passed_hash": None})
    entry.update(status=status, passed=passed, total=total, checked_hash=checked_hash)
    if status == "passed":
        entry["completed"] = True
        entry["passed_hash"] = checked_hash
    _save(data, path)


def save_settings(seed=None, delay=None, path=None):
    data = load(path)
    if seed is not None:
        data["last_seed"] = seed
    if delay is not None:
        data["last_delay"] = delay
    _save(data, path)


def record_score(scenario: str, net_cents: int, path=None):
    """Keep the best result for a scenario. Never call this for demo orders."""
    data = load(path)
    best = data["best_scores"].get(scenario)
    if best is None or net_cents > best:
        data["best_scores"][scenario] = net_cents
        _save(data, path)
