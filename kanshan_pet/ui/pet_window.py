"""Small desktop pet window with GIF feedback and transparent hit testing."""

from __future__ import annotations

import logging
import random
from typing import Literal
from uuid import UUID

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QRegion
from PySide6.QtWidgets import (
    QApplication,
    QMenu,
    QSystemTrayIcon,
    QToolTip,
    QWidget,
)

from kanshan_pet.domain.animation_state import animation_for_task
from kanshan_pet.domain.history import ScreenshotId
from kanshan_pet.domain.outfit import resolve_animation
from kanshan_pet.domain.question import Answer, KnowledgeError
from kanshan_pet.domain.shuffle_bag import ShuffleBag
from kanshan_pet.domain.task import TaskState
from kanshan_pet.infrastructure.first_time_store import FirstTimeStore
from kanshan_pet.infrastructure.preferences import (
    PetPreferences,
    PreferenceSaveError,
    PreferenceStore,
)

from .animation_catalog import DEFAULT_MANIFEST, CharacterCatalog
from .animation_catalog import load_classic_catalog as load_catalog
from .animation_player import AnimationPlayer
from .answer_card import AnswerCard, answer_card_rect_for_anchor
from .answer_display import choose_answer_surface, markdown_to_plain_text, preview_text
from .chat_transcript import chat_avatar
from .desktop_theme import desktop_icon
from .dialogue_bubble import DialogueBubble
from .dialogue_lines import DialogueLineSelector, choose_feedback_line
from .edge_snap import snap_to_outer_edge
from .feeding_drag import FEED_MIME, AnswerCookie, FeedingThumbnail
from .first_time_guide import FirstTimeGuide
from .follow_up_dialog import FollowUpDialog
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

        self._app_controller = app_controller
        self._feeding = getattr(app_controller, "feeding_controller", None)
        self._menu = PetActionMenu(self, notes_available=self._feeding is not None)
        self._feeding_animation = ""
        self._thumbnail_drag = False
        self._follow_up_dialog: FollowUpDialog | None = None
        self._follow_up_draft = ""
        self._conversation_message = ""
        self.setAcceptDrops(self._feeding is not None)
        if self._feeding is not None:
            self._feeding.status.connect(self._feed_status)
            self._feeding.busy_changed.connect(self._feed_busy_changed)
            self._feeding.note_saved.connect(self._feed_saved)
            self._feeding.note_reused.connect(self._feed_reused)
        self._question_panel = None
        self._main_window: MainWindow | None = None
        self._hotkey: WindowsCaptureHotkey | None = None
        self._tray: QSystemTrayIcon | None = None
        self._restore_main_after_capture = False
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
            question_controller = getattr(app_controller, "question_controller", None)
            if hasattr(question_controller, "follow_up_status"):
                question_controller.follow_up_status.connect(self._follow_up_status)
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
                if hasattr(history_controller, "search_notes"):
                    self._question_panel.bind_history(history_controller)
        self._bubble = DialogueBubble(self)
        self._connect_answer_cookie(self._bubble.feeding_cookie)
        self._bubble.follow_up_actions.requested.connect(self._open_follow_up)
        self._bubble.follow_up_actions.cancel_requested.connect(self._cancel_follow_up)
        self._bubble.full_answer_requested.connect(self._show_full_answer)
        self._answer_card: AnswerCard | None = None
        self._current_answer: Answer | None = None
        self._presented_turn_count = -1
        self._dialogue_rng = random.Random()
        self._dialogue_selector = DialogueLineSelector(self._dialogue_rng)
        self._press_local: QPoint | None = None
        self._press_global: QPoint | None = None
        self._dragging = False
        self._closed = False
        self._visual_state = "idle"
        self._terminal_reaction_played: tuple[str, TaskState] | None = None
        self._variant_indices: dict[str, int] = {}
        self._animation_rng = random.Random()
        self._click_bag = ShuffleBag(self._animation_rng)
        self._idle_bag = ShuffleBag(self._animation_rng)
        self._idle_action_timer = QTimer(self)
        self._idle_action_timer.setSingleShot(True)
        self._idle_action_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._idle_action_timer.timeout.connect(self._play_idle_action)
        self._placeholder_timer = QTimer(self)
        self._placeholder_timer.setSingleShot(True)
        self._placeholder_timer.setInterval(300)
        self._placeholder_timer.timeout.connect(lambda: self._play_state("idle"))
        self._celebration_timer = QTimer(self)
        self._celebration_timer.setSingleShot(True)
        self._celebration_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._celebration_timer.setInterval(1800)
        self._celebration_timer.timeout.connect(self._end_celebration)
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
            if not self._functional_animation_active():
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
            self._schedule_idle_action()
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
                if not self._functional_animation_active():
                    self._restore_task_animation()
                    self._show_local_line("drag_release")
                event.accept()
                return
            if pressed and self.mask().contains(event.position().toPoint()):
                if not self._functional_animation_active():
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
        full_answer: bool = False,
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
        controller = getattr(self._app_controller, "question_controller", None)
        pending = bool(
            kind == "status"
            and task_id is not None
            and getattr(controller, "follow_up_pending", False)
            and str(controller.task_id) == task_id
        )
        available = bool(
            kind == "answer"
            and self._current_answer is not None
            and str(self._current_answer.task_id) == task_id
            and getattr(controller, "can_follow_up", False)
        )
        self._bubble.show_message(
            text,
            kind=kind,
            task_id=task_id,
            follow_up_available=available,
            follow_up_pending=pending,
            follow_up_message=self._follow_up_hint() if available or pending else "",
            full_answer=full_answer,
        )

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
        if state_value == "capturing":
            self._thumbnail_drag = False
            self._suspend_main_for_capture()
        elif self._restore_main_after_capture:
            # Selection has ended. Restore once, regardless of the outcome;
            # OCR, review, and answers must not own main-window visibility.
            self._restore_main_after_capture = False
            self.open_main_window(activate=state_value == "cancelled")
        if state_value in {"capturing", "cancelled", "failed"}:
            self._clear_current_answer()
        if state_value not in {"answer_ready", "failed"}:
            self._terminal_reaction_played = None
        if state_value == "capturing":
            self._conversation_message = self._follow_up_draft = ""
            if self._follow_up_dialog is not None:
                self._follow_up_dialog.reject()
            if self._question_panel is not None and self._question_panel.source_task_id is not None:
                self._question_panel.mark_stopped()
                self._question_panel.hide()
            self._bubble.dismiss()
        elif state_value == "ocr_pending":
            self.show_message("正在本地识别…", kind="status", task_id=task_id)
        elif state_value == "review_required":
            self.show_message("请检查识别内容，再确认提问。", kind="status", task_id=task_id)
        elif state_value == "ask_pending":
            self._bubble.dismiss_task(task_id)
            if self._answer_card is not None:
                self._answer_card.hide_card()
            if self._follow_up_dialog is None:
                self.show_message(
                    "看山正在思考追问…"
                    if getattr(controller, "follow_up_pending", False)
                    else "正在寻找答案…",
                    kind="status",
                    task_id=task_id,
                )
        elif state_value in {"answer_ready", "cancelled", "failed"}:
            self._bubble.dismiss_task(task_id)
        self._update_follow_up_button()
        self._refresh_follow_up_dialog()
        if not self._closed and controller is not None:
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
        controller = getattr(self._app_controller, "question_controller", None)
        if (
            not self._closed
            and self._is_current_task(task_id)
            and getattr(controller, "follow_up_pending", False)
        ):
            self._follow_up_status("追问仍在等待，可继续等待或点击「取消追问」。")
            return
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
        turn_count = len(getattr(controller, "conversation_turns", ()))
        if self._current_answer == answer and turn_count == self._presented_turn_count:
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
        self._presented_turn_count = turn_count
        self._follow_up_draft = ""
        if self._main_window is not None:
            self._main_window.answer_button.setEnabled(True)
        if self._follow_up_dialog is not None:
            self._refresh_follow_up_dialog()
        else:
            self._present_answer(answer, available)
        self._update_follow_up_button()

    def _present_answer(self, answer: Answer, available: QRect) -> None:
        controller = getattr(self._app_controller, "question_controller", None)
        can_follow_up = getattr(controller, "can_follow_up", False)
        hint = self._follow_up_hint()
        mode = getattr(controller, "answer_mode", None)
        self._configure_answer_cookie(self._bubble.feeding_cookie, answer)
        surface = choose_answer_surface(
            answer.text,
            fits_one_bubble_page=self._bubble.fits_answer_on_one_page(
                answer.text, available, follow_up=bool(can_follow_up or hint)
            ),
            answer_mode=mode,
        )
        if surface == "bubble":
            if self._answer_card is not None:
                self._answer_card.hide_card()
            self._bubble.dismiss()
            if mode == "fast":
                plain = markdown_to_plain_text(answer.text)
                if self._bubble.fits_answer_on_one_page(
                    plain, available, follow_up=bool(can_follow_up or hint)
                ):
                    self.show_message(plain, kind="answer", task_id=str(answer.task_id))
                else:
                    self.show_message(
                        preview_text(plain),
                        kind="answer",
                        task_id=str(answer.task_id),
                        full_answer=True,
                    )
            else:
                self.show_message(answer.text, kind="answer", task_id=str(answer.task_id))
        else:
            self._bubble.dismiss()
            self._show_answer_card(answer, available, can_follow_up=can_follow_up, hint=hint)

    def _show_answer_card(
        self, answer: Answer, available: QRect, *, can_follow_up: bool, hint: str
    ) -> None:
        if self._answer_card is None:
            self._answer_card = AnswerCard(self)
            self._answer_card.follow_up_actions.requested.connect(self._open_follow_up)
            self._connect_answer_cookie(self._answer_card.feeding_cookie)
        self._configure_answer_cookie(self._answer_card.feeding_cookie, answer)
        self._answer_card.follow_up_actions.configure(can_follow_up, message=hint)
        self._answer_card.show_answer(answer.text, self.geometry(), available)

    def _show_full_answer(self) -> None:
        if self._closed or self._current_answer is None:
            return
        controller = getattr(self._app_controller, "question_controller", None)
        if getattr(controller, "follow_up_pending", False):
            return
        self._bubble.dismiss()
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is None:
            return
        self._show_answer_card(
            self._current_answer,
            screen.availableGeometry(),
            can_follow_up=getattr(controller, "can_follow_up", False),
            hint=self._follow_up_hint(),
        )

    def _open_current_answer(self) -> None:
        if self._closed or self._current_answer is None:
            return
        if self._follow_up_dialog is not None:
            self._follow_up_dialog.raise_()
            self._follow_up_dialog.activateWindow()
            return
        controller = getattr(self._app_controller, "question_controller", None)
        if getattr(controller, "follow_up_pending", False):
            self.show_message("看山正在思考追问…", kind="status", task_id=str(controller.task_id))
            return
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
        self._bubble.feeding_cookie.set_source(None)
        if self._main_window is not None:
            self._main_window.answer_button.setEnabled(False)
        if self._answer_card is not None:
            self._answer_card.feeding_cookie.set_source(None)
            self._answer_card.hide_card()

    def _connect_answer_cookie(self, cookie: AnswerCookie) -> None:
        if self._feeding is not None:
            cookie.drag_started.connect(self._start_feeding_drag)
            cookie.drag_finished.connect(self._finish_feeding_drag)

    def _configure_answer_cookie(self, cookie: AnswerCookie, answer: Answer) -> None:
        controller = getattr(self._app_controller, "question_controller", None)
        if (
            self._feeding is not None
            and controller is not None
            and controller.state is TaskState.ANSWER_READY
        ):
            cookie.set_source(ScreenshotId(answer.task_id.hex), controller.conversation_turns)
        else:
            cookie.set_source(None)

    def _open_follow_up(self, preset: str = "") -> None:
        controller = getattr(self._app_controller, "question_controller", None)
        if self._closed or controller is None or self._current_answer is None:
            return
        task_id = controller.task_id
        if self._current_answer.task_id != task_id or controller.follow_up_pending:
            return
        if self._feeding is not None and self._feeding.busy:
            self.show_message("请先完成或取消当前投喂。", kind="feedback")
            return
        if not getattr(controller, "can_follow_up", False):
            return
        # A deliberate preset click is the user's send action. No extra review dialog.
        if preset:
            controller.ask_follow_up(task_id, preset)
            return
        if self._follow_up_dialog is not None:
            self._follow_up_dialog.raise_()
            return
        parent = (
            self._main_window
            if self._main_window is not None and self._main_window.isVisible()
            else self
        )
        dialog = FollowUpDialog(
            parent,
            task_id,
            lambda text: controller.preview_follow_up(task_id, text),
            chat_avatar(self._catalog),
        )
        self._follow_up_dialog = dialog
        dialog.editor.setPlainText(self._follow_up_draft)

        def send(question: str) -> None:
            if self._feeding is not None and self._feeding.busy:
                dialog.restore_draft()
                self._refresh_follow_up_dialog()
                return
            if not controller.ask_follow_up(task_id, question):
                dialog.restore_draft()

        dialog.send_requested.connect(send)
        dialog.cancel_requested.connect(self._cancel_follow_up)
        dialog.finished.connect(lambda: self._follow_up_dialog_closed(dialog))
        dialog.finished.connect(dialog.deleteLater)
        self._bubble.dismiss()
        if self._answer_card is not None:
            self._answer_card.hide_card()
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is not None:
            dialog.setGeometry(
                answer_card_rect_for_anchor(
                    self.geometry(), dialog.size(), screen.availableGeometry()
                )
            )
        dialog.open()
        self._refresh_follow_up_dialog()
        dialog.raise_()
        dialog.activateWindow()
        dialog.editor.setFocus()

    def _refresh_follow_up_dialog(self) -> None:
        dialog = self._follow_up_dialog
        controller = getattr(self._app_controller, "question_controller", None)
        if dialog is None or controller is None or dialog.task_id != controller.task_id:
            return
        feeding_busy = self._feeding is not None and self._feeding.busy
        dialog.set_conversation(
            controller.confirmed_text,
            controller.conversation_turns,
            pending_question=controller.pending_follow_up,
            can_send=controller.can_follow_up and not feeding_busy,
            message="请先完成或取消当前投喂。" if feeding_busy else self._conversation_message,
        )

    def _follow_up_dialog_closed(self, dialog: FollowUpDialog) -> None:
        if self._follow_up_dialog is not dialog:
            return
        self._follow_up_dialog = None
        controller = getattr(self._app_controller, "question_controller", None)
        if not self._closed and controller is not None and dialog.task_id == controller.task_id:
            self._follow_up_draft = dialog.editor.toPlainText()
            if self._feeding is None or not self._feeding.busy:
                self._open_current_answer()

    def _cancel_follow_up(self) -> None:
        controller = getattr(self._app_controller, "question_controller", None)
        if not self._closed and getattr(controller, "follow_up_pending", False):
            controller.cancel(controller.task_id)

    def _follow_up_hint(self) -> str:
        controller = getattr(self._app_controller, "question_controller", None)
        if not hasattr(controller, "can_follow_up"):
            return ""
        if self._conversation_message:
            return self._conversation_message
        return ""

    def _follow_up_status(self, message: str) -> None:
        self._conversation_message = message
        controller = getattr(self._app_controller, "question_controller", None)
        if self._follow_up_dialog is not None:
            self._refresh_follow_up_dialog()
        elif message and controller is not None and self._current_answer is not None:
            if controller.state is TaskState.ANSWER_READY and not controller.follow_up_pending:
                self._open_current_answer()
            elif controller.state is TaskState.ASK_PENDING and controller.follow_up_pending:
                self.show_message(
                    "看山正在思考追问…", kind="status", task_id=str(controller.task_id)
                )
        self._update_follow_up_button()

    def _update_follow_up_button(self) -> None:
        if self._main_window is None:
            return
        controller = getattr(self._app_controller, "question_controller", None)
        if not hasattr(controller, "can_follow_up"):
            return
        window = self._main_window
        has_answer = self._current_answer is not None
        window.answer_button.setEnabled(has_answer)
        window.conversation_status.setText(self._conversation_message)
        window.conversation_status.setVisible(bool(self._conversation_message))

    def _start_feeding_drag(self) -> None:
        controller = self._app_controller.question_controller
        if (
            self._feeding.busy
            or self._celebration_timer.isActive()
            or not (controller.state is TaskState.IDLE or controller.state.is_terminal)
        ):
            self._feeding.status.emit("请先完成当前问答或投喂。")
            return
        self._thumbnail_drag = True
        self._feeding_animation = "feeding_wait"
        if not isinstance(self.sender(), AnswerCookie):
            self._bubble.dismiss()
        self._set_feeding_mask()
        self._play_state("feeding_wait")

    def _set_feeding_mask(self) -> None:
        # A stable target while jumping frames change their silhouette.
        self.setMask(QRegion(self.rect().adjusted(8, 6, -8, -6), QRegion.RegionType.Ellipse))

    def _finish_feeding_drag(self, dropped: bool) -> None:
        self._thumbnail_drag = False
        self._on_animation_frame()
        if dropped and isinstance(self.sender(), AnswerCookie):
            if self._bubble.message_kind == "answer":
                self._bubble.dismiss()
            if self._answer_card is not None:
                self._answer_card.hide_card()
        if not dropped and self._feeding_animation == "feeding_wait":
            self._feeding_animation = ""
            self._restore_task_animation()

    def _can_feed_drop(self, event) -> bool:
        if self._closed or not self._thumbnail_drag or self._feeding is None or self._feeding.busy:
            return False
        source = event.source()
        if isinstance(source, AnswerCookie):
            controller = self._app_controller.question_controller
            snapshot = source.drag_snapshot
            valid_source = (
                (
                    source is self._bubble.feeding_cookie
                    or (
                        self._answer_card is not None and source is self._answer_card.feeding_cookie
                    )
                )
                and snapshot is not None
                and controller.state is TaskState.ANSWER_READY
                and (
                    controller.task_id is not None
                    and snapshot
                    == (ScreenshotId(controller.task_id.hex), controller.conversation_turns)
                    and source.screenshot_id == snapshot[0]
                )
            )
        else:
            valid_source = (
                isinstance(source, FeedingThumbnail)
                and self._main_window is not None
                and self._main_window.history is not None
                and self._main_window.history.isAncestorOf(source)
            )
        return (
            valid_source
            and bytes(event.mimeData().data(FEED_MIME))
            == source.screenshot_id.value.encode("utf-8")
            and self.mask().contains(event.position().toPoint())
        )

    def dragEnterEvent(self, event) -> None:
        if self._can_feed_drop(event):
            self._feeding_animation = "feeding_wait"
            self._restore_task_animation()
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:
        if self._can_feed_drop(event):
            event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:
        if self._feeding_animation == "feeding_wait":
            self._feeding_animation = ""
            self._restore_task_animation()
        event.accept()

    def dropEvent(self, event) -> None:
        if not self._can_feed_drop(event):
            return
        source = event.source()
        if isinstance(source, AnswerCookie):
            screenshot_id, turns = source.drag_snapshot
            accepted = self._feeding.begin(screenshot_id, expected_turns=turns)
        else:
            accepted = self._feeding.begin(source.screenshot_id)
        if accepted:
            event.acceptProposedAction()

    def _feed_status(self, message: str) -> None:
        if self._closed:
            return
        if not self._feeding.busy:
            self.show_message(message, kind="feedback")
        elif self._feeding_animation == "feeding_thinking":
            self.show_message(message, kind="status")

    def _feed_busy_changed(self, busy: bool) -> None:
        if self._closed:
            return
        if busy:
            self._feeding_animation = "feeding_thinking"
            self._restore_task_animation()
        else:
            if self._feeding_animation != "feeding_celebrate":
                self._feeding_animation = ""
                self._restore_task_animation()
        self._refresh_follow_up_dialog()

    def _feed_saved(self) -> None:
        self._learning_feedback("我学会啦！")

    def _feed_reused(self) -> None:
        self._learning_feedback("这段我已经学会啦！原笔记还在。")

    def _learning_feedback(self, message: str) -> None:
        if self._closed:
            return
        self._feeding_animation = "feeding_celebrate"
        self._celebration_timer.start()
        self._restore_task_animation()
        self.show_message(message, kind="feedback")

    def _end_celebration(self) -> None:
        self._celebration_timer.stop()
        if self._feeding_animation == "feeding_celebrate":
            self._feeding_animation = ""
            self._restore_task_animation()

    def _show_no_text_feedback(self, task_id) -> None:
        if not self._closed and self._is_current_task(task_id):
            line = choose_feedback_line("ocr_no_text", self._dialogue_rng)
            self.show_message(line, kind="feedback", task_id=task_id)

    def _show_local_line(self, event: Literal["click", "drag_release"]) -> None:
        if self._closed or self._bubble.message_kind not in (None, "interaction"):
            return
        line = self._dialogue_selector.choose_line(event)
        if line is not None:
            self.show_message(line)

    def moveEvent(self, event) -> None:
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
            if state == "idle":
                index = self._idle_variant
            elif state == "clicked":
                index = self._click_bag.draw(len(choices))
            else:
                index = self._variant_indices.get(state, 0)
                self._variant_indices[state] = index + 1
            self._player.play(state, choices[index % len(choices)])
            self._schedule_idle_action()
        else:
            self.update()
            if state == "clicked":
                self._placeholder_timer.start()

    def _schedule_idle_action(self) -> None:
        if (
            not self._closed
            and self._catalog is not None
            and self._catalog.idle_actions
            and self._idle_actions_enabled
            and self._visual_state == "idle"
            and not self._functional_animation_active()
        ):
            interval = self._catalog.idle_action_interval_ms
            self._idle_action_timer.start(interval)

    def _play_idle_action(self) -> None:
        if (
            self._closed
            or self._catalog is None
            or not self._catalog.idle_actions
            or not self._idle_actions_enabled
            or self._visual_state != "idle"
            or self._functional_animation_active()
        ):
            return
        if self._press_local is not None:
            self._schedule_idle_action()
            return
        actions = self._catalog.idle_actions
        spec = actions[self._idle_bag.draw(len(actions))]
        self._idle_action_timer.stop()
        self._visual_state = "idle_action"
        self._player.play("idle_action", spec)

    def _on_animation_frame(self) -> None:
        if self._closed:
            return
        if self._thumbnail_drag:
            self._set_feeding_mask()
        else:
            self.setMask(self._player.hit_region)
        self.update()

    def _on_animation_finished(self, name: str) -> None:
        if self._feeding_animation == "feeding_celebrate":
            # Hold the final frame until the celebration's owned timer finishes.
            return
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

    def _functional_animation_active(self) -> bool:
        """Keep capture/answer/feeding feedback ahead of decorative actions."""
        controller = getattr(self._app_controller, "question_controller", None)
        state = controller.state if controller is not None else TaskState.IDLE
        return bool(
            self._feeding_animation
            or self._thumbnail_drag
            or (state != TaskState.IDLE and not state.is_terminal)
            or (self._visual_state in {"answering", "error"} and self._player.is_playing)
        )

    def offer_first_time_guide(self, store: FirstTimeStore) -> None:
        """Offer the introduction once, independently of business-task state."""
        if self._closed or not self.isVisible() or self._first_time_offered:
            return
        self._first_time_store = store
        self._first_time_offered = True
        if store.is_completed():
            self._first_time_completion_attempted = True
            return
        self.open_first_time_guide()

    def open_first_time_guide(self) -> None:
        """Start or resume the walkthrough, even while a question is pending."""
        if self._closed:
            return
        self.open_main_window()
        window = self._main_window
        if self._first_time_guide is None:
            guide = window.create_guide()
            guide.capture_requested.connect(lambda: self.begin_desktop_capture(return_to_main=True))
            guide.dismiss_requested.connect(self._complete_first_time_guide)
            self._first_time_guide = guide
        self._first_time_guide.start()

    def _capture_in_progress(self) -> bool:
        controller = getattr(self._app_controller, "question_controller", None)
        return controller is not None and controller.state == TaskState.CAPTURING

    def _suspend_main_for_capture(self) -> None:
        # The state transition occurs before CaptureService grabs the screen.
        # Only hide a visible, non-minimized window; leave other states alone.
        window = self._main_window
        if window is not None and window.isVisible() and not window.isMinimized():
            self._restore_main_after_capture = True
            window.close()

    def _complete_first_time_guide(self) -> None:
        if self._closed:
            return
        if self._first_time_guide is None or not self._first_time_guide.active:
            return
        self._first_time_guide.finish()
        if self._first_time_completion_attempted:
            return
        self._first_time_completion_attempted = True
        if self._first_time_store is not None and not self._first_time_store.mark_completed():
            logger.warning("First-use guide completion was not persisted")

    def start_desktop_ui(self) -> None:
        self._hotkey = WindowsCaptureHotkey(self.begin_desktop_capture)
        QApplication.instance().aboutToQuit.connect(self._hotkey.close)
        icon = desktop_icon()
        if icon.isNull():
            icon = QIcon(self._player.current_pixmap)
        QApplication.instance().setWindowIcon(icon)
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
        elif action == "知识书架":
            self.open_main_window()
            if self._main_window is not None:
                self._main_window.show_page(4)

    def open_main_window(self, *, activate: bool = True, show: bool = True) -> None:
        if self._closed:
            return
        opening = self._main_window is None
        if opening:
            history = getattr(self._app_controller, "history_controller", None)
            window = MainWindow(self, self._player, history)
            self._main_window = window
            window.capture_button.setEnabled(self._app_controller is not None)
            window.answer_button.setEnabled(self._current_answer is not None)
            status = self._hotkey.status if self._hotkey is not None else ""
            window.set_hotkey_status(status)
            area = self.screen().availableGeometry()
            frame_budget = area.adjusted(8, 32, -8, -8)
            window.resize(window.size().boundedTo(frame_budget.size()))
            window.move(frame_budget.center() - window.rect().center())
            self._update_follow_up_button()
        if not show:
            return
        if self._capture_in_progress():
            # An explicit request from the tray/menu/guide during selection is
            # honored after capture rather than covering the selection overlay.
            self._restore_main_after_capture = True
            return
        window = self._main_window
        without_activation = Qt.WidgetAttribute.WA_ShowWithoutActivating
        previous = window.testAttribute(without_activation)
        if not activate:
            window.setAttribute(without_activation, True)
        try:
            if window.isMinimized():
                window.showNormal()
            else:
                window.show()
        finally:
            window.setAttribute(without_activation, previous)
        if opening:
            frame = self._main_window.frameGeometry()
            frame.moveCenter(area.center())
            self._main_window.move(_clamp_to_available(frame.topLeft(), area, frame.size()))
        window.raise_()
        if activate:
            window.activateWindow()

    def begin_desktop_capture(self, *, return_to_main: bool = False) -> None:
        if self._closed or self._app_controller is None:
            return
        controller = getattr(self._app_controller, "question_controller", None)
        if controller is not None and controller.state == TaskState.CAPTURING:
            return
        if self._feeding is not None:
            if self._feeding.busy and not self._feeding.can_cancel:
                self.show_message("笔记正在保存，请稍候。", kind="feedback")
                return
            self._feeding.cancel()
        self._end_celebration()
        self._menu.hide()
        self._bubble.dismiss()
        self._restore_main_after_capture = return_to_main
        self._app_controller.begin_capture()

    def _is_current_task(self, task_id: str) -> bool:
        controller = getattr(self._app_controller, "question_controller", None)
        return controller is None or str(controller.task_id) == task_id

    def _restore_task_animation(self) -> None:
        if self._feeding_animation:
            state = self._feeding_animation
            if self._catalog is not None and state not in self._catalog.animations:
                if state == "feeding_celebrate":
                    state = "answering" if "answering" in self._catalog.animations else "idle"
                elif state == "feeding_thinking":
                    state = "thinking" if "thinking" in self._catalog.animations else "idle"
                else:
                    state = "idle"
            if self._catalog is not None:
                # Repositioning or other unrelated events must not restart the loop.
                if self._player.active_name != state or self._switching_outfit:
                    self._play_state(state)
            return
        controller = getattr(self._app_controller, "question_controller", None)
        state = controller.state if controller is not None else TaskState.IDLE
        if state in {TaskState.ANSWER_READY, TaskState.FAILED}:
            reaction = (str(controller.task_id), state)
            if self._terminal_reaction_played == reaction:
                if self._visual_state == animation_for_task(state) and self._player.is_playing:
                    return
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
        if (
            self._visual_state in {"idle", "idle_action"}
            and not self._functional_animation_active()
        ):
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
            if self._visual_state == "idle_action" and not self._functional_animation_active():
                self._play_state("idle")
        else:
            self._schedule_idle_action()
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
        old_click_bag, old_idle_bag = self._click_bag, self._idle_bag
        old_idle_variant = self._idle_variant
        self._switching_outfit = True
        try:
            self._idle_action_timer.stop()
            self._placeholder_timer.stop()
            self._clear_press()
            self._player.clear()
            self._catalog = candidate
            self._variant_indices.clear()
            self._click_bag = ShuffleBag(self._animation_rng)
            self._idle_bag = ShuffleBag(self._animation_rng)
            self._idle_variant = 0
            self._restore_task_animation()
            if self._player.active_movie is None:
                self._player.clear()
                self._catalog = old_catalog
                self._variant_indices = old_variants
                self._click_bag, self._idle_bag = old_click_bag, old_idle_bag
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
        if self._follow_up_dialog is not None:
            self._follow_up_dialog.reject()
        if self._first_time_guide is not None:
            self._first_time_guide.finish()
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
        self._celebration_timer.stop()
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
