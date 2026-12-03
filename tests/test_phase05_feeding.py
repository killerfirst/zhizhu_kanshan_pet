from uuid import UUID

from kanshan_pet.application.feeding_controller import FeedingController
from kanshan_pet.domain.history import QuestionTurn, ScreenshotId
from kanshan_pet.domain.question import Answer, KnowledgeError
from kanshan_pet.ui import feeding_drag
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPixmap
from tests.test_question_asking import Knowledge


class LocalHistory(QObject):
    completed = Signal(str, str, object)
    operation_failed = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.loaded = []
        self.checked = []
        self.requested_saves = []

    def load_turns(self, screenshot_id, request_id, *, for_feeding):
        assert for_feeding
        self.loaded.append((screenshot_id, request_id))

    def check_note(self, request_id, digest):
        self.checked.append((request_id, digest))

    def save_note(self, request_id, text, digest):
        self.requested_saves.append((request_id, text, digest))


def test_feeding_sends_directly_reuses_notes_and_recovers_from_failure(qt_app):
    history = LocalHistory()
    client = Knowledge()
    feeding = FeedingController(history, client, min_processing_ms=0)
    screenshot = ScreenshotId("synthetic-screenshot")
    messages = []
    saved = []
    reused = []
    feeding.status.connect(messages.append)
    feeding.note_saved.connect(lambda: saved.append(True))
    feeding.note_reused.connect(lambda: reused.append(True))

    def drop(*, already_exists=False, turns=True):
        assert feeding.begin(screenshot)
        key = history.loaded[-1][1]
        history.completed.emit(
            "feed_turns",
            key,
            (QuestionTurn("条件概率？", "检查分母", "原始识别材料"),) if turns else (),
        )
        if turns:
            history.completed.emit("check_note", key, already_exists)
        return key

    drop(turns=False)
    assert "没有可投喂" in messages[-1]
    assert not client.requests

    key = drop()
    payload = client.requests[-1][0].text
    assert "条件概率" in payload and "检查分母" in payload
    assert "原始识别材料" not in payload
    assert len(client.requests) == 1
    assert not feeding.begin(screenshot)
    history.completed.emit("check_note", key, False)
    assert len(client.requests) == 1
    assert feeding.cancel()
    client.answer_ready.emit(key, Answer(task_id=UUID(key), text="过期笔记"))
    assert not history.requested_saves

    key = drop()
    client.failed.emit(key, KnowledgeError("provider_failed", "替身失败"))
    assert "笔记生成失败" in messages[-1]
    assert not feeding.busy and not saved

    key = drop()
    client.answer_ready.emit(key, Answer(task_id=UUID(key), text="生成结果"))
    assert history.requested_saves[-1][:2] == (key, "生成结果")
    assert not saved
    history.operation_failed.emit("save_note", key)
    assert "保存失败" in messages[-1]
    assert not feeding.busy and not saved

    key = drop()
    client.answer_ready.emit(key, Answer(task_id=UUID(key), text="生成结果"))
    history.completed.emit("save_note", key, None)
    assert saved == [True]
    assert not feeding.busy
    before = len(client.requests)
    key = drop(already_exists=True)
    assert "已经学过" in messages[-1]
    assert reused == [True]
    assert len(client.requests) == before
    assert not feeding.busy

    key = drop()
    feeding.shutdown()
    client.answer_ready.emit(key, Answer(task_id=UUID(key), text="退出后的笔记"))
    assert saved == [True]
    assert history.requested_saves[-1][1] == "生成结果"


