"""Opens the game without Terminal. Run by "Aegis Quant.app", or on Windows by STARTER.

Uses only the standard library, because nothing may be installed yet. It sets up
.venv if needed, then turns into the game's own window (see window.py). If that
can't be used, it opens the game in a browser window instead.

On Windows the starter opens a black console window. Setting up happens there, where it
can say what it's doing. Then the game carries on in a process without a console.
"""

import json
import os
import socket
import subprocess
import sys
import sysconfig
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

WINDOWS = sys.platform == "win32"
ROOT = Path(__file__).resolve().parent.parent
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
PYTHONW = PYTHON.with_name("pythonw.exe")      # the same Python, without a console window
STARTER = ROOT / "Aegis Quant for Windows.bat"
PACKAGES = ("flask", "numpy", "pandas", "webview", "jedi") + (("tzdata",) if WINDOWS else ())
LOG = ROOT / "logs" / "app.log"
# Python under this name inside the app, so that macOS sees the app and not Python.
LINK = ROOT / "Aegis Quant.app" / "Contents" / "MacOS" / "Aegis Quant"
# There from the moment the window starts until the game shows in it.
OPENING = ROOT / "logs" / "window-opening"
PORTS = range(8765, 8785)
# Keeps helpers from opening console windows of their own.
QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}
# Never send requests for this computer through a proxy.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


# Edge comes with Windows, and can show the game without tabs or an address bar.
EDGE = [Path(os.environ[name], "Microsoft", "Edge", "Application", "msedge.exe")
        for name in ("ProgramFiles(x86)", "ProgramFiles") if name in os.environ]


class LaunchError(Exception):
    pass


def ask(port: int, path: str, body: dict | None = None) -> dict | None:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data,
                                     headers={"Content-Type": "application/json"})
    try:
        with OPENER.open(request, timeout=2) as reply:
            answer = json.load(reply)
    except (OSError, ValueError, urllib.error.URLError):
        return None
    return answer if isinstance(answer, dict) else None


def answers(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.3)     # Windows would take two seconds to say that nobody does
        return probe.connect_ex(("127.0.0.1", port)) == 0


def is_free(port: int) -> bool:
    if not WINDOWS:
        return not answers(port)
    with socket.socket() as probe:     # far quicker there than waiting for no answer on every port
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def has(*modules: str) -> bool:
    test = f"import importlib.util as u, sys; sys.exit(not all(map(u.find_spec, {modules!r})))"
    return PYTHON.exists() and subprocess.run([PYTHON, "-c", test], capture_output=True, **QUIET).returncode == 0


def prepare() -> None:
    if has(*PACKAGES):
        return
    playable = has("flask")
    tell("Finishing an update. This takes about a minute." if playable
         else "Setting up Aegis Quant for the first time. This takes a few minutes." if WINDOWS
         else "Setting up Aegis Quant for the first time. This takes about a minute.")
    steps = []
    if not has():      # there's no .venv, or the Python that it was made with is gone
        steps.append([sys.executable, "-m", "venv", "--clear", str(ROOT / ".venv")])
    steps.append([str(PYTHON), "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")])
    with open_log() as log:
        for step in steps:
            if subprocess.run(step, stdout=log, stderr=log, **QUIET).returncode != 0:
                if playable:
                    return   # probably offline: everything that is already there still works
                raise LaunchError("Setup didn't finish. Check your internet connection, then open the app again.")


def show_open_window() -> bool:
    """Bring the game's window to the front, if this copy of the game already has one."""
    if WINDOWS:     # only the program that was just opened may let another one come forward
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
    return any(hello.get("window") and ask(port, "/api/show", {}) for port, hello in running_copies())


def running_copies():
    for port in PORTS:
        hello = None if is_free(port) else ask(port, "/api/hello")
        if hello and hello.get("app") == "aegis-quant" and hello.get("root") == str(ROOT):
            yield port, hello


def take_port() -> int:
    """Stop servers left over from earlier, then pick a free port.

    One that was started from Terminal refuses to stop, and is left alone.
    """
    for port, _hello in running_copies():
        if ask(port, "/api/quit", {}):
            for _ in range(30):
                if is_free(port):
                    break
                time.sleep(0.1)
    for port in PORTS:
        if is_free(port):
            return port
    raise LaunchError("No free port was found. Restart your computer and try again.")


def start_server(port: int, *options: str, **pipes) -> subprocess.Popen:
    process = subprocess.Popen([str(PYTHON), "-X", "utf8", "-m", "aegis", "--port", str(port), *options],
                               cwd=ROOT, **QUIET, **pipes)
    for _ in range(100):
        if answers(port) and ask(port, "/api/hello"):
            return process
        if process.poll() is not None:
            break
        time.sleep(0.1)
    process.kill()
    raise LaunchError("The game didn't start.")


