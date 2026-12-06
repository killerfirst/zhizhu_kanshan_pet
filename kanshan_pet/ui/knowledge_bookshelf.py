"""Original pixel book art in a virtualized, wrapping Qt item view."""

from dataclasses import dataclass
from hashlib import blake2b
from html import escape
from math import pi, sin

from PySide6.QtCore import (
    QAbstractListModel,
    QEvent,
    QModelIndex,
    QRect,
    QSize,
    Qt,
    QVariantAnimation,
)
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QListView, QStyle, QStyledItemDelegate, QToolTip

from .desktop_theme import EDGE, GOLD, INK, pixel_outline

ROW_HEIGHT = 124
PLANK_TOP = 92
CELL_WIDTH = 100
_PALETTES = (
    ("#a64e35", "#db8663", "#733322"),
    ("#48776a", "#86b29a", "#31594e"),
    ("#d4a04b", "#f6d17a", "#976a2b"),
    ("#576f92", "#96b0d1", "#374c70"),
    ("#8a607d", "#c49bb9", "#5d3e60"),
    ("#747b46", "#b4b77a", "#4e5631"),
)


@dataclass(frozen=True)
class BookStyle:
    cover: str
    light: str
    dark: str
    width: int
    height: int
    motif: int


def book_style(note_id: str) -> BookStyle:
    """Stable across restarts; visual variation is not a progress or rarity score."""
    digest = blake2b(note_id.encode("utf-8"), digest_size=4).digest()
    return BookStyle(
        *_PALETTES[digest[0] % len(_PALETTES)],
        (44, 50, 56, 62)[digest[1] % 4],
        (58, 66, 74, 80)[digest[2] % 4],
        digest[3] % 3,
    )


class BookshelfModel(QAbstractListModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.notes = ()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.notes)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.notes):
            return None
        note = self.notes[index.row()]
        if role in (
            Qt.ItemDataRole.DisplayRole,
            Qt.ItemDataRole.ToolTipRole,
            Qt.ItemDataRole.AccessibleTextRole,
        ):
            return note.title
        if role == Qt.ItemDataRole.AccessibleDescriptionRole:
            return f"学习时间 {note.created_at.astimezone():%Y-%m-%d %H:%M}，打开阅读"
        if role == Qt.ItemDataRole.UserRole:
            return note
        return None

    def set_notes(self, notes):
        notes = tuple(notes)
        if notes == self.notes:
            return False
        self.beginResetModel()
        self.notes = notes
        self.endResetModel()
        return True


