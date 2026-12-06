"""Review UI keeps local hints separate from explicit submission."""

from datetime import datetime
from uuid import uuid4

from kanshan_pet.domain.history import KnowledgeNote, NoteMatch
from kanshan_pet.domain.intent_advice import ContentKind, Intent
from kanshan_pet.domain.question import QuestionContextDraft
from kanshan_pet.ui.question_panel import QuestionPanel
from PySide6.QtCore import Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QLabel, QPushButton


def _draft(text="材料", warning=None):
    return QuestionContextDraft(source_task_id=uuid4(), text=text, quality_warning=warning)


def test_review_opens_with_three_unselected_hints_and_more_three(qt_app):
    panel = QuestionPanel()
    emitted = QSignalSpy(panel.ask_requested)
    panel.show_draft(_draft("Traceback (most recent call last):\nValueError: bad"))
    assert ContentKind.ERROR.value in panel.content_kind_label.text()
    assert [button.text() for button in panel.recommended_buttons] == [
        Intent.CHECK.value,
        Intent.SIMPLE_EXPLAIN.value,
        Intent.DEEP_EXPLAIN.value,
    ]
    assert all(not button.isChecked() for button in panel.intent_buttons.values())
    assert all(not button.isVisible() for button in panel.remaining_buttons)
    assert panel.own_question_button.isVisible()
    panel.more_button.click()
    assert len([button for button in panel.remaining_buttons if button.isVisible()]) == 3
    assert emitted.count() == 0
    panel.close()


def test_intent_can_be_selected_changed_and_cleared_without_editing_material(qt_app):
    panel = QuestionPanel()
    panel.show_draft(_draft("原材料"))
    panel.editor.setPlainText("人工修改后的材料")
    panel.intent_buttons[Intent.SIMPLE_EXPLAIN].click()
    assert panel.intent_buttons[Intent.SIMPLE_EXPLAIN].isChecked()
    assert panel.intent_buttons[Intent.SIMPLE_EXPLAIN].text().startswith("✓ ")
    panel.intent_buttons[Intent.CHECK].click()
    assert not panel.intent_buttons[Intent.SIMPLE_EXPLAIN].isChecked()
    assert panel.intent_buttons[Intent.SIMPLE_EXPLAIN].text() == Intent.SIMPLE_EXPLAIN.value
    assert panel.intent_buttons[Intent.CHECK].isChecked()
    panel.intent_buttons[Intent.CHECK].click()
    assert all(not button.isChecked() for button in panel.intent_buttons.values())
    assert panel.current_text == "人工修改后的材料"
    panel.close()


def test_collapsed_more_still_names_selected_hidden_intent(qt_app):
    panel = QuestionPanel()
    panel.show_draft(_draft("材料"))
    panel.more_button.click()
    panel.intent_buttons[Intent.TRANSLATE].click()
    panel.more_button.click()
    assert Intent.TRANSLATE.value in panel.more_button.text()
    assert panel.intent_buttons[Intent.TRANSLATE].isChecked()
    panel.close()


def test_own_question_focus_and_keyboard_intent_selection(qt_app):
    panel = QuestionPanel()
    panel.show_draft(_draft())
    qt_app.processEvents()
    panel.own_question_button.click()
    qt_app.processEvents()
    assert panel.supplement_editor.hasFocus()
    button = panel.recommended_buttons[0]
    button.setFocus()
    QTest.keyClick(button, Qt.Key.Key_Space)
    assert button.isChecked()
    assert panel.material_label.text() != panel.supplement_label.text()
    assert "文本" in panel.privacy_label.text()
    panel.close()


def test_composed_question_uses_current_edit_and_cannot_double_submit(qt_app):
    panel = QuestionPanel()
    draft = _draft("OCR 原文")
    requested = QSignalSpy(panel.ask_requested)
    panel.show_draft(draft)
    panel.editor.setPlainText("已审阅材料")
    panel.intent_buttons[Intent.SIMPLE_EXPLAIN].click()
    panel.supplement_editor.setPlainText("这个结论为什么成立？")
    assert requested.count() == 0
    panel.ask_button.click()
    panel.ask_button.click()
    assert requested.count() == 1
    context = requested.at(0)[0]
    assert context.source_task_id == draft.source_task_id
    assert context.answer_mode == "fast"
    assert (
        context.text == "任务：简单解释\n识别材料：\n已审阅材料\n补充问题：\n这个结论为什么成立？"
    )
    panel.close()


