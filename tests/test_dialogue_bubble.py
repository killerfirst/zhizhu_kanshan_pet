from kanshan_pet.ui.dialogue_bubble import DialogueBubble
from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QLabel, QPushButton


def make_bubble(qt_app):
    bubble = DialogueBubble()
    bubble.reposition(QRect(400, 400, 128, 128), QRect(0, 0, 1000, 800))
    return bubble


def test_answer_fit_uses_the_same_single_page_boundary_without_changing_window(qt_app):
    bubble = make_bubble(qt_app)
    area = QRect(0, 0, 1000, 800)
    try:
        text = "简短回答。"
        assert bubble.fits_answer_on_one_page(text, area)
        assert not bubble.isVisible()
        assert not any(timer.isActive() for timer in bubble.findChildren(QTimer))
        bubble.show_message(text, kind="answer")
        assert bubble._pages == (text,)
        before = (bubble.isVisible(), bubble._pages, bubble._typing_timer.isActive())
        assert not bubble.fits_answer_on_one_page("", area)
        assert not bubble.fits_answer_on_one_page("短答", QRect(0, 0, 300, 72))
        assert not bubble.fits_answer_on_one_page("很长的连续说明。" * 50, area)
        assert not bubble.fits_answer_on_one_page("连续说明。" * 20, QRect(0, 0, 260, 150))
        assert (bubble.isVisible(), bubble._pages, bubble._typing_timer.isActive()) == before
    finally:
        bubble.close()


def test_answer_uses_ten_line_page_while_local_dialogue_keeps_four(qt_app):
    bubble = make_bubble(qt_app)
    area = QRect(0, 0, 1000, 800)
    ten_lines = "\n".join(f"第{index}行" for index in range(1, 11))
    eleven_lines = ten_lines + "\n第11行"
    try:
        assert bubble.fits_answer_on_one_page(ten_lines, area)
        assert not bubble.fits_answer_on_one_page(eleven_lines, area)
        bubble.show_message(ten_lines, kind="answer")
        assert bubble._pages == (ten_lines,)
        bubble.dismiss()
        bubble.show_message(ten_lines, kind="interaction")
        assert len(bubble._pages) == 3
    finally:
        bubble.close()


def test_comic_window_sizes_from_full_text_and_stays_stable_while_typing(qt_app):
    bubble = make_bubble(qt_app)
    try:
        assert bubble.windowFlags() & Qt.WindowType.Tool
        assert bubble.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        bubble.show_message("你好呀！")
        short_size = bubble.size()
        assert bubble.isVisible()
        assert bubble.geometry().intersected(QRect(400, 400, 128, 128)).isEmpty()
        bubble.show_message("看山正在逐字展示一段更长的消息。" * 5, kind="answer")
        long_size = bubble.size()
        assert long_size.width() >= short_size.width()
        assert long_size.height() >= short_size.height()
        assert long_size != short_size
        tick = QSignalSpy(bubble._typing_timer.timeout)
        assert tick.wait(1000)
        assert bubble.size() == long_size
    finally:
        bubble.close()


def test_typewriter_pages_and_answer_lifecycle(qt_app):
    bubble = make_bubble(qt_app)
    try:
        bubble.show_message("答" * 500, kind="answer")
        label = bubble.findChild(QLabel)
        buttons = bubble.findChildren(QPushButton)
        next_button = next(button for button in buttons if button.text() == "下一页")
        close_button = next(button for button in buttons if button.text() == "关闭")
        assert next_button.isVisible()
        assert label.text() == ""
        timer = next(timer for timer in bubble.findChildren(QTimer) if timer.isActive())
        tick = QSignalSpy(timer.timeout)
        assert tick.wait(1000)
        assert len(label.text()) == 1
        assert bubble.isVisible()
        QTest.mouseClick(next_button, Qt.MouseButton.LeftButton)
        assert len(label.text()) > 1
        assert bubble._page_index == 0
        while next_button.isVisible():
            QTest.mouseClick(next_button, Qt.MouseButton.LeftButton)
            qt_app.processEvents()
        assert bubble.isVisible()
        QTest.mouseClick(close_button, Qt.MouseButton.LeftButton)
        assert not bubble.isVisible()
        assert not any(timer.isActive() for timer in bubble.findChildren(QTimer))
    finally:
        bubble.close()


