# KVM Ferry

An always-on-top helper for virtual consoles such as iDRAC, iLO or IPMI KVM, where paste and copy do not work.

- **Type** — sends the text in its text box to the target window as keystrokes
- **Read** — captures the target window and turns what it shows into text with OCR
- **Stays on top** — the helper floats above the console, and may cover it: reading still works

Runs on Windows, macOS and Linux (X11). OCR runs on your machine: the text you type or read is neither logged nor sent over the network.

## Installation

You need [uv](https://docs.astral.sh/uv/), which also fetches Python. In a copy of this repository:

```bash
uv run kvmferry
```

The first run downloads about 250 MB of packages (Qt, ONNX Runtime, OpenCV and the OCR models). No other software is needed, except on Linux (see below).

| OS | Requirements |
|---|---|
| Windows | Windows 10 or 11, 64-bit |
| macOS | macOS 14 or later |
| Linux | x86_64 with glibc 2.34 or later, an X11 session, and `libxcb-cursor0` (`sudo apt install libxcb-cursor0`) |

### macOS permissions

macOS asks for two permissions, in **System Settings > Privacy & Security**. Grant both to the application that starts KVM Ferry (Terminal, iTerm, or `KVM Ferry.app`), **not to the browser** that shows the console. Then quit that application and start it again.

- **Accessibility** — to send keys and focus the target window
- **Screen Recording** — to capture the target window and see window titles

### Linux with Wayland

Wayland does not let one application send keys to another. Either log in to an Xorg session, or start the browser that shows the console with `--ozone-platform=x11` (Chrome, Chromium, Edge) so that it runs under XWayland.

## Usage

1. Open the virtual console in a browser and click its screen once, so that it takes the keyboard.
2. In KVM Ferry, leave **Target** at *Foremost window (except KVM Ferry)*: it is the window in front when you press **Send** or **Read screen**. Minimized windows and other always-on-top windows do not count.

To keep using one window, wherever it is, choose it from the list instead (**Refresh** updates the list). With *Window I click within 3 seconds* you click the console after pressing a button.

**Fold** shrinks the window to a single button, so that it does not cover the console. **Unfold** brings it back.

**Translucent** lets you see the console through KVM Ferry. On Linux it works only on a desktop with a compositor.

### Type

Enter the text and press **Send**. KVM Ferry focuses the target and types.

| Setting | Meaning |
|---|---|
| Layout | Keyboard layout set **on the remote server**: JP (default) or US. **Test layout** tells which one is right |
| Key interval | Time per key. Raise it (50–100 ms) if characters get lost or repeated |
| After Enter | Extra wait after each line |
| Enter at the end | Press Enter after the last line |

- **Test layout** types one line of symbols into the target and then shows how the line looks if the chosen layout is right, and how it looks if you need the other one. It sends no Enter, and the line starts with `#`, a comment for a shell. Delete it afterwards (Ctrl+U in a shell). Do not use it in a password field, where you cannot see the symbols.
- Line breaks are sent as Enter: a pasted multi-line text runs line by line. The numbers on the left count these lines. **↳** marks a line that only wraps to fit the window: no Enter is sent there.
- Select a part of the text to send only that part.
- To stop, press **Stop** or click any other window: typing ends as soon as the target loses the focus. The rest stays selected, and **Send** continues from there. If the target is the foremost window, bring the console back to the front first.
- Only ASCII characters can be typed. Text with other characters is refused before anything is sent.
- Turn off your input method (IME) and Caps Lock first.

### Read

Press **Read screen**. Drag over the picture to read only that part; the same part is used the next time, until you press **Whole window**. **Copy** puts the text on the clipboard.

Check the result before you use it. The OCR confuses characters that look alike in console fonts (`1` `l` `I` `|`, `0` `O`) and sometimes drops a space.

## Checking on a real machine

So far only Linux has been tested, on a virtual X display. The steps below check the rest.

**1. With the fake console** (no server needed), on each OS. It behaves like the remote end of a virtual console:

```bash
uv run python tools/fake_console.py
```

Open one of the two printed addresses in Chrome, Edge, Safari or Firefox, choose that window as the target, set **Layout** to match the page, and send this text:

```
abcdefghijklmnopqrstuvwxyz ABCDEFGHIJKLMNOPQRSTUVWXYZ 0123456789
!"#$%&'()*+,-./:;<=>?@[\]^_`{|}~
```

- [ ] The page shows the same text, on the US page and on the JP page
- [ ] Clicking another window while typing stops it, and **Send** continues from there
- [ ] With Caps Lock on, KVM Ferry refuses to type
- [ ] **Read screen** returns the text on the page, also while KVM Ferry covers it
- [ ] KVM Ferry stays above the browser window

**2. With the real console.** At a shell on the server, run `cat > /dev/null` first, so that nothing you send is executed:

- [ ] The two lines above arrive unchanged. **Test layout** names the layout of the page. If symbols differ, switch **Layout**; if characters are missing, raise **Key interval**. Note the values that work
- [ ] A long text (about 1000 characters) arrives without losses
- [ ] **Read screen** on a full text screen gives usable text

## Updating

At every start, KVM Ferry asks GitHub in the background whether there is a newer release. If there is one, a link appears to the right of the tabs. It opens **About**, which shows what is new. **Update to … and restart** downloads and checks the new version and puts it in place of the old one. If anything goes wrong, the old version stays.

Without a connection nothing happens, and everything else works. **Check for updates** under **About** asks again. KVM Ferry makes no other network connections.

This works for a packaged application in a folder that you can write to. If you run KVM Ferry with `uv run`, use `git pull`.

## Building an application

PyInstaller builds a folder that runs without uv or Python. It cannot cross-build, so run this on each OS:

```bash
uv run --group build python packaging/build.py
```

| OS | Application | Package |
|---|---|---|
| Windows | `dist\kvmferry\kvmferry.exe` | `dist\kvmferry-<version>-windows-<processor>.zip` |
| macOS | `dist/KVM Ferry.app` | `dist/kvmferry-<version>-macos-<processor>.dmg` (see below) |
| Linux | `dist/kvmferry/kvmferry` | `dist/kvmferry-<version>-linux-<processor>.tar.gz` |

### macOS installer

On a Mac with uv, build a disk image to install from:

```bash
./packaging/build-macos.sh
open dist/kvmferry-*.dmg
```

The image is made for the processor of the Mac that builds it (Apple silicon or Intel).

1. Drag **KVM Ferry** onto **Applications** in the window that opens, then eject the disk image.
2. Start KVM Ferry from Applications. Allow **Accessibility** and **Screen Recording** for **KVM Ferry** in **System Settings > Privacy & Security**. What you allowed for the terminal does not count here.
3. Quit KVM Ferry and start it again. It shows *Ready.* when both are allowed.

The application has no Apple developer signature, which has two effects:

- **On another Mac**, macOS refuses to open it the first time. Go to **System Settings > Privacy & Security** and press **Open Anyway**.
- **After installing a new build**, the old permissions no longer apply, although the switches still look on. Remove them, then start KVM Ferry and allow both again:

  ```bash
  tccutil reset Accessibility io.github.hayamiz.kvmferry
  tccutil reset ScreenCapture io.github.hayamiz.kvmferry
  ```

To uninstall, run these two commands and move KVM Ferry from Applications to the Trash.

## Known limits

- **Windows**: a console application that runs as administrator accepts keys only if KVM Ferry does too.
- **macOS**: KVM Ferry may not appear above an application in full screen mode. Use a normal window.
- **Minimized windows** cannot be read.
- Special keys (Ctrl+Alt+Del, F keys, ...) are not sent. Use the console's own virtual keyboard.

## Development

See [DEVELOPMENT.md](DEVELOPMENT.md), and [doc/SPEC.md](doc/SPEC.md) for the design.

## License

[MIT](LICENSE). Packages also contain libraries under other licenses; their texts are in the folder `licenses` of the package.
