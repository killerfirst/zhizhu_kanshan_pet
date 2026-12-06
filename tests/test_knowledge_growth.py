from datetime import UTC, datetime
from uuid import uuid4

from kanshan_pet.application.feeding_controller import FeedingController
from kanshan_pet.domain.history import QuestionTurn, ScreenshotId
from kanshan_pet.domain.question import QuestionContextDraft
from kanshan_pet.infrastructure.history.sqlite_history_repository import SqliteHistoryRepository
from kanshan_pet.ui.question_panel import QuestionPanel
from tests.test_phase05_feeding import LocalHistory
from tests.test_question_asking import Knowledge


def test_existing_notes_recalled_by_related_terms_and_deleted(tmp_path):
    repo = SqliteHistoryRepository(tmp_path)
    repo.save_note("p", "# 条件概率\n在给定事件下计算概率。", "p")
    repo.save_note("t", "# 二叉树\n每个节点最多两个孩子。", "t")
    repo.close()
    repo = SqliteHistoryRepository(tmp_path)
    try:
        matches = repo.search_notes("什么是贝叶斯公式？")
        assert [match.note.id for match in matches] == ["p"]
        assert "条件概率" in matches[0].excerpt
        assert repo.search_notes("什么是量子纠缠？") == ()
        assert repo.delete_note("p")
        assert repo.search_notes("贝叶斯公式") == ()
    finally:
        repo.close()


def test_recall_is_bounded_and_new_notes_refresh_index(tmp_path):
    repo = SqliteHistoryRepository(tmp_path)
    try:
        assert repo.search_notes("二叉树") == ()
        for index in range(5):
            repo.save_note(str(index), f"# 二叉树 {index}\n" + "节点" * 250, str(index))
        matches = repo.search_notes("二叉树")
        assert len(matches) == 3
        assert len({match.note.id for match in matches}) == 3
        assert all("二叉树" in match.excerpt and len(match.excerpt) <= 360 for match in matches)
        assert repo.delete_note(matches[0].note.id)
        assert matches[0].note.id not in {match.note.id for match in repo.search_notes("二叉树")}
    finally:
        repo.close()


def test_review_opt_in_and_length(qt_app):
    from kanshan_pet.domain.history import KnowledgeNote, NoteMatch

    panel = QuestionPanel()
    task = uuid4()
    panel.show_draft(QuestionContextDraft(source_task_id=task, text="贝叶斯公式"))
    note = KnowledgeNote("p", datetime.now(UTC), "# 条件概率\n定义与条件。")
    panel.set_memory_matches((NoteMatch(note, note.text),))
    assert panel._composed_text() == "贝叶斯公式"
    panel.memory_checks[0].setChecked(True)
    assert note.text in panel._composed_text()
    assert panel.preview_button.isEnabled()
    panel.memory_checks[0].setChecked(False)
    assert panel._composed_text() == "贝叶斯公式"
    panel.editor.setPlainText("甲" * 4000)
    panel.set_memory_matches((NoteMatch(note, note.text),))
    panel.memory_checks[0].setChecked(True)
    assert not panel.ask_button.isEnabled()
    assert panel.current_text == "甲" * 4000
    panel.close()


def test_growth_counts_local_today_and_handles_empty_and_failure(qt_app):
    from datetime import timedelta

    from kanshan_pet.domain.history import KnowledgeNote
    from kanshan_pet.ui.knowledge_growth import KnowledgeGrowth

    growth = KnowledgeGrowth()
    try:
        growth.show()
        assert growth._clock.isActive()
        now = datetime.now(UTC)
        growth.set_notes(
            (
                KnowledgeNote("new", now, "# 新笔记\n详细内容"),
                KnowledgeNote("old", now - timedelta(days=2), "# 旧笔记"),
            )
        )
        assert growth.total.text() == "2" and growth.today.text() == "+1"
        assert "新笔记" in growth.latest.text() and growth.recall_button.isEnabled()
        growth.set_notes(())
        assert growth.total.text() == "0" and growth.today.text() == "+0"
        assert not growth.recall_button.isEnabled()
        growth.show_error()
        assert growth.total.text() == "—" and not growth.recall_button.isEnabled()
        growth.hide()
        assert not growth._clock.isActive()
    finally:
        growth.close()


def test_instant_feeding_refuses_unpersisted_or_stale_turns(qt_app):
    history = LocalHistory()
    client = Knowledge()
    feeding = FeedingController(history, client, min_processing_ms=0)
    screenshot = ScreenshotId("test")
    turns = (QuestionTurn("q", "a"), QuestionTurn("follow", "new"))
    assert feeding.begin(screenshot, expected_turns=turns)
    key = history.loaded[-1][1]
    history.completed.emit("feed_turns", key, turns[:1])
    assert not feeding.busy
    assert not history.checked and not client.requests