def test_thumbnail_requires_hold_and_reports_cancelled_drag(qt_app, monkeypatch):
    thumbnail = feeding_drag.FeedingThumbnail(ScreenshotId("synthetic"), None)
    thumbnail.resize(148, 85)
    source = QPixmap(148, 85)
    source.fill(QColor("#ff00ff"))
    thumbnail.setPixmap(source)
    began = []
    finished = []
    thumbnail.drag_started.connect(lambda: began.append(True))
    thumbnail.drag_finished.connect(finished.append)

    class Drag:
        def __init__(self, source):
            assert source is thumbnail

        def setMimeData(self, mime):
            assert mime.formats() == [feeding_drag.FEED_MIME]
            assert bytes(mime.data(feeding_drag.FEED_MIME)) == b"synthetic"

        def setPixmap(self, pixmap):
            assert pixmap.size().width() == 48 and pixmap.size().height() == 48
            assert pixmap.toImage().pixelColor(24, 24) != QColor("#ff00ff")
            assert pixmap.toImage().pixelColor(0, 0).alpha() == 0

        def setHotSpot(self, _position):
            pass

        def exec(self, _action):
            return Qt.DropAction.IgnoreAction

        def deleteLater(self):
            pass

    def mouse(kind, position, button, buttons):
        event = QMouseEvent(
            kind,
            QPointF(position),
            QPointF(thumbnail.mapToGlobal(position)),
            button,
            buttons,
            Qt.KeyboardModifier.NoModifier,
        )
        qt_app.sendEvent(thumbnail, event)

    monkeypatch.setattr(feeding_drag, "QDrag", Drag)
    left = Qt.MouseButton.LeftButton
    no_button = Qt.MouseButton.NoButton
    start = QPoint(20, 20)
    end = QPoint(60, 20)
    mouse(QEvent.Type.MouseButtonPress, start, left, left)
    mouse(QEvent.Type.MouseButtonRelease, start, left, no_button)
    assert began == [] and finished == []
    mouse(QEvent.Type.MouseButtonPress, start, left, left)
    mouse(QEvent.Type.MouseMove, end, no_button, left)
    assert began == [] and finished == []
    mouse(QEvent.Type.MouseButtonRelease, end, left, no_button)
    assert not thumbnail._hold_timer.isActive()
    assert 80 <= feeding_drag.HOLD_MS <= 180
    from PySide6.QtTest import QSignalSpy

    started = QSignalSpy(thumbnail.drag_started)
    mouse(QEvent.Type.MouseButtonPress, start, left, left)
    mouse(QEvent.Type.MouseMove, end, no_button, left)
    # Moving before the hold threshold must not discard the gesture.
    assert started.wait(600)
    assert began == [True] and finished == [False]
    assert not thumbnail._hold_timer.isActive()
    thumbnail.close()


def test_pixel_food_sparkles_animate_without_stealing_drag_input(qt_app):
    from kanshan_pet.ui.food_drag_visual import FoodDragSparkles, food_pixmap
    from PySide6.QtTest import QSignalSpy

    food = food_pixmap().toImage()
    assert food.pixelColor(0, 0).alpha() == 0
    assert food.pixelColor(24, 24).alpha() == 255
    sparkles = FoodDragSparkles()
    ticks = QSignalSpy(sparkles._timer.timeout)
    try:
        assert sparkles.windowFlags() & Qt.WindowType.WindowTransparentForInput
        sparkles.start()
        before = sparkles.grab().toImage()
        assert ticks.wait(500)
        after = sparkles.grab().toImage()
        assert before != after
    finally:
        sparkles.stop()
        assert not sparkles._timer.isActive()
        assert not sparkles.isVisible()


def test_fast_note_waits_two_seconds_before_saving_and_late_cancel_is_safe(qt_app):
    from time import monotonic

    from PySide6.QtTest import QSignalSpy

    history = LocalHistory()
    client = Knowledge()
    feeding = FeedingController(history, client)
    saved = QSignalSpy(feeding.note_saved)

    def start():
        assert feeding.begin(ScreenshotId("synthetic"))
        key = history.loaded[-1][1]
        history.completed.emit("feed_turns", key, (QuestionTurn("q", "a"),))
        started = monotonic()
        history.completed.emit("check_note", key, False)
        client.answer_ready.emit(key, Answer(task_id=UUID(key), text="note"))
        assert not history.requested_saves
        return key, started

    first, _ = start()
    assert feeding.cancel(first)
    second, started = start()
    # Complete the save only when the controller actually requests it.
    from PySide6.QtCore import QTimer

    poll = QTimer()
    poll.setInterval(10)

    def finish_save():
        if history.requested_saves:
            poll.stop()
            assert history.requested_saves == [(second, "note", history.checked[-1][1])]
            history.completed.emit("save_note", second, None)

    poll.timeout.connect(finish_save)
    poll.start()
    try:
        assert saved.wait(3500)
        assert monotonic() - started >= 2
        assert not feeding.busy
    finally:
        poll.stop()
        feeding.shutdown()


def test_slow_note_is_saved_without_an_extra_delay(qt_app):
    from PySide6.QtTest import QSignalSpy

    history = LocalHistory()
    client = Knowledge()
    feeding = FeedingController(history, client, min_processing_ms=30)
    elapsed = QSignalSpy(feeding._processing_timer.timeout)
    try:
        assert feeding.begin(ScreenshotId("synthetic"))
        key = history.loaded[-1][1]
        history.completed.emit("feed_turns", key, (QuestionTurn("q", "a"),))
        history.completed.emit("check_note", key, False)
        assert len(client.requests) == 1
        assert elapsed.wait(1000)
        assert feeding.busy and not history.requested_saves
        client.answer_ready.emit(key, Answer(task_id=UUID(key), text="note"))
        assert history.requested_saves == [(key, "note", history.checked[-1][1])]
    finally:
        feeding.shutdown()


