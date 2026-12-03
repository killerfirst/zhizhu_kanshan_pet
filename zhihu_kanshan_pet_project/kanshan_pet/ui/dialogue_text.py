"""Plain-text grapheme typing and lossless page boundaries."""

from PySide6.QtCore import QTextBoundaryFinder
from PySide6.QtGui import QFontMetrics

_CJK_CLOSING = "、。，．！？：；％）》」』】〕〉］｝…"


def graphemes(text: str) -> tuple[str, ...]:
    """Split on Qt grapheme boundaries, converting UTF-16 offsets to Python indexes."""
    if not text:
        return ()
    offsets = {0: 0}
    offset = 0
    for index, char in enumerate(text, 1):
        offset += len(char.encode("utf-16-le")) // 2
        offsets[offset] = index
    finder = QTextBoundaryFinder(QTextBoundaryFinder.BoundaryType.Grapheme, text)
    finder.toStart()
    start = 0
    result = []
    while (end := finder.toNextBoundary()) >= 0:
        result.append(text[offsets[start] : offsets[end]])
        start = end
    return tuple(result)


def typing_interval_ms(count: int) -> int:
    return max(25, 80 - min(55, (max(1, count) - 1) // 4))


def _line_break_units(text: str, metrics: QFontMetrics, width: int) -> list[str]:
    units: list[str] = []
    for unit in graphemes(text):
        if (
            unit in _CJK_CLOSING
            and units
            and units[-1] not in ("\n", "\r\n")
            and metrics.horizontalAdvance(units[-1] + unit) <= width
        ):
            units[-1] += unit
        else:
            units.append(unit)
    return units


def paginate_text(
    text: str, metrics: QFontMetrics, max_width: int, max_lines: int = 4
) -> tuple[str, ...]:
    """Keep original text intact while bounding rendered lines on each page."""
    if not text:
        return ()
    width = max(1, max_width)
    line_limit = max(1, max_lines)
    pages = []
    page = ""
    line = ""
    lines = 1
    for unit in _line_break_units(text, metrics, width):
        if unit in ("\n", "\r\n"):
            if lines == line_limit:
                page += unit
                pages.append(page)
                page, line, lines = "", "", 1
            else:
                page += unit
                line = ""
                lines += 1
            continue
        if line and metrics.horizontalAdvance(line + unit) > width:
            if lines == line_limit:
                pages.append(page)
                page, lines = "", 1
            else:
                lines += 1
            line = ""
        page += unit
        line += unit
    if page:
        pages.append(page)
    return tuple(pages)


def wrapped_lines(text: str, metrics: QFontMetrics, max_width: int) -> tuple[str, ...]:
    """Render pages with the same grapheme wrapping used for pagination."""
    lines = [""]
    width = max(1, max_width)
    for unit in _line_break_units(text, metrics, width):
        if unit in ("\n", "\r\n"):
            lines.append("")
        elif lines[-1] and metrics.horizontalAdvance(lines[-1] + unit) > width:
            lines.append(unit)
        else:
            lines[-1] += unit
    if text.endswith(("\n", "\r\n")) and len(lines) > 1:
        lines.pop()
    return tuple(lines)
