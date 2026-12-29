"""Saves the player's code and progress in player/game/.

    player/game/progress.json                     finished steps, quiz answers, days played
    player/game/code/<unit>/<step>/draft.py       what is in the editor now
    player/game/code/<unit>/<step>/0001.py        every version that was run or replaced
    player/game/code/<unit>/<step>/history.jsonl  what happened to each version
    player/game/desk/days.jsonl                   every real trading day, one per line

Saved versions are only ever added. Nothing here edits or deletes one.
"""

import json
import os
import re
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "player" / "game"
BLANK = {"done": {}, "quiz": {}, "resources": {}, "code": {}, "known": [], "days": [], "desk": {},
         "hints": {}, "spent": [], "owned": {}, "bonuses": {}, "opened": [], "path": None}
VERSION_FILE = re.compile(r"\d{4,}\.py")
DAY_STARTS = timedelta(hours=4)   # so a session that runs past midnight is still one day


def local_day() -> date:
    return (datetime.now() - DAY_STARTS).date()


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


class Journal:
    def __init__(self, root: Path = ROOT, today=local_day):
        self.root = Path(root)
        self.today = today
        self.lock = threading.RLock()

    # ----- progress -----

    def read(self) -> dict:
        path = self.root / "progress.json"
        data = json.loads(json.dumps(BLANK))
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return data
        except ValueError:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            os.replace(path, path.with_name(f"progress.damaged-{stamp}.json"))
            return data
        data.update({key: value for key, value in saved.items() if key in BLANK})
        return data

    def change(self, edit, played=True) -> dict:
        """Apply `edit(data)` to progress, save it, and count today as played."""
        with self.lock:
            data = self.read()
            edit(data)
            today = self.today().isoformat()
            if played and today not in data["days"]:
                data["days"].append(today)
            _write(self.root / "progress.json", json.dumps(data, indent=2) + "\n")
            return data

    def finish(self, key: str) -> dict:
        return self.change(lambda data: data["done"].setdefault(key, self.today().isoformat()))

    # ----- code -----

    def folder(self, key: str) -> Path:
        return self.root / "code" / key

    def draft(self, key: str) -> str | None:
        try:
            return (self.folder(key) / "draft.py").read_text(encoding="utf-8")
        except FileNotFoundError:
            return None

    def versions(self, key: str) -> list[int]:
        folder = self.folder(key)
        if not folder.exists():
            return []
        return sorted(int(path.stem) for path in folder.iterdir() if VERSION_FILE.fullmatch(path.name))

    def version_path(self, key: str, number: int) -> Path:
        return self.folder(key) / f"{number:04d}.py"

    def keep_version(self, key: str, code: str) -> int:
        """Save code as a numbered version, reusing the newest if it is the same."""
        with self.lock:
            numbers = self.versions(key)
            if numbers and self.version_path(key, numbers[-1]).read_text(encoding="utf-8") == code:
                return numbers[-1]
            number = numbers[-1] + 1 if numbers else 1
            path = self.version_path(key, number)
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "x", encoding="utf-8", newline="") as handle:
                handle.write(code)
            return number

    def save_draft(self, key: str, code: str, based_on: str | None) -> None:
        """Save the editor. `based_on` is the draft this edit started from.

        If the saved draft is something else, for example from a second window,
        it is kept as a numbered version before being replaced.
        """
        with self.lock:
            current = self.draft(key)
            if current == code:
                return
            if current is not None and current != based_on:
                self.log(key, self.keep_version(key, current), "replaced")
            _write(self.folder(key) / "draft.py", code)

    def log(self, key: str, version: int, event: str, **details) -> None:
        entry = {"version": version, "event": event,
                 "at": datetime.now().isoformat(timespec="seconds"), **details}
        self._append(self.folder(key) / "history.jsonl", [entry])

    def history(self, key: str) -> list[dict]:
        return self._lines(self.folder(key) / "history.jsonl")

    # ----- the desk's real days -----

    def add_days(self, entries: list[dict]) -> None:
        self._append(self.root / "desk" / "days.jsonl", entries)

    def desk_days(self) -> list[dict]:
        return self._lines(self.root / "desk" / "days.jsonl")

    def _append(self, path: Path, entries: list[dict]) -> None:
        with self.lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as handle:
                handle.write("".join(json.dumps(entry) + "\n" for entry in entries))

    def _lines(self, path: Path) -> list[dict]:
        entries = []
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return entries
        for line in lines:
            try:
                entries.append(json.loads(line))
            except ValueError:
                continue   # a line cut short by a crash
        return entries
