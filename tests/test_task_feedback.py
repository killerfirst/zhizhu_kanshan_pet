"""Task feedback across the real question controller and Qt pet window."""

import pytest
from kanshan_pet.application.ports import (
    CaptureCancelled,
    CaptureCompleted,
    CaptureFailure,
    ImageFrame,
)
from kanshan_pet.application.question_controller import QuestionController
from kanshan_pet.domain.question import (
    Answer,
    KnowledgeError,
    OCRResult,
    QuestionContext,
    QuestionContextDraft,
)
from kanshan_pet.domain.task import TaskState
from kanshan_pet.infrastructure.first_time_store import FirstTimeStore
from kanshan_pet.ui.pet_window import PetWindow
from PySide6.QtCore import QObject, QRect, Signal
from PySide6.QtGui import QImage
from PySide6.QtTest import QSignalSpy


class CaptureHandle(QObject):
    completed = Signal(object)

    def cancel(self):
        return True


class Capture:
    def __init__(self):
        self.handles = []

    def capture(self):
        handle = CaptureHandle()
        self.handles.append(handle)
        return handle


class OCR(QObject):
    result_ready = Signal(str, object)
    failed = Signal(str, object)

    def __init__(self):
        super().__init__()
        self.requests = []

    def recognize(self, task_id, frame):
        self.requests.append((task_id, frame))

    def cancel(self, task_id):
        pass


class Knowledge(QObject):
    answer_ready = Signal(str, object)
    failed = Signal(str, object)

    def __init__(self):
        super().__init__()
        self.requests = []
        self.cancelled = []

    def ask(self, context, task_id):
        self.requests.append((context, task_id))
        return True

    def cancel(self, task_id):
        self.cancelled.append(task_id)


class AppAdapter:
    def __init__(self, question):
        self.question_controller = question
        for name in (
            "state_changed",
            "review_ready",
            "no_text_detected",
            "failed",
            "answer_ready",
            "long_wait_prompt",
            "long_wait_resolved",
        ):
            setattr(self, name, getattr(question, name))

    def begin_capture(self):
        return self.question_controller.begin_capture()

    def confirm_question(self, context):
        return self.question_controller.confirm_and_ask(context.source_task_id, context)

    def cancel_question(self, task_id):
        return self.question_controller.cancel(task_id)

    def continue_wait(self, task_id):
        return self.question_controller.continue_wait(task_id)

    def shutdown(self):
        self.question_controller.shutdown()


def setup_pet(qt_app, *, wait_ms=30_000):
    capture, ocr, knowledge = Capture(), OCR(), Knowledge()
    question = QuestionController(
        capture, ocr, knowledge_client=knowledge, long_wait_after_ms=wait_ms
    )
    pet = PetWindow(AppAdapter(question))
    pet.show()
    qt_app.processEvents()
    return pet, question, capture, ocr, knowledge


def complete_capture(capture):
    frame = ImageFrame(QImage(2, 2, QImage.Format.Format_RGB32), QRect(0, 0, 2, 2))
    capture.handles[-1].completed.emit(CaptureCompleted(frame))


def test_full_task_stages_keep_knowledge_behind_confirmation(qt_app):
    pet, question, capture, ocr, knowledge = setup_pet(qt_app)
    try:
        task_id = question.begin_capture()
        assert pet._bubble.message_task_id is None
        complete_capture(capture)
        assert question.state is TaskState.OCR_PENDING
        assert pet._player.active_name == "reading"
        assert pet._bubble._pages == ("正在本地识别…",)
        assert len(knowledge.requests) == 0
        ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text="synthetic source"))
        assert question.state is TaskState.REVIEW_REQUIRED
        assert pet._bubble.message_kind is None
        assert pet._question_panel.source_task_id == task_id
        assert len(knowledge.requests) == 0
        assert question.confirm_and_ask(
            task_id, QuestionContext(source_task_id=task_id, text="question")
        )
        assert pet._bubble._pages == ("正在寻找答案…",)
        assert pet._player.active_name == "thinking"
        assert len(knowledge.requests) == 1
        knowledge.answer_ready.emit(str(task_id), Answer(task_id=task_id, text="synthetic answer"))
        assert question.state is TaskState.ANSWER_READY
        assert pet._player.active_name == "answering"
        assert pet._bubble.message_kind == "answer"
        assert pet._bubble._pages == ("synthetic answer",)
    finally:
        pet.close()


