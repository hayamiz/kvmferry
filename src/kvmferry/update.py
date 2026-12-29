"""Replace the installed application with a newer release from GitHub.

The new version is downloaded next to the installed one and checked before anything
changes. Windows does not let a program replace its own files, so the new copy does it
after this one has quit ("finish"), and then starts the application again.
"""

import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import requests

from . import APP_NAME, __version__

LATEST_RELEASE = "https://api.github.com/repos/hayamiz/kvmferry/releases/latest"
CHECKSUMS = "SHA256SUMS"
TIMEOUT = 15  # Seconds without any answer.
STAGING_PREFIX = ".kvmferry-update-"
_ERROR_FILE = "error.txt"


class UpdateError(RuntimeError):
    """The update failed and the installed version is unchanged. Shown to the user as is."""


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    package: str
    package_url: str
    checksums_url: str


def package_name(version: str) -> str:
    """Return the file name of the package for this system."""
    system, suffix = {
        "win32": ("windows", "zip"),
        "darwin": ("macos", "dmg"),
    }.get(sys.platform, ("linux", "tar.gz"))
    machine = platform.machine().lower().replace("amd64", "x86_64")
    return f"kvmferry-{version}-{system}-{machine}.{suffix}"


def find_update(url: str = LATEST_RELEASE) -> Release | None:
    """Return the latest release if it is newer than this version."""
    try:
        response = requests.get(url, timeout=TIMEOUT)
        if response.status_code == 404:
            return None  # Nothing was released yet.
        response.raise_for_status()
        release = response.json()
    except requests.RequestException as exc:
        raise _network_error(exc) from exc
    version = release["tag_name"].removeprefix("v")
    if _numbers(version) <= _numbers(__version__):
        return None
    package = package_name(version)
    urls = {asset["name"]: asset["browser_download_url"] for asset in release["assets"]}
    if package not in urls or CHECKSUMS not in urls:
        raise UpdateError(f"Version {version} has no package for this system ({package}).")
    return Release(version, release["body"] or "", package, urls[package], urls[CHECKSUMS])


def prepare(release: Release, progress: Callable[[int], None], cancelled: threading.Event) -> Path:
    """Download and check the release. Return the folder to pass to start_finishing."""
    root = _installation_root()
    try:
        staging = Path(tempfile.mkdtemp(prefix=STAGING_PREFIX, dir=root))
    except OSError as exc:
        raise UpdateError(
            f"Cannot write to {root} ({exc.strerror}). "
            f"Move {APP_NAME} to a folder that you can change, and start it from there."
        ) from exc
    try:
        package = staging / release.package
        _download(release, package, progress, cancelled)
        new = staging / "new"
        _unpack(package, new)
        package.unlink()
        # The copy in "new" runs while it moves the files in "ready" into place.
        shutil.copytree(new, staging / "ready", symlinks=True)
        command = [_executable(new), "--version"]
        if subprocess.run(command, env=_clean_environment(), timeout=120).returncode:
            raise UpdateError(f"Version {release.version} does not start on this system.")
    except BaseException as exc:
        shutil.rmtree(staging, ignore_errors=True)
        if isinstance(
            exc, OSError | subprocess.SubprocessError | tarfile.TarError | zipfile.BadZipFile
        ):
            raise UpdateError(f"Cannot prepare the new version: {exc}") from exc
        raise
    return staging


def start_finishing(staging: Path) -> None:
    """Start the new copy, which takes over. This process must quit right after."""
    _spawn([_executable(staging / "new"), "--finish-update", staging], staging)


def finish(staging: Path) -> int:
    """Move the new files into place and start the application. Runs in the new copy."""
    root = staging.parent
    try:
        _replace(root, staging)
    except OSError as exc:
        (staging / _ERROR_FILE).write_text(str(exc), "utf-8")
    _start_application(root, staging)
    return 0


def outcome(staging: Path) -> str:
    """Tell how the update ended, and remove what it left. Runs in the restarted application."""
    error = staging / _ERROR_FILE
    message = f"Updated to version {__version__}."
    if error.exists():
        message = f"The update failed: {error.read_text('utf-8')}"
    # Delete nothing but our own folder, whatever the command line says.
    if staging.name.startswith(STAGING_PREFIX) and staging.parent == _installation_root():
        threading.Thread(target=_remove, args=(staging,), daemon=True).start()
    return message


def _numbers(version: str) -> tuple[int, ...]:
    if not re.fullmatch(r"\d+(\.\d+)*", version):
        raise UpdateError(f"Cannot compare with the version {version!r}.")
    return tuple(int(part) for part in version.split("."))


def _network_error(exc: requests.RequestException) -> UpdateError:
    if exc.response is not None:
        return UpdateError(f"GitHub answered with the error {exc.response.status_code}.")
    return UpdateError("Cannot reach GitHub. Check the network connection.")


