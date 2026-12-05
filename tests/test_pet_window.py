"""Public Qt behavior of the GIF desktop pet."""

import shutil
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
from kanshan_pet.domain.task import TaskState
from kanshan_pet.infrastructure.first_time_store import FirstTimeStore
from kanshan_pet.ui.animation_catalog import load_catalog
from kanshan_pet.ui.animation_player import AnimationPlayer
from kanshan_pet.ui.answer_card import AnswerCard
from kanshan_pet.ui.dialogue_bubble import DialogueBubble
from kanshan_pet.ui.pet_window import PetWindow
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QMouseEvent
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication


@pytest.fixture
def window(qt_app):
    pet = PetWindow()
    pet.show()
    qt_app.processEvents()
    yield pet
    pet.close()
    qt_app.processEvents()


def test_window_shows_idle_gif_with_transparent_hit_region(window):
    assert window.size().width() == 128
    assert window.size().height() == 128
    assert window.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert window.windowFlags() & Qt.WindowType.Tool
    assert window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    assert window.testAttribute(Qt.WidgetAttribute.WA_QuitOnClose)
    assert window.isVisible()
    player = window.findChild(AnimationPlayer)
    assert player is not None
    assert player.active_name == "idle"
    assert window.mask().contains(QPoint(64, 64))
    assert not window.mask().contains(QPoint(0, 0))
    image = window.grab().toImage()
    assert image.pixelColor(64, 64).alpha() > 0
    assert image.pixelColor(0, 0).alpha() == 0


def test_context_menu_is_discoverable_from_the_pet(window, qt_app):
    assert "右键" in window.toolTip()
    QTest.mouseClick(window, Qt.MouseButton.RightButton, pos=QPoint(64, 64))
    qt_app.processEvents()
    assert window._menu.isVisible()
    assert [button.text() for button in window._menu.buttons] == ["截图识别", "打开主窗口"]
    QTest.keyClick(window._menu, Qt.Key.Key_Escape)
    assert window.isVisible() and not window._menu.isVisible()


def test_context_menu_starts_user_requested_screenshot_and_closes_controller(qt_app):
    class FakeController(QObject):
        review_ready = Signal(str, object)
        no_text_detected = Signal(str)
        failed = Signal(str, object)

        def __init__(self):
            super().__init__()
            self.started = 0
            self.closed = 0

        def begin_capture(self):
            self.started += 1

        def shutdown(self):
            self.closed += 1

    controller = FakeController()
    pet = PetWindow(app_controller=controller)
    actions = {action.text(): action for action in pet._menu.buttons}

    assert "\u622a\u56fe\u8bc6\u522b" in actions
    actions["\u622a\u56fe\u8bc6\u522b"].click()
    assert controller.started == 1
    pet.close()
    assert controller.closed == 1


def test_main_window_opens_embedded_history(qt_app):
    class FakeHistory(QObject):
        screenshots_listed = Signal(object)
        thumbnail_ready = Signal(object, object)
        screenshot_saved = Signal(object)
        original_loaded = Signal(object, object)
        screenshot_deleted = Signal(object, bool)
        failed = Signal(str, str)

        def list_screenshots(self):
            pass

    class FakeController(QObject):
        review_ready = Signal(str, object)
        no_text_detected = Signal(str)
        failed = Signal(str, object)

        def __init__(self):
            super().__init__()
            self.history_controller = FakeHistory()

        def begin_capture(self):
            pass

        def shutdown(self):
            pass

    pet = PetWindow(app_controller=FakeController())
    pet.open_main_window()
    pet._main_window._nav.button(1).click()
    qt_app.processEvents()
    assert pet._main_window.history.isVisible()
    assert not pet._main_window.history.isWindow()
    pet.close()


def test_click_feedback_returns_to_idle(window, qt_app):
    player = window.findChild(AnimationPlayer)
    finished = QSignalSpy(player.finished)
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=QPoint(64, 64))
    qt_app.processEvents()
    assert player.active_name == "clicked"
    assert finished.wait(5500)
    qt_app.processEvents()
    assert player.active_name == "idle"


def test_repeated_clicks_reuse_movie_objects(window, qt_app):
    player = window.findChild(AnimationPlayer)
    movies = {}
    selections = []
    for _ in range(14):
        region = window.mask()
        point = next(
            QPoint(x, y)
            for y in range(20, 110)
            for x in range(20, 110)
            if region.contains(QPoint(x, y))
        )
        QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=point)
        assert player.active_name == "clicked"
        movie = player.active_movie
        filename = movie.fileName()
        assert movies.setdefault(filename, movie) is movie
        selections.append(filename)
    qt_app.processEvents()
    assert player.active_name == "clicked"
    assert len(set(selections[:7])) == len(set(selections[7:])) == 7
    assert all(a != b for a, b in zip(selections, selections[1:], strict=False))
    assert len(player._movies) == 8
    assert QSignalSpy(player.finished).wait(5500)
    assert player.active_name == "idle"


def test_non_character_or_right_click_does_not_trigger_feedback(window, qt_app):
    player = window.findChild(AnimationPlayer)
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=QPoint(1, 1))
    qt_app.processEvents()
    assert player.active_name == "idle"
    QTest.mouseClick(window, Qt.MouseButton.RightButton, pos=QPoint(64, 64))
    qt_app.processEvents()
    assert player.active_name == "idle"


def send_mouse(window, kind, local, global_pos, button, buttons):
    event = QMouseEvent(kind, QPointF(local), QPointF(global_pos), button, buttons, Qt.NoModifier)
    QApplication.sendEvent(window, event)


class StatefulController(QObject):
    review_ready = Signal(str, object)
    no_text_detected = Signal(str)
    failed = Signal(str, object)
    state_changed = Signal(str, object)

    def __init__(self):
        super().__init__()
        self.question_controller = self
        self.task_id = None
        self.state = TaskState.IDLE

    def begin_capture(self):
        self.change(TaskState.CAPTURING, uuid4())

    def change(self, state, task_id=None):
        self.task_id = task_id or self.task_id
        self.state = state
        self.state_changed.emit(str(self.task_id), state)

    def shutdown(self):
        pass