@pytest.mark.parametrize(
    ("entry", "window_state"),
    [
        ("menu", "background"),
        ("hotkey", "background"),
        ("main", "foreground"),
        ("direct", "foreground"),
        ("hotkey", "hidden"),
        ("hotkey", "minimized"),
        ("guide", "foreground"),
    ],
)
@pytest.mark.parametrize("outcome", ["escape", "selection"])
def test_capture_restores_main_window_state(qt_app, entry, window_state, outcome):
    from kanshan_pet.capture.capture_service import CaptureService
    from kanshan_pet.ui.capture_overlay import CaptureOverlay
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QWidget
    from tests.test_capture_service import FakeScreen

    capture = CaptureService(screen_provider=FakeScreen)
    ocr, knowledge = OCR(), Knowledge()
    question = QuestionController(capture, ocr, knowledge_client=knowledge)
    pet = PetWindow(AppAdapter(question))
    foreground = QWidget()
    try:
        pet.show()
        pet.open_main_window()
        main = pet._main_window
        page = 0 if entry in {"main", "guide"} else 2
        main.show_page(page)
        if window_state == "background":
            foreground.show()
            foreground.activateWindow()
        elif window_state == "hidden":
            main.close()
        elif window_state == "minimized":
            main.showMinimized()
        if entry == "guide":
            pet.open_first_time_guide()
        qt_app.processEvents()
        if window_state == "background":
            assert main.isVisible() and not main.isActiveWindow()

        if entry == "menu":
            pet._on_menu_action("截图识别")
        elif entry in {"main", "guide"}:
            main.capture_button.click()
        elif entry == "direct":
            question.begin_capture()
        else:
            # The global hotkey uses this callback directly.
            pet.begin_desktop_capture()
        qt_app.processEvents()
        overlay = capture._active._overlay
        assert isinstance(overlay, CaptureOverlay) and overlay.isVisible()
        assert not main.isVisible() or main.isMinimized()
        if outcome == "escape":
            QTest.keyClick(overlay, Qt.Key.Key_Escape)
        else:
            QTest.mousePress(overlay, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
            QTest.mouseRelease(overlay, Qt.MouseButton.LeftButton, pos=QPoint(40, 30))
        qt_app.processEvents()

        def assert_main_state():
            assert main.isVisible() == (window_state != "hidden")
            assert main.isMinimized() == (window_state == "minimized")
            assert main._pages.currentIndex() == page
            if entry == "guide":
                assert pet._first_time_guide.isVisible() and pet._first_time_guide.step == 0

        assert capture._active is None
        assert_main_state()
        if outcome == "escape":
            assert question.state is TaskState.CANCELLED
            assert not ocr.requests and not knowledge.requests
        else:
            assert question.state is TaskState.OCR_PENDING and len(ocr.requests) == 1
            task_id = question.task_id
            ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text="合成问题"))
            assert_main_state()
            assert question.state is TaskState.REVIEW_REQUIRED
            pet._question_panel.ask_button.click()
            assert_main_state()
            assert question.state is TaskState.ASK_PENDING and len(knowledge.requests) == 1
            knowledge.answer_ready.emit(str(task_id), Answer(task_id=task_id, text="合成回答"))
            assert question.state is TaskState.ANSWER_READY
            assert_main_state()
    finally:
        pet.close()
        foreground.close()
        capture.shutdown()


def test_capture_failure_and_retake_restore_main_then_explicit_close_stays_closed(qt_app):
    pet, question, capture, ocr, knowledge = setup_pet(qt_app)
    try:
        pet.open_main_window()
        main = pet._main_window
        main.capture_button.click()
        assert not main.isVisible()
        capture.handles[-1].completed.emit(CaptureFailure("synthetic capture failure"))
        assert question.state is TaskState.FAILED and main.isVisible()

        main.capture_button.click()
        complete_capture(capture)
        assert main.isVisible()
        task_id = question.task_id
        ocr.failed.emit(str(task_id), RuntimeError("synthetic OCR error"))
        assert question.state is TaskState.FAILED and main.isVisible()

        main.capture_button.click()
        complete_capture(capture)
        task_id = question.task_id
        ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text="合成问题"))
        pet._question_panel.retry_button.click()
        assert question.state is TaskState.CAPTURING and not main.isVisible()
        capture.handles[-1].completed.emit(CaptureCancelled())
        assert question.state is TaskState.CANCELLED and main.isVisible()

        main.capture_button.click()
        complete_capture(capture)
        task_id = question.task_id
        ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text="合成问题"))
        pet._question_panel.close()
        assert question.state is TaskState.CANCELLED and main.isVisible()

        main.capture_button.click()
        complete_capture(capture)
        task_id = question.task_id
        ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text="合成问题"))
        pet._question_panel.ask_button.click()
        assert main.isVisible()
        main.close()
        knowledge.answer_ready.emit(str(task_id), Answer(task_id=task_id, text="合成回答"))
        assert not main.isVisible() and question.state is TaskState.ANSWER_READY
    finally:
        pet.close()


