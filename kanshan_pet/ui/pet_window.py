"""Small desktop pet window with GIF feedback and transparent hit testing."""

from __future__ import annotations

import logging
import random
from typing import Literal

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QRegion
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from .animation_catalog import CharacterCatalog, load_catalog
from .animation_player import AnimationPlayer
from .dialogue_bubble import DialogueBubble
from .dialogue_lines import choose_feedback_line, choose_line
from .edge_snap import snap_to_outer_edge
from .question_panel import QuestionPanel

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

    def __init__(self, app_controller=None) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose)
        try:
            self._catalog: CharacterCatalog | None = load_catalog()
        except ValueError as exc:
            logger.warning("Character pack unavailable; using placeholder: %s", exc)
            self._catalog = None
        display_size = self._catalog.display_size if self._catalog else 128
        self.setFixedSize(display_size, display_size)
        self._player = AnimationPlayer(self, display_size)
        self._player.frame_ready.connect(self._on_animation_frame)
        self._player.finished.connect(self._on_animation_finished)
        self._player.failed.connect(self._on_animation_failed)
        self.setMask(QRegion(self.rect(), QRegion.RegionType.Ellipse))
        self.setToolTip("右键退出")

        self._menu = QMenu(self)
        self._app_controller = app_controller
        self._question_panel = None
        if app_controller is not None:
            self._menu.addAction("截图识别", app_controller.begin_capture)
            self._question_panel = QuestionPanel(self)
            app_controller.review_ready.connect(self._show_question_review)
            app_controller.no_text_detected.connect(self._show_no_text_feedback)
            app_controller.failed.connect(self._show_capture_error)
            self._question_panel.capture_requested.connect(app_controller.begin_capture)
        self._menu.addAction("退出", self.close)
        self._bubble = DialogueBubble(self)
        self._dialogue_rng = random.Random()
        self._press_local: QPoint | None = None
        self._press_global: QPoint | None = None
        self._dragging = False
        self._closed = False
        self._visual_state = "idle"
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
            self._menu.popup(self.mapToGlobal(event.position().toPoint()))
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
                self._play_state("idle")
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
        kind: Literal["interaction", "answer", "feedback"] = "interaction",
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
        self._bubble.show_message(text, kind=kind)

    def _show_question_review(self, _task_id, draft) -> None:
        if not self._closed and self._question_panel is not None:
            self._question_panel.show_draft(draft)

    def _show_capture_error(self, _task_id, error) -> None:
        if not self._closed:
            self.show_message(f"截图识别失败：{error}")

    def _show_no_text_feedback(self, _task_id) -> None:
        if not self._closed:
            line = choose_feedback_line("ocr_no_text", self._dialogue_rng)
            self.show_message(line, kind="feedback")

    def _show_local_line(self, event: Literal["click", "drag_release"]) -> None:
        if self._bubble.message_kind == "answer":
            return
        line = choose_line(event, self._dialogue_rng)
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
        super().moveEvent(event)

    def _play_state(self, state: str) -> None:
        if self._closed:
            return
        self._idle_action_timer.stop()
        self._placeholder_timer.stop()
        self._visual_state = state
        if self._catalog is not None:
            choices = (self._catalog.animations[state],) + self._catalog.variants.get(state, ())
            index = self._variant_indices.get(state, 0)
            self._variant_indices[state] = index + 1
            self._player.play(state, choices[index % len(choices)])
            if self._catalog is not None and state == "idle" and self._catalog.idle_actions:
                self._idle_action_timer.start(self._catalog.idle_action_interval_ms)
        else:
            self.update()
            if state == "clicked":
                self._placeholder_timer.start()

    def _play_idle_action(self) -> None:
        if self._closed or self._catalog is None or self._visual_state != "idle":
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
            self._play_state("idle")

    def _on_animation_failed(self, name: str) -> None:
        if self._closed:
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

    def _clear_press(self) -> None:
        self._press_local = None
        self._press_global = None
        self._dragging = False

    def event(self, event) -> bool:
        if event.type() in (QEvent.Type.UngrabMouse, QEvent.Type.WindowDeactivate):
            if self._press_local is not None:
                self._clear_press()
                if self._visual_state == "dragging":
                    self._play_state("idle")
        return super().event(event)

    def closeEvent(self, event) -> None:
        self._closed = True
        if self._app_controller is not None:
            self._app_controller.shutdown()
        if self._question_panel is not None:
            self._question_panel.close()
        self._bubble.close()
        self._idle_action_timer.stop()
        self._placeholder_timer.stop()
        self._player.stop()
        self._clear_press()
        self._visual_state = "idle"
        self._menu.hide()
        super().closeEvent(event)
