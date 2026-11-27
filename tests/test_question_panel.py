from uuid import uuid4

from kanshan_pet.domain.question import OCRResult, QuestionContextBuilder, QuestionContextDraft
from kanshan_pet.ui.question_panel import QuestionPanel


def test_question_panel_shows_and_preserves_editable_draft(qt_app):
    task_id = uuid4()
    panel = QuestionPanel()
    panel.show_draft(QuestionContextDraft(source_task_id=task_id, text="识别原文"))
    qt_app.processEvents()

    assert panel.editor.toPlainText() == "识别原文"
    assert not panel.editor.isReadOnly()
    panel.editor.setPlainText("识别原文补充")

    assert panel.current_text == "识别原文补充"
    panel.close()


def test_question_panel_keeps_structured_ocr_draft_editable(qt_app):
    result = OCRResult(
        task_id=uuid4(),
        text="原始识别行",
        structured_text="结构化识别草稿",
    )
    panel = QuestionPanel()
    panel.show_draft(QuestionContextBuilder.build(result))
    qt_app.processEvents()

    assert panel.editor.toPlainText() == "结构化识别草稿"
    assert not panel.editor.isReadOnly()
    panel.editor.setPlainText("用户修改后的确认文本")
    assert panel.current_text == "用户修改后的确认文本"
    panel.close()


def test_question_panel_allows_manual_entry_after_empty_ocr(qt_app):
    panel = QuestionPanel()
    panel.show_draft(QuestionContextDraft(source_task_id=uuid4(), text=""))
    qt_app.processEvents()

    assert panel.editor.isEnabled()
    assert panel.editor.toPlainText() == ""
    panel.editor.setPlainText("手工补充的问题")

    assert panel.current_text == "手工补充的问题"
    panel.close()


def test_question_panel_warns_about_low_score_and_keeps_text_editable(qt_app):
    panel = QuestionPanel()
    draft = QuestionContextDraft(
        source_task_id=uuid4(),
        text="保留的低分识别文字",
        quality_warning="low_confidence",
    )

    panel.show_draft(draft)
    qt_app.processEvents()

    assert panel.status_label.text() == "识别分数偏低，请检查文本或重新截图。"
    assert panel.editor.toPlainText() == draft.text
    assert not panel.editor.isReadOnly()
    panel.close()


def test_question_panel_warns_when_legacy_result_has_no_scores(qt_app):
    panel = QuestionPanel()
    panel.show_draft(
        QuestionContextDraft(
            source_task_id=uuid4(), text="旧版文本", quality_warning="score_unavailable"
        )
    )
    qt_app.processEvents()

    assert panel.status_label.text() == "识别分数不可用，请检查文本或重新截图。"
    assert panel.editor.toPlainText() == "旧版文本"
    panel.close()


def test_question_panel_retry_action_is_explicit(qt_app):
    panel = QuestionPanel()
    requested = []
    panel.capture_requested.connect(lambda: requested.append(True))
    panel.show()
    qt_app.processEvents()

    panel.retry_button.click()

    assert requested == [True]
    panel.close()
