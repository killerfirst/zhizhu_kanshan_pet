"""Read and delete independent local notes in the main window."""

from uuid import uuid4

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .knowledge_growth import KnowledgeGrowth


class KnowledgeNotesPage(QWidget):
    notes_loaded = Signal(object)
    notes_failed = Signal()

    def __init__(self, history, feeding, parent=None) -> None:
        super().__init__(parent)
        self._history = history
        self._request_id = ""
        self._deleting = ""
        self.growth = KnowledgeGrowth(self)
        self.growth.recall_requested.connect(self.recall_note)
        self.notes = QListWidget(self)
        self.notes.setAccessibleName("知识笔记列表")
        self.notes.currentItemChanged.connect(self._show_note)
        self.reader = QPlainTextEdit(self)
        self.reader.setReadOnly(True)
        self.reader.setAccessibleName("知识笔记正文")
        self.status = QLabel(self)
        self.status.setProperty("role", "muted")
        self.delete_button = QPushButton("删除笔记", self)
        self.delete_button.setEnabled(False)
        self.delete_button.clicked.connect(self._delete)
        pane = QHBoxLayout()
        pane.addWidget(self.notes, 2)
        pane.addWidget(self.reader, 3)
        actions = QHBoxLayout()
        actions.addWidget(self.status, 1)
        actions.addWidget(self.delete_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.growth)
        layout.addLayout(pane, 1)
        layout.addLayout(actions)
        history.completed.connect(self._loaded)
        history.operation_failed.connect(self._failed)
        feeding.note_saved.connect(self._reload)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._reload()

    def recall_note(self) -> None:
        if self.notes.count():
            self.notes.setCurrentRow((self.notes.currentRow() + 1) % self.notes.count())
            self.reader.setFocus()

    def _reload(self) -> None:
        self._request_id = uuid4().hex
        self.status.setText("正在读取笔记…")
        self._history.list_notes(self._request_id)

    def _loaded(self, operation: str, request_id: str, result: object) -> None:
        if operation == "list_notes" and request_id == self._request_id:
            self.growth.set_notes(result)
            self.notes_loaded.emit(result)
            current = self.notes.currentItem()
            selected = current.data(Qt.ItemDataRole.UserRole).id if current is not None else ""
            self.notes.clear()
            self._show_note(None)
            selected_row = 0
            for row, note in enumerate(result):
                title = note.title
                item = QListWidgetItem(
                    f"{title[:32]}\n{note.created_at.astimezone():%Y-%m-%d %H:%M}"
                )
                item.setData(Qt.ItemDataRole.UserRole, note)
                self.notes.addItem(item)
                if note.id == selected:
                    selected_row = row
            if result:
                self.notes.setCurrentRow(selected_row)
            self.status.setText(f"共 {len(result)} 条笔记" if result else "暂无知识笔记")
        elif operation == "delete_note" and request_id == self._deleting:
            self._deleting = ""
            self._reload()

    def _failed(self, operation: str, request_id: str) -> None:
        if operation == "list_notes" and request_id == self._request_id:
            self.status.setText("笔记读取失败，重新打开此页可重试。")
            self.growth.show_error()
            self.notes_failed.emit()
        elif operation == "delete_note" and request_id == self._deleting:
            self._deleting = ""
            self.delete_button.setEnabled(self.notes.currentItem() is not None)
            self.status.setText("笔记删除失败，可以重试。")

    def _show_note(self, item) -> None:
        self.delete_button.setEnabled(item is not None and not self._deleting)
        self.reader.setPlainText(item.data(Qt.ItemDataRole.UserRole).text if item else "")

    def _delete(self) -> None:
        item = self.notes.currentItem()
        if item is None or self._deleting:
            return
        note = item.data(Qt.ItemDataRole.UserRole)
        if (
            QMessageBox.question(
                self,
                "删除笔记",
                "确定删除这条知识笔记？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        ):
            self._deleting = note.id
            self.delete_button.setEnabled(False)
            self._history.delete_note(note.id)
