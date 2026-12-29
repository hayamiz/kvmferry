"""Operating system backends."""

import sys

from .base import Backend, KeyboardState, PlatformError, Window, WindowId

__all__ = ["Backend", "KeyboardState", "PlatformError", "Window", "WindowId", "create_backend"]


def create_backend() -> Backend:
    """Return the backend for the running OS."""
    if sys.platform == "win32":
        from .windows import WindowsBackend

        return WindowsBackend()
    if sys.platform == "darwin":
        from .macos import MacBackend

        return MacBackend()
    from .x11 import X11Backend

    return X11Backend()
