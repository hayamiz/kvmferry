import string

import pytest

from kvmferry.layout import LAYOUTS, Stroke, UnsupportedTextError, normalize, to_strokes
from kvmferry.platform.scancodes import SCANCODES


@pytest.mark.parametrize("layout", LAYOUTS)
def test_every_printable_ascii_character_can_be_typed(layout):
    text = string.ascii_letters + string.digits + string.punctuation + " \t\n"
    assert len(to_strokes(text, layout)) == len(text)


@pytest.mark.parametrize("layout", LAYOUTS)
def test_no_two_characters_share_a_stroke(layout):
    strokes = list(LAYOUTS[layout].values())
    assert len(set(strokes)) == len(strokes)


@pytest.mark.parametrize("layout", LAYOUTS)
def test_every_key_has_a_scan_code(layout):
    assert {stroke.code for stroke in LAYOUTS[layout].values()} <= SCANCODES.keys()


@pytest.mark.parametrize(
    ("layout", "char", "stroke"),
    [
        ("US", "@", Stroke("Digit2", shift=True)),
        ("JP", "@", Stroke("BracketLeft")),
        ("US", "_", Stroke("Minus", shift=True)),
        ("JP", "_", Stroke("IntlRo", shift=True)),
        ("US", ":", Stroke("Semicolon", shift=True)),
        ("JP", ":", Stroke("Quote")),
        ("JP", "]", Stroke("Backslash")),
    ],
)
def test_symbols_depend_on_the_layout(layout, char, stroke):
    assert to_strokes(char, layout) == [stroke]


def test_unsupported_characters_are_reported_with_their_position():
    with pytest.raises(UnsupportedTextError) as caught:
        to_strokes("ls\necho あ", "US")
    assert caught.value.problems == [(2, 6, "あ")]


def test_normalize_uses_one_newline_per_line_ending():
    assert normalize("a\r\nb\rc\n") == "a\nb\nc\n"