def _installation_root() -> Path:
    """Return the folder that holds the files of the application."""
    if not getattr(sys, "frozen", False):
        raise UpdateError("This copy runs from the source code. Update it with git pull.")
    executable = Path(sys.executable).resolve()
    # <root>/KVM Ferry.app/Contents/MacOS/kvmferry, or <root>/kvmferry
    return executable.parents[3 if sys.platform == "darwin" else 0]


def _executable(root: Path) -> Path:
    if sys.platform == "darwin":
        return root / f"{APP_NAME}.app" / "Contents" / "MacOS" / "kvmferry"
    return root / ("kvmferry.exe" if sys.platform == "win32" else "kvmferry")


def _download(
    release: Release, target: Path, progress: Callable[[int], None], cancelled: threading.Event
) -> None:
    digest = hashlib.sha256()
    try:
        response = requests.get(release.checksums_url, timeout=TIMEOUT)
        response.raise_for_status()
        checksums = dict(reversed(line.split()) for line in response.text.splitlines())
        with (
            requests.get(release.package_url, timeout=TIMEOUT, stream=True) as response,
            target.open("wb") as file,
        ):
            response.raise_for_status()
            size = int(response.headers.get("Content-Length", 0))
            for chunk in response.iter_content(1 << 20):
                if cancelled.is_set():
                    raise UpdateError("Stopped.")
                file.write(chunk)
                digest.update(chunk)
                if size:
                    progress(100 * file.tell() // size)
    except requests.RequestException as exc:
        raise _network_error(exc) from exc
    if checksums.get(release.package) != digest.hexdigest():
        raise UpdateError("The download is damaged: its checksum is wrong. Try again.")


def _unpack(package: Path, target: Path) -> None:
    """Put the files of the application directly into the target folder."""
    if package.suffix == ".dmg":
        _unpack_disk_image(package, target)
        return
    folder = package.parent / "unpacked"
    if package.suffix == ".zip":
        with zipfile.ZipFile(package) as archive:
            archive.extractall(folder)
    else:
        with tarfile.open(package) as archive:
            archive.extractall(folder, filter="data")
    (folder / "kvmferry").rename(target)
    folder.rmdir()


def _unpack_disk_image(package: Path, target: Path) -> None:
    volume = package.parent / "volume"
    volume.mkdir()
    attach = ["/usr/bin/hdiutil", "attach", "-quiet", "-nobrowse", "-readonly"]
    subprocess.run([*attach, "-mountpoint", volume, package], check=True)
    try:
        application = f"{APP_NAME}.app"
        subprocess.run(["/usr/bin/ditto", volume / application, target / application], check=True)
    finally:
        subprocess.run(["/usr/bin/hdiutil", "detach", "-quiet", "-force", volume], check=True)
    volume.rmdir()


def _replace(root: Path, staging: Path) -> None:
    """Exchange the parts of the application, or none of them. Other files stay as they are."""
    old = staging / "old"
    old.mkdir()
    undo: list[tuple[Path, Path]] = []
    try:
        for part in sorted((staging / "ready").iterdir()):
            installed = root / part.name
            if installed.exists():
                _move(installed, old / part.name)
                undo.append((old / part.name, installed))
            _move(part, installed)
            undo.append((installed, part))
    except OSError:
        for source, target in reversed(undo):
            _move(source, target)
        raise


def _move(source: Path, target: Path, patience: float = 60.0) -> None:
    """Rename. On Windows, wait until the program that runs from the source has quit."""
    deadline = time.monotonic() + patience
    while True:
        try:
            source.rename(target)
            return
        except PermissionError:
            if sys.platform != "win32" or time.monotonic() > deadline:
                raise
            time.sleep(0.5)


def _start_application(root: Path, staging: Path) -> None:
    arguments = ["--after-update", staging]
    if sys.platform == "darwin":
        # Started by "open", the application has its own permissions, not those of this process.
        _spawn(["/usr/bin/open", "-n", root / f"{APP_NAME}.app", "--args", *arguments], root)
    else:
        _spawn([_executable(root), *arguments], root)


def _spawn(command: list[Path | str], folder: Path) -> None:
    options = {"start_new_session": True}
    if sys.platform == "win32":
        options = {"creationflags": subprocess.DETACHED_PROCESS}
    subprocess.Popen(
        command,
        cwd=folder,
        env=_clean_environment(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **options,
    )


def _clean_environment() -> dict[str, str]:
    """Return the environment without what PyInstaller set for this process."""
    environment = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    original = environment.pop("LD_LIBRARY_PATH_ORIG", None)
    environment.pop("LD_LIBRARY_PATH", None)
    if original:
        environment["LD_LIBRARY_PATH"] = original
    return environment


def _remove(staging: Path) -> None:
    for _ in range(60):  # On Windows, the copy that did the update may still be running.
        shutil.rmtree(staging, ignore_errors=True)
        if not staging.exists():
            return
        time.sleep(0.5)
