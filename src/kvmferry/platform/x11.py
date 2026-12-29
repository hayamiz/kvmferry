"""Linux backend: EWMH for windows, XTEST for keys, XComposite for capture.

On Wayland it reaches only the windows that run under XWayland.
"""

import os
import time

import numpy as np
from Xlib import X, Xatom, display, error
from Xlib.ext import composite, xtest
from Xlib.protocol import event

from .base import Backend, KeyboardState, PlatformError, Window, WindowId
from .scancodes import SCANCODES

# X11 key codes are Linux input codes + 8. Input codes equal the set 1 scan codes
# except for the keys that only Japanese keyboards have.
KEYCODES = {code: scancode + 8 for code, scancode in SCANCODES.items()} | {
    "IntlRo": 89 + 8,
    "IntlYen": 124 + 8,
}

# How long a window may take to repaint the parts that were covered before it was
# redirected off-screen.
REPAINT_DELAY = 0.3

_ALL_DESKTOPS = 0xFFFFFFFF
_MODIFIERS = X.ShiftMask | X.ControlMask | X.Mod1Mask | X.Mod4Mask


class X11Backend(Backend):
    def __init__(self) -> None:
        try:
            self._display = display.Display()
        except (error.DisplayError, OSError) as exc:
            raise PlatformError(f"Cannot connect to the X server: {exc}") from exc
        for extension in (xtest.extname, composite.extname):
            if not self._display.has_extension(extension):
                raise PlatformError(f"The X server lacks the {extension} extension.")
        self._root = self._display.screen().root
        self._redirected: set[WindowId] = set()

    def problems(self) -> list[str]:
        found = []
        if os.environ.get("XDG_SESSION_TYPE") == "wayland":
            found.append(
                "This is a Wayland session: only windows running under XWayland can be used. "
                "Start the browser with --ozone-platform=x11, or log in to an Xorg session."
            )
        if self._property(self._root, "_NET_CLIENT_LIST", Xatom.WINDOW) is None:
            found.append("The window manager does not list its windows (EWMH is required).")
        return found

    def list_windows(self) -> list[Window]:
        windows = []
        for window_id in self._property(self._root, "_NET_CLIENT_LIST", Xatom.WINDOW) or ():
            window = self._display.create_resource_object("window", window_id)
            try:
                pid = (self._property(window, "_NET_WM_PID", Xatom.CARDINAL) or [0])[0]
                title = self._title(window)
                wm_class = window.get_wm_class()
            except error.XError:
                continue  # Closed while we were looking.
            if pid != os.getpid():
                app = wm_class[1] if wm_class else ""
                windows.append(Window(id=window_id, title=title, app=app, pid=pid))
        return windows

    def foremost_window(self) -> Window | None:
        windows = {window.id: window for window in self.list_windows()}
        back_to_front = self._property(self._root, "_NET_CLIENT_LIST_STACKING", Xatom.WINDOW)
        for window_id in reversed(back_to_front or ()):
            try:
                if window_id in windows and self._is_normal(window_id):
                    return windows[window_id]
            except error.XError:
                continue  # Closed while we were looking.
        return None

    def active_window(self) -> WindowId | None:
        value = self._property(self._root, "_NET_ACTIVE_WINDOW", Xatom.WINDOW)
        return value[0] if value and value[0] else None

    def activate(self, window: Window) -> None:
        # Source indication 2 (a pager acting for the user) is not subject to
        # focus-stealing prevention.
        message = event.ClientMessage(
            window=self._display.create_resource_object("window", window.id),
            client_type=self._display.intern_atom("_NET_ACTIVE_WINDOW"),
            data=(32, [2, X.CurrentTime, 0, 0, 0]),
        )
        mask = X.SubstructureRedirectMask | X.SubstructureNotifyMask
        self._root.send_event(message, event_mask=mask)
        self._display.flush()

    def capture(self, window: Window) -> np.ndarray:
        target = self._display.create_resource_object("window", window.id)
        try:
            if target.get_attributes().map_state != X.IsViewable:
                raise PlatformError("The target window is minimized or hidden.")
            if window.id not in self._redirected:
                # Off-screen storage keeps the parts covered by other windows,
                # such as our own. It ends with our connection to the server.
                target.composite_redirect_window(composite.RedirectAutomatic)
                self._display.sync()
                self._redirected.add(window.id)
                time.sleep(REPAINT_DELAY)
            geometry = target.get_geometry()
            pixmap = target.composite_name_window_pixmap()
            try:
                border = geometry.border_width
                image = pixmap.get_image(
                    border, border, geometry.width, geometry.height, X.ZPixmap, 0xFFFFFFFF
                )
            finally:
                pixmap.free()
        except error.XError as exc:
            raise PlatformError("Cannot capture the target window. Was it closed?") from exc
        if image.depth not in (24, 32):
            raise PlatformError(f"Unsupported color depth: {image.depth}")
        pixels = np.frombuffer(image.data, np.uint8).reshape(geometry.height, geometry.width, 4)
        return pixels[:, :, 2::-1].copy()  # BGRX to RGB

    def keyboard_state(self) -> KeyboardState:
        mask = self._root.query_pointer().mask
        return KeyboardState(
            caps_lock=bool(mask & X.LockMask), modifier_held=bool(mask & _MODIFIERS)
        )

    def press(self, code: str) -> None:
        self._fake_key(X.KeyPress, code)

    def release(self, code: str) -> None:
        self._fake_key(X.KeyRelease, code)

    def _fake_key(self, event_type: int, code: str) -> None:
        xtest.fake_input(self._display, event_type, KEYCODES[code])
        self._display.flush()

    def _is_normal(self, window_id: WindowId) -> bool:
        """Tell whether the window is in view and no panel, desktop or always-on-top window."""
        window = self._display.create_resource_object("window", window_id)
        special = {
            self._display.intern_atom(name)
            for name in (
                "_NET_WM_STATE_HIDDEN",
                "_NET_WM_STATE_ABOVE",
                "_NET_WM_WINDOW_TYPE_DOCK",
                "_NET_WM_WINDOW_TYPE_DESKTOP",
            )
        }
        for name in ("_NET_WM_STATE", "_NET_WM_WINDOW_TYPE"):
            if special.intersection(self._property(window, name, Xatom.ATOM) or ()):
                return False
        # Some window managers keep the windows of other workspaces mapped.
        here = self._property(self._root, "_NET_CURRENT_DESKTOP", Xatom.CARDINAL)
        desktop = self._property(window, "_NET_WM_DESKTOP", Xatom.CARDINAL)
        if here and desktop and desktop[0] not in (here[0], _ALL_DESKTOPS):
            return False
        return window.get_attributes().map_state == X.IsViewable

    def _property(self, window, name: str, kind: int):
        value = window.get_full_property(self._display.intern_atom(name), kind)
        return value.value if value else None

    def _title(self, window) -> str:
        utf8 = self._property(window, "_NET_WM_NAME", self._display.intern_atom("UTF8_STRING"))
        if utf8:
            return utf8.decode("utf-8", "replace")
        legacy = window.get_wm_name()
        return legacy if isinstance(legacy, str) else ""
