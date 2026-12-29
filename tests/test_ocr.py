import difflib
from pathlib import Path

import cv2

from kvmferry.ocr import Piece, TextReader, arrange

DATA = Path(__file__).parent / "data"


def piece(text, column, row, cell=8):
    return Piece(text, column * cell, row * 16, (column + len(text)) * cell, row * 16 + 14)


def test_arrange_keeps_columns():
    pieces = [piece("eno1", 0, 1), piece("UP", 17, 1), piece("lo", 0, 0), piece("UNKNOWN", 17, 0)]
    assert arrange(pieces) == "lo               UNKNOWN\neno1             UP"


def test_arrange_keeps_indentation():
    assert arrange([piece("key:", 0, 0), piece("value", 2, 1)]) == "key:\n  value"


def test_arrange_separates_touching_pieces():
    assert arrange([piece("ab", 0, 0), piece("cd", 2, 0)]) == "ab cd"


def test_arrange_counts_wide_characters_as_two_columns():
    wide = Piece("日本", 0, 0, 32, 14)
    assert arrange([wide, piece("x", 6, 0)]) == "日本  x"


def test_arrange_ignores_the_character_width_of_a_line_in_another_font():
    banner = Piece("x" * 30, 0, 0, 30 * 5, 14)
    console = [piece("y" * 25, 0, row) for row in (1, 2)]
    assert arrange([banner, *console, piece("z", 10, 3)]).splitlines()[-1] == " " * 10 + "z"


def test_arrange_of_nothing_is_empty():
    assert arrange([]) == ""


def test_reads_a_text_console_in_the_vga_font():
    image = cv2.imread(str(DATA / "console.png"))[:, :, ::-1]
    text = TextReader().read(image)
    expected = (DATA / "console.txt").read_text()
    ratio = difflib.SequenceMatcher(
        None, "".join(expected.split()), "".join(text.split()), autojunk=False
    ).ratio()
    assert ratio > 0.95
    assert "Last login: Tue Dec 29 13:05:11 JST 2026 from 192.168.10.21 on pts/0" in text
    assert "eno1             UP" in text
