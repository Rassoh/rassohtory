"""Opens the game on Windows the way a player does, looks at it, and closes it again.

    python tests/open_on_windows.py

Not part of the normal tests, because it needs Windows, a screen and the internet. It
leaves pictures of the screen in logs/, and prints them too, as base64, for whoever can
only read what it printed.
"""

import base64
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
os.environ["AEGIS_TRACE"] = "10"      # the window's process writes down what it's doing every 10 s

from aegis import launch, window  # noqa: E402

user32 = ctypes.windll.user32
user32.FindWindowW.restype = ctypes.c_void_p
WM_CLOSE = 0x10
PICTURE = """
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$all = [System.Windows.Forms.SystemInformation]::VirtualScreen
$picture = New-Object System.Drawing.Bitmap $all.Width, $all.Height
[System.Drawing.Graphics]::FromImage($picture).CopyFromScreen($all.Location, [System.Drawing.Point]::Empty, $all.Size)
$picture.Save("{}.png")
$small = New-Object System.Drawing.Bitmap $picture, 960, ([int](960 * $all.Height / $all.Width))
$small.Save("{}.jpg", [System.Drawing.Imaging.ImageFormat]::Jpeg)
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
    print(f"FAILED {name}\n\n{log()}\n\nWhat the threads were doing:\n{read(window.TRACE)[-6000:]}", flush=True)
    sys.exit(1)


def read(path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.exists() else f"there is no {path.name}"


def log() -> str:
    return read(launch.LOG)


def picture(name):
    path = ROOT / "logs" / name
    subprocess.run(["powershell", "-NoProfile", "-Command", PICTURE.replace("{}", str(path))])
    small = path.with_suffix(".jpg")
    if small.exists():
        print(f"BEGIN PICTURE {name}\n{base64.encodebytes(small.read_bytes()).decode()}END PICTURE", flush=True)


def open_game():
    start = time.monotonic()
    subprocess.run(["cmd", "/c", launch.STARTER.name], check=True, timeout=1200)
    print(f"the starter was done after {time.monotonic() - start:.1f} s", flush=True)


def find_window():
    return ctypes.c_void_p(step("there is a window called Aegis Quant", lambda: user32.FindWindowW(None, "Aegis Quant")))


def close_window():
    user32.PostMessageW(find_window(), WM_CLOSE, 0, 0)


def fits() -> bool:
    """Whether all of the window is on the screen, above the taskbar."""
    place, room = wintypes.RECT(), wintypes.RECT()
    user32.GetWindowRect(find_window(), ctypes.byref(place))
    user32.SystemParametersInfoW(0x30, 0, ctypes.byref(room), 0)
    print(f"the window is at {place.left, place.top, place.right, place.bottom}, in a room of {room.left, room.top, room.right, room.bottom}")
    return room.left <= place.left and room.top <= place.top and place.right <= room.right and place.bottom <= room.bottom


def copies():
    return [hello for _port, hello in launch.running_copies()]


def left_behind() -> bool:
    return "pythonw" in subprocess.run(["tasklist", "/fi", "imagename eq pythonw.exe"], capture_output=True, text=True).stdout


open_game()
step("the page shows in the game's own window", lambda: "window: showing" in log())
step("the page answers", lambda: "window: the page is in" in log(), 20)
step("one copy is running, with a window", lambda: [hello["window"] for hello in copies()] == [True])
step("the whole window is on the screen", fits, 3)
time.sleep(4)
picture("open")
open_game()
time.sleep(3)
step("opening it twice still gives one copy", lambda: len(copies()) == 1)
close_window()
step("closing the window stops everything", lambda: not copies() and not left_behind(), 20)
open_game()
step("it opens again", lambda: log().count("window: the page is in") == 2)
close_window()
step("and closes again", lambda: not copies() and not left_behind(), 20)
print(log()[-3000:])
if "Traceback" in log() or "no taskbar details" in log():
    sys.exit("The log has an error.")
changed = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True).stdout
if changed:
    sys.exit(f"Playing changed files that an update would touch:\n{changed}")
