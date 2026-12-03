"""Choose a local answer surface from structure and measured readability."""

from __future__ import annotations

import re
from typing import Literal

_FENCE = re.compile(r"^\s{0,3}(?:`{3,}|~{3,})")
_HEADING = re.compile(r"^\s{0,3}#{1,3}\s+")
_LIST = re.compile(r"^\s{0,3}(?:[-*+]\s+|\d+[.)]\s+)")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?$")
_EQUATION = re.compile(r"^\s*[^=\n]+\s=\s?[^=\n]+$")


def choose_answer_surface(text: str, *, fits_one_bubble_page: bool) -> Literal["bubble", "card"]:
    """Keep structured answers intact in a card, then use actual bubble fit."""
    lines = text.splitlines()
    if any(_FENCE.match(line) or _HEADING.match(line) for line in lines):
        return "card"
    if any(
        _TABLE_RULE.match(line) and index > 0 and "|" in lines[index - 1]
        for index, line in enumerate(lines)
    ):
        return "card"
    if any(line.strip() in {"$$", r"\[", r"\]"} for line in lines):
        return "card"
    if any(
        not lines[index].strip() and lines[index - 1].strip() and lines[index + 1].strip()
        for index in range(1, len(lines) - 1)
    ):
        return "card"
    if sum(bool(_LIST.match(line)) for line in lines) >= 2:
        return "card"
    if sum(bool(_EQUATION.match(line)) for line in lines) >= 2:
        return "card"
    return "bubble" if fits_one_bubble_page else "card"
