"""Command line entry point."""

import argparse
import os
import sys

from . import __version__


def main() -> int:
    parser = argparse.ArgumentParser(prog="kvmferry", description=sys.modules[__package__].__doc__)
    parser.add_argument("--version", action="version", version=f"kvmferry {__version__}")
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
        QMessageBox.critical(None, "kvmferry", str(exc))
        return 1
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
