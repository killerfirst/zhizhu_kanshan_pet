"""Browse and read real saved notes on the desktop knowledge bookshelf."""

from html import escape
from uuid import uuid4

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .desktop_theme import EDGE, MUTED, WHITE, PixelButton
from .knowledge_bookshelf import KnowledgeBookshelf
from .knowledge_growth import KnowledgeGrowth


class KnowledgeNotesPage(QWidget):
    notes_loaded = Signal(object)
    notes_failed = Signal()

    def __init__(self, history, feeding, parent=None) -> None:
        super().__init__(parent)
        self._history = history
        self._request_id = ""
        self._deleting = ""
        self._notes = None
        self._selected_id = None
        self._last_read_id = None
        self._saved_since_load = False
        self._load_error = False
        self._loading = False

        self.growth = KnowledgeGrowth(self)
        self.growth.recall_requested.connect(self.recall_note)
        self.stack = QStackedWidget(self)
        self.shelf_pane = QWidget(self.stack)
        shelf_layout = QVBoxLayout(self.shelf_pane)
        shelf_layout.setContentsMargins(0, 0, 0, 0)
        shelf_layout.setSpacing(5)
        self.empty_message = QLabel("正在读取我的小书架…", self.shelf_pane)
        self.empty_message.setWordWrap(True)
        self.empty_message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_message.setStyleSheet(
            f"background: #f9e7bd; color: {MUTED}; padding: 9px; border: 1px solid #d4b88b;"
        )
        shelf_layout.addWidget(self.empty_message)
        self.shelf = KnowledgeBookshelf(self.shelf_pane)
        self.shelf.clicked.connect(self.open_book)
        self.shelf.activated.connect(self.open_book)
        shelf_layout.addWidget(self.shelf, 1)
        self.stack.addWidget(self.shelf_pane)

        self.reading_pane = QFrame(self.stack)
        self.reading_pane.setObjectName("readingPage")
        self.reading_pane.setStyleSheet(
            f"QFrame#readingPage {{background: {WHITE}; border: 2px solid {EDGE};}}"
            "QPlainTextEdit {border: 0; border-top: 2px solid #d4b88b;"
            "border-radius: 0; padding: 8px; font-size: 15px;}"
        )
        reading = QVBoxLayout(self.reading_pane)
        reading.setContentsMargins(12, 9, 12, 8)
        reading.setSpacing(6)
        toolbar = QHBoxLayout()
        self.back_button = PixelButton("返回书架", self.reading_pane)
        self.back_button.setMinimumSize(94, 32)
        self.back_button.clicked.connect(self.show_shelf)
        toolbar.addWidget(self.back_button)
        toolbar.addStretch(1)
        self.delete_button = QPushButton("删除笔记", self.reading_pane)
        self.delete_button.setEnabled(False)
        self.delete_button.clicked.connect(self._delete)
        toolbar.addWidget(self.delete_button)
        reading.addLayout(toolbar)
        self.reader_title = QLabel(self.reading_pane)
        self.reader_title.setTextFormat(Qt.TextFormat.PlainText)
        self.reader_title.setWordWrap(True)
        self.reader_title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.reader_title.setMaximumHeight(78)
        self.reader_title.setStyleSheet("font-size: 19px; font-weight: 700;")
        reading.addWidget(self.reader_title)
        self.reader_time = QLabel(self.reading_pane)
        self.reader_time.setProperty("role", "muted")
        reading.addWidget(self.reader_time)
        self.reader = QPlainTextEdit(self.reading_pane)
        self.reader.setReadOnly(True)
        self.reader.setAccessibleName("知识笔记正文")
        self.reader.setMinimumHeight(80)
        reading.addWidget(self.reader, 1)
        self.stack.addWidget(self.reading_pane)

        self.status = QLabel(self)
        self.status.setProperty("role", "muted")
        self.status.setWordWrap(True)
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.retry_button = QPushButton("重试读取", self)
        self.retry_button.clicked.connect(self._reload)
        self.retry_button.hide()
        actions = QHBoxLayout()
        actions.addWidget(self.status, 1)
        actions.addWidget(self.retry_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.growth)
        layout.addWidget(self.stack, 1)
        layout.addLayout(actions)
        history.completed.connect(self._loaded)
        history.operation_failed.connect(self._failed)
        feeding.note_saved.connect(self._note_saved)

    @property
    def current_note(self):
        return next((n for n in self._notes or () if n.id == self._selected_id), None)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._reload()

    def open_book(self, index) -> None:
        note = index.data(Qt.ItemDataRole.UserRole)
        if note is not None:
            self._read_note(note)

    def _read_note(self, note) -> None:
        self._selected_id = self._last_read_id = note.id
        if self.reader.toPlainText() != note.text:
            self.reader.setPlainText(note.text)
        self.reader_title.setText(note.title)
        self.reader_title.setToolTip(f"<qt>{escape(note.title)}</qt>")
        self.reader_time.setText(f"学习于 {note.created_at.astimezone():%Y-%m-%d %H:%M}")
        self.growth.hide()
        self.stack.setCurrentWidget(self.reading_pane)
        self._update_delete_enabled()
        self.reader.setFocus()
        self._set_count_status()

    def show_shelf(self) -> None:
        self._selected_id = None
        self.stack.setCurrentWidget(self.shelf_pane)
        self.growth.show()
        self._update_delete_enabled()
        self.shelf.setFocus()
        self._set_count_status()

    def recall_note(self) -> None:
        if self._notes:
            last = next((i for i, n in enumerate(self._notes) if n.id == self._last_read_id), -1)
            self._read_note(self._notes[(last + 1) % len(self._notes)])

    def _note_saved(self) -> None:
        # Only a successful persistence notification can request an animation.
        self._saved_since_load = True
        self._reload()

    def _reload(self) -> None:
        self._request_id = uuid4().hex
        self._loading = True
        self.status.setText("正在读取书架…")
        self.retry_button.hide()
        self._update_delete_enabled()
        self._history.list_notes(self._request_id)

    def _apply_notes(self, notes) -> None:
        self._notes = tuple(notes)
        self.shelf.set_notes(self._notes)
        self.growth.set_notes(self._notes)
        self.notes_loaded.emit(self._notes)
        self.empty_message.setText("我的书架还是空的，今天一起学点新知识吧！\n拖动饼干投喂看山。")
        self.empty_message.setVisible(not self._notes)
        if self._selected_id is not None:
            selected = self.current_note
            if selected is None:
                self.show_shelf()
            elif self.reader.toPlainText() != selected.text:
                self._read_note(selected)
        self._update_delete_enabled()

    def _set_count_status(self) -> None:
        if self._loading or self._load_error or self._deleting or self._notes is None:
            return
        if not self._notes:
            self.status.setText("暂无已学知识")
        else:
            action = "正在阅读" if self._selected_id is not None else "点击书籍开始阅读"
            self.status.setText(f"共 {len(self._notes)} 本书 · {action}")

    def _loaded(self, operation: str, request_id: str, result: object) -> None:
        if operation == "list_notes" and request_id == self._request_id:
            old_ids = {note.id for note in self._notes or ()}
            notes = tuple(result)
            fresh = (
                {note.id for note in notes} - old_ids
                if self._saved_since_load and self._notes is not None
                else set()
            )
            self._saved_since_load = False
            self._loading = self._load_error = False
            self._request_id = ""
            self._apply_notes(notes)
            self.shelf.highlight(fresh)
            self._set_count_status()
        elif operation == "delete_note" and request_id == self._deleting:
            self._deleting = ""
            # A completed delete is authoritative (False means already absent).
            # Do not keep showing a deleted cached note if the reload fails.
            self._apply_notes(n for n in self._notes or () if n.id != request_id)
            self._reload()

    def _failed(self, operation: str, request_id: str) -> None:
        if operation == "list_notes" and request_id == self._request_id:
            self._request_id = ""
            self._loading = False
            self._load_error = True
            self.status.setText("书架读取失败；保留上次成功读取的内容，请重试。")
            if not self._notes:
                self.empty_message.setText("暂时打不开书架，再试一次吧。")
                self.empty_message.show()
            self.growth.show_error()
            self.notes_failed.emit()
            self.retry_button.show()
            self._update_delete_enabled()
        elif operation == "delete_note" and request_id == self._deleting:
            self._deleting = ""
            self._update_delete_enabled()
            self.status.setText("笔记删除失败，书籍仍在，可以重试。")

    def _update_delete_enabled(self) -> None:
        self.delete_button.setEnabled(
            self.current_note is not None
            and not self._deleting
            and not self._load_error
            and not self._loading
        )

    def _delete(self) -> None:
        note = self.current_note
        if note is None or not self.delete_button.isEnabled():
            return
        if (
            QMessageBox.question(
                self,
                "删除知识笔记",
                "确定将这本书从书架移除？对应的知识笔记也将删除。",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        ):
            self._deleting = note.id
            self.status.setText("正在移除这本书…")
            self._update_delete_enabled()
            self._history.delete_note(note.id)
