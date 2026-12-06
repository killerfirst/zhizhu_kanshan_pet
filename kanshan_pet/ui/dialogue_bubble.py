"""One owned comic-style speech bubble for plain local text."""

from __future__ import annotations

from typing import Literal

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPolygonF
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .bubble_geometry import bubble_rect_for_anchor
from .desktop_theme import BORDER, EDGE, WHITE, WIDGET_STYLE, pixel_outline
from .dialogue_text import graphemes, paginate_text, typing_interval_ms, wrapped_lines
from .feeding_drag import AnswerCookie
from .follow_up_actions import FollowUpActions


class DialogueBubble(QWidget):
    """Show at most one paged message, with timers owned by this widget."""

    full_answer_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setStyleSheet(WIDGET_STYLE)
        self._label = QLabel(self)
        self._label.setTextFormat(Qt.TextFormat.PlainText)
        self._label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self._next = QPushButton("下一页", self)
        self._next.clicked.connect(self._next_page)
        self._close = QPushButton("关闭", self)
        self._close.clicked.connect(self.dismiss)
        self._full_answer = QPushButton("查看完整回答", self)
        self._full_answer.clicked.connect(lambda _checked=False: self.full_answer_requested.emit())
        self._full_answer.hide()
        self.follow_up_actions = FollowUpActions(self)
        self.feeding_cookie = AnswerCookie(self)
        self.feeding_hint = QLabel("拖给看山", self)
        self.feeding_hint.setProperty("role", "muted")
        self.feeding_cookie.hide()
        self.feeding_hint.hide()
        buttons = QHBoxLayout()
        buttons.addWidget(self.feeding_cookie)
        buttons.addWidget(self.feeding_hint)
        buttons.addStretch()
        buttons.addWidget(self._full_answer)
        buttons.addWidget(self._next)
        buttons.addWidget(self._close)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 19)
        layout.setSpacing(6)
        layout.addWidget(self._label)
        layout.addWidget(self.follow_up_actions)
        layout.addLayout(buttons)
        self._typing_timer = QTimer(self)
        self._typing_timer.timeout.connect(self._type_one)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.dismiss)
        self._anchor = QRect()
        screen = QGuiApplication.primaryScreen()
        self._available = screen.availableGeometry() if screen else QRect()
        self._pages: tuple[str, ...] = ()
        self._page_index = 0
        self._units: tuple[str, ...] = ()
        self._typed_count = 0
        self._kind: Literal["interaction", "answer", "feedback", "status"] = "interaction"
        self._show_full_answer = False
        self._task_id: str | None = None
        self._body_width = 140
        self._tail_side = "bottom"

    @property
    def message_kind(self) -> Literal["interaction", "answer", "feedback", "status"] | None:
        return self._kind if self.isVisible() else None

    @property
    def message_task_id(self) -> str | None:
        return self._task_id if self.isVisible() else None

    def show_message(
        self,
        text: str,
        *,
        kind: Literal["interaction", "answer", "feedback", "status"] = "interaction",
        task_id: str | None = None,
        follow_up_available: bool = False,
        follow_up_pending: bool = False,
        follow_up_message: str = "",
        full_answer: bool = False,
    ) -> None:
        current_kind = self.message_kind
        if kind not in ("interaction", "answer", "feedback", "status"):
            raise ValueError("unknown dialogue kind")
        if not text.strip() or (kind != "feedback" and current_kind == "feedback"):
            return
        if kind in ("interaction", "status") and current_kind == "answer":
            return
        if kind == "interaction" and current_kind == "status":
            return
        self._typing_timer.stop()
        self._hide_timer.stop()
        self._kind = kind
        self._task_id = task_id
        self._show_full_answer = bool(full_answer and kind == "answer")
        feeding = kind == "answer" and self.feeding_cookie.isEnabled()
        self.feeding_cookie.setVisible(feeding)
        self.feeding_hint.setVisible(feeding)
        self._full_answer.setVisible(self._show_full_answer)
        metrics = self._label.fontMetrics()
        show_actions = kind in {"answer", "status"} and (
            follow_up_available or follow_up_pending or bool(follow_up_message)
        )
        self.follow_up_actions.configure(
            follow_up_available, pending=follow_up_pending, message=follow_up_message
        )
        self.follow_up_actions.setVisible(show_actions)
        self._body_width, self._pages = self._layout_pages(
            text, self._available, kind=kind, follow_up=show_actions
        )
        self._page_index = 0
        max_lines = max(len(wrapped_lines(page, metrics, self._body_width)) for page in self._pages)
        action_height = self.follow_up_actions.sizeHint().height() + 6 if show_actions else 0
        shell_height = min(
            self._available.height(),
            70 + action_height + max_lines * metrics.lineSpacing() + (4 if feeding else 0),
        )
        self.setFixedSize(min(self._available.width(), self._body_width + 30), shell_height)
        self._label.setFixedWidth(max(1, self.width() - 30))
        self._label.setFixedHeight(max_lines * metrics.lineSpacing())
        self._start_page()
        self._place()
        self.show()

    def fits_answer_on_one_page(
        self, text: str, available: QRect, *, follow_up: bool = False
    ) -> bool:
        """Measure with the exact pagination used by show_message, without showing it."""
        if (
            not text.strip()
            or available.isEmpty()
            or available.height() < 70 + self._label.fontMetrics().lineSpacing()
        ):
            return False
        _, pages = self._layout_pages(text, available, kind="answer", follow_up=follow_up)
        return len(pages) == 1

    def _layout_pages(
        self,
        text: str,
        available: QRect,
        *,
        kind: Literal["interaction", "answer", "feedback", "status"],
        follow_up: bool = False,
    ) -> tuple[int, tuple[str, ...]]:
        metrics = self._label.fontMetrics()
        width_limit = max(1, min(360, available.width() - 34))
        longest = max((metrics.horizontalAdvance(line) for line in text.splitlines()), default=0)
        body_width = min(width_limit, max(min(300 if follow_up else 140, width_limit), longest))
        max_lines = 10 if kind == "answer" else 4
        reserved = 170 if follow_up else 70
        line_limit = max(
            1, min(max_lines, (available.height() - reserved) // metrics.lineSpacing())
        )
        return body_width, paginate_text(text, metrics, body_width, line_limit)

    def reposition(self, anchor_rect: QRect, available: QRect) -> None:
        self._anchor = QRect(anchor_rect)
        if not available.isEmpty():
            self._available = QRect(available)
        if self.isVisible():
            self._place()

    def dismiss(self) -> None:
        self._typing_timer.stop()
        self._hide_timer.stop()
        self._task_id = None
        self._show_full_answer = False
        self.follow_up_actions.hide()
        self.feeding_cookie.hide()
        self.feeding_hint.hide()
        self._full_answer.hide()
        self.hide()

    def dismiss_task(self, task_id: str) -> bool:
        if self.message_task_id != task_id:
            return False
        self.dismiss()
        return True

    def _place(self) -> None:
        if self._available.isEmpty() or self.size().isEmpty():
            return
        rect = bubble_rect_for_anchor(self._anchor, self.size(), self._available)
        if rect.isEmpty():
            return
        self._tail_side = (
            "bottom"
            if rect.bottom() < self._anchor.top()
            else "top"
            if rect.top() > self._anchor.bottom()
            else "left"
            if rect.left() > self._anchor.right()
            else "right"
            if rect.right() < self._anchor.left()
            else "bottom"
        )
        self.move(rect.topLeft())
        self.update()

    def _start_page(self) -> None:
        self._typing_timer.stop()
        self._typed_count = 0
        metrics = self._label.fontMetrics()
        rendered = "\n".join(
            wrapped_lines(self._pages[self._page_index], metrics, self._body_width)
        )
        self._units = graphemes(rendered)
        self._label.setText("")
        self._next.setVisible(
            self._page_index < len(self._pages) - 1 and not self._show_full_answer
        )
        visible_count = sum(unit not in ("\n", "\r\n") for unit in graphemes("".join(self._pages)))
        self._typing_timer.start(typing_interval_ms(visible_count))

    def _type_one(self) -> None:
        if self._typed_count >= len(self._units):
            self._typing_timer.stop()
            return
        self._typed_count += 1
        self._label.setText("".join(self._units[: self._typed_count]))
        if self._typed_count == len(self._units):
            self._typing_timer.stop()
            if self._kind == "interaction" and len(self._pages) == 1:
                self._hide_timer.start(3000)

    def _next_page(self) -> None:
        if self._typed_count < len(self._units):
            self._typing_timer.stop()
            self._typed_count = len(self._units)
            self._label.setText("".join(self._units))
            return
        if self._page_index < len(self._pages) - 1:
            self._page_index += 1
            self._start_page()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        inset = 10
        body = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if self._tail_side == "bottom":
            body.adjust(0, 0, 0, -inset)
        elif self._tail_side == "top":
            body.adjust(0, inset, 0, 0)
        elif self._tail_side == "left":
            body.adjust(inset, 0, 0, 0)
        else:
            body.adjust(0, 0, -inset, 0)
        color = EDGE if self._kind in {"answer", "feedback"} else BORDER
        painter.setPen(QColor(color))
        painter.setBrush(QColor(WHITE))
        anchor = self._anchor.center() - self.pos()
        if self._tail_side in ("top", "bottom"):
            x = max(22, min(self.width() - 22, anchor.x()))
            y = body.top() if self._tail_side == "top" else body.bottom()
            tip = 1 if self._tail_side == "top" else self.height() - 1
            points = [QPoint(x - 9, int(y)), QPoint(x + 9, int(y)), QPoint(x, tip)]
        else:
            y = max(22, min(self.height() - 22, anchor.y()))
            x = body.left() if self._tail_side == "left" else body.right()
            tip = 1 if self._tail_side == "left" else self.width() - 1
            points = [QPoint(int(x), y - 9), QPoint(int(x), y + 9), QPoint(tip, y)]
        path = QPainterPath()
        path.addPolygon(QPolygonF(pixel_outline(body.toRect(), step=4)))
        path.closeSubpath()
        tail = QPainterPath()
        tail.addPolygon(QPolygonF(points))
        tail.closeSubpath()
        painter.drawPath(path.united(tail))

    def closeEvent(self, event) -> None:
        self.dismiss()
        super().closeEvent(event)