def test_answer_surface_presets_send_directly_and_cancel_without_main_window(qt_app):
    from kanshan_pet.domain.question import OCRResult, QuestionContext
    from tests.test_task_feedback import complete_capture, setup_pet

    pet, question, capture, ocr, knowledge = setup_pet(qt_app)
    try:
        task_id = question.begin_capture()
        complete_capture(capture)
        ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text="source"))
        question.confirm_and_ask(task_id, QuestionContext(source_task_id=task_id, text="q"))
        knowledge.answer_ready.emit(str(task_id), Answer(task_id=task_id, text="简短回答。"))
        assert pet._main_window is None
        actions = pet._bubble.follow_up_actions
        assert actions.isVisible()
        assert not actions.hint.isVisible()
        actions.preset_buttons[0].click()
        assert pet._follow_up_dialog is None
        assert "没看懂" in knowledge.requests[-1][0].text
        actions.preset_buttons[0].click()
        assert question.follow_up_pending
        assert len(knowledge.requests) == 2
        assert pet._bubble.follow_up_actions.cancel_button.isVisible()
        stale = knowledge.requests[-1][1]
        pet._bubble.follow_up_actions.cancel_button.click()
        assert pet._bubble.message_kind == "answer"
        assert pet._bubble.follow_up_actions.isVisible()
        knowledge.answer_ready.emit(str(stale), Answer(task_id=stale, text="obsolete"))
        assert pet._current_answer.text == "简短回答。"
        actions.custom_button.click()
        dialog = pet._follow_up_dialog
        assert dialog.isVisible()
        qt_app.processEvents()
        assert dialog.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
        mine, kanshan = dialog.transcript.messages
        assert mine.mine and not kanshan.mine
        assert mine.avatar.x() > mine.bubble.mapTo(mine, QPoint()).x()
        assert kanshan.avatar.x() < kanshan.bubble.mapTo(kanshan, QPoint()).x()
        assert not kanshan.avatar.pixmap().isNull()
        assert not mine.avatar.pixmap().isNull()
        assert "q" in dialog.transcript.toPlainText()
        assert "简短回答。" in dialog.transcript.toPlainText()
        assert len(knowledge.requests) == 2
        dialog.editor.setPlainText("再解释定义")
        dialog.preview_toggle.click()
        preview = dialog.preview.toPlainText()
        assert "再解释定义" in preview and "简短回答。" in preview
        dialog.send.click()
        assert knowledge.requests[-1][0].text == preview
        assert dialog.isVisible()
        assert "再解释定义" in dialog.transcript.toPlainText()
        rid = knowledge.requests[-1][1]
        knowledge.answer_ready.emit(str(rid), Answer(task_id=rid, text="第二轮回答"))
        assert dialog.isVisible()
        assert "第二轮回答" in dialog.transcript.toPlainText()
        assert "简短回答。" in dialog.transcript.toPlainText()
        assert dialog.transcript.toPlainText().count("再解释定义") == 1
        dialog.reject()
        assert pet._current_answer.text == "第二轮回答"
    finally:
        pet.close()


def test_conversation_presets_send_once_and_keep_unsubmitted_draft(qt_app, monkeypatch):
    from kanshan_pet.domain.question import OCRResult, QuestionContext
    from PySide6.QtWidgets import QPushButton
    from tests.test_task_feedback import complete_capture, setup_pet

    pet, question, capture, ocr, knowledge = setup_pet(qt_app)
    try:
        task_id = question.begin_capture()
        complete_capture(capture)
        ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text="source"))
        question.confirm_and_ask(
            task_id, QuestionContext(source_task_id=task_id, text="q", answer_mode="fast")
        )
        knowledge.answer_ready.emit(str(task_id), Answer(task_id=task_id, text="首轮回答"))
        pet._bubble.follow_up_actions.custom_button.click()
        dialog = pet._follow_up_dialog
        labels = ("看不懂", "深入解释", "举个例子")
        presets = {
            button.text(): button
            for button in dialog.findChildren(QPushButton)
            if button.text() in labels
        }
        assert set(presets) == set(labels)
        dialog.editor.setPlainText("我的草稿")
        presets["举个例子"].click()
        assert len(knowledge.requests) == 2
        assert "请结合一个具体例子帮助我理解。" in knowledge.requests[-1][0].text
        assert knowledge.requests[-1][0].answer_mode == "fast"
        assert question.follow_up_pending
        assert all(not button.isEnabled() for button in presets.values())
        presets["看不懂"].click()
        assert len(knowledge.requests) == 2
        dialog.cancel_button.click()
        assert dialog.editor.toPlainText() == "我的草稿"
        assert all(button.isEnabled() for button in presets.values())

        dialog.editor.clear()
        presets["深入解释"].click()
        assert question.follow_up_pending
        assert knowledge.requests[-1][0].answer_mode == "deep"
        dialog.cancel_button.click()
        assert not dialog.editor.toPlainText()

        monkeypatch.setattr(question, "ask_follow_up", lambda _task_id, _prompt: False)
        presets["看不懂"].click()
        assert not dialog.editor.toPlainText()
    finally:
        pet.close()