def _paint_book(painter: QPainter, x: int, bottom: int, style: BookStyle):
    w, h = style.width, style.height
    y = bottom - h
    # Stepped outline, paper fore-edge, spine and cover. All edges land on
    # integer logical pixels; no external raster or character art is needed.
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(EDGE))
    painter.drawPolygon(pixel_outline(QRect(x, y, w, h), step=2))
    painter.fillRect(x + 3, y + 3, w - 7, h - 6, QColor(style.cover))
    painter.fillRect(x + w - 8, y + 4, 5, h - 8, QColor("#f9e8bc"))
    for offset in range(9, h - 7, 8):
        painter.fillRect(x + w - 7, y + offset, 4, 1, QColor("#bfa77e"))
    painter.fillRect(x + 3, y + 3, 5, h - 6, QColor(style.dark))
    painter.fillRect(x + 9, y + 3, w - 18, 2, QColor(style.light))
    painter.fillRect(x + 9, bottom - 5, w - 18, 2, QColor(style.dark))
    # Gold bands, a spine medallion, or a small cover label.
    ink = QColor("#ffe5a0")
    if style.motif == 0:
        painter.fillRect(x + 11, y + 11, w - 22, 3, ink)
        painter.fillRect(x + 11, bottom - 15, w - 22, 3, ink)
        painter.fillRect(x + w // 2 - 2, y + h // 2 - 5, 4, 10, ink)
        painter.fillRect(x + w // 2 - 5, y + h // 2 - 2, 10, 4, ink)
    elif style.motif == 1:
        painter.fillRect(x + 12, y + 12, w - 25, 19, ink)
        painter.fillRect(x + 15, y + 16, w - 31, 2, QColor(style.dark))
        painter.fillRect(x + 15, y + 22, w - 35, 2, QColor(style.dark))
    else:
        painter.fillRect(x + 11, y + 11, w - 22, 2, ink)
        painter.fillRect(x + 11, bottom - 13, w - 22, 2, ink)
        cx, cy = x + w // 2, y + h // 2
        for dx, dy in ((0, -6), (-4, -2), (4, -2), (-4, 2), (4, 2), (0, 6)):
            painter.fillRect(cx + dx - 1, cy + dy - 1, 3, 3, ink)


class _BookDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return self.parent().gridSize()

    def helpEvent(self, event, view, option, index):
        if event.type() == QEvent.Type.ToolTip and index.isValid():
            # A title is local plain text, never interpreted as supplied HTML.
            title = index.data(Qt.ItemDataRole.ToolTipRole)
            QToolTip.showText(
                event.globalPos(), f"<qt>{escape(title)}</qt>", view.viewport(), option.rect
            )
            return True
        return super().helpEvent(event, view, option, index)

    def paint(self, painter, option, index):
        shelf = self.parent()
        note = index.data(Qt.ItemDataRole.UserRole)
        if note is None:
            return
        rect = option.rect
        style = book_style(note.id)
        hovered = note.id == shelf.hovered_id
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        fresh = note.id in shelf.new_ids
        rise = 5 if hovered or selected else 0
        if fresh:
            rise += round(5 * sin(pi * min(1.0, shelf.progress * 4)))
        base = rect.top() + PLANK_TOP - 1
        x = rect.center().x() - style.width // 2
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        if hovered or selected or fresh:
            painter.fillRect(rect.adjusted(4, 3, -4, -ROW_HEIGHT + PLANK_TOP), QColor("#f9eac7"))
        painter.fillRect(x - 3, base - 3, style.width + 6, 3, QColor("#c6a477"))
        _paint_book(painter, x, base - rise, style)
        if fresh:
            painter.fillRect(rect.right() - 17, rect.top() + 10, 3, 11, QColor(GOLD))
            painter.fillRect(rect.right() - 21, rect.top() + 14, 11, 3, QColor(GOLD))
        if selected:
            painter.setPen(QPen(QColor(EDGE), 1, Qt.PenStyle.DotLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rect.adjusted(4, 3, -5, -ROW_HEIGHT + PLANK_TOP - 1))
        font = option.font
        font.setPixelSize(12)
        font.setBold(hovered or selected)
        painter.setFont(font)
        painter.setPen(QColor(INK))
        label = rect.adjusted(5, PLANK_TOP + 12, -5, -1)
        title = painter.fontMetrics().elidedText(
            note.title, Qt.TextElideMode.ElideRight, label.width()
        )
        painter.drawText(label, Qt.AlignmentFlag.AlignCenter, title)
        painter.restore()


class KnowledgeBookshelf(QListView):
    """One model row per note, painting only the viewport's visible books."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("knowledgeBookshelf")
        self.setAccessibleName("知识书架，选择一本书阅读")
        self.setStyleSheet(
            f"QListView#knowledgeBookshelf {{ background: #f0dcb9; border: 2px solid {EDGE}; }}"
            "QScrollBar:vertical {background: #e5cba4; width: 12px; margin: 0;}"
            "QScrollBar::handle:vertical {background: #9d7650; min-height: 24px; margin: 2px;}"
            "QScrollBar::handle:vertical:disabled {background: #e5cba4;}"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height: 0;}"
        )
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setDragEnabled(False)
        self.setGridSize(QSize(CELL_WIDTH, ROW_HEIGHT))
        self.setMinimumSize(110, 120)
        self.setModel(BookshelfModel(self))
        self.setItemDelegate(_BookDelegate(self))
        self.hovered_id = None
        self.new_ids: set[str] = set()
        self.progress = 0.0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(1800)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.valueChanged.connect(self._animate)
        self._animation.finished.connect(self._finish_highlight)

    @property
    def animation_running(self):
        return self._animation.state() == QVariantAnimation.State.Running

    def set_notes(self, notes):
        scroll = self.verticalScrollBar().value()
        if self.model().set_notes(notes):
            self.hovered_id = None
            self.new_ids.intersection_update(note.id for note in notes)
            if not self.new_ids:
                self._animation.stop()
            self.doItemsLayout()
            self.verticalScrollBar().setValue(scroll)
            self.viewport().update()

    def highlight(self, ids):
        if not ids:
            return
        self.new_ids.update(ids)
        if self.isVisible():
            self._animation.stop()
            self._animation.start()

    def _animate(self, value):
        self.progress = value
        self.viewport().update()

    def _finish_highlight(self):
        self.new_ids.clear()
        self.viewport().update()

    def showEvent(self, event):
        super().showEvent(event)
        self._reflow()
        if self.new_ids:
            self._animation.start()

    def hideEvent(self, event):
        self._animation.stop()
        self.hovered_id = None
        super().hideEvent(event)

    def viewportEvent(self, event):
        if event.type() in (QEvent.Type.MouseMove, QEvent.Type.Leave):
            index = (
                self.indexAt(event.position().toPoint())
                if event.type() == QEvent.Type.MouseMove
                else QModelIndex()
            )
            note = index.data(Qt.ItemDataRole.UserRole)
            hovered = note.id if note is not None else None
            if hovered != self.hovered_id:
                self.hovered_id = hovered
                self.viewport().update()
        return super().viewportEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow()

    def _reflow(self):
        width = max(1, self.viewport().width())
        cols = max(1, width // CELL_WIDTH)
        size = QSize(max(1, width // cols), ROW_HEIGHT)
        if size != self.gridSize():
            self.setGridSize(size)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self.viewport())
        width = self.viewport().width()
        first = self.model().index(0, 0)
        top = self.visualRect(first).top() if first.isValid() else 0
        # Repeat the shared wooden plank across the full row, including empty
        # space at the end. Empty slots are decoration, not model rows.
        for y in range(top % ROW_HEIGHT - ROW_HEIGHT, self.viewport().height(), ROW_HEIGHT):
            plank = y + PLANK_TOP
            painter.fillRect(0, plank, width, 3, QColor("#bd905b"))
            painter.fillRect(0, plank + 3, width, 6, QColor("#946239"))
            painter.fillRect(0, plank + 9, width, 2, QColor(EDGE))
            for grain in range(18, width, 74):
                painter.fillRect(grain, plank + 5, 21, 1, QColor("#b4814c"))
        painter.fillRect(0, 0, 2, self.viewport().height(), QColor("#946239"))
        painter.fillRect(width - 2, 0, 2, self.viewport().height(), QColor("#946239"))
        painter.end()
