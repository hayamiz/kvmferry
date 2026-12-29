"""Print the section of NEWS.md about the current version, or fail if it is not ready.

    uv run python packaging/release_notes.py [tag]

With a tag, also check that it names the current version.
"""

import re
import sys
from pathlib import Path

from kvmferry import __version__


def notes(news: str, version: str) -> str:
    heading = rf"^## v{re.escape(version)} \(\d{{4}}-\d\d-\d\d\)$"
    section = re.search(rf"{heading}\n(.*?)(?=^## |\Z)", news, re.MULTILINE | re.DOTALL)
    if not section or not section[1].strip():
        raise SystemExit(f"NEWS.md needs a section '## v{version} (YYYY-MM-DD)' with text.")
    return section[1].strip()


if __name__ == "__main__":
    if sys.argv[1:] and sys.argv[1] != f"v{__version__}":
        raise SystemExit(f"The tag {sys.argv[1]} does not match the version {__version__}.")
    news = Path(__file__).resolve().parent.parent / "NEWS.md"
    print(notes(news.read_text("utf-8"), __version__))
