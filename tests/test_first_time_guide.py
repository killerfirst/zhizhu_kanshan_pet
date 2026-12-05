from kanshan_pet.ui.first_time_guide import FirstTimeGuide
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget


def make_guide(qt_app):
    host = QWidget()
    host.resize(780, 457)
    root = QHBoxLayout(host)
    sidebar = QWidget(host)
    sidebar.setFixedWidth(160)
    nav = QVBoxLayout(sidebar)
    history = QPushButton("截图历史", sidebar)
    outfit = QPushButton("桌宠装扮", sidebar)
    idle = QPushButton("待机设置", sidebar)
    notes = QPushButton("知识笔记", sidebar)
    for button in (history, outfit, idle, notes):
        nav.addWidget(button)
    nav.addStretch()
    root.addWidget(sidebar)
    right = QVBoxLayout()
    content = QWidget(host)
    content_layout = QVBoxLayout(content)
    capture = QPushButton("开始截图", content)
    action = QPushButton("实际页面操作", content)
    content_layout.addWidget(capture)
    content_layout.addWidget(action)
    content_layout.addStretch()
    right.addWidget(content, 1)
    guide = FirstTimeGuide(host, ((capture,), (history, notes), (outfit, idle)), sidebar=sidebar)
    right.addWidget(guide)
    root.addLayout(right, 1)
    host.show()
    guide.start()
    qt_app.processEvents()
    return host, guide, (capture, history, outfit, idle, notes, action)


def rect_in(host, widget):
    return QRect(widget.mapTo(host, QPoint()), widget.size())


def click_real_control(host, widget):
    point = rect_in(host, widget).center()
    # Test the actual Qt hit target, not a direct call that bypasses the overlay.
    assert host.childAt(point) is widget
    QTest.mouseClick(host.windowHandle(), Qt.MouseButton.LeftButton, pos=point)


def test_three_steps_highlight_real_controls_and_finish(qt_app):
    host, guide, (capture, history, outfit, idle, notes, action) = make_guide(qt_app)
    dismissals, actions = [], []
    guide.dismiss_requested.connect(lambda: dismissals.append(True))
    for button in (capture, history, outfit, idle, notes, action):
        button.clicked.connect(lambda checked=False, source=button: actions.append(source))
    try:
        assert guide.isVisible()
        assert guide.highlight_rects[0].contains(rect_in(host, capture))
        assert "确认" in guide.message.text()
        assert not guide.previous_button.isVisible()
        click_real_control(host, capture)
        assert actions == [capture]
        assert guide.step == 0 and not dismissals
        guide.next_button.click()
        assert "投喂" in guide.title.text()
        assert any(box.contains(rect_in(host, history)) for box in guide.highlight_rects)
        assert any(box.contains(rect_in(host, notes)) for box in guide.highlight_rects)
        click_real_control(host, history)
        click_real_control(host, action)
        click_real_control(host, notes)
        assert guide.step == 1
        guide.previous_button.click()
        assert guide.step == 0
        guide.next_button.click()
        guide.next_button.click()
        assert any(box.contains(rect_in(host, outfit)) for box in guide.highlight_rects)
        assert any(box.contains(rect_in(host, idle)) for box in guide.highlight_rects)
        click_real_control(host, outfit)
        click_real_control(host, idle)
        click_real_control(host, action)
        assert actions == [capture, history, action, notes, outfit, idle, action]
        assert guide.step == 2 and not dismissals
        assert guide.next_button.text() == "完成教程"
        guide.next_button.click()
        assert dismissals == [True]
    finally:
        host.close()


def test_capture_and_skip_explicit_and_focus_can_access_real_widgets(qt_app):
    host, guide, (capture, *_others) = make_guide(qt_app)
    captures, dismissals = [], []
    guide.capture_requested.connect(lambda: captures.append(True))
    guide.dismiss_requested.connect(lambda: dismissals.append(True))
    try:
        guide.capture_button.click()
        assert captures == [True] and not dismissals
        host.activateWindow()
        qt_app.processEvents()
        capture.setFocus()
        assert capture.hasFocus()
        QTest.keyClick(capture, Qt.Key.Key_Escape)
        assert not dismissals
        guide.next_button.setFocus()
        QTest.keyClick(guide.next_button, Qt.Key.Key_Escape)
        assert dismissals == [True]
    finally:
        host.close()


def test_guide_uses_reserved_space_and_survives_parent_hide(qt_app):
    host, guide, (capture, *_others) = make_guide(qt_app)
    try:
        for width, height in ((780, 457), (480, 360)):
            host.resize(width, height)
            qt_app.processEvents()
            assert host.rect().contains(guide.geometry())
            assert guide.highlight_rects[0].contains(rect_in(host, capture))
            assert not guide.geometry().intersects(rect_in(host, capture))
            assert guide.next_button.isVisible()
            assert guide.dismiss_button.isVisible()
        guide.next_button.click()
        host.hide()
        assert guide.active and not guide.isVisible()
        host.show()
        qt_app.processEvents()
        assert guide.isVisible() and guide.step == 1
        guide.finish()
        assert not guide.isVisible() and not guide.active
    finally:
        host.close()
