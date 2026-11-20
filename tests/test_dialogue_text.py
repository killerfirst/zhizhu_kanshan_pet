from kanshan_pet.ui.dialogue_text import graphemes, paginate_text, typing_interval_ms, wrapped_lines
from PySide6.QtGui import QFont, QFontMetrics


def test_graphemes_keep_combining_and_emoji_together():
    assert graphemes("a\u0301👨‍👩‍👧‍👦中\n") == ("a\u0301", "👨‍👩‍👧‍👦", "中", "\n")


def test_typing_interval_is_bounded_and_longer_is_faster():
    assert typing_interval_ms(1) == 80
    assert typing_interval_ms(21) == 75
    assert typing_interval_ms(1000) == 25
    assert typing_interval_ms(100) < typing_interval_ms(10)


def test_pages_reassemble_without_losing_text(qt_app):
    metrics = QFontMetrics(QFont())
    text = "你好呀，世界！\n" + "longword中文👨‍👩‍👧‍👦" * 20
    pages = paginate_text(text, metrics, 140)
    assert len(pages) > 1
    assert "".join(pages) == text
    for page in pages:
        lines = wrapped_lines(page, metrics, 140)
        assert len(lines) <= 4
        assert all(metrics.horizontalAdvance(line) <= 140 for line in lines)


def test_newline_at_page_boundary_respects_one_line_limit(qt_app):
    metrics = QFontMetrics(QFont())
    text = "甲\n乙\n丙"
    pages = paginate_text(text, metrics, 140, max_lines=1)
    assert "".join(pages) == text
    assert all(len(wrapped_lines(page, metrics, 140)) <= 1 for page in pages)