def test_replacement_empty_message_and_reposition(qt_app):
    bubble = make_bubble(qt_app)
    try:
        bubble.show_message("旧消息" * 20)
        bubble.show_message("新消息", kind="answer")
        assert bubble.findChild(QLabel).text() == ""
        bubble.reposition(QRect(0, 0, 128, 128), QRect(0, 0, 320, 240))
        assert QRect(0, 0, 320, 240).contains(bubble.geometry())
        bubble.show_message("   ")
        assert bubble.isVisible()
        bubble.dismiss()
        bubble.dismiss()
        assert not bubble.isVisible()
        assert not any(timer.isActive() for timer in bubble.findChildren(QTimer))
    finally:
        bubble.close()


def test_answer_is_plain_text_and_never_auto_hides(qt_app):
    bubble = make_bubble(qt_app)
    try:
        bubble.show_message("<b>原文</b>", kind="answer")
        for _ in bubble._units:
            bubble._type_one()
        assert bubble.findChild(QLabel).text() == "<b>原文</b>"
        assert bubble.isVisible()
        assert not any(timer.isActive() for timer in bubble.findChildren(QTimer))
        bubble.show_message("新答案", kind="answer")
        assert bubble.findChild(QLabel).text() == ""
        assert bubble.isVisible()
    finally:
        bubble.close()


def test_feedback_replaces_old_messages_and_daily_interaction_cannot_cover_it(qt_app):
    bubble = make_bubble(qt_app)
    try:
        bubble.show_message("旧答案", kind="answer")
        bubble.show_message("OCR 固定反馈", kind="feedback")

        assert bubble.message_kind == "feedback"
        assert bubble._pages == ("OCR 固定反馈",)

        bubble.show_message("日常互动", kind="interaction")

        assert bubble.message_kind == "feedback"
        assert bubble._pages == ("OCR 固定反馈",)
    finally:
        bubble.close()


def test_local_single_page_auto_hides_after_typing(qt_app):
    bubble = make_bubble(qt_app)
    try:
        bubble.show_message("你好")
        hide_timer = bubble._hide_timer
        finished = QSignalSpy(hide_timer.timeout)
        assert finished.wait(4000)
        qt_app.processEvents()
        assert not bubble.isVisible()
    finally:
        bubble.close()


def test_status_priority_and_task_owned_cleanup(qt_app):
    bubble = make_bubble(qt_app)
    try:
        bubble.show_message("日常", kind="interaction")
        bubble.show_message("识别中", kind="status", task_id="a")
        assert bubble.message_kind == "status"
        assert bubble.message_task_id == "a"
        bubble.show_message("点我", kind="interaction")
        assert bubble._pages == ("识别中",)
        bubble.show_message("等待选择", kind="feedback", task_id="a")
        bubble.show_message("思考中", kind="status", task_id="a")
        assert bubble._pages == ("等待选择",)
        assert not bubble.dismiss_task("b")
        assert bubble.dismiss_task("a")
        assert not bubble.isVisible()
        assert not any(timer.isActive() for timer in bubble.findChildren(QTimer))
        bubble.show_message("新答案", kind="answer")
        bubble.show_message("旧进度", kind="status", task_id="a")
        assert bubble._pages == ("新答案",)
        assert not bubble.dismiss_task("a")
    finally:
        bubble.close()


def test_full_answer_button_shows_for_preview_and_requests_full_view(qt_app):
    bubble = make_bubble(qt_app)
    spy = QSignalSpy(bubble.full_answer_requested)
    try:
        bubble.show_message("简短预览……", kind="answer", full_answer=True)
        buttons = {button.text(): button for button in bubble.findChildren(QPushButton)}
        assert buttons["查看完整回答"].isVisible()
        assert not buttons["下一页"].isVisible()
        QTest.mouseClick(buttons["查看完整回答"], Qt.MouseButton.LeftButton)
        assert spy.count() == 1

        bubble.show_message("普通完整回答", kind="answer")
        buttons = {button.text(): button for button in bubble.findChildren(QPushButton)}
        assert not buttons["查看完整回答"].isVisible()
    finally:
        bubble.close()
