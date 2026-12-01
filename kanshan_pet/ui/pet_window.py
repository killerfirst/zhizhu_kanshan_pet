"""Small desktop pet window with GIF feedback and transparent hit testing."""

from __future__ import annotations

import logging
import random
from typing import Literal
from uuid import UUID

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QRegion
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QToolTip, QWidget

from kanshan_pet.domain.animation_state import animation_for_task
from kanshan_pet.domain.outfit import resolve_animation
from kanshan_pet.domain.question import Answer, KnowledgeError
from kanshan_pet.domain.task import TaskState
from kanshan_pet.infrastructure.first_time_store import FirstTimeStore
from kanshan_pet.infrastructure.preferences import (
    PetPreferences,
    PreferenceSaveError,
    PreferenceStore,
)

from .animation_catalog import DEFAULT_MANIFEST, CharacterCatalog, load_catalog
from .animation_player import AnimationPlayer
from .answer_card import AnswerCard
from .answer_display import choose_answer_surface
from .dialogue_bubble import DialogueBubble
from .dialogue_lines import choose_feedback_line, choose_line
from .edge_snap import snap_to_outer_edge
from .first_time_guide import FirstTimeGuide
from .main_window import MainWindow
from .outfit_catalog_loader import OutfitCatalogLoader
from .pet_action_menu import PetActionMenu
from .question_panel import QuestionPanel
from .windows_hotkey import WindowsCaptureHotkey

logger = logging.getLogger(__name__)


def _clamp_to_available(position: QPoint, available: QRect, size: QSize) -> QPoint:
    max_x = available.left() + max(0, available.width() - size.width())
    max_y = available.top() + max(0, available.height() - size.height())
    return QPoint(
        min(max(position.x(), available.left()), max_x),
        min(max(position.y(), available.top()), max_y),
    )


