"""The real window against the fake console in Chrome, on a virtual X display.

Skipped unless Xvfb, openbox, setxkbmap, Chrome and libxcb-cursor0 are installed.
"""

import ctypes.util
import difflib
import os
import shutil
import signal
import string
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

CHROME = shutil.which("google-chrome") or shutil.which("chromium")
MISSING = [tool for tool in ("Xvfb", "openbox", "setxkbmap") if not shutil.which(tool)]
if not CHROME:
    MISSING.append("Chrome")


OTHER_WINDOW = """
from PySide6.QtWidgets import QApplication, QLabel
app = QApplication([])
label = QLabel("Another window")
label.resize(400, 300)
label.show()
app.exec()
"""


def _has_xcb_cursor() -> bool:
    try:
        ctypes.CDLL("libxcb-cursor.so.0")
    except OSError:
        return False
    return True


if sys.platform == "linux" and not _has_xcb_cursor():
    MISSING.append("libxcb-cursor0")

pytestmark = pytest.mark.skipif(
    sys.platform != "linux" or bool(MISSING), reason=f"needs Linux with {', '.join(MISSING)}"
)

sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))

ALL_CHARACTERS = string.ascii_letters + string.digits + string.punctuation


def wait_for(condition, timeout=15.0):
    from PySide6.QtWidgets import QApplication

    deadline = time.monotonic() + timeout
    while not (result := condition()):
        assert time.monotonic() < deadline, "timed out"
        if QApplication.instance():
            QApplication.processEvents()
        time.sleep(0.01)
    return result


def screenshot(name):
    from PySide6.QtTest import QTest

    if directory := os.environ.get("KVMFERRY_SCREENSHOTS"):
        QTest.qWait(500)  # Keeps handling events, so that the window gets painted.
        subprocess.run(["import", "-window", "root", f"{directory}/{name}.png"], check=True)


@pytest.fixture(scope="module")
def display():
    read_end, write_end = os.pipe()
    server = subprocess.Popen(
        ["Xvfb", "-displayfd", str(write_end), "-screen", "0", "1280x900x24", "-nolisten", "tcp"],
        pass_fds=[write_end],
        stderr=subprocess.DEVNULL,
    )
    os.close(write_end)
    with os.fdopen(read_end) as pipe:
        name = f":{pipe.readline().strip()}"
    previous = {key: os.environ.get(key) for key in ("DISPLAY", "QT_QPA_PLATFORM")}
    os.environ.update(DISPLAY=name, QT_QPA_PLATFORM="xcb")
    manager = subprocess.Popen(["openbox"], stderr=subprocess.DEVNULL)
    yield name
    manager.terminate()
    server.terminate()
    for key, value in previous.items():
        os.environ.pop(key) if value is None else os.environ.update({key: value})


@pytest.fixture(scope="module")
def window(display):
    from PySide6.QtWidgets import QApplication

    from kvmferry.app import MainWindow
    from kvmferry.platform import create_backend

    app = QApplication.instance() or QApplication([])
    backend = wait_for(lambda: (b := create_backend()) and not b.problems() and b)
    main = MainWindow(backend)
    main.show()
    yield main
    main.close()
    app.processEvents()