def test_first_time_ack_and_restart(qt_app, tmp_path):
    store = FirstTimeStore(tmp_path / "first_time.ini")
    pet = PetWindow()
    pet.show()
    pet.offer_first_time_guide(store)
    assert pet._first_time_guide.isVisible()
    pet._first_time_guide.dismiss_button.click()
    assert store.is_completed()
    assert not pet._first_time_guide.isVisible()
    pet.close()
    for _ in range(2):
        restarted = PetWindow()
        restarted.show()
        restarted.offer_first_time_guide(FirstTimeStore(store.path))
        assert restarted._first_time_guide is None
        restarted.close()


def test_first_time_marks_completion_only_at_end_of_walkthrough(qt_app, tmp_path):
    store = FirstTimeStore(tmp_path / "first_time.ini")
    pet = PetWindow()
    pet.show()
    pet.offer_first_time_guide(store)
    try:
        guide = pet._first_time_guide
        guide.next_button.click()
        assert guide.isVisible() and not store.is_completed()
        guide.next_button.click()
        assert guide.isVisible() and not store.is_completed()
        guide.next_button.click()
        assert not guide.isVisible() and store.is_completed()
        assert pet._main_window.isVisible()
    finally:
        pet.close()


def test_first_time_menu_and_guide_capture_preserve_progress(qt_app, tmp_path):
    for entry in ("menu", "guide", "home"):
        controller = StatefulController()
        store = FirstTimeStore(tmp_path / f"{entry}.ini")
        pet = PetWindow(controller)
        pet.show()
        pet.offer_first_time_guide(store)
        assert pet._first_time_guide.isVisible()
        if entry == "menu":
            pet._menu._buttons_by_label["截图识别"].click()
        elif entry == "guide":
            pet._first_time_guide.capture_button.click()
        else:
            pet._main_window.capture_button.click()
        assert controller.state == TaskState.CAPTURING
        assert not store.is_completed()
        assert not pet._first_time_guide.isVisible()
        assert not pet._main_window.isVisible()
        controller.change(TaskState.OCR_PENDING)
        assert pet._first_time_guide.isVisible()
        assert pet._first_time_guide.step == 0
        assert not store.is_completed()
        pet.close()


def test_first_time_unfinished_reappears_and_task_does_not_hide(qt_app, tmp_path):
    store = FirstTimeStore(tmp_path / "first_time.ini")
    controller = StatefulController()
    pet = PetWindow(controller)
    pet.show()
    pet.offer_first_time_guide(store)
    assert pet._first_time_guide.isVisible()
    controller.change(TaskState.OCR_PENDING, uuid4())
    assert pet._first_time_guide.isVisible()
    assert not store.is_completed()
    pet.close()
    restarted = PetWindow()
    restarted.show()
    restarted.offer_first_time_guide(store)
    assert restarted._first_time_guide.isVisible()
    restarted.close()


def test_first_time_failed_write_only_hides_for_session(qt_app, tmp_path):
    path = tmp_path / "parent_file"
    path.write_text("x", encoding="utf-8")
    store = FirstTimeStore(path / "first_time.ini")
    pet = PetWindow()
    pet.show()
    pet.offer_first_time_guide(store)
    pet._first_time_guide.dismiss_button.click()
    pet.offer_first_time_guide(store)
    assert not pet._first_time_guide.isVisible()
    assert not store.is_completed()
    pet.close()


@pytest.mark.parametrize("outcome", [TaskState.CANCELLED, TaskState.FAILED, TaskState.OCR_PENDING])
def test_capture_restore_keeps_later_step_even_on_failure(qt_app, tmp_path, outcome):
    controller = StatefulController()
    calls = []
    original = controller.begin_capture

    def capture():
        calls.append(True)
        original()

    controller.begin_capture = capture
    store = FirstTimeStore(tmp_path / "first_time.ini")
    pet = PetWindow(controller)
    pet.show()
    pet.offer_first_time_guide(store)
    guide = pet._first_time_guide
    guide.next_button.click()
    assert guide.step == 1
    pet._menu._buttons_by_label["截图识别"].click()
    assert calls == [True]
    assert not guide.isVisible() and guide.active
    controller.change(outcome)
    assert guide.isVisible() and guide.step == 1
    assert not store.is_completed()
    guide.next_button.click()
    assert guide.step == 2
    pet.close()


def test_first_time_guide_stays_with_main_window_and_closes(qt_app, tmp_path):
    pet = PetWindow()
    pet.show()
    pet.offer_first_time_guide(FirstTimeStore(tmp_path / "first_time.ini"))
    main = pet._main_window
    guide = pet._first_time_guide
    assert guide.parentWidget() is main
    pet.move(pet.x() - 30, pet.y() - 30)
    qt_app.processEvents()
    assert main.rect().contains(guide.geometry())
    main.close()
    assert not guide.isVisible()
    pet.open_main_window()
    assert guide.isVisible() and guide.step == 0
    pet.close()
    assert not guide.isVisible()


def test_first_time_can_replay_from_main_window_without_rewriting_marker(
    qt_app, tmp_path, monkeypatch
):
    store = FirstTimeStore(tmp_path / "first_time.ini")
    assert store.mark_completed()
    pet = PetWindow()
    pet.show()
    pet.offer_first_time_guide(store)
    monkeypatch.setattr(store, "mark_completed", lambda: pytest.fail("unnecessary marker write"))
    try:
        pet.open_main_window()
        main = pet._main_window
        main.guide_button.click()
        guide = pet._first_time_guide
        assert guide.isVisible()
        guide.next_button.click()
        guide.dismiss_button.click()
        assert not guide.isVisible()
        main.guide_button.click()
        assert guide.isVisible()
        assert "截图" in guide.title.text()
        guide.dismiss_button.click()
        assert main.isVisible()
        assert store.is_completed()
    finally:
        pet.close()


