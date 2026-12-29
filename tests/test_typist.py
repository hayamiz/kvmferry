import threading

import pytest

from kvmferry.layout import UnsupportedTextError
from kvmferry.platform import KeyboardState, Window
from kvmferry.typist import Pace, TypingStopped, type_text

TARGET = Window(id=1, title="console", app="browser", pid=100)
FAST = Pace(key=0, line=0)


class FakeBackend:
    """Records key events. Focus moves to the target as soon as it is asked for."""

    def __init__(self, can_focus=True, lose_focus_after=None, state=None):
        self.events = []
        self.active = 99
        self.can_focus = can_focus
        self.lose_focus_after = lose_focus_after
        self.state = state or KeyboardState(caps_lock=False, modifier_held=False)

    def active_window(self):
        return self.active

    def activate(self, window):
        if self.can_focus:
            self.active = window.id

    def keyboard_state(self):
        return self.state

    def press(self, code):
        self.events.append(f"+{code}")

    def release(self, code):
        self.events.append(f"-{code}")
        if len(self.events) == self.lose_focus_after:
            self.active = 99


@pytest.fixture(autouse=True)
def short_timeouts(monkeypatch):
    for name in ("FOCUS_TIMEOUT", "MODIFIER_TIMEOUT", "FOCUS_SETTLE"):
        monkeypatch.setattr(f"kvmferry.typist.{name}", 0.05)


def run(backend, text, cancel=None, **kwargs):
    type_text(backend, TARGET, text, "US", FAST, cancel or threading.Event(), **kwargs)


def test_shift_is_held_across_consecutive_shifted_characters():
    backend = FakeBackend()
    run(backend, "aBC1")
    assert backend.events == [
        *("+KeyA", "-KeyA", "+ShiftLeft", "+KeyB", "-KeyB", "+KeyC", "-KeyC"),
        *("-ShiftLeft", "+Digit1", "-Digit1"),
    ]


def test_shift_is_released_at_the_end():
    backend = FakeBackend()
    run(backend, "A")
    assert backend.events[-1] == "-ShiftLeft"


def test_progress_counts_characters():
    progress = []
    run(FakeBackend(), "ab\n", on_progress=progress.append)
    assert progress == [1, 2, 3]


def test_typing_stops_when_the_target_loses_the_focus():
    backend = FakeBackend(lose_focus_after=3)  # After "+Shift +A -A".
    with pytest.raises(TypingStopped) as caught:
        run(backend, "ABC")
    assert caught.value.sent == 1
    assert backend.events == ["+ShiftLeft", "+KeyA", "-KeyA", "-ShiftLeft"]


def test_cancel_stops_typing():
    cancel = threading.Event()
    backend = FakeBackend()
    with pytest.raises(TypingStopped) as caught:
        run(backend, "abc", cancel, on_progress=lambda sent: sent == 2 and cancel.set())
    assert caught.value.sent == 2


def test_nothing_is_typed_when_a_character_is_unsupported():
    backend = FakeBackend()
    with pytest.raises(UnsupportedTextError):
        run(backend, "ls あ")
    assert backend.events == []
    assert backend.active == 99


@pytest.mark.parametrize(
    "backend",
    [
        FakeBackend(can_focus=False),
        FakeBackend(state=KeyboardState(caps_lock=True, modifier_held=False)),
        FakeBackend(state=KeyboardState(caps_lock=False, modifier_held=True)),
    ],
    ids=["no focus", "caps lock", "modifier held"],
)
def test_nothing_is_typed_when_the_keyboard_is_not_ready(backend):
    with pytest.raises(TypingStopped) as caught:
        run(backend, "ls")
    assert caught.value.sent == 0
    assert backend.events == []