@pytest.fixture
def console(display, window, tmp_path, request):
    """A Chrome window with the fake console, chosen as the target."""
    from fake_console import FakeConsole

    layout = getattr(request, "param", "US")
    subprocess.run(["setxkbmap", layout.lower()], check=True)
    server = FakeConsole()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    chrome = subprocess.Popen(
        [
            CHROME,
            f"--app={server.url(layout)}",
            f"--user-data-dir={tmp_path}",
            "--window-position=0,0",
            "--window-size=820,500",
            *("--no-first-run", "--no-sandbox", "--disable-gpu", "--password-store=basic"),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    def choose() -> bool:
        window.refresh_targets()
        index = window.targets.findText("Fake virtual console", _contains())
        window.targets.setCurrentIndex(max(index, 0))
        return index > 0

    wait_for(choose, timeout=30)
    time.sleep(1)  # Let the page draw and start to listen.
    window.layout_choice.setCurrentText(layout)
    window.input.clear()
    window.key_delay.setValue(10)
    yield server
    chrome.terminate()
    chrome.wait()
    server.shutdown()
    server.server_close()


def _contains():
    from PySide6.QtCore import Qt

    return Qt.MatchFlag.MatchContains


def click(button):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


def send(window, text):
    window.input.setPlainText(text)
    click(window.send_button)
    wait_for(lambda: window.send_button.isEnabled(), timeout=30)


@pytest.mark.parametrize("console", ["US", "JP"], indirect=True)
def test_every_character_arrives(window, console):
    text = f"{ALL_CHARACTERS}\necho  two  spaces\n"
    send(window, text)
    assert window.status.text() == f"Sent all {len(text)} characters."
    wait_for(lambda: len(console.typed["byCode"]) >= len(text))
    assert console.typed["byCode"] == text
    # The X server has its own idea of the layout: a check on our tables.
    assert console.typed["byKey"] == text


@pytest.mark.parametrize("console", ["US", "JP"], indirect=True)
def test_layout_test_tells_which_layout_the_console_has(window, console):
    from html import escape

    from kvmferry.layout import LAYOUT_TEST

    remote = window.layout_choice.currentText()
    for chosen in ("US", "JP"):
        console.typed["byCode"] = ""
        window.layout_choice.setCurrentText(chosen)
        click(window.test_button)
        wait_for(lambda: window.test_button.isEnabled(), timeout=30)
        time.sleep(0.3)  # Let the page report the last key.
        seen = console.typed["byCode"].rpartition("#")[2]
        assert (seen == LAYOUT_TEST[1:]) == (chosen == remote)
        verdict = "is right" if chosen == remote else "if you need"
        line = next(x for x in window.status.text().split("<br>") if f"#{escape(seen)}<" in x)
        assert verdict in line and f"<b>{remote}</b>" in line
    screenshot(f"layout-test-{remote}")


def test_reads_what_the_console_shows_under_the_helper(window, console):
    window.move(60, 60)  # Cover the console text with our own window.
    send(window, "ip -br addr show dev eno1\n" * 8 + "systemctl status sshd.service")
    click(window.read_button)
    wait_for(lambda: window.read_button.isEnabled() and window.output.toPlainText(), timeout=60)
    lines = window.output.toPlainText().splitlines()
    for expected in ("Fake virtual console, US keyboard", "systemctl status sshd.service_"):
        assert difflib.get_close_matches(expected, lines, cutoff=0.9), lines
    screenshot("type")
    window.tabs.setCurrentIndex(1)
    screenshot("read")
    window.tabs.setCurrentIndex(0)


def test_stays_on_top_of_the_focused_target(window, console):
    from Xlib import Xatom
    from Xlib.display import Display

    window._backend.activate(window.targets.currentData())
    target = window.targets.currentData().id
    wait_for(lambda: window._backend.active_window() == target)
    root = Display().screen().root
    atom = root.display.get_atom("_NET_CLIENT_LIST_STACKING")
    stacking = root.get_full_property(atom, Xatom.WINDOW).value
    assert stacking[-1] == window.winId()


def test_window_can_be_made_translucent(window):
    click(window.translucent_button)
    assert window.windowOpacity() == pytest.approx(0.6, abs=0.01)
    click(window.translucent_button)
    assert window.windowOpacity() == 1.0


def test_window_folds_to_a_button_and_back(window):
    size = window.size()
    start = window.pos()
    click(window.fold_button)
    wait_for(lambda: window.height() < 50 and window.width() < 200)
    assert window.fold_button.isVisible()
    assert not window.tabs.isVisible()
    assert window.pos() == start
    click(window.fold_button)
    wait_for(lambda: window.size() == size)
    assert window.tabs.isVisible()
    assert window.pos() == start

    # Folded into a corner: it opens inside the screen and goes back to the corner.
    click(window.fold_button)
    window.move(1150, 840)
    corner = wait_for(lambda: window.pos() != start and window.pos())
    click(window.fold_button)
    area = window.windowHandle().screen().availableGeometry()
    wait_for(lambda: window.size() == size and area.contains(window.frameGeometry()))
    click(window.fold_button)
    wait_for(lambda: window.pos() == corner)
    click(window.fold_button)
    window.move(start)
    wait_for(lambda: window.pos() == start)


def test_wrapped_lines_are_told_from_separate_ones(window):
    from PySide6.QtGui import QTextCursor

    def labels():
        return [label for _, label in window.input.rows()]

    window.input.setPlainText("short\n" + "x" * 100 + "\n\nlast")
    wrapped = labels()
    marks = wrapped.count("↳")
    assert marks >= 1
    assert wrapped == ["1", "2", *["↳"] * marks, "3", "4"]

    window.input.setPlainText("\n".join("y" * 100 for _ in range(120)))
    window.input.moveCursor(QTextCursor.MoveOperation.End)
    assert "120" in labels()
    assert "1" not in labels()
    window.input.clear()
    assert labels() == ["1"]


def test_an_update_is_announced_without_disturbing(window, monkeypatch):
    from kvmferry import update

    window.tabs.setCurrentIndex(0)
    window.status.setText("something else")
    size = window.size()
    asked = []

    def offline():
        asked.append(True)
        raise update.UpdateError("Cannot reach GitHub.")

    monkeypatch.setattr(update, "find_update", offline)
    window.look_for_update()
    wait_for(lambda: asked)
    assert not window.update_notice.isVisible()

    release = update.Release("9.8.7", "- Something new", "p", "u", "c")
    monkeypatch.setattr(update, "find_update", lambda: release)
    window.look_for_update()
    assert window.send_button.isEnabled()
    wait_for(window.update_notice.isVisible)
    assert "9.8.7" in window.update_notice.text()
    assert window.tabs.currentIndex() == 0
    assert window.status.text() == "something else"
    assert window.size() == size

    window.update_notice.linkActivated.emit("#")
    assert window.release_notes.isVisible()
    assert window.release_notes.toPlainText() == "- Something new"
    assert window.update_button.text() == "Update to 9.8.7 and restart"
    window.tabs.setCurrentIndex(0)


def test_ctrl_c_in_the_terminal_quits(display, window):
    offline = os.environ | {"HTTPS_PROXY": "http://127.0.0.1:9"}  # Do not ask GitHub.
    app = subprocess.Popen([sys.executable, "-m", "kvmferry"], env=offline)
    try:
        wait_for(lambda: any(w.pid == app.pid for w in window._backend.list_windows()))
        app.send_signal(signal.SIGINT)
        assert app.wait(timeout=10) == 0
    finally:
        app.kill()


def test_typing_stops_when_the_focus_moves_and_resumes_from_there(window, console):
    text = "0123456789" * 10
    window.input.setPlainText(text)
    window.key_delay.setValue(30)
    click(window.send_button)
    wait_for(lambda: len(console.typed["byCode"]) >= 20)
    window.activateWindow()  # As if the user clicked our window.
    wait_for(lambda: window.send_button.isEnabled())
    assert "lost the focus" in window.status.text()
    rest = window.input.textCursor().selectedText()
    assert rest and text.endswith(rest)

    click(window.send_button)
    wait_for(lambda: window.send_button.isEnabled(), timeout=30)
    wait_for(lambda: len(console.typed["byCode"]) >= len(text))
    assert console.typed["byCode"] == text


def test_target_can_be_picked_by_clicking_it(window, console):
    target = window.targets.currentData()
    window.targets.setCurrentIndex(1)
    window.input.setPlainText("uptime")
    click(window.send_button)
    window._backend.activate(target)
    wait_for(lambda: console.typed["byCode"] == "uptime")


def test_foremost_window_is_the_default_target(window, console):
    from kvmferry.app import MainWindow

    target = window.targets.currentData()
    behind = subprocess.Popen([sys.executable, "-c", OTHER_WINDOW])
    try:
        backend = window._backend
        other = wait_for(
            lambda: next((w for w in backend.list_windows() if w.pid == behind.pid), None)
        )
        backend.activate(other)
        wait_for(lambda: backend.foremost_window() == other)
        backend.activate(target)
        wait_for(lambda: backend.foremost_window() == target)
        # Our own window is in front of both, also with the focus.
        window.activateWindow()
        wait_for(window.isActiveWindow)
        assert backend.foremost_window() == target

        window.targets.setCurrentIndex(0)
        assert window.targets.currentText() == "Foremost window (except KVM Ferry)"
        window.refresh_targets()
        assert window.targets.currentIndex() == 0
        window.input.setPlainText("hostname")
        click(window.send_button)
        wait_for(lambda: console.typed["byCode"] == "hostname")
    finally:
        behind.kill()
        behind.wait()
    fresh = MainWindow(window._backend)
    assert fresh.targets.currentIndex() == 0
    assert fresh.layout_choice.currentText() == "JP"