def test_manual_guide_available_while_asking_and_does_not_restart_active_step(qt_app, tmp_path):
    controller = StatefulController()
    store = FirstTimeStore(tmp_path / "first_time.ini")
    assert store.mark_completed()
    pet = PetWindow(controller)
    pet.show()
    pet.offer_first_time_guide(store)
    try:
        controller.change(TaskState.ASK_PENDING, uuid4())
        pet.open_main_window()
        pet._main_window.guide_button.click()
        guide = pet._first_time_guide
        assert guide.isVisible() and guide.step == 0
        guide.next_button.click()
        pet._main_window.guide_button.click()
        assert guide.isVisible() and guide.step == 1
        assert controller.state == TaskState.ASK_PENDING
        guide.next_button.click()
        guide.next_button.click()
        assert not guide.isVisible() and controller.state == TaskState.ASK_PENDING
    finally:
        pet.close()


def test_request_guide_during_selection_resumes_after_selection(qt_app, tmp_path):
    controller = StatefulController()
    store = FirstTimeStore(tmp_path / "first_time.ini")
    assert store.mark_completed()
    pet = PetWindow(controller)
    pet.show()
    pet.offer_first_time_guide(store)
    try:
        pet.begin_desktop_capture()
        pet.open_first_time_guide()
        guide = pet._first_time_guide
        assert guide.active and not guide.isVisible()
        assert not pet._main_window.isVisible()
        controller.change(TaskState.CANCELLED)
        assert guide.isVisible() and guide.step == 0
    finally:
        pet.close()


def test_completed_first_time_does_not_rewrite_on_later_capture(qt_app, tmp_path, monkeypatch):
    controller = StatefulController()
    store = FirstTimeStore(tmp_path / "first_time.ini")
    assert store.mark_completed()
    pet = PetWindow(controller)
    pet.show()
    pet.offer_first_time_guide(store)
    monkeypatch.setattr(store, "mark_completed", lambda: pytest.fail("unnecessary marker write"))
    pet._menu._buttons_by_label["截图识别"].click()
    assert controller.state == TaskState.CAPTURING
    pet.close()


def test_task_action_uses_current_controller_even_before_review_panel(qt_app, monkeypatch):
    import kanshan_pet.ui.pet_window as pet_module

    catalog = load_catalog()
    animations = dict(catalog.animations)
    for name, source in (
        ("reading", "idle"),
        ("thinking", "idle"),
        ("answering", "clicked"),
        ("error", "clicked"),
    ):
        animations[name] = animations[source]
    monkeypatch.setattr(pet_module, "load_catalog", lambda: replace(catalog, animations=animations))
    controller = StatefulController()
    pet = PetWindow(controller)
    pet.show()
    qt_app.processEvents()
    try:
        controller.begin_capture()
        assert pet._player.active_name == "idle"
        assert pet._question_panel.source_task_id is None
        for state, expected in (
            (TaskState.OCR_PENDING, "reading"),
            (TaskState.REVIEW_REQUIRED, "reading"),
            (TaskState.ASK_PENDING, "thinking"),
            (TaskState.ANSWER_READY, "answering"),
            (TaskState.FAILED, "error"),
            (TaskState.CANCELLED, "idle"),
        ):
            controller.change(state)
            assert pet._player.active_name == expected
        stale = str(uuid4())
        controller.state_changed.emit(stale, TaskState.ASK_PENDING)
        assert pet._player.active_name == "idle"
    finally:
        pet.close()


def test_click_and_drag_do_not_interrupt_task_action(qt_app, monkeypatch):
    import kanshan_pet.ui.pet_window as pet_module

    catalog = load_catalog()
    monkeypatch.setattr(
        pet_module,
        "load_catalog",
        lambda: replace(
            catalog,
            animations={
                **catalog.animations,
                "reading": catalog.animations["idle"],
                "thinking": catalog.animations["idle"],
            },
        ),
    )
    controller = StatefulController()
    pet = PetWindow(controller)
    pet.show()
    qt_app.processEvents()
    try:
        controller.begin_capture()
        controller.change(TaskState.OCR_PENDING)
        QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=QPoint(64, 64))
        assert pet._player.active_name == "reading"
        assert not pet._idle_action_timer.isActive()
        controller.change(TaskState.ASK_PENDING)
        assert pet._player.active_name == "thinking"
        center = QPoint(64, 64)
        send_mouse(
            pet,
            QEvent.Type.MouseButtonPress,
            center,
            pet.pos() + center,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
        )
        send_mouse(
            pet,
            QEvent.Type.MouseMove,
            center,
            pet.pos() + center + QPoint(80, 0),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
        )
        assert pet._player.active_name == "thinking"
        send_mouse(
            pet,
            QEvent.Type.MouseButtonRelease,
            center,
            pet.pos() + center,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
        )
        assert pet._player.active_name == "thinking"
    finally:
        pet.close()


def test_task_status_copy_and_new_task_cleanup(qt_app):
    controller = StatefulController()
    pet = PetWindow(controller)
    pet.show()
    qt_app.processEvents()
    bubble = pet._bubble
    try:
        controller.begin_capture()
        old_id = str(controller.task_id)
        controller.change(TaskState.OCR_PENDING)
        assert bubble.message_kind == "status"
        assert bubble.message_task_id == old_id
        assert bubble._pages == ("正在本地识别…",)
        pet._show_local_line("click")
        assert bubble._pages == ("正在本地识别…",)
        controller.change(TaskState.REVIEW_REQUIRED)
        assert bubble._pages == ("请检查识别内容，再确认提问。",)
        controller.change(TaskState.ASK_PENDING)
        assert bubble._pages == ("正在寻找答案…",)
        bubble.show_message("等待选择", kind="feedback", task_id=old_id)
        controller.begin_capture()
        assert bubble.message_kind is None
        controller.state_changed.emit(old_id, TaskState.FAILED)
        assert bubble.message_task_id is None
        controller.change(TaskState.CANCELLED)
        assert bubble.message_kind is None
    finally:
        pet.close()


def test_lost_mouse_grab_restores_current_task_action(qt_app, monkeypatch):
    import kanshan_pet.ui.pet_window as pet_module

    catalog = load_catalog()
    monkeypatch.setattr(
        pet_module,
        "load_catalog",
        lambda: replace(
            catalog, animations={**catalog.animations, "thinking": catalog.animations["idle"]}
        ),
    )
    controller = StatefulController()
    pet = PetWindow(controller)
    pet.show()
    qt_app.processEvents()
    try:
        controller.begin_capture()
        controller.change(TaskState.ASK_PENDING)
        center = QPoint(64, 64)
        send_mouse(
            pet,
            QEvent.Type.MouseButtonPress,
            center,
            pet.pos() + center,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
        )
        send_mouse(
            pet,
            QEvent.Type.MouseMove,
            center,
            pet.pos() + center + QPoint(80, 0),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
        )
        assert pet._player.active_name == "thinking"
        QApplication.sendEvent(pet, QEvent(QEvent.Type.UngrabMouse))
        assert pet._player.active_name == "thinking"
    finally:
        pet.close()


