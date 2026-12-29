"""Find the license texts of the libraries that go into the package."""

import re
import sysconfig
from importlib import metadata
from pathlib import Path

HERE = Path(__file__).resolve().parent
_LICENSE_FILE = re.compile(r"(LICEN[CS]E|COPYING|NOTICE|MODEL_LICENSES|ThirdPartyNotices)", re.I)
# Qt for Python has no license file in its packages. It is used under the LGPL,
# which refers to the GPL.
_LGPL = [HERE / "licenses" / "LGPL-3.0.txt", HERE / "licenses" / "GPL-3.0.txt"]
# These two leave out the license that the other parts of pyobjc contain.
_PYOBJC = [HERE / "licenses" / "pyobjc.txt"]
_MISSING = {
    "pyside6-essentials": _LGPL,
    "shiboken6": _LGPL,
    "pyobjc-core": _PYOBJC,
    "pyobjc-framework-applicationservices": _PYOBJC,
}


def license_files() -> list[tuple[str, str]]:
    """Return (file, folder in the package) pairs, in the form that PyInstaller takes."""
    found = []
    python = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    if python.exists():
        found.append((str(python), "licenses/python"))
    for name in sorted(_libraries("kvmferry") - {"kvmferry"}):
        files = [
            Path(path.locate())
            for path in metadata.distribution(name).files or ()
            if _LICENSE_FILE.match(path.name) and path.suffix not in {".py", ".pyc", ".xml"}
        ] or _MISSING.get(name)
        if not files:
            raise SystemExit(f"No license text found for {name}. Add it to {__file__}.")
        # Files of the same name go to separate folders.
        for number, file in enumerate(files):
            found.append((str(file), f"licenses/{name}/{number}" if number else f"licenses/{name}"))
    return found


def _libraries(name: str, seen: frozenset[str] = frozenset()) -> set[str]:
    """Return the names of the installed libraries that the given one needs, and its own."""
    name = re.sub(r"[-_.]+", "-", name).lower()
    if name in seen:
        return set()
    try:
        requirements = metadata.requires(name) or []
    except metadata.PackageNotFoundError:
        return set()  # Only needed on other systems.
    result = {name}
    for requirement in requirements:
        if "extra ==" not in requirement:
            needed = re.match(r"[\w.-]+", requirement)[0]
            result |= _libraries(needed, seen | result)
    return result


if __name__ == "__main__":
    for file, folder in license_files():
        print(f"{folder}: {file}")
