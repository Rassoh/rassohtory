"""Finds which part of the window stops answering on Windows. Only for the working branch, until that's fixed."""

import faulthandler
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = "<!doctype html><title>probe</title><p>hello"


class Api:
    def __init__(self):
        self._unsaved = False

    def unsaved(self, waiting):
        self._unsaved = bool(waiting)


def one(name):
    start = time.monotonic()
    say = lambda text: print(f"  {time.monotonic() - start:5.1f} s  {text}", flush=True)
    faulthandler.dump_traceback_later(20, exit=True, file=sys.stdout)
    if name == "platforms-first":
        from webview.platforms import winforms
        say(f"chromium {winforms.is_chromium}")
    import webview
    extra = {"js_api": Api()} if name in ("api", "all") else {}
    if name in ("options", "all"):
        extra |= {"background_color": "#0a0a0b", "min_size": (900, 600), "text_select": True, "zoomable": True, "easy_drag": False}
    window = webview.create_window("probe", html=HTML, width=1000, height=700, **extra)
    if name in ("closing", "all"):
        window.events.closing += lambda: None

    def watch():
        say(f"loaded {window.events.loaded.wait(15)}, ready {window.events._pywebviewready.wait(1)}")
        for number in range(3):
            say(f"answer {number}: {window.evaluate_js('navigator.userAgent')}")
        window.destroy()
        say("destroyed")

    options = {"private_mode": False, "storage_path": str(ROOT / "logs" / f"probe-{name}")} if name in ("storage", "all") else {}
    if name in ("icon", "all"):
        options["icon"] = str(ROOT / "static" / "shield.ico")
    webview.start(watch, **options)
    say(f"start came back, threads left: {[thread.name for thread in threading.enumerate()]}")


def running_game():
    """Every thread of a game that is still open, with its native calls."""
    found = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "Get-CimInstance Win32_Process -Filter \"name='pythonw.exe' or name='python.exe'\" | ForEach-Object { \"$($_.ProcessId) $($_.CommandLine)\" }"],
                           capture_output=True, text=True).stdout
    print(found)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "py-spy"])
    for line in found.splitlines():
        if "--ready" in line:
            for native in (["--native"], []):
                subprocess.run([str(Path(sys.executable).with_name("py-spy.exe")), "dump", *native, "--pid", line.split()[0]], timeout=60)


if len(sys.argv) > 1:
    one(sys.argv[1])
else:
    try:
        running_game()
    except Exception as error:
        print(f"no picture of the running game: {error!r}")
    subprocess.run([sys.executable, "-m", "pip", "list"])
    for name in ("plain", "platforms-first", "api", "options", "closing", "storage", "icon", "all"):
        print(f"\n== {name}", flush=True)
        try:
            print("  exit code", subprocess.run([sys.executable, __file__, name], timeout=45).returncode, flush=True)
        except subprocess.TimeoutExpired:
            print("  never ended", flush=True)