@pytest.mark.parametrize(
    "terminal,action", [(TaskState.ANSWER_READY, "answering"), (TaskState.FAILED, "error")]
)
def test_optional_terminal_reaction_finishes_to_idle(qt_app, monkeypatch, terminal, action):
    import kanshan_pet.ui.pet_window as pet_module

    catalog = load_catalog()
    monkeypatch.setattr(
        pet_module,
        "load_catalog",
        lambda: replace(
            catalog, animations={**catalog.animations, action: catalog.animations["clicked"]}
        ),
    )
    controller = StatefulController()
    pet = PetWindow(controller)
    pet.show()
    qt_app.processEvents()
    try:
        controller.begin_capture()
        finished = QSignalSpy(pet._player.finished)
        controller.change(terminal)
        assert pet._player.active_name == action
        assert finished.wait(2000)
        assert pet._player.active_name == "idle"

        center = QPoint(64, 64)
        clicked = QSignalSpy(pet._player.finished)
        QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=center)
        assert pet._player.active_name == "clicked"
        assert clicked.wait(5500)
        assert pet._player.active_name == "idle"

        send_mouse(
            pet,
            QEvent.Type.MouseButtonPress,
            center,
            pet.pos() + center,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
        )
        send_mouse(
            pet,
            QEvent.Type.MouseMove,
            center,
            pet.pos() + center + QPoint(80, 0),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
        )
        assert pet._player.active_name == "dragging"
        send_mouse(
            pet,
            QEvent.Type.MouseButtonRelease,
            center,
            pet.pos() + center,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
        )
        assert pet._player.active_name == "idle"
    finally:
        pet.close()


def test_task_preempts_click_and_terminal_reaction_plays_once(qt_app, monkeypatch):
    import kanshan_pet.ui.pet_window as pet_module

    catalog = load_catalog()
    monkeypatch.setattr(
        pet_module,
        "load_catalog",
        lambda: replace(
            catalog,
            animations={**catalog.animations, "answering": catalog.animations["clicked"]},
        ),
    )
    controller = StatefulController()
    pet = PetWindow(controller)
    pet.show()
    qt_app.processEvents()
    try:
        center = QPoint(64, 64)
        QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=center)
        assert pet._player.active_name == "clicked"
        controller.begin_capture()
        assert pet._player.active_name == "idle"
        controller.change(TaskState.OCR_PENDING)
        assert pet._player.active_name == "reading"
        controller.change(TaskState.ANSWER_READY)
        assert pet._player.active_name == "answering"
        QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=center)
        assert pet._player.active_name == "answering"
        assert QSignalSpy(pet._player.finished).wait(2000)
        assert pet._player.active_name == "idle"
        assert pet._idle_action_timer.isActive()
    finally:
        pet.close()


@pytest.mark.parametrize("distance", [48, 49])
def test_drag_release_snaps_only_inside_threshold(window, monkeypatch, distance):
    screen = QGuiApplication.primaryScreen()
    area = screen.availableGeometry()
    monkeypatch.setattr(QGuiApplication, "screenAt", lambda _: screen)
    window.move(area.left() + 200, area.top() + 200)
    center = QPoint(64, 64)
    send_mouse(
        window,
        QEvent.Type.MouseButtonPress,
        center,
        window.pos() + center,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
    )
    target = QPoint(area.left() + distance, area.top() + 200)
    pointer = target + center
    send_mouse(
        window,
        QEvent.Type.MouseMove,
        center,
        pointer,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
    )
    assert window.pos() == target
    send_mouse(
        window,
        QEvent.Type.MouseButtonRelease,
        center,
        pointer,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
    )
    assert window.pos().x() == area.left() + (0 if distance == 48 else 49)
    assert window.findChild(AnimationPlayer).active_name == "idle"


def test_release_without_screen_keeps_drag_position(window, monkeypatch):
    screen = QGuiApplication.primaryScreen()
    area = screen.availableGeometry()
    monkeypatch.setattr(QGuiApplication, "screenAt", lambda _: screen)
    window.move(area.left() + 200, area.top() + 200)
    center = QPoint(64, 64)
    send_mouse(
        window,
        QEvent.Type.MouseButtonPress,
        center,
        window.pos() + center,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
    )
    target = QPoint(area.left() + 16, area.top() + 200)
    pointer = target + center
    send_mouse(
        window,
        QEvent.Type.MouseMove,
        center,
        pointer,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
    )
    monkeypatch.setattr(QGuiApplication, "screenAt", lambda _: None)
    send_mouse(
        window,
        QEvent.Type.MouseButtonRelease,
        center,
        pointer,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
    )
    assert window.pos() == target


def test_click_and_drag_use_one_owned_bubble_and_keep_gifs(window, qt_app, monkeypatch):
    from kanshan_pet.ui import pet_window

    monkeypatch.setattr(pet_window.DialogueLineSelector, "choose_line", lambda self, event: event)
    bubble = window.findChild(DialogueBubble)
    assert bubble is not None
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=QPoint(64, 64))
    assert window.findChild(AnimationPlayer).active_name == "clicked"
    assert bubble.isVisible()
    center = QPoint(64, 64)
    origin = window.pos()
    send_mouse(
        window,
        QEvent.Type.MouseButtonPress,
        center,
        origin + center,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
    )
    pointer = origin + center + QPoint(-40, 0)
    send_mouse(
        window,
        QEvent.Type.MouseMove,
        center,
        pointer,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
    )
    assert window.findChild(AnimationPlayer).active_name == "dragging"
    assert bubble.isVisible()
    send_mouse(
        window,
        QEvent.Type.MouseButtonRelease,
        center,
        pointer,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
    )
    assert window.findChild(AnimationPlayer).active_name == "idle"
    assert window.findChildren(DialogueBubble) == [bubble]
    assert bubble.isVisible()