def test_conversation_window_preserves_draft_on_cancel_and_discards_old_session(qt_app):
    from kanshan_pet.domain.question import OCRResult, QuestionContext
    from tests.test_task_feedback import complete_capture, setup_pet

    pet, question, capture, ocr, knowledge = setup_pet(qt_app)
    try:
        task_id = question.begin_capture()
        complete_capture(capture)
        ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text="source"))
        question.confirm_and_ask(task_id, QuestionContext(source_task_id=task_id, text="q"))
        knowledge.answer_ready.emit(str(task_id), Answer(task_id=task_id, text="首轮回答"))
        pet._bubble.follow_up_actions.custom_button.click()
        dialog = pet._follow_up_dialog
        dialog.editor.setPlainText("再次追问")
        dialog.send.click()
        old = knowledge.requests[-1][1]
        assert dialog.cancel_button.isVisible()
        assert not dialog.send.isEnabled()
        dialog.cancel_button.click()
        assert dialog.editor.toPlainText() == "再次追问"
        assert "再次追问" not in dialog.transcript.toPlainText()
        assert dialog.send.isEnabled()
        knowledge.answer_ready.emit(str(old), Answer(task_id=old, text="过期回答"))
        assert "过期回答" not in dialog.transcript.toPlainText()
        dialog.send.click()
        current = knowledge.requests[-1][1]
        dialog.reject()
        assert pet._follow_up_dialog is None
        assert pet._bubble.follow_up_actions.cancel_button.isVisible()
        knowledge.answer_ready.emit(str(current), Answer(task_id=current, text="新回答"))
        pet._bubble.follow_up_actions.custom_button.click()
        dialog = pet._follow_up_dialog
        assert "新回答" in dialog.transcript.toPlainText()
        dialog.editor.setPlainText("还有疑问")
        dialog.send.click()
        old = knowledge.requests[-1][1]
        question.begin_capture()
        assert pet._follow_up_dialog is None
        assert not dialog.isVisible()
        knowledge.answer_ready.emit(str(old), Answer(task_id=old, text="旧会话回答"))
        assert pet._current_answer is None
    finally:
        pet.close()


def test_open_conversation_does_not_send_during_feeding(qt_app, tmp_path):
    from kanshan_pet.application.question_controller import QuestionController
    from kanshan_pet.domain.question import OCRResult, QuestionContext
    from kanshan_pet.infrastructure.preferences import PreferenceStore
    from kanshan_pet.ui.pet_window import PetWindow
    from tests.test_task_feedback import OCR, AppAdapter, Capture, complete_capture

    capture, ocr, client = Capture(), OCR(), Knowledge()
    question = QuestionController(capture, ocr, knowledge_client=client)
    feeding = FeedingController(LocalHistory(), client)
    adapter = AppAdapter(question)
    adapter.feeding_controller = feeding
    pet = PetWindow(adapter, preference_store=PreferenceStore(tmp_path / "prefs.ini"))
    pet.show()
    try:
        task_id = question.begin_capture()
        complete_capture(capture)
        ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text="source"))
        question.confirm_and_ask(task_id, QuestionContext(source_task_id=task_id, text="q"))
        client.answer_ready.emit(str(task_id), Answer(task_id=task_id, text="首轮回答"))
        pet._bubble.follow_up_actions.custom_button.click()
        dialog = pet._follow_up_dialog
        dialog.editor.setPlainText("待发送问题")
        assert dialog.send.isEnabled()
        assert feeding.begin(ScreenshotId("synthetic"))
        assert not dialog.send.isEnabled()
        assert "投喂" in dialog.status.text()
        dialog.send.click()
        assert len(client.requests) == 1
        assert feeding.cancel()
        assert dialog.send.isEnabled()
        assert dialog.editor.toPlainText() == "待发送问题"
    finally:
        pet.close()
        feeding.shutdown()


