"""The macOS backend with its system libraries replaced, to run on any OS."""

import importlib
import os
import sys
from unittest.mock import MagicMock

import pytest

from kvmferry.platform import PlatformError, Window


@pytest.fixture
def macos(monkeypatch):
    for name in ("Quartz", "AppKit", "ApplicationServices"):
        monkeypatch.setitem(sys.modules, name, MagicMock())
    monkeypatch.delitem(sys.modules, "kvmferry.platform.macos", raising=False)
    module = importlib.import_module("kvmferry.platform.macos")
    yield module
    sys.modules.pop("kvmferry.platform.macos", None)


def test_press_fails_without_the_accessibility_permission(macos):
    macos.AXIsProcessTrusted.return_value = False
    with pytest.raises(PlatformError, match="allow Accessibility"):
        macos.MacBackend().press("KeyA")
    macos.Quartz.CGEventPost.assert_not_called()


def test_press_posts_an_event_with_the_permission(macos):
    macos.AXIsProcessTrusted.return_value = True
    macos.MacBackend().press("KeyA")
    macos.Quartz.CGEventPost.assert_called_once()


def test_capture_fails_without_the_screen_recording_permission(macos):
    macos.Quartz.CGPreflightScreenCaptureAccess.return_value = False
    with pytest.raises(PlatformError, match="allow Screen Recording"):
        macos.MacBackend().capture(Window(id=1, title="", app="", pid=1))


def test_foremost_window_skips_other_layers_and_our_own(macos):
    def info(number, layer, pid):
        return {"id": number, "layer": layer, "pid": pid, "bounds": {"Height": 500}}

    quartz = macos.Quartz
    quartz.kCGWindowNumber, quartz.kCGWindowLayer = "id", "layer"
    quartz.kCGWindowOwnerPID, quartz.kCGWindowBounds = "pid", "bounds"
    quartz.CGWindowListCopyWindowInfo.return_value = [
        info(1, 25, 100),  # The menu bar.
        info(2, 3, os.getpid()),
        info(3, 0, os.getpid()),
        info(4, 0, 200),
        info(5, 0, 300),
    ]
    assert macos.MacBackend().foremost_window().id == 4