def test_answer_is_not_replaced_by_local_dialogue(window, monkeypatch):
    from kanshan_pet.ui import pet_window

    monkeypatch.setattr(pet_window.DialogueLineSelector, "choose_line", lambda self, event: "local")
    window.show_message("  ")
    bubble = window.findChild(DialogueBubble)
    assert not bubble.isVisible()
    window.show_message("answer", kind="answer")
    assert bubble.message_kind == "answer"
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=QPoint(64, 64))
    assert bubble.message_kind == "answer"
    assert bubble._pages == ("answer",)
    window.close()
    assert not bubble.isVisible()
    assert not any(timer.isActive() for timer in bubble.findChildren(QTimer))


def test_no_text_feedback_bypasses_daily_pool_and_resists_daily_interaction(qt_app, monkeypatch):
    from kanshan_pet.ui import pet_window

    class FakeController(QObject):
        review_ready = Signal(str, object)
        no_text_detected = Signal(str)
        failed = Signal(str, object)

        def begin_capture(self):
            pass

        def shutdown(self):
            pass

    monkeypatch.setattr(
        pet_window,
        "choose_feedback_line",
        lambda event, rng: "对不起啊，我看不清，再拍一次吧。",
    )
    monkeypatch.setattr(
        pet_window.DialogueLineSelector, "choose_line", lambda self, event: "日常台词"
    )
    controller = FakeController()
    window = PetWindow(app_controller=controller)
    try:
        controller.no_text_detected.emit("task-no-text")
        bubble = window.findChild(DialogueBubble)
        assert bubble.message_kind == "feedback"
        assert bubble._pages == ("对不起啊，我看不清，再拍一次吧。",)

        window._show_local_line("click")

        assert bubble.message_kind == "feedback"
        assert bubble._pages == ("对不起啊，我看不清，再拍一次吧。",)
    finally:
        window.close()


def test_invalid_interactions_never_start_dialogue(window, monkeypatch):
    from kanshan_pet.ui import pet_window

    monkeypatch.setattr(
        pet_window.DialogueLineSelector, "choose_line", lambda self, event: "unexpected"
    )
    bubble = window.findChild(DialogueBubble)
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=QPoint(1, 1))
    QTest.mouseClick(window, Qt.MouseButton.RightButton, pos=QPoint(64, 64))
    assert not bubble.isVisible()
    center = QPoint(64, 64)
    origin = window.pos()
    send_mouse(
        window,
        QEvent.Type.MouseButtonPress,
        center,
        origin + center,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
    )
    QApplication.sendEvent(window, QEvent(QEvent.Type.UngrabMouse))
    send_mouse(
        window,
        QEvent.Type.MouseButtonRelease,
        center,
        origin + center,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
    )
    assert not bubble.isVisible()


def test_visible_bubble_follows_pet_without_covering_it(window, qt_app):
    window.show_message("跟随测试", kind="answer")
    bubble = window.findChild(DialogueBubble)
    screen = QGuiApplication.primaryScreen()
    area = screen.availableGeometry()
    window.move(area.left() + 240, area.top() + 300)
    qt_app.processEvents()
    assert area.contains(bubble.geometry())
    assert not bubble.geometry().intersects(window.geometry())
    first = bubble.pos()
    window.move(area.left() + 320, area.top() + 300)
    qt_app.processEvents()
    assert bubble.pos() != first


def test_under_threshold_is_click(window):
    threshold = QApplication.startDragDistance()
    origin = window.pos()
    center = QPoint(64, 64)
    player = window.findChild(AnimationPlayer)
    send_mouse(
        window,
        QEvent.Type.MouseButtonPress,
        center,
        origin + center,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
    )
    short = QPoint(threshold - 1, 0)
    send_mouse(
        window,
        QEvent.Type.MouseMove,
        center + short,
        origin + center + short,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
    )
    assert window.pos() == origin
    send_mouse(
        window,
        QEvent.Type.MouseButtonRelease,
        center + short,
        origin + center + short,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
    )
    assert player.active_name == "clicked"


def test_threshold_move_drags_without_click(window, qt_app):
    threshold = QApplication.startDragDistance()
    origin = window.pos()
    center = QPoint(64, 64)
    player = window.findChild(AnimationPlayer)
    send_mouse(
        window,
        QEvent.Type.MouseButtonPress,
        center,
        origin + center,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
    )
    far = QPoint(-threshold, 0)
    send_mouse(
        window,
        QEvent.Type.MouseMove,
        center + far,
        origin + center + far,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
    )
    qt_app.processEvents()
    assert window.pos() != origin
    assert player.active_name == "dragging"
    send_mouse(
        window,
        QEvent.Type.MouseButtonRelease,
        center,
        window.pos() + center,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
    )
    assert player.active_name == "idle"


def test_drag_clamps_to_available_geometry_even_with_negative_coordinates():
    from kanshan_pet.ui.pet_window import _clamp_to_available

    available = QRect(-1200, -100, 1000, 800)
    size = QSize(128, 128)
    assert _clamp_to_available(QPoint(-2000, -500), available, size) == QPoint(-1200, -100)
    assert _clamp_to_available(QPoint(100, 1000), available, size) == QPoint(-328, 572)


@pytest.mark.parametrize("window_screen_available", [True, False])
def test_drag_uses_screen_fallback(window, monkeypatch, window_screen_available):
    screen = window.screen()
    assert screen is not None
    monkeypatch.setattr(QGuiApplication, "screenAt", lambda _: None)
    if not window_screen_available:
        monkeypatch.setattr(window, "screen", lambda: None)
        screen = QGuiApplication.primaryScreen()
        assert screen is not None
    center = QPoint(64, 64)
    origin = window.pos()
    send_mouse(
        window,
        QEvent.Type.MouseButtonPress,
        center,
        origin + center,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
    )
    pointer = QPoint(-2000, -2000)
    send_mouse(
        window,
        QEvent.Type.MouseMove,
        center,
        pointer,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
    )
    assert window.pos() == screen.availableGeometry().topLeft()
    send_mouse(
        window,
        QEvent.Type.MouseButtonRelease,
        center,
        pointer,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
    )


