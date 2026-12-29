"""Command line entry point."""

import argparse
import os
import signal
import socket
import sys

from . import APP_NAME, __version__


def main() -> int:
    parser = argparse.ArgumentParser(prog="kvmferry", description=sys.modules[__package__].__doc__)
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    parser.parse_args()

    if sys.platform.startswith("linux"):
        # Wayland has no way to keep a window on top; through XWayland it works.
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

    from PySide6.QtWidgets import QApplication, QMessageBox

    from .app import MainWindow
    from .platform import PlatformError, create_backend

    app = QApplication(sys.argv[:1])
    app.setApplicationName("kvmferry")
    try:
        window = MainWindow(create_backend())
    except PlatformError as exc:
        QMessageBox.critical(None, APP_NAME, str(exc))
        return 1
    window.show()
    interrupts = _close_on_ctrl_c(window)  # noqa: F841 - must live as long as the event loop.
    return app.exec()


def _close_on_ctrl_c(window):
    """Close the window when Ctrl+C is pressed in the terminal.

    Python handles a signal only when it runs Python code, which it does not while Qt
    waits for events. By default the KeyboardInterrupt would come up at the next event,
    inside PySide6, which crashes. The wakeup socket makes the signal an event of its own.
    """
    from PySide6.QtCore import QSocketNotifier

    receiver, sender = socket.socketpair()
    sender.setblocking(False)
    signal.set_wakeup_fd(sender.fileno())
    signal.signal(signal.SIGINT, lambda *_: None)
    notifier = QSocketNotifier(receiver.fileno(), QSocketNotifier.Type.Read)
    notifier.activated.connect(lambda *_: window.close())
    return notifier, receiver, sender


if __name__ == "__main__":
    sys.exit(main())
