"""Read console text from an image, keeping its rows and columns."""

import statistics
import threading
import unicodedata
from dataclasses import dataclass

import numpy as np

# RapidOCR shrinks longer images by default, which blurs console fonts.
MAX_SIDE = 8192


@dataclass(frozen=True)
class Piece:
    """A run of text and its bounding box in pixels."""

    text: str
    left: float
    top: float
    right: float
    bottom: float

    @property
    def middle(self) -> float:
        return (self.top + self.bottom) / 2


class TextReader:
    """OCR with the models that ship with RapidOCR. Works offline."""

    def __init__(self) -> None:
        self._engine = None
        self._lock = threading.Lock()

    def read(self, image: np.ndarray) -> str:
        """Return the text in an RGB image. The first call also loads the models."""
        with self._lock:
            if self._engine is None:
                from rapidocr import RapidOCR  # Slow import; keep the start-up fast.

                self._engine = RapidOCR(
                    params={"Global.log_level": "error", "Global.max_side_len": MAX_SIDE}
                )
            # The engine expects BGR. Consoles have no rotated text to classify.
            result = self._engine(image[:, :, ::-1].copy(), use_cls=False)
        if result.boxes is None:
            return ""
        pieces = [
            Piece(text, *np.min(box, axis=0).tolist(), *np.max(box, axis=0).tolist())
            for box, text in zip(result.boxes, result.txts, strict=True)
            if text.strip()
        ]
        return arrange(pieces)


def arrange(pieces: list[Piece]) -> str:
    """Join pieces into lines, with spaces that reproduce the columns on the screen."""
    if not pieces:
        return ""
    # Weighted by length: short pieces are mostly padding, and a single long line in
    # another font (a browser's message bar) must not outvote the console's lines.
    cell = statistics.median(
        width
        for p in pieces
        for width in [(p.right - p.left) / _columns(p.text)] * _columns(p.text)
    )

    def start(piece: Piece) -> float:
        slack = piece.right - piece.left - _columns(piece.text) * cell
        if abs(slack) > 1.5 * cell:
            return piece.left  # Not in the console font.
        return piece.left + slack / 2  # The padding is the same on both sides.

    origin = min(start(p) for p in pieces)
    lines = []
    for row in _rows(pieces):
        line = ""
        for piece in row:
            column = round((start(piece) - origin) / cell)
            gap = column - _columns(line)
            line += " " * (max(gap, 1) if line else max(gap, 0)) + piece.text
        lines.append(line)
    return "\n".join(lines)


def _rows(pieces: list[Piece]) -> list[list[Piece]]:
    rows: list[list[Piece]] = []
    for piece in sorted(pieces, key=lambda p: p.middle):
        # Pieces share a row when the middle of one lies within the other's height.
        if rows and piece.top < rows[-1][0].middle < piece.bottom:
            rows[-1].append(piece)
        else:
            rows.append([piece])
    return [sorted(row, key=lambda p: p.left) for row in rows]


def _columns(text: str) -> int:
    """Return the width in console cells: East Asian wide characters take two."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)
