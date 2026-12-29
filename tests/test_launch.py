"""Checks for opening and closing the app. The window itself needs a real screen, so it isn't tested here."""

import os
import socket
import subprocess
import sys
import threading
import time

import pytest

from aegis import launch, window


@pytest.fixture
def port(tmp_path, monkeypatch):
    monkeypatch.setattr(launch, "PYTHON", sys.executable)
    monkeypatch.setattr(launch, "LOG", tmp_path / "app.log")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_server_brings_the_window_forward_and_stops_with_it(port):
    asked = threading.Event()
    server = window.Server(port, asked.set)
    assert launch.ask(port, "/api/hello")["window"] is True
    assert launch.ask(port, "/api/show", {}) and asked.wait(5)
    assert launch.ask(port, "/api/quit", {}) is None      # refused: it stops with its window
    server.stop()
    assert server.process.returncode == 0 and launch.is_free(port)


def test_server_starts_again_if_it_stops_by_itself(port):
    server = window.Server(port, lambda: None)
    first = server.process
    server.started -= 60      # it had been running for a while
    first.kill()
    first.wait()
    for _ in range(100):
        if server.process is not first and launch.ask(port, "/api/hello"):
            break
        time.sleep(0.1)
    assert server.process.pid != first.pid and server.process.poll() is None
    server.stop()
    assert launch.is_free(port)


def test_server_stops_when_the_window_crashes(port):
    keeper = subprocess.Popen([sys.executable, "-c", f"""
import os, sys
from pathlib import Path
from aegis import launch, window
launch.PYTHON, launch.LOG = sys.executable, Path({str(launch.LOG)!r})
window.Server({port}, print)
os.kill(os.getpid(), 9)
"""], cwd=launch.ROOT)
    keeper.wait(20)
    for _ in range(50):
        if launch.is_free(port):
            break
        time.sleep(0.1)
    assert launch.is_free(port)


@pytest.mark.skipif(launch.WINDOWS, reason="only a Mac needs this")
def test_python_is_linked_into_the_app_once(tmp_path, monkeypatch):
    link = tmp_path / "Aegis Quant"
    monkeypatch.setattr(launch, "LINK", link)
    launch.link_python()
    made = os.lstat(link).st_ino
    launch.link_python()
    assert os.lstat(link).st_ino == made
    version = subprocess.run([link, "-I", "-S", "-c", "import sys; print(sys.version)"], capture_output=True, text=True)
    assert version.stdout.strip() == sys.version
    os.remove(link)
    link.symlink_to("/nowhere")     # Python was updated or moved
    launch.link_python()
    assert link.exists()


def test_browser_is_used_after_a_window_that_never_opened(tmp_path, monkeypatch):
    monkeypatch.setattr(launch, "OPENING", tmp_path / "opening")
    monkeypatch.setattr(launch, "tell", lambda message: None)
    monkeypatch.setattr(launch.os, "execv", lambda *call: pytest.fail("tried the window again"))
    launch.OPENING.touch()
    launch.open_own_window()
    assert not launch.OPENING.exists()


def test_free_and_taken_ports_are_told_apart(port):
    assert launch.is_free(port) and not launch.answers(port)
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", port))
        taken.listen()
        assert launch.answers(port) and not launch.is_free(port)


def test_a_new_package_is_installed_on_the_next_open(tmp_path, monkeypatch):
    ran = []
    ready = subprocess.CompletedProcess([], 0)
    monkeypatch.setattr(launch, "LOG", tmp_path / "app.log")
    monkeypatch.setattr(launch, "tell", ran.append)
    monkeypatch.setattr(launch, "has", lambda *modules: modules != launch.PACKAGES)
    monkeypatch.setattr(launch.subprocess, "run", lambda command, **_options: ran.append(command) or ready)
    launch.prepare()
    assert ran[0].startswith("Finishing an update")
    assert [command[1:4] for command in ran[1:]] == [["-m", "pip", "install"]]      # .venv itself is kept


def test_every_required_package_is_looked_for():
    wanted = (launch.ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    for name in launch.PACKAGES:
        assert {"webview": "pywebview"}.get(name, name) in wanted


def test_processes_that_share_the_log_add_to_its_end(tmp_path, monkeypatch):
    monkeypatch.setattr(launch, "LOG", tmp_path / "app.log")
    launch.note("before")
    with launch.open_log() as log:
        child = subprocess.Popen([sys.executable, "-c", "import sys\nfor line in sys.stdin: print('child', line.strip(), file=sys.stderr, flush=True); print('ok', flush=True)"],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True)
    for number in range(3):
        child.stdin.write(f"{number}\n")
        child.stdin.flush()
        assert child.stdout.readline().strip() == "ok"
        launch.note(f"parent {number}, which writes rather more than the child does")
    child.communicate()
    lines = launch.LOG.read_text(encoding="utf-8").splitlines()
    assert [" ".join(line.split()[:2]).strip(",") for line in lines] == ["before", "child 0", "parent 0", "child 1", "parent 1", "child 2", "parent 2"]
