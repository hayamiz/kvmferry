# KVM Ferry specification

## Purpose

Virtual consoles (iDRAC and similar) accept only key presses and show only pixels. KVM Ferry carries text across in both directions: it types text into the console window, and reads the window back with OCR. It works from outside, on the window of any viewer, and needs nothing on the server or the BMC.

## Technology

| Part | Choice | Reason |
|---|---|---|
| Language | Python 3.11+, run with uv | The OCR stack exists as ready-made packages for all three OSes, and `uv run` starts it without a build on each |
| GUI | PySide6 (Qt Widgets) | Always-on-top windows and a good text editor on all three OSes |
| OCR | RapidOCR (PP-OCRv6 models on ONNX Runtime) | The models ship in the package: no separate installation, works offline, and reads Japanese. Tesseract would have to be installed separately on Windows and macOS |
| Keys, windows, capture | One small backend per OS | Portable input libraries send *characters*, which consoles ignore or garble. A console needs key *positions* |

## Typing

- Keys are named by position (`KeyboardEvent.code`). The chosen layout is the one of the **remote** OS, because the console forwards positions and the remote OS turns them into characters.
- The default layout is JP. **Test layout** types every symbol that is on different keys in the two layouts, without Enter. It then shows the line as it appears with the chosen layout and as it appears if the remote OS has the other one. The user compares the two, because OCR can mix up such symbols.
- Some consoles translate the *character* that the local OS produced instead. For those, choose the layout of the local keyboard.
- Text is checked first. If any character is not on the layout, nothing is sent and the characters are listed with line and column.
- The target is focused, then typing waits 0.2 s. It does not start while a modifier key is held or Caps Lock is on.
- Each key is held for half of the key interval. Shift changes get a slot of half an interval of their own.
- Before every key, the target must still have the focus. Otherwise typing stops, so that the text cannot end up in another window. Shift is always released.
- On macOS, sending or capturing without the needed permission fails with a message. macOS itself would drop the keys silently.
- After a stop, the unsent text is selected in the text box.

| Backend | How a key is sent |
|---|---|
| Windows | `SendInput` with `KEYEVENTF_SCANCODE` |
| macOS | `CGEventPost` with virtual key codes |
| Linux | XTEST with key codes (Linux input code + 8) |

## Reading

- The backend captures the target window itself, not the screen area, so the helper may cover it.

| Backend | How a window is captured |
|---|---|
| Windows | `PrintWindow` with `PW_RENDERFULLCONTENT` |
| macOS | `/usr/sbin/screencapture -l<window id>` |
| Linux | XComposite: the window is redirected off-screen from its first capture until KVM Ferry exits |

- The marked region is stored as fractions of the window and applies to later captures. Marking a region reads the last picture again.
- The OCR returns pieces of text with boxes. Pieces at the same height form a line, and spaces between them are restored from the width of a character cell.
- Accuracy on an 80x25 screen in the VGA font is about 97 % of the characters (`tests/data/console.png`). A 640x400 screen takes about 1 s on a desktop CPU, a full 1920x1072 text screen about 7 s.

## Updates

- Packages are published as GitHub releases, one per system, with a `SHA256SUMS` file. The checksums detect damage; they are not a signature.
- The application asks GitHub for the latest release at every start, in the background, and when the user presses **Check for updates**. At the start, a newer version is announced by a link in the free space next to the tabs, and a failure is not shown. Nothing is downloaded before the user presses the button. Only a version with a higher number is offered, so that an update never goes back.
- The package is downloaded to a hidden folder next to the application. Its checksum must match and the new version must start before anything is replaced.
- The new copy then replaces the files, because Windows does not let a program replace its own. It exchanges only the parts that the package contains. If that fails, it puts the old ones back. In both cases it starts the application, which tells the result and deletes the hidden folder.

## Window

- One window, always on top, with the target at the top, the tabs **Type**, **Read** and **About**, and a status line. It starts small, with a text box of 8 lines, and can be resized.
- The text box under **Type** wraps long lines. Its left margin has a number where a line starts and `↳` where a wrapped line goes on, because only real line breaks are sent as Enter.
- **Fold** hides everything but its own button, which stays where it was, and **Unfold** restores the window's size. A window unfolded at an edge of the screen moves into view, and back to that place when it is folded again.
- **Translucent** switches the window's opacity between 100 % and 60 %.
- The target is by default the foremost window at the moment the button is pressed, leaving out KVM Ferry, minimized windows and always-on-top windows (overlays, panels). It can also be a fixed window from the list, or the window that has the focus 3 seconds after the button is pressed.
- Typing, capturing and OCR run in a background thread. Only one of them runs at a time.
- Settings are not saved between runs.

## Privacy

Text, captures and OCR results stay in memory. On macOS, `screencapture` writes the picture to a private temporary directory, which is deleted right away. Nothing is logged or sent.
