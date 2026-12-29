"""Windows backend: SendInput with scan codes, PrintWindow for capture."""

import ctypes
import os
from ctypes import wintypes

import numpy as np

from .base import Backend, KeyboardState, PlatformError, Window, WindowId
from .scancodes import SCANCODES

_SW_RESTORE = 9
_GWL_EXSTYLE = -20
_WS_EX_TOPMOST = 0x8
_WS_EX_TOOLWINDOW = 0x80
_DWMWA_CLOAKED = 14
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_PW_RENDERFULLCONTENT = 2
_INPUT_KEYBOARD = 1
_KEYEVENTF_KEYUP = 0x2
_KEYEVENTF_SCANCODE = 0x8
_VK_CAPITAL = 0x14
_VK_MODIFIERS = (0x10, 0x11, 0x12, 0x5B, 0x5C)  # Shift, Ctrl, Alt, left Win, right Win


class _KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("vk", wintypes.WORD),
        ("scan", wintypes.WORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("extra_info", ctypes.c_size_t),
    ]


class _MouseInput(ctypes.Structure):
    # Never sent, but it is the largest member and sets the size of the union.
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouse_data", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("extra_info", ctypes.c_size_t),
    ]


class _InputUnion(ctypes.Union):
    _fields_ = [("keyboard", _KeyboardInput), ("mouse", _MouseInput)]


class _Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _InputUnion)]


class _BitmapInfoHeader(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("width", wintypes.LONG),
        ("height", wintypes.LONG),
        ("planes", wintypes.WORD),
        ("bit_count", wintypes.WORD),
        ("compression", wintypes.DWORD),
        ("size_image", wintypes.DWORD),
        ("x_pixels_per_meter", wintypes.LONG),
        ("y_pixels_per_meter", wintypes.LONG),
        ("colors_used", wintypes.DWORD),
        ("colors_important", wintypes.DWORD),
    ]


class WindowsBackend(Backend):
    def __init__(self) -> None:
        self._user32 = _load_user32()
        self._gdi32 = _load_gdi32()
        self._kernel32 = _load_kernel32()
        self._dwmapi = ctypes.WinDLL("dwmapi")

    def list_windows(self) -> list[Window]:
        windows = []

        @_ENUM_WINDOWS_PROC
        def visit(hwnd, _):
            if self._is_app_window(hwnd):
                pid = wintypes.DWORD()
                self._user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value != os.getpid():
                    windows.append(
                        Window(
                            id=hwnd,
                            title=self._title(hwnd),
                            app=self._process_name(pid.value),
                            pid=pid.value,
                        )
                    )
            return True

        self._user32.EnumWindows(visit, 0)
        return windows

    def foremost_window(self) -> Window | None:
        for window in self.list_windows():  # EnumWindows goes from front to back.
            topmost = self._user32.GetWindowLongW(window.id, _GWL_EXSTYLE) & _WS_EX_TOPMOST
            if not topmost and not self._user32.IsIconic(window.id):
                return window
        return None

    def active_window(self) -> WindowId | None:
        return self._user32.GetForegroundWindow()

    def activate(self, window: Window) -> None:
        if self._user32.IsIconic(window.id):
            self._user32.ShowWindow(window.id, _SW_RESTORE)
        self._user32.SetForegroundWindow(window.id)

    def capture(self, window: Window) -> np.ndarray:
        if self._user32.IsIconic(window.id):
            raise PlatformError("The target window is minimized.")
        rect = wintypes.RECT()
        if not self._user32.GetWindowRect(window.id, ctypes.byref(rect)):
            raise PlatformError("Cannot capture the target window. Was it closed?")
        width, height = rect.right - rect.left, rect.bottom - rect.top

        header = _BitmapInfoHeader(
            size=ctypes.sizeof(_BitmapInfoHeader),
            width=width,
            height=-height,  # Negative: rows from top to bottom.
            planes=1,
            bit_count=32,
        )
        bits = ctypes.c_void_p()
        context = self._gdi32.CreateCompatibleDC(None)
        bitmap = self._gdi32.CreateDIBSection(
            context, ctypes.byref(header), 0, ctypes.byref(bits), None, 0
        )
        try:
            if not bitmap:
                raise PlatformError(f"Cannot allocate a {width} x {height} bitmap.")
            previous = self._gdi32.SelectObject(context, bitmap)
            # Works for covered windows and for hardware-accelerated browsers.
            printed = self._user32.PrintWindow(window.id, context, _PW_RENDERFULLCONTENT)
            self._gdi32.GdiFlush()
            pixels = np.frombuffer(ctypes.string_at(bits, width * height * 4), np.uint8)
            self._gdi32.SelectObject(context, previous)
        finally:
            if bitmap:
                self._gdi32.DeleteObject(bitmap)
            self._gdi32.DeleteDC(context)
        if not printed:
            raise PlatformError("The target window did not draw itself for the capture.")
        return pixels.reshape(height, width, 4)[:, :, 2::-1].copy()  # BGRX to RGB

    def keyboard_state(self) -> KeyboardState:
        return KeyboardState(
            caps_lock=bool(self._user32.GetKeyState(_VK_CAPITAL) & 1),
            modifier_held=any(self._user32.GetAsyncKeyState(vk) & 0x8000 for vk in _VK_MODIFIERS),
        )

    def press(self, code: str) -> None:
        self._send_key(code, 0)

    def release(self, code: str) -> None:
        self._send_key(code, _KEYEVENTF_KEYUP)

    def _send_key(self, code: str, flags: int) -> None:
        # Consoles in a browser look at the scan code; characters sent with
        # KEYEVENTF_UNICODE have none and would be ignored.
        keyboard = _KeyboardInput(scan=SCANCODES[code], flags=_KEYEVENTF_SCANCODE | flags)
        item = _Input(type=_INPUT_KEYBOARD, union=_InputUnion(keyboard=keyboard))
        if self._user32.SendInput(1, ctypes.byref(item), ctypes.sizeof(item)) != 1:
            raise PlatformError("Windows blocked the key press.")

    def _is_app_window(self, hwnd: int) -> bool:
        if not self._user32.IsWindowVisible(hwnd) or not self._title(hwnd):
            return False
        if self._user32.GetWindowLongW(hwnd, _GWL_EXSTYLE) & _WS_EX_TOOLWINDOW:
            return False
        # Suspended store apps and windows on other virtual desktops are "cloaked".
        cloaked = wintypes.DWORD()
        self._dwmapi.DwmGetWindowAttribute(
            wintypes.HWND(hwnd), _DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
        )
        return not cloaked.value

    def _title(self, hwnd: int) -> str:
        buffer = ctypes.create_unicode_buffer(512)
        self._user32.GetWindowTextW(hwnd, buffer, len(buffer))
        return buffer.value

    def _process_name(self, pid: int) -> str:
        process = self._kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not process:
            return ""
        try:
            buffer = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(len(buffer))
            if not self._kernel32.QueryFullProcessImageNameW(
                process, 0, buffer, ctypes.byref(size)
            ):
                return ""
            return buffer.value.rsplit("\\", 1)[-1]
        finally:
            self._kernel32.CloseHandle(process)