def open_own_window() -> None:
    """Become the window's process. Comes back only if that isn't possible."""
    if OPENING.exists():
        OPENING.unlink()
        tell("The game's own window didn't open last time, so this time it's in your browser.")
        return
    if not has("webview"):
        return
    if WINDOWS:
        from aegis import window
        OPENING.touch()
        window.main()      # stays until the window is closed
        sys.exit()
    try:
        link_python()
        OPENING.touch()
        os.environ.pop("__PYVENV_LAUNCHER__", None)   # would send Python back to .venv's own copy
        os.execv(LINK, [str(LINK), "-I", "-S", str(ROOT / "aegis" / "window.py")])
    except OSError as error:
        OPENING.unlink(missing_ok=True)
        note(f"window: {error}")


def left_the_console() -> bool:
    """On Windows, carry on in a process without a console. True if this one is done."""
    if not WINDOWS or "--browser" in sys.argv:
        return False
    if Path(sys.executable).stem.lower() != "pythonw":     # opened with STARTER
        prepare()
        subprocess.Popen([str(PYTHONW), "-I", str(ROOT / "aegis" / "launch.py"), "--ready"], cwd=ROOT)
        return True
    if "--ready" not in sys.argv and not has(*PACKAGES):   # opened from the taskbar, after an update
        os.startfile(STARTER)
        return True
    return False


def link_python() -> None:
    target = Path(sys._base_executable).resolve()
    if sysconfig.get_config_var("PYTHONFRAMEWORK"):
        # python.org and Homebrew: bin/python3 only starts this one, which can open windows.
        inner = Path(sys.base_prefix, "Resources", "Python.app", "Contents", "MacOS", "Python")
        target = inner if inner.exists() else target
    if LINK.is_symlink() and os.readlink(LINK) == str(target):
        return
    fresh = LINK.with_name("new-link")
    fresh.unlink(missing_ok=True)
    fresh.symlink_to(target)
    os.replace(fresh, LINK)


def open_in_browser() -> None:
    port = take_port()
    with open_log() as log:
        start_server(port, "--from-app", stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                     start_new_session=True)   # keeps running after this launcher exits
    url = f"http://127.0.0.1:{port}/"
    if WINDOWS:
        edge = next((path for path in EDGE if path.exists()), None)
        if edge:
            subprocess.Popen([str(edge), f"--app={url}"])
        else:
            webbrowser.open(url)
        return
    # Chrome can show the game in its own window, without tabs or an address bar.
    if subprocess.run(["open", "-na", "Google Chrome", "--args", f"--app={url}"],
                      capture_output=True).returncode != 0:
        subprocess.run(["open", url])


def open_log():
    """The log, to add to. Several of the game's processes write in it at the same time.

    Windows forgets that a file was opened with "a" when it's handed to another process,
    which then writes over what the others have added. A file that may only be added to
    keeps that rule wherever it goes.
    """
    if not WINDOWS:
        return open(LOG, "ab", buffering=0)
    import _winapi
    import msvcrt
    add, shared, open_or_create, normal = 0x4, 0x7, 4, 0x80
    handle = _winapi.CreateFile(str(LOG), add, shared, 0, open_or_create, normal, 0)
    return open(msvcrt.open_osfhandle(handle, os.O_APPEND), "ab", buffering=0)


def note(line: str) -> None:
    with open_log() as log:
        log.write(f"{line}\n".encode())


def tell(message: str) -> None:
    if WINDOWS:
        if sys.stdout:
            print(f"\n  {message}\n  This window closes by itself.", flush=True)
        note(message)
        return
    script = "on run argv\ndisplay notification (item 1 of argv) with title \"Aegis Quant\"\nend run"
    subprocess.run(["osascript", "-e", script, message], capture_output=True)


def alert(message: str) -> None:
    if WINDOWS:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, "Aegis Quant", 0x10000)     # in front of other windows
        return
    script = "on run argv\ndisplay alert \"Aegis Quant\" message (item 1 of argv)\nend run"
    subprocess.run(["osascript", "-e", script, message], capture_output=True)


def main() -> None:
    os.chdir(ROOT)
    LOG.parent.mkdir(exist_ok=True)
    if show_open_window():
        return
    if LOG.exists() and LOG.stat().st_size > 1_000_000:
        LOG.write_bytes(b"")
    try:
        if left_the_console():
            return
        if "--ready" not in sys.argv:
            prepare()
        if "--browser" not in sys.argv:
            open_own_window()
        open_in_browser()
    except LaunchError as error:
        alert(f"{error}\n\nDetails are in {LOG}.")
        sys.exit(1)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    main()
