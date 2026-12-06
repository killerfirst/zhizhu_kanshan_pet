"""Compact pixel-style growth summary backed only by saved notes."""

from datetime import datetime
from html import escape

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout

from .desktop_theme import EDGE, HONEY, PAPER, PixelButton


class _TopicLabel(QLabel):
    """Keep the growth summary compact, with the complete topic in a tooltip."""

    def __init__(self, parent):
        super().__init__(parent)
        self._full_text = ""
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def setText(self, text):
        self._full_text = text
        self.setToolTip(f"<qt>{escape(text)}</qt>")
        self._elide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def _elide(self):
        super().setText(
            self.fontMetrics().elidedText(
                self._full_text, Qt.TextElideMode.ElideRight, max(1, self.contentsRect().width())
            )
        )


class KnowledgeGrowth(QFrame):
    recall_requested = Signal()

    def __init__(self, parent=None, *, action="回忆一条") -> None:
        super().__init__(parent)
        self.setObjectName("knowledgeGrowth")
        self.setStyleSheet(
            f"QFrame#knowledgeGrowth {{ background: {PAPER}; border: 2px solid {EDGE}; }}"
            f"QLabel[role='growthCount'] {{ background: {HONEY}; "
            "font-size: 21px; font-weight: 700; padding: 3px 9px; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)
        header = QHBoxLayout()
        title = QLabel("看山的知识成长", self)
        title.setProperty("role", "heading")
        header.addWidget(title)
        header.addStretch(1)
        self.recall_button = PixelButton(action, self)
        self.recall_button.setMinimumSize(98, 32)
        self.recall_button.clicked.connect(self.recall_requested)
        header.addWidget(self.recall_button)
        layout.addLayout(header)
        stats = QHBoxLayout()
        self.total = QLabel("—", self)
        self.today = QLabel("—", self)
        for value, label in ((self.total, "已学知识"), (self.today, "今日新增")):
            value.setProperty("role", "growthCount")
            stats.addWidget(value)
            stats.addWidget(QLabel(label, self))
        stats.addStretch(1)
        layout.addLayout(stats)
        self.latest = _TopicLabel(self)
        self.latest.setText("正在读取本地笔记…")
        self.latest.setProperty("role", "muted")
        layout.addWidget(self.latest)
        self._notes = None
        self.recall_button.setEnabled(False)
        self._clock = QTimer(self)
        self._clock.setInterval(60_000)
        self._clock.timeout.connect(self._refresh)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._refresh()
        self._clock.start()

    def hideEvent(self, event) -> None:
        self._clock.stop()
        super().hideEvent(event)

    def set_notes(self, notes) -> None:
        self._notes = tuple(notes)
        self._refresh()

    def _refresh(self) -> None:
        if self._notes is None:
            return
        today = datetime.now().astimezone().date()
        self.total.setText(str(len(self._notes)))
        new = sum(note.created_at.astimezone().date() == today for note in self._notes)
        self.today.setText(f"+{new}")
        self.latest.setText(
            f"最近学习：{self._notes[0].title}"
            if self._notes
            else "还没有学过知识，拖动饼干填满书架吧！"
        )
        self.recall_button.setEnabled(bool(self._notes))

    def show_error(self) -> None:
        self._notes = None
        self.total.setText("—")
        self.today.setText("—")
        self.latest.setText("笔记读取失败，打开知识书架可重试。")
        self.recall_button.setEnabled(False)
