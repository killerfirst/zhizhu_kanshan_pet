"""Build a readable text view from RapidOCR text blocks and their geometry."""

from __future__ import annotations

import math
from collections.abc import Sequence


def _is_cjk(character: str) -> bool:
    codepoint = ord(character)
    return (
        0x3400 <= codepoint <= 0x4DBF
        or 0x4E00 <= codepoint <= 0x9FFF
        or 0xF900 <= codepoint <= 0xFAFF
        or 0x3000 <= codepoint <= 0x303F
        or 0xFF00 <= codepoint <= 0xFFEF
    )


def _validated_blocks(texts, boxes):
    if boxes is None or len(boxes) != len(texts):
        return None

    blocks = []
    try:
        for text, box in zip(texts, boxes, strict=True):
            text = str(text).strip()
            if not text:
                continue
            if len(box) != 4:
                return None
            points = [(float(point[0]), float(point[1])) for point in box]
            if any(not math.isfinite(coordinate) for point in points for coordinate in point):
                return None
            left = min(point[0] for point in points)
            right = max(point[0] for point in points)
            top = min(point[1] for point in points)
            bottom = max(point[1] for point in points)
            if right <= left or bottom <= top:
                return None
            blocks.append((text, left, top, right, bottom))
    except (TypeError, ValueError, IndexError, OverflowError):
        return None

    return blocks or None


def _join_line(blocks) -> str:
    result = ""
    for text, *_ in blocks:
        if result and not (_is_cjk(result[-1]) and _is_cjk(text[0])):
            result += " "
        result += text
    return result


def build_structured_text(
    raw_text: str,
    texts: Sequence[str],
    boxes: Sequence[Sequence[Sequence[float]]] | None,
) -> str:
    """Return visual rows ordered top-to-bottom and left-to-right.

    Invalid or incomplete geometry falls back to the original OCR text. Blocks
    in one row are separated with spaces except where adjacent characters are
    both CJK. Row membership uses vertical overlap to tolerate small baseline
    and height differences.
    """
    try:
        blocks = _validated_blocks(texts, boxes)
    except (TypeError, ValueError, IndexError, OverflowError):
        return raw_text
    if not blocks:
        return raw_text

    ordered = sorted(blocks, key=lambda block: (block[2], block[1]))
    rows = []
    spans = []
    for block in ordered:
        _, _, top, _, bottom = block
        height = bottom - top
        if rows:
            row_top, row_bottom = spans[-1]
            overlap = min(row_bottom, bottom) - max(row_top, top)
            if overlap > 0 and overlap > 0.5 * min(row_bottom - row_top, height):
                rows[-1].append(block)
                spans[-1] = (min(row_top, top), max(row_bottom, bottom))
                continue
        rows.append([block])
        spans.append((top, bottom))

    rows = [sorted(row, key=lambda block: block[1]) for row in rows]
    rendered = [_join_line(row) for row in rows]
    return "\n".join(line for line in rendered if line) or raw_text
