from uuid import uuid4

from kanshan_pet.domain.question import QuestionContextDraft
from kanshan_pet.ui.question_panel import QuestionPanel
from PySide6.QtTest import QSignalSpy


def test_panel_requires_explicit_click_and_emits_confirmed_context(qt_app):
    task_id = uuid4()
    panel = QuestionPanel()
    panel.show_draft(QuestionContextDraft(source_task_id=task_id, text="draft"))
    requested = QSignalSpy(panel.ask_requested)

    assert panel.ask_button.isEnabled()
    assert requested.count() == 0
    panel.editor.setPlainText("  edited question  ")
    panel.ask_button.click()

    assert requested.count() == 1
    context = requested.at(0)[0]
    assert context.source_task_id == task_id
    assert context.text == "edited question"
    panel.close()


def test_panel_disables_empty_and_overlong_questions(qt_app):
    panel = QuestionPanel()
    panel.show_draft(QuestionContextDraft(source_task_id=uuid4(), text=""))
    assert not panel.ask_button.isEnabled()

    panel.editor.setPlainText("q" * 4001)
    assert not panel.ask_button.isEnabled()
    panel.close()


def test_panel_emits_cancel_when_closed_during_question_review(qt_app):
    task_id = uuid4()
    panel = QuestionPanel()
    panel.show_draft(QuestionContextDraft(source_task_id=task_id, text="question"))
    cancelled = QSignalSpy(panel.cancel_requested)

    panel.close()

    assert cancelled.count() == 1
    assert cancelled.at(0)[0] == task_id


def test_panel_asking_and_error_states_can_be_retried(qt_app):
    panel = QuestionPanel()
    panel.show_draft(QuestionContextDraft(source_task_id=uuid4(), text="question"))

    panel.set_asking(True)
    assert not panel.ask_button.isEnabled()
    panel.show_ask_error("synthetic safe error")
    assert panel.ask_button.isEnabled()
    assert panel.status_label.text() == "synthetic safe error"
    panel.close()


def test_panel_offers_explicit_continue_or_stop_during_long_wait(qt_app):
    task_id = uuid4()
    panel = QuestionPanel()
    panel.show_draft(QuestionContextDraft(source_task_id=task_id, text="question"))
    continued = QSignalSpy(panel.continue_wait_requested)
    stopped = QSignalSpy(panel.stop_wait_requested)
    panel.set_asking(True)

    assert panel.show_long_wait(str(task_id)) is True
    assert panel.status_label.text() == "回答仍在等待，是否继续？"
    assert panel.continue_wait_button.isVisible()
    assert panel.stop_wait_button.isVisible()

    panel.continue_wait_button.click()
    assert continued.count() == 1
    assert continued.at(0)[0] == task_id
    panel.stop_wait_button.click()
    assert stopped.count() == 1
    assert stopped.at(0)[0] == task_id
    panel.close()
