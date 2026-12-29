"""Build the package of KVM Ferry that a release offers for this system.

    uv run --group build python packaging/build.py

The result is dist/kvmferry-<version>-<system>-<processor>.<zip|tar.gz|dmg>.
"""

import shutil
import subprocess
import sys
from pathlib import Path

from kvmferry import __version__
from kvmferry.update import package_name

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"


def main() -> None:
    package = DIST / package_name(__version__)
    if sys.platform == "darwin":
        subprocess.run([ROOT / "packaging" / "build-macos.sh"], check=True)
    else:
        spec = ROOT / "packaging" / "kvmferry.spec"
        command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", spec]
        subprocess.run(command, cwd=ROOT, check=True)
        kind, suffix = ("zip", ".zip") if sys.platform == "win32" else ("gztar", ".tar.gz")
        shutil.make_archive(str(package).removesuffix(suffix), kind, DIST, "kvmferry")
    print(f"{package.relative_to(ROOT)}: {package.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
