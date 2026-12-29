"""Update a copy of the package in dist/ to itself, to check the package and the update.

    uv run python packaging/check_update.py

It needs a display, because the update ends with the start of the application.
"""

import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))

from kvmferry import __version__, update  # noqa: E402
from release_server import serve_release  # noqa: E402


def main() -> None:
    package = ROOT / "dist" / update.package_name(__version__)
    # Not deleted at the end: the application still runs from there.
    folder = Path(tempfile.mkdtemp(prefix="kvmferry-check-")).resolve()
    copy = folder / package.name
    copy.write_bytes(package.read_bytes())
    installed = folder / "installed"
    update._unpack(copy, installed)
    program = update._executable(installed)
    stale = program.parent / "_internal" / "stale"
    if sys.platform == "darwin":
        stale = program.parent.parent / "Resources" / "stale"
    stale.write_text("not in the new version")
    kept = installed / "notes.txt"
    kept.write_text("a file of the user")

    sys.frozen, sys.executable = True, str(program)
    update.__version__ = "0.0.1"
    with serve_release(folder, __version__, copy) as url:
        release = update.find_update(url)
        staging = update.prepare(release, lambda _: None, threading.Event())
    assert stale.exists()
    update.start_finishing(staging)
    # The restarted application deletes the folder when its window is open.
    deadline = time.monotonic() + 120
    while staging.exists():
        if time.monotonic() > deadline:
            error = staging / "error.txt"
            sys.exit(error.read_text() if error.exists() else "The application did not restart.")
        time.sleep(0.5)
    assert not stale.exists()
    assert kept.exists()
    print("The update works.")


if __name__ == "__main__":
    main()
