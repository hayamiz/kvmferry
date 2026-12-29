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
└── platform/         # One backend per OS behind platform/base.py
    ├── windows.py    # SendInput, PrintWindow (ctypes)
    ├── macos.py      # Quartz events, Accessibility, screencapture (pyobjc)
    └── x11.py        # XTEST, EWMH, XComposite (python-xlib)
tools/fake_console.*  # A stand-in for a BMC's HTML5 console
packaging/            # PyInstaller configuration, and the script for the macOS disk image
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

## Dependencies

`uv.lock` covers all supported platforms (`tool.uv.required-environments` in `pyproject.toml`). After changing dependencies, run `uv lock` and commit the result.
