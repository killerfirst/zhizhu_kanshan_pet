"""Answer card rendering, interaction and geometry on a real Qt event loop."""

from kanshan_pet.ui.answer_card import AnswerCard, AnswerMarkdownView, answer_card_rect_for_anchor
from PySide6.QtCore import QRect, QSize, Qt, QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget


def test_markdown_view_renders_supported_structure_and_preserves_raw_answer(qt_app):
    source = (
        "# 一级\n## 二级\n### 三级\n\n**粗体** *斜体* `inline`\n\n"
        "- 第一项\n- 第二项\n\n> 引用\n\n```python\n  x = 1\n```\n\n"
        "| 键 | 值 |\n| --- | --- |\n| a | b |\n\n$$ x = y $$"
    )
    view = AnswerMarkdownView()
    try:
        view.set_answer_text(source)
        visible = view.toPlainText()
        assert view.isReadOnly()
        assert view.raw_text == source
        assert view.document().firstBlock().blockFormat().headingLevel() == 1
        assert "<table" in view.document().toHtml()
        for item in (
            "一级",
            "二级",
            "三级",
            "粗体",
            "斜体",
            "inline",
            "第一项",
            "第二项",
            "引用",
            "  x = 1",
            "a",
            "b",
            "x = y",
        ):
            assert item in visible
        assert "$$ x = y $$" in visible
        view.selectAll()
        view.set_answer_text("新答案")
        assert view.raw_text == "新答案"
        assert view.toPlainText() == "新答案"
        assert not view.textCursor().hasSelection()
    finally:
        view.close()


def test_untrusted_markup_and_images_remain_readable_without_resource_loading(qt_app):
    view = AnswerMarkdownView()
    try:
        source = "<script>alert(1)</script>\n<img src='https://example.invalid/a'>\n[点我](https://example.invalid)"
        view.set_answer_text(source)
        assert "<script>" in view.toPlainText()
        assert "<img" in view.toPlainText()
        assert view.loadResource(2, QUrl("https://example.invalid/a.png")) is None
        image = "![图片](https://example.invalid/x.png)\n未知 ~~标记~~"
        view.set_answer_text(image)
        assert view.raw_text == image
        assert view.toPlainText() == image
    finally:
        view.close()


def test_long_code_line_scrolls_horizontally_without_losing_source(qt_app):
    source = "```python\n    value = '" + "x" * 500 + "'\n```"
    view = AnswerMarkdownView()
    try:
        view.resize(300, 200)
        view.set_answer_text(source)
        view.show()
        qt_app.processEvents()
        assert view.raw_text == source
        assert "    value = '" in view.toPlainText()
        assert view.horizontalScrollBar().maximum() > 0
    finally:
        view.close()


def test_card_scroll_copy_close_and_reopen(qt_app):
    card = AnswerCard()
    area = QRect(0, 0, 1000, 800)
    anchor = QRect(800, 500, 128, 128)
    source = "# 回答\n\n" + "一段内容。\n\n" * 120 + "末行标记"
    try:
        card.show_answer(source, anchor, area)
        qt_app.processEvents()
        assert card.isVisible()
        assert area.contains(card.geometry())
        assert card.view.verticalScrollBar().maximum() > 0
        card.view.verticalScrollBar().setValue(card.view.verticalScrollBar().maximum())
        assert "末行标记" in card.view.toPlainText()
        assert card.copy_full_answer()
        assert QApplication.clipboard().text() == source
        assert card.copy_feedback.text() == "已复制"
        card.hide_card()
        assert not card.isVisible()
        card.show_answer(source, anchor, area)
        assert card.view.raw_text == source
        QTest.keyClick(card.view, Qt.Key.Key_Escape)
        assert not card.isVisible()
    finally:
        card.close()


def test_card_geometry_stays_on_screen_and_avoids_anchor_when_possible():
    area = QRect(0, 0, 1200, 800)
    for anchor in (
        QRect(0, 0, 128, 128),
        QRect(1072, 0, 128, 128),
        QRect(0, 672, 128, 128),
        QRect(1072, 672, 128, 128),
    ):
        rect = answer_card_rect_for_anchor(anchor, QSize(600, 560), area)
        assert area.contains(rect)
        assert rect.intersected(anchor).isEmpty()
    tight = QRect(10, 20, 300, 230)
    assert tight.contains(
        answer_card_rect_for_anchor(QRect(100, 100, 128, 128), QSize(600, 560), tight)
    )


def test_card_selection_copy_and_reposition_preserve_user_reading_state(qt_app):
    card = AnswerCard()
    source = "第一段，选中这里。\n\n第二段。"
    try:
        card.show_answer(source, QRect(900, 500, 80, 80), QRect(0, 0, 1000, 800))
        qt_app.processEvents()
        cursor = card.view.textCursor()
        cursor.setPosition(0)
        cursor.setPosition(4, cursor.MoveMode.KeepAnchor)
        card.view.setTextCursor(cursor)
        QTest.keyClick(card.view, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        assert QApplication.clipboard().text() == "第一段，"
        previous = card.geometry()
        card.reposition(QRect(0, 0, 80, 80), QRect(0, 0, 1000, 800))
        assert card.geometry() != previous
        assert card.view.textCursor().selectedText() == "第一段，"
        assert card.view.raw_text == source
        assert not (card.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus)
        assert card.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    finally:
        card.close()


def test_card_copy_failure_is_visible_and_close_stops_visibility(qt_app, monkeypatch):
    card = AnswerCard()
    try:
        card.show_answer("可复制原文", QRect(10, 10, 80, 80), QRect(0, 0, 800, 600))
        monkeypatch.setattr(QApplication, "clipboard", lambda: None)
        assert not card.copy_full_answer()
        assert card.copy_feedback.text() == "复制失败"
        card.close_button.click()
        assert not card.isVisible()
    finally:
        card.close()


def test_copy_reports_failure_if_clipboard_does_not_retain_answer(qt_app, monkeypatch):
    class ClipboardThatRejectsWrites:
        def setText(self, _text):
            pass

        def text(self):
            return "other"

    card = AnswerCard()
    try:
        card.show_answer("应复制的原文", QRect(10, 10, 80, 80), QRect(0, 0, 800, 600))
        monkeypatch.setattr(QApplication, "clipboard", lambda: ClipboardThatRejectsWrites())
        assert not card.copy_full_answer()
        assert card.copy_feedback.text() == "复制失败"
    finally:
        card.close()


def test_showing_card_does_not_take_focus_but_clicking_view_can(qt_app):
    other = QWidget()
    card = AnswerCard()
    try:
        other.show()
        other.activateWindow()
        qt_app.processEvents()
        assert QApplication.activeWindow() is other
        card.show_answer("# 标题\n\n正文", QRect(300, 300, 80, 80), QRect(0, 0, 1000, 800))
        qt_app.processEvents()
        # The offscreen plugin activates shown top-level widgets despite this flag.
        # Its real focus behavior is checked when running on the Windows platform.
        if qt_app.platformName() != "offscreen":
            assert QApplication.activeWindow() is other
        QTest.mouseClick(card.view.viewport(), Qt.MouseButton.LeftButton)
        qt_app.processEvents()
        assert card.view.hasFocus()
        card.view.selectAll()
        QTest.keyClick(card.view, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        assert "标题" in QApplication.clipboard().text()
    finally:
        card.close()
        other.close()