def test_interrupted_press_drops_late_release(window):
    player = window.findChild(AnimationPlayer)
    center = QPoint(64, 64)
    origin = window.pos()
    send_mouse(
        window,
        QEvent.Type.MouseButtonPress,
        center,
        origin + center,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
    )
    QApplication.sendEvent(window, QEvent(QEvent.Type.UngrabMouse))
    send_mouse(
        window,
        QEvent.Type.MouseButtonRelease,
        center,
        origin + center,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
    )
    assert player.active_name == "idle"
    assert not window.findChildren(QTimer)[0].isActive()
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=center)
    assert player.active_name == "clicked"


def test_window_deactivation_during_drag_restores_idle(window):
    player = window.findChild(AnimationPlayer)
    center = QPoint(64, 64)
    origin = window.pos()
    send_mouse(
        window,
        QEvent.Type.MouseButtonPress,
        center,
        origin + center,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
    )
    pointer = origin + center + QPoint(-QApplication.startDragDistance(), 0)
    send_mouse(
        window,
        QEvent.Type.MouseMove,
        center,
        pointer,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
    )
    assert player.active_name == "dragging"
    QApplication.sendEvent(window, QEvent(QEvent.Type.WindowDeactivate))
    assert player.active_name == "idle"
    send_mouse(
        window,
        QEvent.Type.MouseButtonRelease,
        center,
        pointer,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
    )
    assert player.active_name == "idle"
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=center)
    assert player.active_name == "clicked"


def test_click_uses_registered_variant_without_changing_window_code(qt_app, monkeypatch, tmp_path):
    from kanshan_pet.ui import pet_window
    from tests.test_pet_animations import configured_pack

    variant = {
        "file": "clicked_alt.gif",
        "repeat": False,
        "source_box": [15, 103, 274, 414],
        "max_duration_ms": 1600,
    }
    manifest = configured_pack(tmp_path, variants={"clicked": [variant]})
    shutil.copyfile(
        manifest.parent / "animations/clicked.gif", manifest.parent / "animations/clicked_alt.gif"
    )
    monkeypatch.setattr(pet_window, "load_catalog", lambda: load_catalog(manifest))
    pet = PetWindow()
    pet.show()
    qt_app.processEvents()
    player = pet.findChild(AnimationPlayer)
    try:
        QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=QPoint(64, 64))
        first = player.active_movie.fileName()
        assert QSignalSpy(player.finished).wait(2000)
        QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=QPoint(64, 64))
        second = player.active_movie.fileName()
        assert first != second
        assert {Path(first).name, Path(second).name} == {"clicked.gif", "clicked_alt.gif"}
    finally:
        pet.close()


def test_configured_idle_action_runs_and_returns_to_idle(qt_app, monkeypatch, tmp_path):
    from kanshan_pet.ui import pet_window
    from tests.test_pet_animations import configured_pack

    action = {
        "file": "clicked.gif",
        "repeat": False,
        "source_box": [15, 103, 274, 414],
        "max_duration_ms": 1600,
    }
    manifest = configured_pack(tmp_path, idle_actions=[action], interval=30)
    monkeypatch.setattr(pet_window, "load_catalog", lambda: load_catalog(manifest))
    pet = PetWindow()
    pet.show()
    player = pet.findChild(AnimationPlayer)
    try:
        finished = QSignalSpy(player.finished)
        assert finished.wait(2000)
        assert finished.at(0)[0] == "idle_action"
        assert player.active_name == "idle"
    finally:
        pet.close()


def test_missing_character_pack_keeps_placeholder_interactive(qt_app, monkeypatch):
    from kanshan_pet.ui import pet_window

    def unavailable():
        raise ValueError("missing manifest")

    monkeypatch.setattr(pet_window, "load_catalog", unavailable)
    pet = PetWindow()
    pet.show()
    qt_app.processEvents()
    try:
        idle = pet.grab().toImage().pixelColor(64, 64)
        QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=QPoint(64, 64))
        qt_app.processEvents()
        assert pet.grab().toImage().pixelColor(64, 64) != idle
    finally:
        pet.close()


def test_asset_deleted_after_catalog_load_falls_back_cleanly(qt_app, monkeypatch, tmp_path):
    from kanshan_pet.ui import pet_window
    from tests.test_pet_animations import configured_pack

    manifest = configured_pack(tmp_path)
    catalog = load_catalog(manifest)
    (manifest.parent / "animations/idle.gif").unlink()
    monkeypatch.setattr(pet_window, "load_catalog", lambda: catalog)
    pet = PetWindow()
    pet.show()
    qt_app.processEvents()
    try:
        assert pet.grab().toImage().pixelColor(64, 64).alpha() > 0
        assert pet.findChild(AnimationPlayer).active_name is None
    finally:
        pet.close()


def test_close_stops_gif_and_all_window_timers(window, qt_app):
    player = window.findChild(AnimationPlayer)
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=QPoint(64, 64))
    assert player.is_playing
    window.close()
    qt_app.processEvents()
    assert not player.is_playing
    assert not any(timer.isActive() for timer in window.findChildren(QTimer))


def test_v2_optional_gif_removed_after_load_falls_back_and_closes(qt_app, monkeypatch, tmp_path):
    from kanshan_pet.ui import pet_window
    from kanshan_pet.ui.animation_catalog import DEFAULT_MANIFEST
    from tests.test_outfit_catalog import change_manifest, make_outfit

    manifest = make_outfit(tmp_path, full=True)
    shutil.copyfile(
        DEFAULT_MANIFEST.parent / "animations" / "thinking.gif",
        manifest.parent / "animations" / "feeding_wait.gif",
    )
    change_manifest(
        manifest,
        lambda raw: raw["animations"]["feeding_wait"].update(file="feeding_wait.gif"),
    )
    catalog = load_catalog(manifest)
    (manifest.parent / "animations" / "feeding_wait.gif").unlink()
    monkeypatch.setattr(pet_window, "load_catalog", lambda: catalog)
    pet = PetWindow()
    pet.show()
    qt_app.processEvents()
    player = pet.findChild(AnimationPlayer)
    try:
        pet._play_state("feeding_wait")
        qt_app.processEvents()
        assert player.active_name == "idle"
        assert pet.grab().toImage().pixelColor(64, 64).alpha() > 0
    finally:
        pet.close()
    qt_app.processEvents()
    assert not player.is_playing
    assert not any(timer.isActive() for timer in pet.findChildren(QTimer))


