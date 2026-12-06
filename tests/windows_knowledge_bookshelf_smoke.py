"""Inspect real Windows Qt bookshelf windows with isolated synthetic SQLite notes."""

import argparse
import tempfile
from pathlib import Path

from kanshan_pet.application.app_controller import AppController
from kanshan_pet.infrastructure.preferences import PreferenceStore
from kanshan_pet.ui.pet_window import PetWindow
from PySide6.QtCore import QEvent, QEventLoop, QPointF, Qt, QTimer
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication
from tests.test_app_controller_lifecycle import FakeKnowledgeClient


def until(predicate):
    if predicate():
        return
    loop = QEventLoop()
    poll = QTimer()
    poll.setInterval(10)
    poll.timeout.connect(lambda: loop.quit() if predicate() else None)
    timeout = QTimer()
    timeout.setSingleShot(True)
    timeout.timeout.connect(loop.quit)
    poll.start()
    timeout.start(7000)
    loop.exec()
    poll.stop()
    timeout.stop()
    assert predicate(), "bookshelf smoke timed out"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    scratch = Path(__file__).resolve().parents[1] / ".scratch"
    scratch.mkdir(exist_ok=True)
    data = Path(tempfile.mkdtemp(prefix="shelf-db-", dir=scratch))
    qt = QApplication([])
    qt.setQuitOnLastWindowClosed(False)
    app = AppController(history_data_dir=data / "db", knowledge_client=FakeKnowledgeClient())
    stopped = QSignalSpy(app.shutdown_complete)
    pet = PetWindow(app, preference_store=PreferenceStore(data / "preferences.ini"))
    saved = set()
    app.history_controller.completed.connect(
        lambda op, rid, _result: saved.add(rid) if op == "save_note" else None
    )
    try:
        app.start()
        pet.show()
        pet.open_main_window()
        window = pet._main_window
        window.show_page(4)
        page = window.notes

        def shot(name):
            qt.processEvents()
            assert window.isVisible() and window.grab().save(str(output / f"{name}.png"))

        def add_notes(start, count):
            topics = (
                "条件概率",
                "贝叶斯公式",
                "二叉树遍历",
                "梯度与方向导数",
                "概率密度函数",
                "大语言模型与上下文",
                "矩阵的特征值",
                "一致收敛与连续性",
                "动态规划",
                "格林公式",
                "线性代数",
                "数学建模",
                "非常长的标题用于检查提示和省略显示" * 4,
            )
            for i in range(start, start + count):
                topic = topics[i % len(topics)]
                app.history_controller.save_note(
                    f"synthetic-{i}",
                    f"# {topic}\n\n这是合成演示笔记，不包含真实用户数据。\n\n"
                    "## 核心概念\n已知条件时，先明确事件与适用范围。\n\n"
                    "## 学习提示\n尝试用一个独立的例子检验自己的理解。\n\n"
                    "P(A|B) = P(A∩B) / P(B)\n",
                    f"synthetic-digest-{i}",
                )
            until(lambda: all(f"synthetic-{i}" in saved for i in range(start, start + count)))
            # Exercise only the real persistence-triggered display update here;
            # end-to-end feeding with a service substitute has separate tests.
            app.feeding_controller.note_saved.emit()
            until(lambda: page.shelf.model().rowCount() == start + count)

        until(lambda: page.growth.total.text() == "0")
        shot("01-empty")
        add_notes(0, 1)
        shot("02-new-book")
        until(lambda: not page.shelf.animation_running)
        add_notes(1, 14)
        until(lambda: not page.shelf.animation_running)
        shot("03-collection")
        idx = page.shelf.model().index(0, 0)
        pos = page.shelf.visualRect(idx).center()
        qt.sendEvent(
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
        assert page.shelf.hovered_id == idx.data(Qt.ItemDataRole.UserRole).id
        shot("04-hover")
        QTest.mouseClick(
            page.shelf.viewport(),
            Qt.MouseButton.LeftButton,
            pos=page.shelf.visualRect(idx).center(),
        )
        assert page.reader.isVisible()
        shot("05-reading")
        page.back_button.click()
        window.resize(590, 430)
        shot("06-compact")
        window.resize(1030, 640)
        shot("07-wide")
        add_notes(15, 65)
        last = page.shelf.model().index(79, 0)
        page.shelf.scrollTo(last)
        qt.processEvents()
        assert page.shelf.viewport().rect().intersects(page.shelf.visualRect(last))
        shot("08-many-books")
        print(f"platform={qt.platformName()} dpr={window.devicePixelRatioF()} books=80")
        print(f"screenshots={output}")
    finally:
        pet.close()
        until(lambda: stopped.count() == 1)


if __name__ == "__main__":
    main()
