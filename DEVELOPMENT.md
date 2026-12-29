# KVM Ferry development

Code, comments, commit messages and documentation are in English.

## Layout

```
src/kvmferry/
├── __main__.py       # Entry point
├── app.py            # The window (PySide6) and its background workers
├── layout.py         # Text to key positions, for US and JP keyboards
├── typist.py         # Focus, pacing, and stopping when the focus is lost
├── ocr.py            # RapidOCR, and joining its pieces into console lines
├── update.py         # Replacing the installed application with a newer release
└── platform/         # One backend per OS behind platform/base.py
    ├── windows.py    # SendInput, PrintWindow (ctypes)
    ├── macos.py      # Quartz events, Accessibility, screencapture (pyobjc)
    └── x11.py        # XTEST, EWMH, XComposite (python-xlib)
tools/fake_console.*  # A stand-in for a BMC's HTML5 console
packaging/            # PyInstaller configuration, build and release scripts
tests/
```

## Checks

```bash
uv run ruff check && uv run ruff format --check
uv run pytest
```

`tests/test_e2e_x11.py` starts its own virtual display and drives the real window against the fake console in Chrome. It is skipped unless these are installed:

```bash
sudo apt install xvfb openbox x11-xkb-utils libxcb-cursor0   # and google-chrome or chromium
```

Set `KVMFERRY_SCREENSHOTS=<directory>` to save pictures of the window during that test.

The Windows and macOS backends have no automated tests. After changing them, go through "Checking on a real machine" in the README.

## Releases

`__version__` in `src/kvmferry/__init__.py` is the only place that holds the version.

1. Raise `__version__`, and give [NEWS.md](NEWS.md) a section `## v<version> (YYYY-MM-DD)`. The application shows its text to users who update. Commit and push both.
2. Run `./packaging/release.sh`. It checks the repository and runs the tests, asks, and then pushes the tag `v<version>`.
3. GitHub Actions ([release.yml](.github/workflows/release.yml)) tests, builds and checks the package on each system, and makes a draft release with all packages and `SHA256SUMS`.
4. Look at the draft on GitHub and publish it. Only then is it offered as an update.

The workflow also runs without a release when the build files change on `master`, and by hand from the Actions page.

To check the package and the update on your own system (this starts the application):

```bash
uv run --group build python packaging/build.py
uv run python packaging/check_update.py
```

The package contains the license texts of all libraries in `licenses/`. The build stops if a library has none; add it to `packaging/third_party.py`.

## Dependencies

`uv.lock` covers all supported platforms (`tool.uv.required-environments` in `pyproject.toml`). After changing dependencies, run `uv lock` and commit the result.