def test_confirmed_long_answer_reaches_result_card(qt_app):
    from kanshan_pet.domain.question import Answer, QuestionContextDraft

    class FakeController(QObject):
        review_ready = Signal(str, object)
        no_text_detected = Signal(str)
        failed = Signal(str, object)
        state_changed = Signal(str, object)
        answer_ready = Signal(str, object)

        def __init__(self):
            super().__init__()
            self.confirmed = []
            self.cancelled = []

        def begin_capture(self):
            pass

        def confirm_question(self, context):
            self.confirmed.append(context)
            return True

        def cancel_question(self, task_id):
            self.cancelled.append(task_id)
            return True

        def shutdown(self):
            pass

    controller = FakeController()
    pet = PetWindow(controller)
    task_id = __import__("uuid").uuid4()
    controller.review_ready.emit(
        str(task_id), QuestionContextDraft(source_task_id=task_id, text="draft")
    )
    pet._question_panel.editor.setPlainText("confirmed question")
    pet._question_panel.ask_button.click()

    assert len(controller.confirmed) == 1
    assert controller.confirmed[0].source_task_id == task_id
    assert controller.confirmed[0].text == "confirmed question"
    assert pet._question_panel.ask_button.isEnabled() is False

    answer_text = "完整回答：" + "一段详细解释。" * 80
    pet.show_message("回答仍在等待，是否继续？", kind="feedback")
    controller.answer_ready.emit(str(task_id), Answer(task_id=task_id, text=answer_text))

    bubble = pet.findChild(DialogueBubble)
    card = pet.findChild(AnswerCard)
    assert card is not None and card.isVisible()
    assert card.view.raw_text == answer_text
    assert not bubble.isVisible()
    assert not pet._question_panel.isVisible()
    pet.close()
    assert not card.isVisible()
    assert not bubble.isVisible()
    assert not bubble._typing_timer.isActive()


class AnswerStateController(StatefulController):
    answer_ready = Signal(str, object)


def test_short_answer_reopens_as_single_bubble_from_main_window(qt_app):
    from kanshan_pet.domain.question import Answer, QuestionContextDraft

    controller = AnswerStateController()
    pet = PetWindow(controller)
    task_id = uuid4()
    try:
        controller.change(TaskState.REVIEW_REQUIRED, task_id)
        controller.review_ready.emit(
            str(task_id), QuestionContextDraft(source_task_id=task_id, text="问题")
        )
        controller.change(TaskState.ANSWER_READY)
        controller.answer_ready.emit(str(task_id), Answer(task_id=task_id, text="简短结论。"))
        assert pet._bubble.message_kind == "answer"
        assert pet._bubble._pages == ("简短结论。",)
        assert pet.findChild(AnswerCard) is None
        pet._bubble.dismiss()
        pet.open_main_window()
        assert pet._main_window.answer_button.isEnabled()
        pet._main_window.answer_button.click()
        assert pet._bubble.message_kind == "answer"
    finally:
        pet.close()


def test_current_card_reopens_and_new_task_invalidates_old_answer(qt_app):
    from kanshan_pet.domain.question import Answer, QuestionContextDraft

    controller = AnswerStateController()
    pet = PetWindow(controller)
    first = uuid4()
    second = uuid4()
    try:
        controller.change(TaskState.REVIEW_REQUIRED, first)
        controller.review_ready.emit(
            str(first), QuestionContextDraft(source_task_id=first, text="问题")
        )
        controller.change(TaskState.ANSWER_READY)
        controller.answer_ready.emit(
            str(first), Answer(task_id=first, text="```python\nprint(1)\n```")
        )
        card = pet.findChild(AnswerCard)
        assert card is not None and card.isVisible()
        card.hide_card()
        pet.open_main_window()
        assert pet._main_window.answer_button.isEnabled()
        pet._main_window.answer_button.click()
        assert card.isVisible()
        controller.change(TaskState.CAPTURING, second)
        assert not card.isVisible()
        assert not pet._main_window.answer_button.isEnabled()
        controller.answer_ready.emit(str(first), Answer(task_id=first, text="旧回答"))
        assert not card.isVisible()
        assert pet._bubble.message_kind is None
    finally:
        pet.close()


@pytest.mark.parametrize("terminal_state", [TaskState.FAILED, TaskState.CANCELLED])
def test_duplicate_answer_preserves_selection_and_terminal_state_clears_card(
    qt_app, terminal_state
):
    from kanshan_pet.domain.question import Answer, QuestionContextDraft

    controller = AnswerStateController()
    pet = PetWindow(controller)
    task_id = uuid4()
    try:
        controller.change(TaskState.REVIEW_REQUIRED, task_id)
        controller.review_ready.emit(
            str(task_id), QuestionContextDraft(source_task_id=task_id, text="问题")
        )
        controller.change(TaskState.ANSWER_READY)
        answer = Answer(task_id=task_id, text="```text\nfirst\n```\n\nsecond")
        controller.answer_ready.emit(str(task_id), answer)
        card = pet.findChild(AnswerCard)
        cursor = card.view.textCursor()
        cursor.setPosition(0)
        cursor.setPosition(5, cursor.MoveMode.KeepAnchor)
        card.view.setTextCursor(cursor)
        selected = card.view.textCursor().selectedText()
        controller.answer_ready.emit(str(task_id), answer)
        assert card.view.textCursor().selectedText() == selected
        controller.change(terminal_state)
        assert not card.isVisible()
        pet.open_main_window()
        assert not pet._main_window.answer_button.isEnabled()
        pet._main_window.answer_button.click()
        assert not card.isVisible()
        pet.close()
        controller.answer_ready.emit(str(task_id), answer)
        assert not card.isVisible()
    finally:
        pet.close()