@pytest.mark.parametrize("outcome", ["selection", "escape", "failure"])
def test_open_main_during_selection_defers_until_capture_ends(qt_app, outcome):
    pet, question, capture, _, _ = setup_pet(qt_app)
    try:
        pet.begin_desktop_capture()
        pet._on_menu_action("打开主窗口")
        main = pet._main_window
        assert question.state is TaskState.CAPTURING and not main.isVisible()
        if outcome == "selection":
            complete_capture(capture)
            assert question.state is TaskState.OCR_PENDING
        elif outcome == "escape":
            capture.handles[-1].completed.emit(CaptureCancelled())
            assert question.state is TaskState.CANCELLED
        else:
            capture.handles[-1].completed.emit(CaptureFailure("synthetic error"))
            assert question.state is TaskState.FAILED
        assert main.isVisible()
    finally:
        pet.close()


def test_main_stays_visible_on_question_failure_retry_and_follow_up(qt_app):
    pet, question, capture, ocr, knowledge = setup_pet(qt_app)
    try:
        pet.open_main_window()
        main = pet._main_window
        main.capture_button.click()
        complete_capture(capture)
        task_id = question.task_id
        ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text="合成问题"))
        panel = pet._question_panel
        panel.ask_button.click()
        assert question.state is TaskState.ASK_PENDING and main.isVisible()
        _, request_id = knowledge.requests[-1]
        knowledge.failed.emit(str(request_id), KnowledgeError("provider_failed", "测试错误"))
        assert question.state is TaskState.FAILED and main.isVisible()
        assert panel.isVisible() and panel.ask_button.isEnabled()
        panel.ask_button.click()
        _, request_id = knowledge.requests[-1]
        knowledge.answer_ready.emit(str(request_id), Answer(task_id=request_id, text="合成回答"))
        assert question.state is TaskState.ANSWER_READY and main.isVisible()
        pet._bubble.follow_up_actions.preset_buttons[0].click()
        assert question.follow_up_pending and main.isVisible()
        _, request_id = knowledge.requests[-1]
        knowledge.answer_ready.emit(str(request_id), Answer(task_id=request_id, text="追问回答"))
        assert question.state is TaskState.ANSWER_READY and main.isVisible()
        pet._bubble.follow_up_actions.preset_buttons[0].click()
        pet._bubble.follow_up_actions.cancel_button.click()
        assert question.state is TaskState.ANSWER_READY and main.isVisible()
    finally:
        pet.close()


def test_guide_remains_during_real_question_flow_and_turns_pages_while_waiting(qt_app, tmp_path):
    pet, question, capture, ocr, knowledge = setup_pet(qt_app)
    store = FirstTimeStore(tmp_path / "first_time.ini")
    try:
        pet.offer_first_time_guide(store)
        guide = pet._first_time_guide
        pet._main_window.capture_button.click()
        task_id = question.task_id
        assert question.state is TaskState.CAPTURING and not guide.isVisible()
        complete_capture(capture)
        assert question.state is TaskState.OCR_PENDING and guide.isVisible()
        assert guide.step == 0 and not store.is_completed()
        ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text="synthetic source"))
        assert question.state is TaskState.REVIEW_REQUIRED and guide.isVisible()
        assert not knowledge.requests
        pet._question_panel.ask_button.click()
        assert question.state is TaskState.ASK_PENDING and guide.isVisible()
        assert len(knowledge.requests) == 1 and guide.step == 0
        guide.next_button.click()
        assert guide.step == 1 and question.state is TaskState.ASK_PENDING
        knowledge.answer_ready.emit(str(task_id), Answer(task_id=task_id, text="synthetic answer"))
        assert question.state is TaskState.ANSWER_READY and guide.isVisible() and guide.step == 1
        assert not store.is_completed()
        guide.next_button.click()
        guide.next_button.click()
        assert store.is_completed() and not guide.isVisible()
    finally:
        pet.close()


