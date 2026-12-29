"""macOS backend: Quartz events for keys, Accessibility for focus, screencapture.

Needs two permissions for the app that runs KVM Ferry (the terminal, or KVM Ferry.app):
Accessibility to send keys and move the focus, Screen Recording to see other windows.
"""

import os
import subprocess
import tempfile

import cv2
import numpy as np
import Quartz
from AppKit import NSRunningApplication, NSWorkspace
from ApplicationServices import (
    AXIsProcessTrusted,
    AXIsProcessTrustedWithOptions,
    AXUIElementCopyAttributeValue,
    AXUIElementCreateApplication,
    AXUIElementPerformAction,
    AXUIElementSetAttributeValue,
    kAXErrorSuccess,
    kAXFrontmostAttribute,
    kAXRaiseAction,
    kAXTitleAttribute,
    kAXTrustedCheckOptionPrompt,
    kAXWindowsAttribute,
)

from .. import APP_NAME
from .base import Backend, KeyboardState, PlatformError, Window, WindowId

# Virtual key codes (kVK_* in Carbon's Events.h). They are positions, like scan codes.
KEYCODES: dict[str, int] = {
    "KeyA": 0x00, "KeyS": 0x01, "KeyD": 0x02, "KeyF": 0x03, "KeyH": 0x04, "KeyG": 0x05,
    "KeyZ": 0x06, "KeyX": 0x07, "KeyC": 0x08, "KeyV": 0x09, "KeyB": 0x0B, "KeyQ": 0x0C,
    "KeyW": 0x0D, "KeyE": 0x0E, "KeyR": 0x0F, "KeyY": 0x10, "KeyT": 0x11, "KeyO": 0x1F,
    "KeyU": 0x20, "KeyI": 0x22, "KeyP": 0x23, "KeyL": 0x25, "KeyJ": 0x26, "KeyK": 0x28,
    "KeyN": 0x2D, "KeyM": 0x2E,
    "Digit1": 0x12, "Digit2": 0x13, "Digit3": 0x14, "Digit4": 0x15, "Digit6": 0x16,
    "Digit5": 0x17, "Digit9": 0x19, "Digit7": 0x1A, "Digit8": 0x1C, "Digit0": 0x1D,
    "Equal": 0x18, "Minus": 0x1B, "BracketRight": 0x1E, "BracketLeft": 0x21, "Quote": 0x27,
    "Semicolon": 0x29, "Backslash": 0x2A, "Comma": 0x2B, "Slash": 0x2C, "Period": 0x2F,
    "Backquote": 0x32, "Enter": 0x24, "Tab": 0x30, "Space": 0x31, "ShiftLeft": 0x38,
    "IntlYen": 0x5D, "IntlRo": 0x5E,
}  # fmt: skip

_WHERE = (
    f"in System Settings > Privacy & Security for the application that started {APP_NAME} "
    "(such as Terminal), not for the target. Then restart that application."
)
_NO_ACCESSIBILITY = f"Keys cannot be sent: allow Accessibility {_WHERE}"
_NO_SCREEN_RECORDING = f"The screen cannot be read: allow Screen Recording {_WHERE}"

_MODIFIERS = (
    Quartz.kCGEventFlagMaskShift
    | Quartz.kCGEventFlagMaskControl
    | Quartz.kCGEventFlagMaskAlternate
    | Quartz.kCGEventFlagMaskCommand
)


class MacBackend(Backend):
    def __init__(self) -> None:
        self._shift_down = False

    def problems(self) -> list[str]:
        # Both checks make macOS show its permission dialog the first time.
        found = []
        if not AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True}):
            found.append(_NO_ACCESSIBILITY)
        if not Quartz.CGPreflightScreenCaptureAccess():
            Quartz.CGRequestScreenCaptureAccess()
            found.append(_NO_SCREEN_RECORDING)
        return found

    def list_windows(self) -> list[Window]:
        return [window for window in self._windows_front_to_back() if window.pid != os.getpid()]

    def foremost_window(self) -> Window | None:
        return next(iter(self.list_windows()), None)

    def active_window(self) -> WindowId | None:
        front = NSWorkspace.sharedWorkspace().frontmostApplication()
        if front is None:
            return None
        pid = front.processIdentifier()
        return next((w.id for w in self._windows_front_to_back() if w.pid == pid), None)

    def activate(self, window: Window) -> None:
        application = AXUIElementCreateApplication(window.pid)
        status, elements = AXUIElementCopyAttributeValue(application, kAXWindowsAttribute, None)
        if status == kAXErrorSuccess:
            for element in elements or ():
                _, title = AXUIElementCopyAttributeValue(element, kAXTitleAttribute, None)
                if title == window.title:
                    AXUIElementPerformAction(element, kAXRaiseAction)
                    break
        if (
            AXUIElementSetAttributeValue(application, kAXFrontmostAttribute, True)
            != kAXErrorSuccess
        ):
            running = NSRunningApplication.runningApplicationWithProcessIdentifier_(window.pid)
            if running is None:
                raise PlatformError("The target application is not running any more.")
            running.activateWithOptions_(0)

    def capture(self, window: Window) -> np.ndarray:
        if not Quartz.CGPreflightScreenCaptureAccess():
            raise PlatformError(_NO_SCREEN_RECORDING)
        # The command line tool still captures a covered window by its ID on every macOS
        # version; the C function that did so is gone from the macOS 15 SDK.
        with tempfile.TemporaryDirectory(prefix="kvmferry-") as directory:
            path = os.path.join(directory, "window.png")
            command = ["/usr/sbin/screencapture", "-x", "-o", f"-l{window.id}", path]
            subprocess.run(command, capture_output=True, check=False)
            image = cv2.imread(path) if os.path.exists(path) else None
        if image is None:
            raise PlatformError("Cannot capture the target window. Was it closed?")
        return image[:, :, ::-1].copy()  # BGR to RGB

    def keyboard_state(self) -> KeyboardState:
        flags = Quartz.CGEventSourceFlagsState(Quartz.kCGEventSourceStateHIDSystemState)
        return KeyboardState(
            caps_lock=bool(flags & Quartz.kCGEventFlagMaskAlphaShift),
            modifier_held=bool(flags & _MODIFIERS),
        )

    def press(self, code: str) -> None:
        # Without the permission macOS drops the events and reports no error.
        if not AXIsProcessTrusted():
            raise PlatformError(_NO_ACCESSIBILITY)
        self._post_key(code, True)

    def release(self, code: str) -> None:
        self._post_key(code, False)

    def _post_key(self, code: str, down: bool) -> None:
        if code == "ShiftLeft":
            self._shift_down = down
        event = Quartz.CGEventCreateKeyboardEvent(None, KEYCODES[code], down)
        # Applications read Shift from the flags of each event, not from earlier events.
        Quartz.CGEventSetFlags(event, Quartz.kCGEventFlagMaskShift if self._shift_down else 0)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)

    def _windows_front_to_back(self) -> list[Window]:
        options = (
            Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
        )
        windows = []
        for info in Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID) or ():
            # Layer 0 holds normal windows. Menus, the Dock and our own always-on-top
            # window are on other layers; so are no windows worth typing into.
            if info[Quartz.kCGWindowLayer] != 0 or info[Quartz.kCGWindowBounds]["Height"] < 50:
                continue
            windows.append(
                Window(
                    id=int(info[Quartz.kCGWindowNumber]),
                    title=str(info.get(Quartz.kCGWindowName) or ""),
                    app=str(info.get(Quartz.kCGWindowOwnerName) or ""),
                    pid=int(info[Quartz.kCGWindowOwnerPID]),
                )
            )
        return windows
