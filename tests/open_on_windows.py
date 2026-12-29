"""Opens the game on Windows the way a player does, looks at it, and closes it again.

    python tests/open_on_windows.py

Not part of the normal tests, because it needs Windows, a screen and the internet. It
leaves pictures of the screen in logs/.
"""

import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from aegis import launch  # noqa: E402

user32 = ctypes.windll.user32
user32.FindWindowW.restype = ctypes.c_void_p
WM_CLOSE = 0x10
PICTURE = """
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$all = [System.Windows.Forms.SystemInformation]::VirtualScreen
$picture = New-Object System.Drawing.Bitmap $all.Width, $all.Height
[System.Drawing.Graphics]::FromImage($picture).CopyFromScreen($all.Location, [System.Drawing.Point]::Empty, $all.Size)
$picture.Save("{}")
"""


def step(name, done, seconds=60):
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        found = done()
        if found:
            print(f"ok    {name} ({time.monotonic() - start:.1f} s)", flush=True)
            return found
        time.sleep(0.5)
    picture("failed")
    print(f"FAILED {name}\n\n{log()}", flush=True)
    sys.exit(1)


def log() -> str:
    return launch.LOG.read_text(encoding="utf-8", errors="replace") if launch.LOG.exists() else "no log"


def picture(name):
    subprocess.run(["powershell", "-NoProfile", "-Command", PICTURE.replace("{}", str(ROOT / "logs" / f"{name}.png"))])


def open_game():
    start = time.monotonic()
    subprocess.run(["cmd", "/c", launch.STARTER.name], check=True, timeout=1200)
    print(f"the starter was done after {time.monotonic() - start:.1f} s", flush=True)


def copies():
    return [hello for _port, hello in launch.running_copies()]


open_game()
step("the page shows in the game's own window", lambda: "window: showing" in log())
step("one copy is running, with a window", lambda: [hello["window"] for hello in copies()] == [True])
time.sleep(4)
picture("open")
open_game()
time.sleep(3)
step("opening it twice still gives one copy", lambda: len(copies()) == 1)
window = step("the window is called Aegis Quant", lambda: user32.FindWindowW(None, "Aegis Quant"))
user32.PostMessageW(ctypes.c_void_p(window), WM_CLOSE, 0, 0)
step("closing the window stops everything", lambda: not copies(), 20)
open_game()
step("it opens again", lambda: log().count("window: showing") == 2)
user32.PostMessageW(ctypes.c_void_p(step("with a window", lambda: user32.FindWindowW(None, "Aegis Quant"))), WM_CLOSE, 0, 0)
step("and closes again", lambda: not copies(), 20)
print(log()[-3000:])
if "Traceback" in log() or "no taskbar details" in log():
    sys.exit("The log has an error.")
changed = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True).stdout
if changed:
    sys.exit(f"Playing changed files that an update would touch:\n{changed}")
