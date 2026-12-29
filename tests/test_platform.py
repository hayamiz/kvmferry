import ctypes

import pytest

from kvmferry.platform import windows


@pytest.mark.skipif(ctypes.sizeof(ctypes.c_void_p) != 8, reason="64-bit sizes")
def test_windows_input_structure_has_the_size_that_sendinput_expects():
    # wintypes.LONG and DWORD are C longs, which are 8 bytes on 64-bit Linux and macOS.
    long_size = ctypes.sizeof(ctypes.c_long)
    if long_size == 4:
        assert ctypes.sizeof(windows._Input) == 40
        assert ctypes.sizeof(windows._BitmapInfoHeader) == 40
    else:
        pytest.skip("C long is not 32 bits here")
