import os
import subprocess
import sys

import kanshan_pet.app as app_module
import pytest
from kanshan_pet.app import main
from kanshan_pet.ui.animation_player import AnimationPlayer
from kanshan_pet.ui.pet_window import PetWindow
from PySide6.QtCore import QEvent, QEventLoop, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


def send_mouse(window, kind, local, global_pos, button, buttons):
    event = QMouseEvent(kind, QPointF(local), QPointF(global_pos), button, buttons, Qt.NoModifier)
    QApplication.sendEvent(window, event)


def test_client_entrypoint_is_importable() -> None:
    assert callable(main)


def test_real_entrypoint_exits_after_only_window_closes():
    script = (
        "from PySide6.QtCore import QTimer; "
        "from PySide6.QtWidgets import QApplication; "
        "from kanshan_pet.app import main; "
        "from kanshan_pet.ui.pet_window import PetWindow; "
        "QTimer.singleShot(0, lambda: next(w for w in QApplication.topLevelWidgets() "
        "if isinstance(w, PetWindow)).close()); "
        "raise SystemExit(main(['pet-test']))"
    )
    environment = os.environ.copy()
    environment["QT_QPA_PLATFORM"] = "offscreen"
    completed = subprocess.run(
        [sys.executable, "-c", script],
        env=environment,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr


def test_main_creates_exactly_one_pet_window(monkeypatch, qt_app):
    created = []
    controllers = []

    class FakeController:
        def __init__(self):
            controllers.append(self)
            self.started = 0
            self.closed = 0
            self.shutdown_complete = type("SignalStub", (), {"connect": lambda *_args: None})()

        def start(self):
            self.started += 1

        def shutdown(self):
            self.closed += 1

    class FakeWindow:
        def __init__(self, controller):
            created.append(self)
            self.controller = controller
            self.shown = False
            self.guide_store = None
            self.desktop_started = False

        def show(self):
            self.shown = True

        def offer_first_time_guide(self, store):
            assert self.shown
            self.guide_store = store

        def start_desktop_ui(self):
            assert self.shown
            self.desktop_started = True

    class FakeApplication:
        def __init__(self, argv):
            assert argv == ["pet-test"]
            self.aboutToQuit = type("SignalStub", (), {"connect": lambda *_args: None})()
            self.quit = lambda: None

        def setQuitOnLastWindowClosed(self, _value):
            pass

        def setOrganizationName(self, _value):
            pass

        def setApplicationName(self, _value):
            pass

        def exec(self):
            return 7

    monkeypatch.setattr(app_module, "QApplication", FakeApplication)
    monkeypatch.setattr(app_module, "PetWindow", FakeWindow, raising=False)
    monkeypatch.setattr(app_module, "AppController", FakeController, raising=False)
    try:
        assert main(["pet-test"]) == 7
        assert len(created) == 1
        assert created[0].shown
        assert created[0].controller is controllers[0]
        assert created[0].guide_store is not None
        assert created[0].desktop_started
        assert controllers[0].started == 1
    finally:
        for widget in QApplication.topLevelWidgets():
            widget.close()
        qt_app.processEvents()


@pytest.mark.parametrize("offline_knowledge", [False, True], ids=["real", "offline"])
def test_real_process_first_then_two_restarts(tmp_path, offline_knowledge):
    script = """
import sys
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
import kanshan_pet.app as app
from kanshan_pet.application.app_controller import AppController
from kanshan_pet.infrastructure.first_time_store import FirstTimeStore
from kanshan_pet.infrastructure.preferences import PreferenceStore
from kanshan_pet.ui.pet_window import PetWindow
from tests.test_app_controller_lifecycle import FakeKnowledgeClient

path = Path(sys.argv[1])
expected = sys.argv[2] == 'show'
app.FirstTimeStore = lambda: FirstTimeStore(path)
offline = sys.argv[3] == 'offline'
app.AppController = lambda: AppController(
    history_data_dir=path.parent / 'history',
    knowledge_client=FakeKnowledgeClient() if offline else None,
)
app.PetWindow = lambda controller: PetWindow(
    controller, preference_store=PreferenceStore(path.parent / 'preferences.json')
)

def verify():
    window = next(w for w in QApplication.topLevelWidgets() if isinstance(w, PetWindow))
    guide = window._first_time_guide
    assert (guide is not None and guide.isVisible()) == expected
    if expected:
        guide.dismiss_button.click()
    window.close()

QTimer.singleShot(0, verify)
raise SystemExit(app.main(['pet-test']))
"""
    environment = os.environ.copy()
    environment["QT_QPA_PLATFORM"] = "offscreen"
    path = tmp_path / "first_time.ini"
    for expected in ("show", "hide", "hide"):
        completed = subprocess.run(
            [
                sys.executable,
                "-c",
                script,
                str(path),
                expected,
                "offline" if offline_knowledge else "real",
            ],
            env=environment,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        assert completed.returncode == 0, completed.stderr
    assert "completed=1" in path.read_text(encoding="utf-8")


def test_real_qt_loop_supports_click_drag_and_exit(qt_app):
    window = PetWindow()
    window.show()
    loop = QEventLoop()
    observed = []

    def interact():
        idle = window.grab().toImage()
        player = window.findChild(AnimationPlayer)
        QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=QPoint(64, 64))
        observed.append(player.active_name == "clicked" and window.grab().toImage() != idle)
        origin = window.pos()
        center = QPoint(64, 64)
        distance = QPoint(-QApplication.startDragDistance(), 0)
        send_mouse(
            window,
            QEvent.Type.MouseButtonPress,
            center,
            origin + center,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
        )
        send_mouse(
            window,
            QEvent.Type.MouseMove,
            center + distance,
            origin + center + distance,
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
        )
        send_mouse(
            window,
            QEvent.Type.MouseButtonRelease,
            center,
            window.pos() + center,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
        )
        observed.append(window.pos() != origin)
        QTest.mouseClick(window, Qt.MouseButton.RightButton, pos=center)
        window._menu._buttons_by_label["打开主窗口"].click()
        window._main_window.exit_button.click()
        observed.append(not window.isVisible())
        loop.quit()

    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(loop.quit)
    QTimer.singleShot(0, interact)
    watchdog.start(2000)
    loop.exec()
    watchdog.stop()
    assert observed == [True, True, True]
    assert not any(timer.isActive() for timer in window.findChildren(QTimer))


def test_close_during_feedback_stops_movie_and_ignores_late_input(qt_app):
    window = PetWindow()
    window.show()
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=QPoint(64, 64))
    player = window.findChild(AnimationPlayer)
    assert player.active_name == "clicked"
    assert player.is_playing
    window.close()
    window.close()
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=QPoint(64, 64))
    qt_app.processEvents()
    assert not window.isVisible()
    assert not player.is_playing
    assert not any(timer.isActive() for timer in window.findChildren(QTimer))


def test_close_during_drag_drops_late_release(qt_app):
    window = PetWindow()
    window.show()
    center = QPoint(64, 64)
    origin = window.pos()
    shift = QPoint(-QApplication.startDragDistance(), 0)
    send_mouse(
        window,
        QEvent.Type.MouseButtonPress,
        center,
        origin + center,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
    )
    send_mouse(
        window,
        QEvent.Type.MouseMove,
        center + shift,
        origin + center + shift,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
    )
    window.close()
    send_mouse(
        window,
        QEvent.Type.MouseButtonRelease,
        center,
        window.pos() + center,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
    )
    qt_app.processEvents()
    assert not window.isVisible()
    assert not any(timer.isActive() for timer in window.findChildren(QTimer))
