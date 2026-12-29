"""What KVM Ferry needs from the operating system."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np

WindowId = int


class PlatformError(RuntimeError):
    """An OS operation failed. The message is shown to the user as is."""


@dataclass(frozen=True)
class Window:
    id: WindowId
    title: str
    app: str
    pid: int


@dataclass(frozen=True)
class KeyboardState:
    caps_lock: bool
    # Any of Shift, Ctrl, Alt, or Win/Cmd is held down.
    modifier_held: bool


class Backend(ABC):
    """Windows, keyboard and screen of one OS.

    ``press`` and ``release`` take KeyboardEvent.code names (see layout.py).
    All methods may be called from a worker thread, one at a time.
    """

    def problems(self) -> list[str]:
        """Return what the user must fix (permissions, session type) before use."""
        return []

    @abstractmethod
    def list_windows(self) -> list[Window]:
        """Return the visible top-level windows of other applications."""

    @abstractmethod
    def foremost_window(self) -> Window | None:
        """Return the listed window in front of the others.

        Minimized windows and always-on-top ones, such as overlays, do not count.
        """

    @abstractmethod
    def active_window(self) -> WindowId | None:
        """Return the window that receives key presses now."""

    @abstractmethod
    def activate(self, window: Window) -> None:
        """Ask the OS to give the window the keyboard focus (may take effect later)."""

    @abstractmethod
    def capture(self, window: Window) -> np.ndarray:
        """Return the window's pixels as a height x width x 3 RGB array."""

    @abstractmethod
    def keyboard_state(self) -> KeyboardState:
        """Return the state of the local keyboard."""

    @abstractmethod
    def press(self, code: str) -> None:
        """Press a key down."""

    @abstractmethod
    def release(self, code: str) -> None:
        """Let a key up."""