def test_cancel_stale_result_and_failure_do_not_replace_new_task(qt_app):
    pet, question, capture, ocr, knowledge = setup_pet(qt_app)
    try:
        first = question.begin_capture()
        capture.handles[-1].completed.emit(CaptureCancelled())
        assert question.state is TaskState.CANCELLED
        assert ocr.requests == []
        assert pet._bubble.message_kind is None
        second = question.begin_capture()
        complete_capture(capture)
        ocr.failed.emit(str(first), RuntimeError("late"))
        assert question.state is TaskState.OCR_PENDING
        assert pet._bubble.message_task_id == str(second)
        ocr.failed.emit(str(second), RuntimeError("synthetic OCR failure"))
        assert question.state is TaskState.FAILED
        assert pet._player.active_name == "error"
        assert pet._bubble.message_kind == "feedback"
        assert "synthetic OCR failure" in pet._bubble._pages[0]
        question.begin_capture()
        assert pet._bubble.message_task_id is None
        question.failed.emit(str(second), RuntimeError("late failure"))
        assert pet._bubble.message_task_id is None
    finally:
        pet.close()


def test_long_wait_continue_and_close_stop_feedback(qt_app):
    pet, question, capture, ocr, knowledge = setup_pet(qt_app, wait_ms=10)
    task_id = question.begin_capture()
    complete_capture(capture)
    ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text="source"))
    assert question.confirm_and_ask(
        task_id, QuestionContext(source_task_id=task_id, text="question")
    )
    prompt = QSignalSpy(question.long_wait_prompt)
    assert prompt.wait(1000)
    assert pet._bubble.message_kind == "feedback"
    assert question.continue_wait(task_id)
    assert pet._bubble.message_kind == "status"
    assert len(knowledge.requests) == 1
    pet.close()
    assert question.state is TaskState.CANCELLED
    assert not pet._bubble._typing_timer.isActive()
    assert not pet._bubble._hide_timer.isActive()
    knowledge.answer_ready.emit(str(task_id), Answer(task_id=task_id, text="late"))
    assert not pet._bubble.isVisible()


def test_stale_review_and_wait_resolution_cannot_touch_newer_display(qt_app):
    pet, question, capture, ocr, knowledge = setup_pet(qt_app)
    try:
        first = question.begin_capture()
        second = question.begin_capture()
        question.review_ready.emit(
            str(first),
            QuestionContextDraft(source_task_id=first, text="stale"),
        )
        assert pet._question_panel.source_task_id is None
        complete_capture(capture)
        ocr.result_ready.emit(str(second), OCRResult(task_id=second, text="source"))
        assert question.confirm_and_ask(
            second, QuestionContext(source_task_id=second, text="question")
        )
        knowledge.answer_ready.emit(str(second), Answer(task_id=second, text="answer"))
        question.long_wait_resolved.emit(str(second))
        assert pet._bubble.message_kind == "answer"
        assert pet._bubble._pages == ("answer",)
    finally:
        pet.close()


def test_new_capture_clears_previous_review_panel(qt_app):
    pet, question, capture, ocr, knowledge = setup_pet(qt_app)
    try:
        first = question.begin_capture()
        complete_capture(capture)
        ocr.result_ready.emit(str(first), OCRResult(task_id=first, text="old source"))
        assert pet._question_panel.source_task_id == first
        second = question.begin_capture()
        assert second != first
        assert pet._question_panel.source_task_id is None
        assert not pet._question_panel.isVisible()
        assert pet._bubble.message_task_id is None
    finally:
        pet.close()


def test_empty_ocr_and_knowledge_failure_keep_review_and_retry(qt_app):
    pet, question, capture, ocr, knowledge = setup_pet(qt_app)
    try:
        task_id = question.begin_capture()
        complete_capture(capture)
        ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text=""))
        assert question.state is TaskState.REVIEW_REQUIRED
        assert pet._question_panel.source_task_id == task_id
        assert "没有识别到文字" in pet._question_panel.status_label.text()
        assert pet._bubble.message_kind is None
        assert knowledge.requests == []
        pet._question_panel.editor.setPlainText("manual question")
        assert question.confirm_and_ask(
            task_id, QuestionContext(source_task_id=task_id, text="manual question")
        )
        knowledge.failed.emit(str(task_id), RuntimeError("synthetic service failure"))
        assert question.state is TaskState.FAILED
        assert pet._bubble.message_kind == "feedback"
        assert "synthetic service failure" in pet._bubble._pages[0]
        assert pet._question_panel.ask_button.isEnabled()
        assert question.confirm_and_ask(
            task_id, QuestionContext(source_task_id=task_id, text="revised")
        )
        assert len(knowledge.requests) == 2
        assert pet._bubble.message_kind == "status"
    finally:
        pet.close()
