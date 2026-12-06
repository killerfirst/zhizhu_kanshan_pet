from datetime import UTC, datetime, timedelta

from kanshan_pet.domain.history import KnowledgeNote
from kanshan_pet.ui.knowledge_notes_page import KnowledgeNotesPage
from PySide6.QtCore import QEvent, QObject, QPointF, Qt, Signal
from PySide6.QtGui import QHelpEvent, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox, QToolTip


class NotesHistory(QObject):
    completed = Signal(str, str, object)
    operation_failed = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.requests = []
        self.deleted = []

    def list_notes(self, request_id):
        self.requests.append(request_id)

    def delete_note(self, note_id):
        self.deleted.append(note_id)

    def deliver(self, notes):
        self.completed.emit("list_notes", self.requests[-1], tuple(notes))


class Feeding(QObject):
    note_saved = Signal()
    note_reused = Signal()


def note(index, title=None):
    return KnowledgeNote(
        f"note-{index}",
        datetime.now(UTC) - timedelta(minutes=index),
        f"# {title or f'合成知识 {index}'}\n完整正文，第 {index} 条。",
    )


def test_shelf_empty_select_read_return_and_recall(qt_app):
    history, feeding = NotesHistory(), Feeding()
    page = KnowledgeNotesPage(history, feeding)
    page.resize(530, 420)
    page.show()
    try:
        history.deliver(())
        assert page.shelf.model().rowCount() == 0
        assert "空" in page.empty_message.text()
        assert page.growth.total.text() == "0"
        assert not page.growth.recall_button.isEnabled()
        notes = (note(0, "条件概率"), note(1, "超长标题" * 20))
        feeding.note_saved.emit()
        history.deliver(notes)
        qt_app.processEvents()
        model = page.shelf.model()
        assert model.rowCount() == 2
        assert model.index(1, 0).data(Qt.ItemDataRole.ToolTipRole) == notes[1].title
        pos = page.shelf.visualRect(model.index(1, 0)).center()
        qt_app.sendEvent(
            page.shelf.viewport(),
            QMouseEvent(
                QEvent.Type.MouseMove,
                QPointF(pos),
                QPointF(page.shelf.viewport().mapToGlobal(pos)),
                Qt.MouseButton.NoButton,
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
            ),
        )
        assert page.shelf.hovered_id == notes[1].id
        qt_app.sendEvent(
            page.shelf.viewport(),
            QHelpEvent(QEvent.Type.ToolTip, pos, page.shelf.viewport().mapToGlobal(pos)),
        )
        assert notes[1].title in QToolTip.text()
        QToolTip.hideText()
        QTest.mouseClick(
            page.shelf.viewport(),
            Qt.MouseButton.LeftButton,
            pos=page.shelf.visualRect(model.index(1, 0)).center(),
        )
        assert page.reader.isVisible()
        assert page.reader.toPlainText() == notes[1].text
        assert page.reader_title.text() == notes[1].title
        assert page.reader_time.text()
        page.back_button.click()
        assert page.shelf.isVisible() and not page.reader.isVisible()
        page.shelf.setCurrentIndex(model.index(0, 0))
        QTest.keyClick(page.shelf, Qt.Key.Key_Return)
        assert page.reader.isVisible() and page.reader.toPlainText() == notes[0].text
        page.back_button.click()
        page.growth.recall_button.click()
        assert page.reader.isVisible() and page.reader.toPlainText() in [n.text for n in notes]
    finally:
        page.close()


def test_refresh_deletion_and_highlight_use_saved_ids_only(qt_app, monkeypatch):
    history, feeding = NotesHistory(), Feeding()
    page = KnowledgeNotesPage(history, feeding)
    page.resize(530, 420)
    page.show()
    try:
        first, second = note(1), note(0)
        history.deliver((first,))
        page.growth.recall_button.click()
        assert page.reader.toPlainText() == first.text
        feeding.note_saved.emit()
        stale_request = history.requests[-1]
        feeding.note_saved.emit()
        history.completed.emit("list_notes", stale_request, ())
        assert page.growth.total.text() == "1"
        history.deliver((second, first))
        assert page.growth.total.text() == "2"
        assert page.reader.toPlainText() == first.text and page.reader.isVisible()
        assert page.shelf.new_ids == {second.id}
        assert not page.shelf.animation_running
        page.back_button.click()
        assert page.shelf.animation_running
        before = len(history.requests)
        feeding.note_reused.emit()
        assert len(history.requests) == before and page.shelf.model().rowCount() == 2
        page.growth.recall_button.click()
        chosen = page.current_note
        monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.No)
        page.delete_button.click()
        assert not history.deleted
        monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
        page.delete_button.click()
        assert history.deleted == [chosen.id]
        history.operation_failed.emit("delete_note", chosen.id)
        assert page.delete_button.isEnabled() and page.reader.isVisible()
        assert "失败" in page.status.text() and page.growth.total.text() == "2"
        page.delete_button.click()
        history.completed.emit("delete_note", chosen.id, True)
        history.deliver(tuple(n for n in (second, first) if n.id != chosen.id))
        assert page.shelf.isVisible() and page.shelf.model().rowCount() == 1
        assert page.growth.total.text() == "1"
        page._reload()
        history.operation_failed.emit("list_notes", history.requests[-1])
        assert page.retry_button.isVisible() and "失败" in page.status.text()
        assert page.shelf.model().rowCount() == 1  # last successfully loaded data
        page.retry_button.click()
        history.deliver(())
        assert not page.retry_button.isVisible() and page.growth.total.text() == "0"
    finally:
        page.close()


def test_large_shelf_scrolls_reflows_and_uses_stable_book_styles(qt_app):
    from kanshan_pet.ui.knowledge_bookshelf import book_style

    history, feeding = NotesHistory(), Feeding()
    page = KnowledgeNotesPage(history, feeding)
    page.resize(660, 480)
    page.show()
    try:
        notes = tuple(note(i) for i in range(1200))
        history.deliver(notes)
        qt_app.processEvents()
        shelf = page.shelf
        model = shelf.model()
        assert model.rowCount() == len(notes)
        assert len({book_style(n.id) for n in notes[:20]}) > 4
        assert book_style(notes[0].id) == book_style(notes[0].id)
        wide = shelf.gridSize().width()
        page.resize(330, 420)
        qt_app.processEvents()
        assert shelf.gridSize().width() <= shelf.viewport().width()
        assert shelf.verticalScrollBar().maximum() > 0
        assert shelf.horizontalScrollBar().maximum() == 0
        last = model.index(len(notes) - 1, 0)
        shelf.scrollTo(last)
        qt_app.processEvents()
        assert shelf.viewport().rect().intersects(shelf.visualRect(last))
        QTest.mouseClick(
            shelf.viewport(), Qt.MouseButton.LeftButton, pos=shelf.visualRect(last).center()
        )
        assert page.reader.toPlainText() == notes[-1].text
        page.back_button.click()
        page.resize(660, 480)
        qt_app.processEvents()
        assert shelf.gridSize().width() == wide
    finally:
        page.close()
