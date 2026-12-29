"""Send text to a window as keystrokes, at a pace a virtual console can follow."""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from .layout import SHIFT, to_strokes
from .platform import Backend, Window

# How long to wait for the OS to move the focus, and for held modifiers to be let go.
FOCUS_TIMEOUT = 2.0
MODIFIER_TIMEOUT = 2.0
# Consoles drop the first keys when they arrive right after the focus change.
FOCUS_SETTLE = 0.2


@dataclass(frozen=True)
class Pace:
    """Delays in seconds."""

    # From one key to the next. Half of it is spent with the key held down.
    key: float = 0.03
    # Extra wait after Enter, while the remote side runs the line.
    line: float = 0.2


class TypingStopped(Exception):
    """Typing ended early. ``sent`` characters had been typed by then."""

    def __init__(self, reason: str, sent: int):
        super().__init__(reason)
        self.sent = sent


def type_text(
    backend: Backend,
    window: Window,
    text: str,
    layout: str,
    pace: Pace,
    cancel: threading.Event,
    on_progress: Callable[[int], None] = lambda sent: None,
) -> None:
    """Focus the window and type the (normalized) text into it.

    Raises UnsupportedTextError before typing anything if a character is not on
    the layout, and TypingStopped if it is cancelled or the window loses the focus:
    the rest of the text must not end up in another window.
    """
    strokes = to_strokes(text, layout)
    _focus(backend, window, cancel)
    _check_keyboard(backend, cancel)

    shift_down = False
    try:
        for sent, stroke in enumerate(strokes):
            if cancel.is_set():
                raise TypingStopped("Stopped.", sent)
            if backend.active_window() != window.id:
                raise TypingStopped("Stopped: the target window lost the focus.", sent)
            if stroke.shift != shift_down:
                # Shift gets its own time slot: consoles that sample the keyboard
                # state miss a Shift that changes together with the key.
                (backend.press if stroke.shift else backend.release)(SHIFT)
                shift_down = stroke.shift
                time.sleep(pace.key / 2)
            backend.press(stroke.code)
            try:
                time.sleep(pace.key / 2)
            finally:
                backend.release(stroke.code)
            on_progress(sent + 1)
            time.sleep(pace.key / 2)
            if stroke.code == "Enter":
                cancel.wait(pace.line)
    finally:
        if shift_down:
            backend.release(SHIFT)


def _focus(backend: Backend, window: Window, cancel: threading.Event) -> None:
    if backend.active_window() != window.id:
        backend.activate(window)
        deadline = time.monotonic() + FOCUS_TIMEOUT
        while backend.active_window() != window.id:
            if cancel.is_set():
                raise TypingStopped("Stopped.", 0)
            if time.monotonic() > deadline:
                raise TypingStopped("Could not focus the target window.", 0)
            time.sleep(0.02)
    cancel.wait(FOCUS_SETTLE)


def _check_keyboard(backend: Backend, cancel: threading.Event) -> None:
    deadline = time.monotonic() + MODIFIER_TIMEOUT
    while (state := backend.keyboard_state()).modifier_held:
        if cancel.is_set():
            raise TypingStopped("Stopped.", 0)
        if time.monotonic() > deadline:
            raise TypingStopped("Let go of Shift, Ctrl, Alt and Win/Cmd, then try again.", 0)
        time.sleep(0.02)
    if state.caps_lock:
        raise TypingStopped("Caps Lock is on. Turn it off, then try again.", 0)