# WINFUNCTYPE and WinDLL exist only on Windows. Without them this module can still be
# imported elsewhere, which lets the tests check the structures.
_ENUM_WINDOWS_PROC = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)(
    wintypes.BOOL, wintypes.HWND, wintypes.LPARAM
)


def _declare(library, signatures: dict[str, tuple]) -> None:
    # Handles are 64-bit pointers; without these ctypes would cut them to 32 bits.
    for name, (result, *arguments) in signatures.items():
        function = getattr(library, name)
        function.restype = result
        function.argtypes = arguments


def _load_user32():
    library = ctypes.WinDLL("user32")
    hwnd = wintypes.HWND
    _declare(
        library,
        {
            "EnumWindows": (wintypes.BOOL, _ENUM_WINDOWS_PROC, wintypes.LPARAM),
            "GetAsyncKeyState": (wintypes.SHORT, ctypes.c_int),
            "GetForegroundWindow": (hwnd,),
            "GetKeyState": (wintypes.SHORT, ctypes.c_int),
            "GetWindowLongW": (wintypes.LONG, hwnd, ctypes.c_int),
            "GetWindowRect": (wintypes.BOOL, hwnd, wintypes.LPRECT),
            "GetWindowTextW": (ctypes.c_int, hwnd, wintypes.LPWSTR, ctypes.c_int),
            "GetWindowThreadProcessId": (wintypes.DWORD, hwnd, wintypes.LPDWORD),
            "IsIconic": (wintypes.BOOL, hwnd),
            "IsWindowVisible": (wintypes.BOOL, hwnd),
            "PrintWindow": (wintypes.BOOL, hwnd, wintypes.HDC, wintypes.UINT),
            "SendInput": (wintypes.UINT, wintypes.UINT, ctypes.POINTER(_Input), ctypes.c_int),
            "SetForegroundWindow": (wintypes.BOOL, hwnd),
            "ShowWindow": (wintypes.BOOL, hwnd, ctypes.c_int),
        },
    )
    return library


def _load_gdi32():
    library = ctypes.WinDLL("gdi32")
    _declare(
        library,
        {
            "CreateCompatibleDC": (wintypes.HDC, wintypes.HDC),
            "CreateDIBSection": (
                wintypes.HBITMAP,
                wintypes.HDC,
                ctypes.POINTER(_BitmapInfoHeader),
                wintypes.UINT,
                ctypes.POINTER(ctypes.c_void_p),
                wintypes.HANDLE,
                wintypes.DWORD,
            ),
            "DeleteDC": (wintypes.BOOL, wintypes.HDC),
            "DeleteObject": (wintypes.BOOL, wintypes.HGDIOBJ),
            "GdiFlush": (wintypes.BOOL,),
            "SelectObject": (wintypes.HGDIOBJ, wintypes.HDC, wintypes.HGDIOBJ),
        },
    )
    return library


def _load_kernel32():
    library = ctypes.WinDLL("kernel32")
    _declare(
        library,
        {
            "CloseHandle": (wintypes.BOOL, wintypes.HANDLE),
            "OpenProcess": (wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD),
            "QueryFullProcessImageNameW": (
                wintypes.BOOL,
                wintypes.HANDLE,
                wintypes.DWORD,
                wintypes.LPWSTR,
                wintypes.LPDWORD,
            ),
        },
    )
    return library