def test_learning_story(qt_app, tmp_path, monkeypatch):
    """Real application wiring, worker-owned SQLite and both Qt answer surfaces."""

    from kanshan_pet.application.app_controller import AppController
    from kanshan_pet.application.ports import CaptureCompleted, ImageFrame
    from kanshan_pet.domain.question import Answer, KnowledgeError, OCRResult
    from kanshan_pet.infrastructure.preferences import PreferenceStore
    from kanshan_pet.ui import feeding_drag
    from kanshan_pet.ui.pet_window import PetWindow
    from PySide6.QtCore import QEventLoop, QPointF, Qt, QTimer
    from PySide6.QtGui import QImage
    from PySide6.QtTest import QSignalSpy
    from PySide6.QtWidgets import QMessageBox
    from tests.test_capture_history_integration import ControlledCapture, ControlledOCR

    class OCR(ControlledOCR):
        text = "什么是条件概率？"

        def recognize(self, task_id, _image):
            from uuid import UUID

            self.result_ready.emit(task_id, OCRResult(task_id=UUID(task_id), text=self.text))

    class Client(Knowledge):
        from PySide6.QtCore import Signal

        closed = Signal()

        def start(self):
            pass

        def close(self):
            self.closed.emit()

    image = QImage(60, 40, QImage.Format.Format_RGB32)
    image.fill(0xFFFFFFFF)
    capture = ControlledCapture(CaptureCompleted(ImageFrame(image, image.rect())))
    ocr, client = OCR(), Client()
    app = AppController(
        capture_service=capture,
        ocr_service=ocr,
        knowledge_client=client,
        history_data_dir=tmp_path / "db",
    )
    pet = PetWindow(app, preference_store=PreferenceStore(tmp_path / "prefs.ini"))
    feeding = app.feeding_controller
    feeding._processing_timer.setInterval(0)
    stopped = QSignalSpy(app.shutdown_complete)
    pet.show()
    panel = pet._question_panel

    def until(predicate):
        if predicate():
            return
        loop = QEventLoop()
        poll = QTimer()
        poll.setInterval(10)
        poll.timeout.connect(lambda: loop.quit() if predicate() else None)
        timeout = QTimer()
        timeout.setSingleShot(True)
        timeout.timeout.connect(loop.quit)
        poll.start()
        timeout.start(5000)
        loop.exec()
        poll.stop()
        timeout.stop()
        assert predicate(), "expected application state did not arrive"

    def review(text):
        ocr.text = text
        app.begin_capture()
        until(lambda: panel.isVisible() and panel.current_text == text)

    def answer(text):
        _, request_id = client.requests[-1]
        client.answer_ready.emit(str(request_id), Answer(task_id=request_id, text=text))

    def inspect_native(widget, name):
        qt_app.processEvents()
        if qt_app.platformName() == "windows":
            assert widget.grab().save(str(tmp_path / f"{name}.png"))

    class Drop:
        def __init__(self, source, mime):
            self._source = source
            self._mime = mime
            self.accepted = False

        def source(self):
            return self._source

        def mimeData(self):
            return self._mime

        def position(self):
            return QPointF(pet.rect().center())

        def acceptProposedAction(self):
            self.accepted = True

    drop_mode = "accept"

    class Drag:
        def __init__(self, source):
            self.source = source

        def setMimeData(self, mime):
            self.mime = mime

        def setPixmap(self, _pixmap):
            pass

        def setHotSpot(self, _position):
            pass

        def exec(self, _action):
            if drop_mode == "cancel":
                return Qt.DropAction.IgnoreAction
            if drop_mode == "stale":
                self.source.set_source(None)
            event = Drop(self.source, self.mime)
            pet.dropEvent(event)
            assert event.accepted == (drop_mode == "accept")
            return Qt.DropAction.CopyAction if event.accepted else Qt.DropAction.IgnoreAction

        def deleteLater(self):
            pass

    monkeypatch.setattr(feeding_drag, "QDrag", Drag)
    try:
        pet.open_main_window()
        main = pet._main_window
        until(lambda: main.growth.total.text() == "0")
        review("什么是条件概率？")
        assert len(client.requests) == 0
        panel.ask_button.click()
        answer("条件概率是在已知事件发生时的概率。")
        cookie = pet._bubble.feeding_cookie
        assert cookie.isVisible() and cookie.isEnabled()
        until(lambda: not pet._bubble._typing_timer.isActive())
        inspect_native(pet._bubble, "short-answer")
        drop_mode = "cancel"
        cookie._begin_drag()
        assert not feeding.busy and len(client.requests) == 1
        assert not pet._thumbnail_drag
        drop_mode = "accept"
        cookie._begin_drag()
        until(lambda: len(client.requests) == 2)
        assert "条件概率" in client.requests[-1][0].text
        assert feeding.busy
        answer("# 条件概率\n已知事件 B 时，用 P(A∩B)/P(B) 计算条件概率。")
        until(lambda: main.growth.total.text() == "1" and not feeding.busy)
        assert main.growth.today.text() == "+1"
        assert "条件概率" in main.growth.latest.text()
        inspect_native(main, "home-growth")
        main.growth.recall_button.click()
        until(lambda: main.notes.shelf.model().rowCount() == 1)
        until(lambda: main.notes.status.text().startswith("共 "))
        assert main._pages.currentIndex() == 4
        assert main.notes.growth.total.text() == "1"
        main.notes.growth.recall_button.click()
        assert "条件概率" in main.notes.reader.toPlainText()
        inspect_native(main, "notes-growth")
        until(lambda: not pet._celebration_timer.isActive())
        main.answer_button.click()
        assert cookie.isVisible()
        cookie._begin_drag()
        until(lambda: not feeding.busy)
        assert len(client.requests) == 2
        assert main.growth.total.text() == "1"
        until(lambda: not pet._celebration_timer.isActive())

        review("什么是贝叶斯公式？")
        until(lambda: len(panel.memory_checks) == 1)
        assert not panel.memory_checks[0].isChecked()
        qt_app.processEvents()
        assert (
            panel._scroll.viewport()
            .rect()
            .contains(
                panel.memory_heading.mapTo(
                    panel._scroll.viewport(), panel.memory_heading.rect().center()
                )
            )
        )
        assert "条件概率" not in panel._composed_text()
        panel.memory_checks[0].setChecked(True)
        panel.memory_checks[0].setChecked(False)
        assert "条件概率" not in panel._composed_text()
        panel.memory_checks[0].setChecked(True)
        expected = panel._composed_text()
        assert len(expected) <= 4000 and "条件概率" in expected
        inspect_native(panel, "review-memory")
        panel.ask_button.click()
        assert client.requests[-1][0].text == expected
        answer("## 贝叶斯公式\n\n- 联系此前的条件概率。\n- 交换已知与目标事件。")
        long_cookie = pet._answer_card.feeding_cookie
        assert long_cookie.isVisible() and long_cookie.isEnabled()
        inspect_native(pet._answer_card, "long-answer")
        drop_mode = "stale"
        long_cookie._begin_drag()
        assert not feeding.busy and len(client.requests) == 3
        main.answer_button.click()
        drop_mode = "accept"
        assert long_cookie.isEnabled()
        long_cookie._begin_drag()
        until(lambda: len(client.requests) == 4)
        _, request_id = client.requests[-1]
        client.failed.emit(str(request_id), KnowledgeError("provider_failed", "替身失败"))
        until(lambda: not feeding.busy)
        assert main.growth.total.text() == "1"

        review("贝叶斯公式")
        until(lambda: len(panel.memory_checks) == 1)
        panel.memory_checks[0].setChecked(True)
        main.show_page(4)
        monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
        main.notes.delete_button.click()
        until(lambda: main.growth.total.text() == "0" and not panel.memory_checks)
        assert "条件概率" not in panel._composed_text()
        assert panel.ask_button.isEnabled()
        panel.ask_button.click()
        assert client.requests[-1][0].text == "贝叶斯公式"
        answer("独立回答。")
        completed = []
        app.history_controller.completed.connect(
            lambda stage, rid, result: completed.append((stage, rid, result))
        )
        review("什么是量子纠缠？")
        until(lambda: ("search_notes", panel._memory_request, ()) in completed)
        assert not panel.memory_checks and panel.ask_button.isEnabled()

        def fail_search(*_args):
            raise RuntimeError("synthetic search failure")

        monkeypatch.setattr(SqliteHistoryRepository, "search_notes", fail_search)
        failures = []
        app.history_controller.operation_failed.connect(lambda *args: failures.append(args))
        review("检索故障测试")
        until(lambda: ("search_notes", panel._memory_request) in failures)
        assert not panel.memory_checks and panel.ask_button.isEnabled()
        panel.ask_button.click()
        assert client.requests[-1][0].text == "检索故障测试"
    finally:
        pet.close()
        until(lambda: stopped.count() == 1)