def test_long_answer_presets_restore_on_failure_and_do_not_run_out(qt_app):
    from kanshan_pet.domain.question import OCRResult, QuestionContext
    from tests.test_task_feedback import complete_capture, setup_pet

    pet, question, capture, ocr, knowledge = setup_pet(qt_app)
    try:
        task_id = question.begin_capture()
        complete_capture(capture)
        ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text="source"))
        question.confirm_and_ask(task_id, QuestionContext(source_task_id=task_id, text="q"))
        answer_text = "# Long answer\n\n" + "Explanation. " * 100
        knowledge.answer_ready.emit(str(task_id), Answer(task_id=task_id, text=answer_text))
        card = pet._answer_card
        assert card.isVisible()
        actions = card.follow_up_actions
        assert actions.isVisible()
        actions.preset_buttons[2].click()
        assert pet._follow_up_dialog is None
        assert "具体例子" in knowledge.requests[-1][0].text
        rid = knowledge.requests[-1][1]
        knowledge.failed.emit(str(rid), KnowledgeError("failed", "synthetic"))
        assert card.isVisible()
        assert "追问失败" in actions.hint.text()
        for _ in range(6):
            actions.preset_buttons[1].click()
            rid = knowledge.requests[-1][1]
            knowledge.answer_ready.emit(str(rid), Answer(task_id=rid, text=answer_text))
        assert card.isVisible()
        assert actions.choices.isVisible()
        assert question.can_follow_up
        assert len(question.conversation_turns) == 7
    finally:
        pet.close()


def test_pet_feeding_thinking_failure_and_celebration(qt_app, tmp_path):
    from time import monotonic

    from kanshan_pet.application.question_controller import QuestionController
    from kanshan_pet.infrastructure.preferences import PreferenceStore
    from kanshan_pet.ui.outfit_catalog_loader import OutfitCatalogLoader
    from kanshan_pet.ui.pet_window import PetWindow
    from PySide6.QtTest import QSignalSpy
    from tests.test_outfit_catalog import make_outfit
    from tests.test_outfit_discovery import make_character_root
    from tests.test_task_feedback import OCR, AppAdapter, Capture

    history = LocalHistory()
    client = Knowledge()
    feeding = FeedingController(history, client, min_processing_ms=0)
    question = QuestionController(Capture(), OCR(), knowledge_client=client)
    adapter = AppAdapter(question)
    adapter.feeding_controller = feeding
    pet = PetWindow(adapter, preference_store=PreferenceStore(tmp_path / "prefs.ini"))
    root = make_character_root(tmp_path)
    make_outfit(tmp_path, full=True)
    pet._outfit_loader = OutfitCatalogLoader(root)
    pet.show()
    try:
        pet._start_feeding_drag()
        assert pet._player.active_name == "feeding_wait"
        pet._finish_feeding_drag(False)
        assert pet._player.active_name == "idle"

        def direct_drop():
            assert feeding.begin(ScreenshotId("synthetic"))
            assert pet._player.active_name == "feeding_thinking"
            key = history.loaded[-1][1]
            history.completed.emit("feed_turns", key, (QuestionTurn("q", "a"),))
            history.completed.emit("check_note", key, False)
            assert pet._player.active_name == "feeding_thinking"
            assert client.requests[-1][1] == UUID(key)
            return key

        key = direct_drop()
        client.failed.emit(key, KnowledgeError("failed", "synthetic"))
        assert pet._player.active_name == "idle"
        assert "笔记生成失败" in "".join(pet._bubble._pages)
        key = direct_drop()
        client.answer_ready.emit(key, Answer(task_id=UUID(key), text="note"))
        assert pet._player.active_name == "feeding_thinking"
        done = QSignalSpy(pet._celebration_timer.timeout)
        started = monotonic()
        history.completed.emit("save_note", key, None)
        assert pet._player.active_name == "feeding_celebrate"
        assert "我学会啦！" in pet._bubble._pages
        assert pet.switch_outfit("winter")
        assert pet._player.active_name == "feeding_celebrate"
        assert done.wait(2400)
        assert monotonic() - started >= 1.7
        assert pet._player.active_name == "idle"
        before = len(client.requests)
        assert feeding.begin(ScreenshotId("synthetic"))
        key = history.loaded[-1][1]
        history.completed.emit("feed_turns", key, (QuestionTurn("q", "a"),))
        history.completed.emit("check_note", key, True)
        assert pet._player.active_name == "feeding_celebrate"
        assert "已经学会" in "".join(pet._bubble._pages)
        assert len(client.requests) == before
    finally:
        pet.close()
        feeding.shutdown()
