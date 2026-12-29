import ctypes
from unittest.mock import MagicMock

import pytest

from kvmferry.platform import Window, windows


@pytest.mark.skipif(ctypes.sizeof(ctypes.c_void_p) != 8, reason="64-bit sizes")
def test_windows_input_structure_has_the_size_that_sendinput_expects():
    # wintypes.LONG and DWORD are C longs, which are 8 bytes on 64-bit Linux and macOS.
    long_size = ctypes.sizeof(ctypes.c_long)
    if long_size == 4:
        assert ctypes.sizeof(windows._Input) == 40
        assert ctypes.sizeof(windows._BitmapInfoHeader) == 40
    else:
        pytest.skip("C long is not 32 bits here")


def test_windows_foremost_window_is_neither_minimized_nor_always_on_top():
    backend = object.__new__(windows.WindowsBackend)  # Without the Windows libraries.
    overlay, minimized, console, behind = (
        Window(id=i, title=str(i), app="", pid=i) for i in range(1, 5)
    )
    backend.list_windows = lambda: [overlay, minimized, console, behind]
    backend._user32 = MagicMock()
    backend._user32.GetWindowLongW.side_effect = lambda hwnd, _: 0x8 if hwnd == 1 else 0x100
    backend._user32.IsIconic.side_effect = lambda hwnd: hwnd == 2
    assert backend.foremost_window() == console
