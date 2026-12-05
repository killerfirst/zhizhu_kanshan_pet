"""Owned, read-only answer surface using Qt's built-in Markdown support."""

from __future__ import annotations

import re

from PySide6.QtCore import QEvent, QRect, QSize, Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .desktop_theme import BORDER, INK, PAPER, WHITE, WIDGET_STYLE
from .feeding_drag import AnswerCookie
from .follow_up_actions import FollowUpActions

_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")


def answer_card_rect_for_anchor(anchor: QRect, size: QSize, available: QRect) -> QRect:
    """Place a card beside its pet when possible, always inside available space."""
    if available.isEmpty():
        return QRect()
    width = min(size.width(), available.width())
    height = min(size.height(), available.height())
    gap = 12
    right_x = anchor.right() + 1 + gap
    left_x = anchor.left() - gap - width
    if right_x + width <= available.right() + 1:
        x = right_x
    elif left_x >= available.left():
        x = left_x
    else:
        x = max(
            available.left(), min(anchor.center().x() - width // 2, available.right() - width + 1)
        )
    y = max(
        available.top(), min(anchor.center().y() - height // 2, available.bottom() - height + 1)
    )
    return QRect(x, y, width, height)


class AnswerMarkdownView(QTextEdit):
    """Keep source text separately from the non-editable rendered document."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.raw_text = ""
        self.setReadOnly(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.setStyleSheet(
            f"QTextEdit {{ background: {WHITE}; color: {INK}; border: 1px solid {BORDER}; "
            "border-radius: 8px; font-size: 15px; }"
        )

    def set_answer_text(self, text: str) -> None:
        self.raw_text = text
        if _IMAGE.search(text):
            self.setPlainText(text)
        else:
            document = QTextDocument(self)
            document.setMarkdown(
                text,
                QTextDocument.MarkdownFeature.MarkdownDialectGitHub
                | QTextDocument.MarkdownFeature.MarkdownNoHTML,
            )
            self.setDocument(document)
        self.moveCursor(self.textCursor().MoveOperation.Start)
        self.verticalScrollBar().setValue(0)

    def loadResource(self, resource_type, name):
        """Never resolve answer-supplied URLs or local file paths."""
        return None

    def mousePressEvent(self, event) -> None:
        self.window().activateWindow()
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        super().mousePressEvent(event)


class AnswerCard(QWidget):
    """One reusable top-level card owned by PetWindow."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setObjectName("answerCard")
        self.setStyleSheet(WIDGET_STYLE + f"QWidget#answerCard {{ background: {PAPER}; }}")
        title = QLabel("看山 · 回答", self)
        title.setProperty("role", "title")
        self.close_button = QPushButton("关闭", self)
        self.close_button.clicked.connect(self.hide_card)
        self.view = AnswerMarkdownView(self)
        self.view.installEventFilter(self)
        self.copy_button = QPushButton("复制全文", self)
        self.copy_button.clicked.connect(self.copy_full_answer)
        self.copy_feedback = QLabel("", self)
        self.copy_feedback.setProperty("role", "muted")
        header = QHBoxLayout()
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.close_button)
        actions = QHBoxLayout()
        self.feeding_cookie = AnswerCookie(self)
        self.feeding_hint = QLabel("拖动饼干投喂看山", self)
        self.feeding_cookie.hide()
        self.feeding_hint.hide()
        actions.addWidget(self.feeding_cookie)
        actions.addWidget(self.feeding_hint)
        actions.addWidget(self.copy_feedback)
        actions.addStretch()
        actions.addWidget(self.copy_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)
        layout.addLayout(header)
        layout.addWidget(self.view, 1)
        self.follow_up_actions = FollowUpActions(self)
        layout.addWidget(self.follow_up_actions)
        layout.addLayout(actions)
        self._anchor = QRect()
        self._available = QRect()

    def show_answer(self, text: str, anchor_rect: QRect, available: QRect) -> None:
        self.view.set_answer_text(text)
        self.copy_feedback.clear()
        self.feeding_cookie.setVisible(self.feeding_cookie.isEnabled())
        self.feeding_hint.setVisible(self.feeding_cookie.isEnabled())
        self.reposition(anchor_rect, available)
        self.show()

    def reposition(self, anchor_rect: QRect, available: QRect) -> None:
        self._anchor = QRect(anchor_rect)
        self._available = QRect(available)
        if available.isEmpty():
            return
        width = min(600, available.width())
        height = min(560, max(1, int(available.height() * 0.8)))
        rect = answer_card_rect_for_anchor(anchor_rect, QSize(width, height), available)
        self.setGeometry(rect)

    def copy_full_answer(self) -> bool:
        clipboard = QApplication.clipboard()
        if clipboard is None:
            self.copy_feedback.setText("复制失败")
            return False
        try:
            clipboard.setText(self.view.raw_text)
            copied = clipboard.text() == self.view.raw_text
        except RuntimeError:
            self.copy_feedback.setText("复制失败")
            return False
        if not copied:
            self.copy_feedback.setText("复制失败")
            return False
        self.copy_feedback.setText("已复制")
        return True

    def hide_card(self) -> None:
        self.hide()

    def eventFilter(self, watched, event) -> bool:
        if (
            watched is self.view
            and event.type() == QEvent.Type.KeyPress
            and event.key() == Qt.Key.Key_Escape
        ):
            self.hide_card()
            return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide_card()
            event.accept()
            return
        super().keyPressEvent(event)
