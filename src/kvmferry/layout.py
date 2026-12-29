"""Turn text into physical keystrokes for a given keyboard layout.

A virtual console forwards the *position* of a key, not a character, and the
remote OS turns the position into a character with its own keyboard layout.
Keys are therefore named by position here, using the W3C ``KeyboardEvent.code``
names ("KeyA", "Digit2", "BracketLeft", ...). Each platform backend maps these
names to its native key codes.
"""

from dataclasses import dataclass

SHIFT = "ShiftLeft"


@dataclass(frozen=True)
class Stroke:
    """One key press, with or without Shift."""

    code: str
    shift: bool = False


class UnsupportedTextError(ValueError):
    """The text has characters that the keyboard layout cannot type."""

    def __init__(self, problems: list[tuple[int, int, str]]):
        self.problems = problems
        shown = ", ".join(
            f"{char!r} (line {line}, column {column})" for line, column, char in problems[:5]
        )
        more = f" and {len(problems) - 5} more" if len(problems) > 5 else ""
        super().__init__(f"cannot be typed with this keyboard layout: {shown}{more}")


def _common() -> dict[str, Stroke]:
    table = {" ": Stroke("Space"), "\t": Stroke("Tab"), "\n": Stroke("Enter")}
    for char in "abcdefghijklmnopqrstuvwxyz":
        table[char] = Stroke(f"Key{char.upper()}")
        table[char.upper()] = Stroke(f"Key{char.upper()}", shift=True)
    for digit in "0123456789":
        table[digit] = Stroke(f"Digit{digit}")
    return table


def _layout(symbols: dict[str, str], shifted_digits: str) -> dict[str, Stroke]:
    """Build a layout from ``{code: "<plain><shifted>"}`` and Shift+1, Shift+2, ..."""
    table = _common()
    for code, chars in symbols.items():
        for char, shift in zip(chars, (False, True), strict=False):
            # The first key listed wins when two keys give the same character.
            table.setdefault(char, Stroke(code, shift))
    for digit, char in zip("1234567890", shifted_digits, strict=False):
        table.setdefault(char, Stroke(f"Digit{digit}", shift=True))
    return table


LAYOUTS: dict[str, dict[str, Stroke]] = {
    "US": _layout(
        {
            "Backquote": "`~",
            "Minus": "-_",
            "Equal": "=+",
            "BracketLeft": "[{",
            "BracketRight": "]}",
            "Backslash": "\\|",
            "Semicolon": ";:",
            "Quote": "'\"",
            "Comma": ",<",
            "Period": ".>",
            "Slash": "/?",
        },
        "!@#$%^&*()",
    ),
    # JIS 106/109 keys. The key right of BracketRight reports the code "Backslash"
    # although it types "]"; the two extra keys are IntlYen and IntlRo.
    "JP": _layout(
        {
            "Minus": "-=",
            "Equal": "^~",
            "IntlYen": "\\|",
            "BracketLeft": "@`",
            "BracketRight": "[{",
            "Semicolon": ";+",
            "Quote": ":*",
            "Backslash": "]}",
            "Comma": ",<",
            "Period": ".>",
            "Slash": "/?",
            "IntlRo": "\\_",
        },
        "!\"#$%&'()",
    ),
}


# Every symbol that is on another key in the other layout. The "#" is the same in both and
# makes the line a comment for a shell. "`" and "~" come last, because the US key for them
# can switch the input method of a Japanese system.
LAYOUT_TEST = "# \"&'()*+:=@[\\]^_{|}`~"


def normalize(text: str) -> str:
    """Use a single newline character for every line ending."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def to_strokes(text: str, layout: str) -> list[Stroke]:
    """Return one stroke per character, or raise UnsupportedTextError.

    The text must already be normalized, so that stroke N is character N.
    """
    table = LAYOUTS[layout]
    problems = []
    line, column = 1, 1
    for char in text:
        if char not in table:
            problems.append((line, column, char))
        if char == "\n":
            line, column = line + 1, 1
        else:
            column += 1
    if problems:
        raise UnsupportedTextError(problems)
    return [table[char] for char in text]


def misread(text: str, typed: str, remote: str) -> str:
    """Return what appears if text typed for one layout meets a remote OS with another one."""
    characters = {stroke: char for char, stroke in LAYOUTS[remote].items()}
    # Keys that the remote layout does not have give nothing.
    return "".join(characters.get(stroke, "") for stroke in to_strokes(text, typed))