class PetWindow(QWidget):
    """Own one pet animation player and the local mouse interactions."""

    def __init__(
        self, app_controller=None, *, preference_store: PreferenceStore | None = None
    ) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose)
        self._outfit_loader = OutfitCatalogLoader(DEFAULT_MANIFEST.parent)
        self._preference_store = preference_store or PreferenceStore()
        loaded_preferences = self._preference_store.load()
        preferences = loaded_preferences.preferences
        startup_warning = ""
        self._idle_variant = preferences.idle_variant
        self._idle_actions_enabled = preferences.idle_actions_enabled
        self._switching_outfit = False
        try:
            self._catalog: CharacterCatalog | None = (
                self._outfit_loader.load(preferences.active_outfit)
                if preferences.active_outfit != "classic"
                else load_catalog()
            )
        except ValueError as exc:
            logger.warning("Saved outfit unavailable; using classic: %s", exc)
            startup_warning = "已保存装扮不可用，已回退经典看山"
            try:
                self._catalog = load_catalog()
            except ValueError as classic_exc:
                logger.warning("Character pack unavailable; using placeholder: %s", classic_exc)
                self._catalog = None
            self._idle_variant = 0
        if self._catalog is None or self._idle_variant > len(
            self._catalog.variants.get("idle", ())
        ):
            if self._catalog is not None and self._idle_variant:
                startup_warning = "已保存待机变体不可用，已回退基础待机"
            self._idle_variant = 0
        if loaded_preferences.status not in {"ok", "missing"}:
            logger.warning("Pet preferences unavailable: %s", loaded_preferences.status)
            startup_warning = "本地偏好不可用，已回退默认值；原文件未覆盖"
        display_size = self._catalog.display_size if self._catalog else 128
        self.setFixedSize(display_size, display_size)
        self._player = AnimationPlayer(self, display_size)
        self._player.frame_ready.connect(self._on_animation_frame)
        self._player.finished.connect(self._on_animation_finished)
        self._player.failed.connect(self._on_animation_failed)
        self.setMask(QRegion(self.rect(), QRegion.RegionType.Ellipse))
        self.setToolTip("右键可截图识别或打开主窗口")

        self._menu = PetActionMenu(self)
        self._app_controller = app_controller
        self._question_panel = None
        self._main_window: MainWindow | None = None
        self._hotkey: WindowsCaptureHotkey | None = None
        self._tray: QSystemTrayIcon | None = None
        self._restore_main_after_cancel = False
        self._first_time_store: FirstTimeStore | None = None
        self._first_time_guide: FirstTimeGuide | None = None
        self._first_time_offered = False
        self._first_time_completion_attempted = False
        self._menu.action_triggered.connect(self._on_menu_action)
        self._menu.set_action_enabled("截图识别", app_controller is not None)
        if app_controller is not None:
            self._question_panel = QuestionPanel(self)
            app_controller.review_ready.connect(self._show_question_review)
            app_controller.no_text_detected.connect(self._show_no_text_feedback)
            app_controller.failed.connect(self._show_capture_error)
            if hasattr(app_controller, "answer_ready"):
                app_controller.answer_ready.connect(self._show_answer)
            if hasattr(app_controller, "state_changed"):
                app_controller.state_changed.connect(self._show_question_state)
            if hasattr(app_controller, "long_wait_prompt"):
                app_controller.long_wait_prompt.connect(self._show_long_wait_prompt)
            if hasattr(app_controller, "long_wait_resolved"):
                app_controller.long_wait_resolved.connect(self._resolve_long_wait_prompt)
            self._question_panel.capture_requested.connect(self.begin_desktop_capture)
            if hasattr(app_controller, "confirm_question"):
                self._question_panel.ask_requested.connect(self._ask_question)
            if hasattr(app_controller, "cancel_question"):
                self._question_panel.cancel_requested.connect(app_controller.cancel_question)
                self._question_panel.stop_wait_requested.connect(app_controller.cancel_question)
            if hasattr(app_controller, "continue_wait"):
                self._question_panel.continue_wait_requested.connect(app_controller.continue_wait)
            history_controller = getattr(app_controller, "history_controller", None)
            if history_controller is not None:
                history_controller.failed.connect(self._show_history_error)
        self._bubble = DialogueBubble(self)
        self._answer_card: AnswerCard | None = None
        self._current_answer: Answer | None = None
        self._dialogue_rng = random.Random()
        self._press_local: QPoint | None = None
        self._press_global: QPoint | None = None
        self._dragging = False
        self._closed = False
        self._visual_state = "idle"
        self._terminal_reaction_played: tuple[str, TaskState] | None = None
        self._variant_indices: dict[str, int] = {}
        self._idle_action_index = 0
        self._idle_action_timer = QTimer(self)
        self._idle_action_timer.setSingleShot(True)
        self._idle_action_timer.timeout.connect(self._play_idle_action)
        self._placeholder_timer = QTimer(self)
        self._placeholder_timer.setSingleShot(True)
        self._placeholder_timer.setInterval(300)
        self._placeholder_timer.timeout.connect(lambda: self._play_state("idle"))
        if self._catalog is not None:
            self._play_state("idle")

        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.move(area.right() - self.width() - 23, area.bottom() - self.height() - 23)
        if startup_warning:
            QTimer.singleShot(
                0,
                lambda: self._show_outfit_error(startup_warning) if not self._closed else None,
            )

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        if self._catalog is not None and not self._player.current_pixmap.isNull():
            painter.drawPixmap(0, 0, self._player.current_pixmap)
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        colors = {"idle": "#84C7DE", "clicked": "#F2B979", "dragging": "#8BD5AD"}
        painter.setBrush(QColor(colors.get(self._visual_state, colors["idle"])))
        painter.drawEllipse(QRectF(1, 1, 126, 126))
        painter.setBrush(QColor("#213647"))
        painter.drawEllipse(QRectF(38, 45, 8, 10))
        painter.drawEllipse(QRectF(82, 45, 8, 10))
        painter.setPen(QColor("#213647"))
        painter.drawArc(QRectF(48, 64, 32, 20), 180 * 16, 180 * 16)

    def mousePressEvent(self, event) -> None:
        if self._closed:
            event.ignore()
            return
        if event.button() == Qt.MouseButton.LeftButton and self.mask().contains(
            event.position().toPoint()
        ):
            self._press_local = event.position().toPoint()
            self._press_global = event.globalPosition().toPoint()
            self._dragging = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._closed:
            event.ignore()
            return
        if self._press_local is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            super().mouseMoveEvent(event)
            return
        global_pos = event.globalPosition().toPoint()
        if not self._dragging:
            distance = (global_pos - self._press_global).manhattanLength()
            if distance < QApplication.startDragDistance():
                return
            self._dragging = True
            self._play_state("dragging")
        screen = (
            QGuiApplication.screenAt(global_pos) or self.screen() or QGuiApplication.primaryScreen()
        )
        if screen is not None:
            self.move(
                _clamp_to_available(
                    global_pos - self._press_local, screen.availableGeometry(), self.size()
                )
            )
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if self._closed:
            event.ignore()
            return
        if event.button() == Qt.MouseButton.RightButton and self.mask().contains(
            event.position().toPoint()
        ):
            self._menu.popup_at(self.mapToGlobal(event.position().toPoint()))
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            pressed = self._press_local is not None
            dragged = self._dragging
            self._clear_press()
            if dragged:
                screen = QGuiApplication.screenAt(event.globalPosition().toPoint())
                if screen is not None:
                    areas = tuple(item.availableGeometry() for item in QGuiApplication.screens())
                    self.move(
                        snap_to_outer_edge(
                            self.pos(), self.size(), screen.availableGeometry(), areas
                        )
                    )
                self._restore_task_animation()
                self._show_local_line("drag_release")
                event.accept()
                return
            if pressed and self.mask().contains(event.position().toPoint()):
                self._play_state("clicked")
                self._show_local_line("click")
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def show_message(
        self,
        text: str,
        *,
        kind: Literal["interaction", "answer", "feedback", "status"] = "interaction",
        task_id: str | None = None,
    ) -> None:
        """Display local plain text; answer task validation belongs to the app layer."""
        if self._closed or not text.strip():
            return
        screen = (
            QGuiApplication.screenAt(self.geometry().center())
            or self.screen()
            or QGuiApplication.primaryScreen()
        )
        if screen is not None:
            self._bubble.reposition(self.geometry(), screen.availableGeometry())
        self._bubble.show_message(text, kind=kind, task_id=task_id)

    def _show_question_review(self, task_id, draft) -> None:
        if not self._closed and self._is_current_task(task_id) and self._question_panel is not None:
            self._bubble.dismiss_task(task_id)
            self._question_panel.show_draft(draft)

    def _show_capture_error(self, task_id, error) -> None:
        if not self._closed and self._is_current_task(task_id):
            if isinstance(error, KnowledgeError):
                if self._question_panel is not None:
                    self._question_panel.show_ask_error(str(error))
                self.show_message(str(error), kind="feedback", task_id=task_id)
                return
            self.show_message(f"截图识别失败：{error}", kind="feedback", task_id=task_id)

    def _ask_question(self, context) -> None:
        if self._app_controller is None:
            return
        if not self._app_controller.confirm_question(context) and self._question_panel is not None:
            self._question_panel.show_ask_error("当前问题已失效，请重新审阅后再试。")

    def _show_question_state(self, task_id: str, state) -> None:
        state_value = getattr(state, "value", state)
        controller = getattr(self._app_controller, "question_controller", None)
        if not self._is_current_task(task_id) or (
            controller is not None and controller.state != state
        ):
            return
        if self._closed:
            return
        if self._first_time_guide is not None:
            self._first_time_guide.hide()
        if state_value in {"capturing", "cancelled", "failed"}:
            self._clear_current_answer()
        if state_value not in {"answer_ready", "failed"}:
            self._terminal_reaction_played = None
        if state_value == "capturing":
            if self._question_panel is not None and self._question_panel.source_task_id is not None:
                self._question_panel.mark_stopped()
                self._question_panel.hide()
            self._bubble.dismiss()
        elif state_value == "ocr_pending":
            self._restore_main_after_cancel = False
            self.show_message("正在本地识别…", kind="status", task_id=task_id)
        elif state_value == "review_required":
            self.show_message("请检查识别内容，再确认提问。", kind="status", task_id=task_id)
        elif state_value == "ask_pending":
            self._bubble.dismiss_task(task_id)
            self.show_message("正在寻找答案…", kind="status", task_id=task_id)
        elif state_value in {"answer_ready", "cancelled", "failed"}:
            self._bubble.dismiss_task(task_id)
            if state_value == "cancelled" and self._restore_main_after_cancel:
                self.open_main_window()
            self._restore_main_after_cancel = False
        if (
            not self._closed
            and controller is not None
            and self._visual_state not in {"clicked", "dragging"}
        ):
            self._restore_task_animation()
        if (
            self._closed
            or self._question_panel is None
            or str(self._question_panel.source_task_id) != task_id
        ):
            return
        if state_value == "ask_pending":
            self._question_panel.set_asking(True)
        elif state_value in {"review_required", "failed"}:
            self._question_panel.set_asking(False)
        elif state_value == "cancelled":
            self._question_panel.mark_stopped()

    def _show_long_wait_prompt(self, task_id: str) -> None:
        if (
            self._closed
            or not self._is_current_task(task_id)
            or self._question_panel is None
            or not self._question_panel.show_long_wait(task_id)
        ):
            return
        self.show_message("回答仍在等待，是否继续？", kind="feedback", task_id=task_id)

    def _resolve_long_wait_prompt(self, task_id: str) -> None:
        if not self._closed and self._is_current_task(task_id) and self._question_panel is not None:
            controller = getattr(self._app_controller, "question_controller", None)
            if controller is not None and controller.state != TaskState.ASK_PENDING:
                return
            self._question_panel.resolve_long_wait(task_id)
            if self._bubble.message_kind == "feedback" and self._bubble.dismiss_task(task_id):
                if controller is not None:
                    self.show_message("正在寻找答案…", kind="status", task_id=task_id)

    def _show_answer(self, task_id: str, answer) -> None:
        if self._closed:
            return
        controller = getattr(self._app_controller, "question_controller", None)
        if controller is not None and (
            str(controller.task_id) != task_id or controller.state.value != "answer_ready"
        ):
            return
        if answer.task_id != UUID(task_id):
            return
        if self._question_panel is not None and str(self._question_panel.source_task_id) != task_id:
            return
        if self._current_answer == answer:
            return
        if self._question_panel is not None:
            self._question_panel.hide()
        self._bubble.dismiss()
        screen = (
            QGuiApplication.screenAt(self.geometry().center())
            or self.screen()
            or QGuiApplication.primaryScreen()
        )
        available = screen.availableGeometry() if screen is not None else QRect()
        self._current_answer = answer
        if self._main_window is not None:
            self._main_window.answer_button.setEnabled(True)
        self._present_answer(answer, available)

    def _present_answer(self, answer: Answer, available: QRect) -> None:
        if (
            choose_answer_surface(
                answer.text,
                fits_one_bubble_page=self._bubble.fits_answer_on_one_page(answer.text, available),
            )
            == "bubble"
        ):
            if self._answer_card is not None:
                self._answer_card.hide_card()
            self._bubble.dismiss()
            self.show_message(answer.text, kind="answer", task_id=str(answer.task_id))
        else:
            self._bubble.dismiss()
            if self._answer_card is None:
                self._answer_card = AnswerCard(self)
            self._answer_card.show_answer(answer.text, self.geometry(), available)

    def _open_current_answer(self) -> None:
        if self._closed or self._current_answer is None:
            return
        controller = getattr(self._app_controller, "question_controller", None)
        if controller is not None and (
            controller.task_id != self._current_answer.task_id
            or controller.state != TaskState.ANSWER_READY
        ):
            self._clear_current_answer()
            return
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is not None:
            self._present_answer(self._current_answer, screen.availableGeometry())

    def _clear_current_answer(self) -> None:
        self._current_answer = None
        if self._main_window is not None:
            self._main_window.answer_button.setEnabled(False)
        if self._answer_card is not None:
            self._answer_card.hide_card()

    def _show_no_text_feedback(self, task_id) -> None:
        if not self._closed and self._is_current_task(task_id):
            line = choose_feedback_line("ocr_no_text", self._dialogue_rng)
            self.show_message(line, kind="feedback", task_id=task_id)

    def _show_local_line(self, event: Literal["click", "drag_release"]) -> None:
        if self._bubble.message_kind == "answer":
            return
        line = choose_line(event, self._dialogue_rng)
        if line is not None:
            self.show_message(line)

    def moveEvent(self, event) -> None:
        if (
            hasattr(self, "_first_time_guide")
            and self._first_time_guide is not None
            and self._first_time_guide.isVisible()
        ):
            self._position_first_time_guide()
        if hasattr(self, "_bubble") and self._bubble.isVisible():
            screen = (
                QGuiApplication.screenAt(self.geometry().center())
                or self.screen()
                or QGuiApplication.primaryScreen()
            )
            if screen is not None:
                self._bubble.reposition(self.geometry(), screen.availableGeometry())
        if (
            hasattr(self, "_answer_card")
            and self._answer_card is not None
            and self._answer_card.isVisible()
        ):
            screen = (
                QGuiApplication.screenAt(self.geometry().center())
                or self.screen()
                or QGuiApplication.primaryScreen()
            )
            if screen is not None:
                self._answer_card.reposition(self.geometry(), screen.availableGeometry())
        super().moveEvent(event)

    def _play_state(self, state: str) -> None:
        if self._closed:
            return
        self._idle_action_timer.stop()
        self._placeholder_timer.stop()
        resolved = resolve_animation(self._catalog, state) if self._catalog is not None else None
        if self._catalog is not None and state not in self._catalog.animations:
            state = "idle"
        self._visual_state = state
        if self._catalog is not None:
            choices = (resolved,) + self._catalog.variants.get(state, ())
            index = self._idle_variant if state == "idle" else self._variant_indices.get(state, 0)
            if state != "idle":
                self._variant_indices[state] = index + 1
            self._player.play(state, choices[index % len(choices)])
            if (
                self._catalog is not None
                and state == "idle"
                and self._catalog.idle_actions
                and self._idle_actions_enabled
                and self._task_is_idle()
            ):
                self._idle_action_timer.start(self._catalog.idle_action_interval_ms)
        else:
            self.update()
            if state == "clicked":
                self._placeholder_timer.start()

    def _play_idle_action(self) -> None:
        if (
            self._closed
            or self._catalog is None
            or not self._idle_actions_enabled
            or self._visual_state != "idle"
            or not self._task_is_idle()
        ):
            return
        if self._press_local is not None:
            self._idle_action_timer.start(self._catalog.idle_action_interval_ms)
            return
        actions = self._catalog.idle_actions
        spec = actions[self._idle_action_index % len(actions)]
        self._idle_action_index += 1
        self._visual_state = "idle_action"
        self._player.play("idle_action", spec)

    def _on_animation_frame(self) -> None:
        if self._closed:
            return
        self.setMask(self._player.hit_region)
        self.update()

    def _on_animation_finished(self, name: str) -> None:
        if not self._closed and name in ("clicked", "idle_action") and self._visual_state == name:
            self._restore_task_animation()
        elif not self._closed and name in ("answering", "error") and self._visual_state == name:
            self._play_state("idle")

    def _on_animation_failed(self, name: str) -> None:
        if self._closed or self._switching_outfit:
            return
        logger.warning("Animation failed: %s", name)
        if name == "idle":
            self._catalog = None
            self._visual_state = "idle"
            self._idle_action_timer.stop()
            self.setMask(QRegion(self.rect(), QRegion.RegionType.Ellipse))
            self.update()
        else:
            self._play_state("idle")

    def _task_is_idle(self) -> bool:
        controller = getattr(self._app_controller, "question_controller", None)
        return controller is None or controller.state == TaskState.IDLE

    def offer_first_time_guide(self, store: FirstTimeStore) -> None:
        """Offer the introduction once while this visible window is idle."""
        if (
            self._closed
            or not self.isVisible()
            or not self._task_is_idle()
            or self._first_time_offered
        ):
            return
        self._first_time_store = store
        self._first_time_offered = True
        if store.is_completed():
            self._first_time_completion_attempted = True
            return
        guide = FirstTimeGuide(self)
        guide.capture_requested.connect(self.begin_desktop_capture)
        guide.dismiss_requested.connect(self._complete_first_time_guide)
        self._first_time_guide = guide
        self._position_first_time_guide()

    def _position_first_time_guide(self) -> None:
        guide = self._first_time_guide
        if guide is None or self._closed:
            return
        screen = (
            QGuiApplication.screenAt(self.geometry().center())
            or self.screen()
            or QGuiApplication.primaryScreen()
        )
        if screen is not None:
            guide.show_at(self.geometry(), screen.availableGeometry())

    def _complete_first_time_guide(self) -> None:
        if self._closed:
            return
        if self._first_time_guide is not None:
            self._first_time_guide.hide()
        if self._first_time_completion_attempted:
            return
        self._first_time_completion_attempted = True
        if self._first_time_store is not None and not self._first_time_store.mark_completed():
            logger.warning("First-use guide completion was not persisted")

    def start_desktop_ui(self) -> None:
        self._hotkey = WindowsCaptureHotkey(self.begin_desktop_capture)
        QApplication.instance().aboutToQuit.connect(self._hotkey.close)
        icon = QIcon(self._player.current_pixmap)
        if QSystemTrayIcon.isSystemTrayAvailable() and not icon.isNull():
            self._tray = QSystemTrayIcon(icon, self)
            self._tray.setToolTip("看山 · 点击打开主窗口")
            menu = QMenu(self)
            menu.addAction("打开看山", self.open_main_window)
            menu.addAction("退出看山", self.close)
            self._tray.setContextMenu(menu)
            self._tray.activated.connect(self._open_from_tray)
            self._tray.show()
        self.open_main_window()

    def _open_from_tray(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.open_main_window()

    def _on_menu_action(self, action: str) -> None:
        if action == "截图识别":
            self.begin_desktop_capture()
        elif action == "打开主窗口":
            self.open_main_window()

    def open_main_window(self) -> None:
        if self._closed:
            return
        if self._main_window is None:
            history = getattr(self._app_controller, "history_controller", None)
            window = MainWindow(self, self._player, history)
            self._main_window = window
            window.setWindowIcon(QIcon(self._player.current_pixmap))
            window.capture_button.setEnabled(self._app_controller is not None)
            window.answer_button.setEnabled(self._current_answer is not None)
            status = self._hotkey.status if self._hotkey is not None else ""
            window.hotkey_status.setText(f"全局快捷键  {status}" if status else "")
            area = self.screen().availableGeometry()
            window.resize(window.size().boundedTo(area.size()))
            window.move(area.center() - window.rect().center())
        if self._main_window.isMinimized():
            self._main_window.showNormal()
        else:
            self._main_window.show()
        self._main_window.raise_()
        self._main_window.activateWindow()

    def begin_desktop_capture(self, *, return_to_main: bool = False) -> None:
        if self._closed or self._app_controller is None:
            return
        controller = getattr(self._app_controller, "question_controller", None)
        if controller is not None and controller.state == TaskState.CAPTURING:
            return
        if self._first_time_store is not None and not self._first_time_completion_attempted:
            self._complete_first_time_guide()
        self._menu.hide()
        self._bubble.dismiss()
        if self._main_window is not None:
            self._restore_main_after_cancel = return_to_main or self._main_window.isActiveWindow()
            self._main_window.close()
        self._app_controller.begin_capture()

    def _is_current_task(self, task_id: str) -> bool:
        controller = getattr(self._app_controller, "question_controller", None)
        return controller is None or str(controller.task_id) == task_id

    def _restore_task_animation(self) -> None:
        controller = getattr(self._app_controller, "question_controller", None)
        state = controller.state if controller is not None else TaskState.IDLE
        if state in {TaskState.ANSWER_READY, TaskState.FAILED}:
            reaction = (str(controller.task_id), state)
            if self._terminal_reaction_played == reaction:
                self._play_state("idle")
                return
            self._terminal_reaction_played = reaction
        self._play_state(animation_for_task(state))

    @property
    def active_outfit_id(self) -> str:
        return self._catalog.outfit_id if self._catalog is not None else "classic"

    @property
    def idle_variant(self) -> int:
        return self._idle_variant

    @property
    def idle_actions_enabled(self) -> bool:
        return self._idle_actions_enabled

    def _save_preferences(self) -> None:
        try:
            self._preference_store.save(
                PetPreferences(
                    self.active_outfit_id, self._idle_variant, self._idle_actions_enabled
                )
            )
        except PreferenceSaveError as exc:
            logger.warning("Pet preferences could not be saved: %s", exc)
            self._show_outfit_error("偏好未保存；本次会话有效，重启后可能不保留")

    def select_idle_variant(self, index: int) -> bool:
        if (
            self._closed
            or self._switching_outfit
            or self._catalog is None
            or type(index) is not int
            or not 0 <= index <= len(self._catalog.variants.get("idle", ()))
        ):
            return False
        if index == self._idle_variant:
            return True
        self._idle_variant = index
        if self._visual_state in {"idle", "idle_action"} and self._task_is_idle():
            self._play_state("idle")
        self._save_preferences()
        if self._main_window is not None:
            self._update_idle_options()
        return True

    def set_idle_actions_enabled(self, enabled: bool) -> bool:
        if self._closed or self._switching_outfit or type(enabled) is not bool:
            return False
        if enabled == self._idle_actions_enabled:
            return True
        self._idle_actions_enabled = enabled
        if not enabled:
            self._idle_action_timer.stop()
            if self._visual_state == "idle_action" and self._task_is_idle():
                self._play_state("idle")
        elif self._catalog is not None and self._visual_state == "idle" and self._task_is_idle():
            if self._catalog.idle_actions:
                self._idle_action_timer.start(self._catalog.idle_action_interval_ms)
        self._save_preferences()
        return True

    def switch_outfit(self, outfit_id: str) -> bool:
        """Validate before replacing the active catalog, then replay the task state."""
        if self._closed or self._switching_outfit:
            return False
        if self._catalog is not None and outfit_id == self._catalog.outfit_id:
            return True
        try:
            candidate = self._outfit_loader.load(outfit_id)
        except ValueError as exc:
            self._show_outfit_error(f"装扮切换失败：{exc}")
            return False
        old_catalog = self._catalog
        old_state = self._visual_state
        old_variants = self._variant_indices.copy()
        old_idle_index = self._idle_action_index
        old_idle_variant = self._idle_variant
        self._switching_outfit = True
        try:
            self._idle_action_timer.stop()
            self._placeholder_timer.stop()
            self._clear_press()
            self._player.clear()
            self._catalog = candidate
            self._variant_indices.clear()
            self._idle_action_index = 0
            self._idle_variant = 0
            self._restore_task_animation()
            if self._player.active_movie is None:
                self._player.clear()
                self._catalog = old_catalog
                self._variant_indices = old_variants
                self._idle_action_index = old_idle_index
                self._idle_variant = old_idle_variant
                if old_catalog is not None:
                    self._play_state(old_state if old_state in old_catalog.animations else "idle")
                else:
                    self._visual_state = "idle"
                    self.setMask(QRegion(self.rect(), QRegion.RegionType.Ellipse))
                    self.update()
                self._show_outfit_error("装扮切换失败：动画无法播放")
                return False
            self._save_preferences()
            if self._main_window is not None:
                self._update_outfit_options()
                self._update_idle_options()
            return True
        finally:
            self._switching_outfit = False

    def _show_outfit_error(self, message: str) -> None:
        QToolTip.showText(self.mapToGlobal(self.rect().topRight()), message, self)

    def _clear_press(self) -> None:
        self._press_local = None
        self._press_global = None
        self._dragging = False

    def event(self, event) -> bool:
        if event.type() in (QEvent.Type.UngrabMouse, QEvent.Type.WindowDeactivate):
            if self._press_local is not None:
                self._clear_press()
                if self._visual_state == "dragging":
                    self._restore_task_animation()
        return super().event(event)

    def closeEvent(self, event) -> None:
        self._closed = True
        if self._first_time_guide is not None:
            self._first_time_guide.close()
        self._clear_current_answer()
        if self._answer_card is not None:
            self._answer_card.close()
        if self._app_controller is not None:
            self._app_controller.shutdown()
        if self._question_panel is not None:
            self._question_panel.close()
        if self._hotkey is not None:
            self._hotkey.close()
        if self._tray is not None:
            self._tray.hide()
        if self._main_window is not None:
            self._main_window.close()
        self._bubble.close()
        self._idle_action_timer.stop()
        self._placeholder_timer.stop()
        self._player.clear()
        self._clear_press()
        self._visual_state = "idle"
        self._menu.hide()
        super().closeEvent(event)

    def _update_outfit_options(self) -> None:
        self._main_window.outfit_picker.set_outfits(
            self._outfit_loader.discover(), self.active_outfit_id
        )

    def _update_idle_options(self) -> None:
        count = len(self._catalog.variants.get("idle", ())) if self._catalog else 0
        self._main_window.idle_picker.set_options(
            count,
            self._idle_variant,
            self._idle_actions_enabled,
            has_idle_actions=bool(self._catalog and self._catalog.idle_actions),
        )

    def _show_history_error(self, operation: str, message: str) -> None:
        if not self._closed:
            self.show_message(
                f"\u622a\u56fe\u5386\u53f2{operation}\u5931\u8d25\uff1a{message}",
                kind="feedback",
            )
