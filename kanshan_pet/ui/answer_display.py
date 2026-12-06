"""Choose a local answer surface from mode, structure and measured readability."""

from __future__ import annotations

import re
from typing import Literal

Surface = Literal["bubble", "card"]

_FENCE = re.compile(r"^\s{0,3}(?:`{3,}|~{3,})")
_HEADING = re.compile(r"^\s{0,3}#{1,3}\s+")
_LIST = re.compile(r"^\s{0,3}(?:[-*+]\s+|\d+[.)]\s+)")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?$")
_EQUATION = re.compile(r"^\s*[^=\n]+\s=\s?[^=\n]+$")

# Plain-text conversion strips only cosmetic Markdown markers; prose and code
# content are kept verbatim. These run per line and never span line boundaries.
_HEADING_STRIP = re.compile(r"^\s{0,3}#{1,6}\s?(.*)$")
_BLOCKQUOTE = re.compile(r"^\s{0,3}>\s?(.*)$")
_UNORDERED = re.compile(r"^\s{0,3}[-*+]\s+(.*)$")
_ORDERED = re.compile(r"^\s{0,3}\d+[.)]\s+(.*)$")
_HORIZONTAL_RULE = re.compile(r"^\s{0,3}(?:[-*_]\s*){3,}$")
_INLINE_CODE = re.compile(r"`([^`]*)`")
_BOLD = re.compile(r"(\*\*|__)(.+?)\1")
_STRIKE = re.compile(r"~~(.+?)~~")
_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")

PREVIEW_CHAR_LIMIT = 120


def choose_answer_surface(
    text: str,
    *,
    fits_one_bubble_page: bool,
    answer_mode: Literal["fast", "deep"] | None = None,
) -> Surface:
    """Route by the user's chosen mode first, then structure and measured fit."""
    if answer_mode == "fast":
        return "bubble"
    if answer_mode == "deep":
        return "card"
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


def markdown_to_plain_text(text: str) -> str:
    """Render a lightweight plain-text form of an answer's Markdown.

    Only cosmetic markers are removed (headings, emphasis, code fences, links,
    lists, quotes and table syntax); the underlying prose is preserved so a
    short companion bubble stays readable without showing raw Markdown.
    """
    if not text:
        return ""
    out: list[str] = []
    in_fence = False
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            out.append("")
            continue
        if in_fence:
            if _FENCE.match(line):
                in_fence = False
            else:
                out.append(line)
            continue
        if _FENCE.match(line):
            in_fence = True
            continue
        if _HORIZONTAL_RULE.match(line) or _TABLE_RULE.match(line):
            continue
        if line.lstrip().startswith("|"):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            out.append("  ".join(cells))
            continue
        heading = _HEADING_STRIP.match(line)
        if heading:
            line = heading.group(1).strip()
        else:
            quote = _BLOCKQUOTE.match(line)
            unordered = _UNORDERED.match(line)
            ordered = _ORDERED.match(line)
            if quote:
                line = quote.group(1).strip()
            elif unordered:
                line = unordered.group(1).strip()
            elif ordered:
                line = ordered.group(1).strip()
        out.append(_plain_inline(line))
    return "\n".join(out).strip()


def _plain_inline(line: str) -> str:
    line = _IMAGE.sub(lambda match: match.group(1), line)
    line = _LINK.sub(lambda match: match.group(1), line)
    line = _INLINE_CODE.sub(r"\1", line)
    line = _BOLD.sub(r"\2", line)
    line = _STRIKE.sub(r"\1", line)
    return line


def preview_text(text: str, *, limit: int = PREVIEW_CHAR_LIMIT) -> str:
    """Short, readable preview for an answer that does not fit one bubble page."""
    text = text.strip()
    if len(text) <= limit:
        return text
    head = text[:limit]
    best = -1
    for marker in "。！？!?；;":
        best = max(best, head.rfind(marker))
    if best >= limit // 2:
        return head[: best + 1] + "……"
    return head.rstrip() + "……"