def test_empty_ocr_allows_manual_question_but_intent_alone_cannot_submit(qt_app):
    panel = QuestionPanel()
    panel.show_draft(_draft(""))
    panel.intent_buttons[Intent.SIMPLE_EXPLAIN].click()
    assert not panel.ask_button.isEnabled()
    assert panel.retry_button.isEnabled()
    panel.supplement_editor.setPlainText("人工输入的问题")
    assert panel.ask_button.isEnabled()
    requested = QSignalSpy(panel.ask_requested)
    panel.ask_button.click()
    assert requested.at(0)[0].text == "任务：简单解释\n补充问题：\n人工输入的问题"
    panel.close()


def test_length_checks_final_text_and_gives_actionable_hint(qt_app):
    panel = QuestionPanel()
    panel.show_draft(_draft("a" * 3990))
    assert panel.ask_button.isEnabled()
    panel.intent_buttons[Intent.SIMPLE_EXPLAIN].click()
    assert not panel.ask_button.isEnabled()
    assert "4000" in panel.length_label.text()
    assert "缩短" in panel.length_label.text()
    panel.editor.setPlainText("a" * 3980)
    assert panel.ask_button.isEnabled()
    panel.close()


def test_new_draft_resets_local_choices_and_preserves_quality_warning(qt_app):
    panel = QuestionPanel()
    first = _draft("def f():\n    return 1")
    panel.show_draft(first)
    panel.intent_buttons[Intent.CHECK].click()
    panel.more_button.click()
    panel.supplement_editor.setPlainText("之前的问题")
    second = _draft("新材料", "low_confidence")
    panel.show_draft(second)
    assert panel.source_task_id == second.source_task_id
    assert panel.current_text == "新材料"
    assert panel.supplement_editor.toPlainText() == ""
    assert all(not button.isChecked() for button in panel.intent_buttons.values())
    assert all(not button.isVisible() for button in panel.remaining_buttons)
    assert "低" in panel.status_label.text()
    panel.close()


def test_error_unlocks_review_controls_for_explicit_retry(qt_app):
    panel = QuestionPanel()
    requested = QSignalSpy(panel.ask_requested)
    panel.show_draft(_draft("材料"))
    panel.ask_button.click()
    assert requested.count() == 1
    assert not panel.editor.isEnabled()
    panel.show_ask_error("合成错误")
    assert panel.editor.isEnabled()
    panel.supplement_editor.setPlainText("修改后的问题")
    panel.ask_button.click()
    assert requested.count() == 2
    assert "修改后的问题" in requested.at(1)[0].text
    panel.close()


def test_deep_explanation_has_an_explicit_mode_and_other_tasks_keep_default(qt_app):
    panel = QuestionPanel()
    requested = QSignalSpy(panel.ask_requested)
    try:
        panel.show_draft(_draft("材料"))
        panel.intent_buttons[Intent.DEEP_EXPLAIN].click()
        panel.ask_button.click()
        assert requested.at(0)[0].answer_mode == "deep"
        assert requested.at(0)[0].intent == "深入解释"
        panel.show_draft(_draft("材料"))
        panel.intent_buttons[Intent.SUMMARIZE].click()
        panel.ask_button.click()
        assert requested.at(1)[0].answer_mode is None
    finally:
        panel.close()


def test_memory_matches_render_as_compact_single_rows(qt_app):
    panel = QuestionPanel()
    note = KnowledgeNote(id="n1", created_at=datetime(2026, 1, 1), text="条件概率\n笔记正文")
    excerpt = "在已知事件 B 发生的条件下，事件 A 发生的概率。"
    try:
        panel.set_memory_matches([NoteMatch(note=note, excerpt=excerpt)])

        assert not panel.memory_box.isHidden()
        assert len(panel.memory_checks) == 1
        assert panel.memory_checks[0].accessibleName() == "引用 条件概率"

        labels = panel.memory_box.findChildren(QLabel)
        title = next(label for label in labels if label.toolTip() == "条件概率")
        snippet = next(label for label in labels if label.toolTip() == excerpt)
        assert title.property("role") == "heading"
        assert not title.wordWrap()
        assert not snippet.wordWrap()
        buttons = {button.text() for button in panel.memory_box.findChildren(QPushButton)}
        assert "查看笔记" in buttons
    finally:
        panel.close()


def test_memory_matches_checking_toggles_label_and_keeps_full_text(qt_app):
    panel = QuestionPanel()
    note = KnowledgeNote(id="n1", created_at=datetime(2026, 1, 1), text="条件概率\n笔记正文")
    excerpt = "在已知事件 B 发生的条件下。"
    try:
        panel.set_memory_matches([NoteMatch(note=note, excerpt=excerpt)])
        check = panel.memory_checks[0]
        check.setChecked(True)
        assert check.text() == "已引用"
        labels = panel.memory_box.findChildren(QLabel)
        assert any(label.toolTip() == "条件概率" for label in labels)
    finally:
        panel.close()
