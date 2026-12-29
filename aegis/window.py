"""The game's own window. launch.py turns into this, through the link inside the app.

macOS decides what a program is from the path it was started at. Python started as
"Aegis Quant.app/Contents/MacOS/Aegis Quant" is therefore Aegis Quant, with its icon in
the Dock and its place in Cmd+Tab. The page inside comes from the same local server as
always, which runs as a child of this process and stops with it.

Windows shows that page with WebView2, a part of Edge. There the window itself says what
it is, for its icon in the taskbar.
"""

import faulthandler
import io
import os
import platform
import site
import subprocess
import sys
import threading
import time
import traceback
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
if sys.prefix == sys.base_prefix:     # started through the link, which doesn't know about .venv
    site.addsitedir(str(ROOT / ".venv" / "lib" / f"python{sys.version_info[0]}.{sys.version_info[1]}" / "site-packages"))

from aegis import launch  # noqa: E402

SIZE = (1440, 940)
SMALLEST = (900, 600)
BACKGROUND = "#0a0a0b"
LOAD_SECONDS = 20
SAVE_SECONDS = 2
TRACE = ROOT / "logs" / "threads.txt"
ICON = ROOT / "static" / "shield.ico"     # for Windows. A Mac takes it from the app


class Server:
    """The web server, on one port for as long as the window is open."""

    def __init__(self, port: int, on_show):
        self.port = port
        self.on_show = on_show
        self.closing = False
        self.start()
        threading.Thread(target=self.follow, daemon=True).start()

    def start(self) -> None:
        self.started = time.monotonic()
        with launch.open_log() as log:
            self.process = launch.start_server(self.port, "--in-window", stdin=subprocess.PIPE,
                                               stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8")

    def follow(self) -> None:
        """Pass on what the server says, and start it again if it ever stops by itself."""
        while True:
            for line in self.process.stdout:
                if line.strip() == "show":
                    self.on_show()
                else:
                    launch.note(line.rstrip())
            if self.closing or time.monotonic() - self.started < 10:
                return
            try:
                self.start()
            except launch.LaunchError as error:
                launch.note(f"window: {error}")
                return

    def stop(self) -> None:
        self.closing = True
        self.process.stdin.close()
        try:
            self.process.wait(5)
        except subprocess.TimeoutExpired:
            self.process.kill()


class Page:
    """What the page can call, as window.pywebview.api. See static/js/window.js."""

    def __init__(self):
        self._unsaved = False

    def unsaved(self, waiting):
        self._unsaved = bool(waiting)


class WindowsPage(Page):
    def zoom(self, level):
        """Ctrl with + and -. pywebview switches the browser's own keys off."""
        from System import Action
        self._form.BeginInvoke(Action(lambda: setattr(self._form.webview, "ZoomFactor", float(level))))


class MacPage(Page):
    def zoom(self, level):
        """Cmd with + and -. Browsers do this themselves, but a bare web view doesn't."""
        from PyObjCTools import AppHelper
        AppHelper.callAfter(lambda: self._view.setPageZoom_(float(level)))


def prepare_mac() -> None:
    """Stop macOS from changing what is typed: Python needs straight quotes and plain dashes."""
    from Foundation import NSUserDefaults
    defaults = NSUserDefaults.standardUserDefaults()
    for change in ("QuoteSubstitution", "DashSubstitution", "TextReplacement", "SpellingCorrection"):
        for owner in ("NS", "Web"):
            defaults.setBool_forKey_(False, f"{owner}Automatic{change}Enabled")
    for change in ("PeriodSubstitution", "Capitalization"):
        defaults.setBool_forKey_(False, f"NSAutomatic{change}Enabled")


def dress_mac(window, page: MacPage) -> None:
    import AppKit
    from webview.platforms.cocoa import BrowserView
    page._view = BrowserView.instances[window.uid].webview
    window.native.setAppearance_(AppKit.NSAppearance.appearanceNamed_("NSAppearanceNameDarkAqua"))
    window.native.setFrameAutosaveName_("main")       # opens where it was last closed
    settings = page._view.configuration().preferences()
    settings.setTabFocusesLinks_(True)
    settings.setElementFullscreenEnabled_(True)       # the full screen button on videos


def describe_mac() -> str:
    """Who macOS thinks this is, for the log. It should be the app and not Python."""
    import AppKit
    app = AppKit.NSRunningApplication.currentApplication()
    seen = subprocess.run(["/usr/bin/lsappinfo", "info", "-app", str(os.getpid())], capture_output=True, text=True)
    return (f"window: name={app.localizedName()} id={app.bundleIdentifier()} policy={app.activationPolicy()} "
            f"bundle={AppKit.NSBundle.mainBundle().bundlePath()} macOS={platform.mac_ver()[0]}\n"
            f"{seen.stdout.strip()}")


def prepare_windows() -> None:
    from webview.platforms import winforms
    if not winforms.is_chromium:     # it would use Internet Explorer, which can't show the game
        raise launch.LaunchError("WebView2 isn't installed")


def place_on_windows(window) -> None:
    """In the middle of the main screen and above the taskbar. Windows puts it anywhere, even half off a small screen."""
    from System.Drawing import Rectangle
    from System.Windows.Forms import Screen
    form, room = window.native, Screen.PrimaryScreen.WorkingArea
    width, height = min(form.Width, int(room.Width * 0.95)), min(form.Height, int(room.Height * 0.95))
    form.Bounds = Rectangle(room.X + (room.Width - width) // 2, room.Y + (room.Height - height) // 2, width, height)


def dress_windows(window) -> None:
    """A dark title bar, and a taskbar icon that opens the game again after it's pinned."""
    import ctypes
    from ctypes import wintypes

    ctypes.windll.ole32.CoInitialize(None)
    handle = wintypes.HWND(window.native.Handle.ToInt64())
    dark = ctypes.c_int(1)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, 20, ctypes.byref(dark), 4)

    class Key(ctypes.Structure):
        _fields_ = [("family", ctypes.c_byte * 16), ("number", wintypes.DWORD)]

    class Text(ctypes.Structure):      # a PROPVARIANT that holds a string
        _fields_ = [("kind", ctypes.c_ushort), ("unused", ctypes.c_ushort * 3),
                    ("text", ctypes.c_wchar_p), ("rest", ctypes.c_void_p)]

    def guid(text):
        return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)

    store = ctypes.c_void_p()
    ctypes.OleDLL("shell32").SHGetPropertyStoreForWindow(
        handle, ctypes.byref(guid("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99")), ctypes.byref(store))
    methods = ctypes.cast(ctypes.cast(store, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(methods[2])
    change = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, ctypes.POINTER(Key), ctypes.POINTER(Text))(methods[6])
    details = {2: f'"{launch.PYTHONW}" -I "{ROOT / "aegis" / "launch.py"}"',      # what a pinned icon runs
               3: f"{ICON},0", 4: "Aegis Quant", 5: "AegisQuant"}      # its icon, its name, and which windows are the game
    for number, text in details.items():
        change(store, Key(guid("9f4c2855-9f79-4b39-a8d0-e1d42de1d5f3"), number), Text(31, (0, 0, 0), text, None))
    release(store)


def run(port: int) -> bool:
    """Show the game until its window is closed. False if it never appeared."""
    mac = sys.platform == "darwin"
    if mac:
        prepare_mac()
    elif launch.WINDOWS:
        prepare_windows()
    import webview

    page = MacPage() if mac else WindowsPage() if launch.WINDOWS else Page()
    screen = webview.screens[0]
    window = webview.create_window(
        "Aegis Quant", f"http://127.0.0.1:{port}/", js_api=page, background_color=BACKGROUND,
        width=min(SIZE[0], int(screen.width * 0.95)), height=min(SIZE[1], int(screen.height * 0.9)),
        min_size=SMALLEST, text_select=True, zoomable=True, easy_drag=False)
    failed = threading.Event()
    saved = threading.Event()

    def bring_forward():
        window.restore()
        window.show()

    def closing():
        launch.OPENING.unlink(missing_ok=True)
        if page._unsaved and not saved.is_set():
            threading.Thread(target=save_then_close, daemon=True).start()
            return False     # not yet

    def save_then_close():
        # In a thread, because this waits for ever if the page has stopped answering.
        threading.Thread(target=window.evaluate_js, args=("window.dispatchEvent(new Event('pagehide')); true",), daemon=True).start()
        give_up = time.monotonic() + SAVE_SECONDS
        while page._unsaved and time.monotonic() < give_up:
            time.sleep(0.02)
        saved.set()
        window.destroy()

    def watch():
        if not window.events.loaded.wait(LOAD_SECONDS):
            if not server.closing:
                launch.note("window: the page never loaded")
                failed.set()
                window.destroy()
            return
        launch.OPENING.unlink(missing_ok=True)
        launch.note(f"window: showing, with Python {platform.python_version()}")
        if mac:
            launch.note(describe_mac())
        elif launch.WINDOWS:
            launch.note(f"window: Windows build {sys.getwindowsversion().build}")
            try:
                dress_windows(window)
            except (OSError, AttributeError) as error:      # it only looks a little worse
                launch.note(f"window: no taskbar details, {error!r}")
        launch.note(f"window: the page is in {window.evaluate_js('navigator.userAgent')}")

    window.events.closing += closing
    if mac:
        window.events.before_show += lambda: dress_mac(window, page)
    elif launch.WINDOWS:
        window.events.before_show += lambda: setattr(page, "_form", window.native)
        window.events.before_show += lambda: place_on_windows(window)
    server = Server(port, bring_forward)
    try:
        webview.start(watch, private_mode=False, storage_path=str(ROOT / "logs" / "window"),
                      icon=str(ICON) if launch.WINDOWS else None)
    finally:
        server.stop()
    return not failed.is_set()


def main() -> None:
    os.chdir(ROOT)
    log = launch.open_log()        # an app has no Terminal to complain to
    if launch.WINDOWS:             # and no output of its own at all
        sys.stdout = sys.stderr = io.TextIOWrapper(log, encoding="utf-8", errors="backslashreplace", write_through=True)
    else:
        os.dup2(log.fileno(), sys.stdout.fileno())
        os.dup2(log.fileno(), sys.stderr.fileno())
    if "AEGIS_TRACE" in os.environ:       # what every thread is doing, every few seconds
        faulthandler.dump_traceback_later(float(os.environ["AEGIS_TRACE"]), repeat=True, file=open(TRACE, "w"))
    try:
        shown = run(launch.take_port())
    except Exception:
        traceback.print_exc()
        shown = False
    if not shown:
        launch.OPENING.unlink(missing_ok=True)
        subprocess.run([str(launch.PYTHON), "-m", "aegis.launch", "--browser"], cwd=ROOT, **launch.QUIET)


if __name__ == "__main__":
    main()