def test_review_advice_reaches_existing_confirmation_only_after_click(qt_app):
    from uuid import uuid4

    from kanshan_pet.domain.intent_advice import Intent
    from kanshan_pet.domain.question import QuestionContextDraft

    class FakeController(QObject):
        review_ready = Signal(str, object)
        no_text_detected = Signal(str)
        failed = Signal(str, object)
        state_changed = Signal(str, object)
        answer_ready = Signal(str, object)

        def __init__(self):
            super().__init__()
            self.confirmed = []
            self.cancelled = []

        def begin_capture(self):
            pass

        def confirm_question(self, context):
            self.confirmed.append(context)
            return True

        def cancel_question(self, task_id):
            self.cancelled.append(task_id)
            return True

        def shutdown(self):
            pass

    controller = FakeController()
    pet = PetWindow(controller)
    task_id = uuid4()
    controller.review_ready.emit(
        str(task_id), QuestionContextDraft(source_task_id=task_id, text="OCR 材料")
    )
    panel = pet._question_panel
    panel.more_button.click()
    panel.intent_buttons[Intent.SUMMARIZE].click()
    panel.editor.setPlainText("已审阅材料")
    panel.supplement_editor.setPlainText("主要结论是什么？")
    assert controller.confirmed == []
    panel.ask_button.click()
    assert len(controller.confirmed) == 1
    assert controller.confirmed[0].text == (
        "任务：总结\n识别材料：\n已审阅材料\n补充问题：\n主要结论是什么？"
    )
    panel.ask_button.click()
    assert len(controller.confirmed) == 1
    pet.close()


def test_long_wait_prompt_reaches_pet_and_continue_choice(qt_app):
    from uuid import uuid4

    from kanshan_pet.domain.question import QuestionContextDraft

    class FakeController(QObject):
        review_ready = Signal(str, object)
        no_text_detected = Signal(str)
        failed = Signal(str, object)
        long_wait_prompt = Signal(str)
        long_wait_resolved = Signal(str)

        def __init__(self):
            super().__init__()
            self.continued = []

        def begin_capture(self):
            pass

        def continue_wait(self, task_id):
            self.continued.append(task_id)
            self.long_wait_resolved.emit(str(task_id))
            return True

        def cancel_question(self, _task_id):
            return True

        def shutdown(self):
            pass

    controller = FakeController()
    pet = PetWindow(controller)
    task_id = uuid4()
    pet._question_panel.show_draft(QuestionContextDraft(source_task_id=task_id, text="question"))
    pet._question_panel.set_asking(True)
    controller.long_wait_prompt.emit(str(task_id))

    bubble = pet.findChild(DialogueBubble)
    assert bubble.message_kind == "feedback"
    assert "仍在等待" in "".join(bubble._pages)
    assert pet._question_panel.continue_wait_button.isVisible()
    pet._question_panel.continue_wait_button.click()

    assert controller.continued == [task_id]
    assert not pet._question_panel.continue_wait_button.isVisible()
    pet.close()


def test_stop_wait_choice_cancels_active_question(qt_app):
    from uuid import uuid4

    from kanshan_pet.domain.question import QuestionContextDraft

    class FakeController(QObject):
        review_ready = Signal(str, object)
        no_text_detected = Signal(str)
        failed = Signal(str, object)
        long_wait_prompt = Signal(str)

        def __init__(self):
            super().__init__()
            self.cancelled = []

        def begin_capture(self):
            pass

        def cancel_question(self, task_id):
            self.cancelled.append(task_id)
            return True

        def shutdown(self):
            pass

    controller = FakeController()
    pet = PetWindow(controller)
    task_id = uuid4()
    pet._question_panel.show_draft(QuestionContextDraft(source_task_id=task_id, text="question"))
    pet._question_panel.set_asking(True)
    controller.long_wait_prompt.emit(str(task_id))

    pet._question_panel.stop_wait_button.click()

    assert controller.cancelled == [task_id]
    pet.close()


def test_secret_exhaustion_is_shown_as_safe_pet_failure(qt_app):
    from uuid import uuid4

    from kanshan_pet.domain.question import KnowledgeError, QuestionContextDraft

    class FakeController(QObject):
        review_ready = Signal(str, object)
        no_text_detected = Signal(str)
        failed = Signal(str, object)

        def begin_capture(self):
            pass

        def shutdown(self):
            pass

    controller = FakeController()
    pet = PetWindow(controller)
    task_id = uuid4()
    pet._question_panel.show_draft(QuestionContextDraft(source_task_id=task_id, text="question"))
    pet._question_panel.set_asking(True)

    controller.failed.emit(
        str(task_id),
        KnowledgeError(
            "provider_secrets_exhausted",
            "知乎服务暂时无法处理请求。",
            retryable=True,
        ),
    )

    bubble = pet.findChild(DialogueBubble)
    assert pet._question_panel.status_label.text() == "知乎服务暂时无法处理请求。"
    assert bubble.message_kind == "feedback"
    assert "synthetic" not in "".join(bubble._pages)
    assert pet._question_panel.ask_button.isEnabled()
    pet.close()


def test_click_dialogues_draw_whole_round_and_keep_progress_after_outfit_switch(
    qt_app, tmp_path, monkeypatch
):
    from kanshan_pet.infrastructure.preferences import PreferenceStore
    from kanshan_pet.ui.dialogue_lines import LINES

    lines = ("line A", "line B", "line C", "line D")
    monkeypatch.setitem(LINES, "click", lines)
    pet = PetWindow(preference_store=PreferenceStore(tmp_path / "prefs.json"))
    pet.show()
    qt_app.processEvents()
    try:
        monkeypatch.setattr(pet._dialogue_rng, "random", lambda: 0.0)
        bubble = pet.findChild(DialogueBubble)
        seen = []
        for index in range(8):
            if index == 1:
                assert pet.switch_outfit("pixel")
                pet.show_message("protected feedback", kind="feedback")
                QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=QPoint(64, 64))
                assert bubble._pages == ("protected feedback",)
                bubble.dismiss()
            QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=QPoint(64, 64))
            assert bubble.isVisible() and bubble.message_kind == "interaction"
            seen.append(bubble._pages[0])
        assert set(seen[:4]) == set(seen[4:]) == set(lines)
        assert all(a != b for a, b in zip(seen, seen[1:], strict=False))
    finally:
        pet.close()
