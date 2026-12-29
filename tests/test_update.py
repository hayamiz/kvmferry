"""The update with a small shell script in place of the packaged application.

packaging/check_update.py does the same with a real package.
"""

import shutil
import sys
import threading

import pytest

from kvmferry import update
from release_server import serve_release

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="uses the Linux package")


def make_application(folder, text, exit_code=0):
    (folder / "_internal").mkdir(parents=True)
    (folder / "_internal" / "library").write_text(text)
    program = folder / "kvmferry"
    program.write_text(f"#!/bin/sh\nexit {exit_code}\n")
    program.chmod(0o755)


@pytest.fixture
def installed(tmp_path, monkeypatch):
    root = tmp_path / "installed"
    make_application(root, "old")
    (root / "notes.txt").write_text("a file of the user")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(root / "kvmferry"))
    monkeypatch.setattr(update, "__version__", "1.2.3")
    return root


@pytest.fixture
def release(tmp_path, request):
    version = "1.10.0"
    make_application(tmp_path / "build" / "kvmferry", "new", getattr(request, "param", 0))
    folder = tmp_path / "served"
    folder.mkdir()
    name = update.package_name(version).removesuffix(".tar.gz")
    package = shutil.make_archive(folder / name, "gztar", tmp_path / "build", "kvmferry")
    with serve_release(folder, version, folder / package) as url:
        yield update.find_update(url)


def content(root):
    return {
        str(path.relative_to(root)): path.read_text() for path in root.rglob("*") if path.is_file()
    }


def prepare(release, cancelled=False):
    event = threading.Event()
    if cancelled:
        event.set()
    return update.prepare(release, lambda _: None, event)


@pytest.mark.parametrize(
    ("latest", "current", "newer"),
    [("1.2.3", "1.2.3", False), ("1.2.2", "1.2.3", False), ("1.10.0", "1.9.9", True)],
)
def test_only_a_newer_version_is_an_update(tmp_path, monkeypatch, latest, current, newer):
    monkeypatch.setattr(update, "__version__", current)
    package = tmp_path / update.package_name(latest)
    package.write_text("")
    with serve_release(tmp_path, latest, package) as url:
        found = update.find_update(url)
    assert (found is not None) == newer
    if newer:
        assert (found.version, found.notes) == (latest, "- Something new")


def test_no_release_yet(tmp_path):
    with serve_release(tmp_path, "9.0.0", None) as url:
        assert update.find_update(url + "-missing") is None


def test_a_release_without_a_package_for_this_system_is_reported(tmp_path):
    with (
        serve_release(tmp_path, "999.0.0", None) as url,
        pytest.raises(update.UpdateError, match="no package for this system"),
    ):
        update.find_update(url)


def test_no_connection_is_reported():
    with pytest.raises(update.UpdateError, match="Cannot reach GitHub"):
        update.find_update("http://127.0.0.1:9/latest")


def test_update_replaces_the_application_and_nothing_else(installed, release, monkeypatch):
    started = []
    monkeypatch.setattr(update, "_spawn", lambda command, _: started.append(command))
    percent = []
    staging = update.prepare(release, percent.append, threading.Event())
    assert percent[-1] == 100
    assert content(installed)["_internal/library"] == "old"

    update.start_finishing(staging)
    assert started.pop() == [staging / "new" / "kvmferry", "--finish-update", staging]
    update.finish(staging)
    assert started.pop() == [installed / "kvmferry", "--after-update", staging]
    assert content(installed)["_internal/library"] == "new"

    monkeypatch.setattr(threading.Thread, "start", threading.Thread.run)
    assert update.outcome(staging) == "Updated to version 1.2.3."
    assert content(installed).keys() == {"kvmferry", "_internal/library", "notes.txt"}


@pytest.mark.parametrize("release", [1], indirect=True)
def test_a_version_that_does_not_start_is_not_installed(installed, release):
    before = content(installed)
    with pytest.raises(update.UpdateError, match="does not start"):
        prepare(release)
    assert content(installed) == before


def test_a_damaged_download_is_not_installed(installed, release, tmp_path):
    before = content(installed)
    package = tmp_path / "served" / release.package
    package.write_bytes(package.read_bytes()[:-1])
    with pytest.raises(update.UpdateError, match="checksum"):
        prepare(release)
    assert content(installed) == before


def test_stopping_leaves_nothing_behind(installed, release):
    before = content(installed)
    with pytest.raises(update.UpdateError, match="Stopped"):
        prepare(release, cancelled=True)
    assert content(installed) == before


def test_a_failure_while_replacing_brings_the_old_version_back(installed, release, monkeypatch):
    monkeypatch.setattr(update, "_spawn", lambda *_: None)
    before = content(installed)
    staging = prepare(release)
    move = update._move

    def fail_once(source, target):
        if source == staging / "ready" / "kvmferry":
            monkeypatch.setattr(update, "_move", move)
            raise OSError("disk trouble")
        move(source, target)

    monkeypatch.setattr(update, "_move", fail_once)
    update.finish(staging)
    monkeypatch.setattr(threading.Thread, "start", threading.Thread.run)
    assert update.outcome(staging) == "The update failed: disk trouble"
    assert content(installed) == before


def test_a_copy_that_runs_from_the_source_is_not_replaced(release):
    with pytest.raises(update.UpdateError, match="source code"):
        prepare(release)


def test_outcome_deletes_only_the_folder_of_an_update(installed, tmp_path):
    other = tmp_path / f"{update.STAGING_PREFIX}elsewhere"
    other.mkdir()
    update.outcome(other)
    update.outcome(installed / "_internal")
    assert other.exists()
    assert (installed / "_internal").exists()
