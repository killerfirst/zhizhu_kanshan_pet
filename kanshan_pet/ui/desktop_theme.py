"""Warm pixel details shared by the desktop widgets."""

import ctypes
import sys
from ctypes import wintypes
from functools import cache
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPen, QPolygon
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

PAPER = "#fbf1df"
WHITE = "#fffbf4"
INK = "#362117"
MUTED = "#674e40"
BORDER = "#b9a58d"
EDGE = "#46281b"
ACCENT = "#b54d2d"
GOLD = "#ffcc43"
HONEY = "#ffe39a"
UI_ASSETS = Path(__file__).parents[1] / "assets" / "ui"
FONT_DIR = Path(__file__).parents[1] / "assets" / "fonts"
FONT_FAMILY = "HarmonyOS Sans SC"


def install_application_font(application: QApplication, *, font_dir=None) -> str | None:
    """Register the bundled HarmonyOS Sans SC font and set it as the default.

    Loads ``*.ttf``/``*.otf`` from ``assets/fonts``, then falls back to a
    system-installed copy, and finally to the platform default when the font is
    absent, so the client keeps working before the font file is added.
    """
    source = FONT_DIR if font_dir is None else font_dir
    registered: list[str] = []
    if source.is_dir():
        for path in sorted((*source.glob("*.ttf"), *source.glob("*.otf"))):
            font_id = QFontDatabase.addApplicationFont(str(path))
            if font_id >= 0:
                registered.extend(QFontDatabase.applicationFontFamilies(font_id))
    if FONT_FAMILY in registered:
        family = FONT_FAMILY
    elif font_dir is None and FONT_FAMILY in set(QFontDatabase.families()):
        family = FONT_FAMILY
    else:
        return None
    application.setFont(QFont(family))
    return family


def desktop_icon() -> QIcon:
    return QIcon(str(UI_ASSETS / "kanshan-camera.png"))


def pixel_outline(rect: QRect, step: int = 3) -> QPolygon:
    x, y, right, bottom = rect.left(), rect.top(), rect.right(), rect.bottom()
    return QPolygon(
        [
            QPoint(x + step, y),
            QPoint(right - step, y),
            QPoint(right - step, y + step),
            QPoint(right, y + step),
            QPoint(right, bottom - step),
            QPoint(right - step, bottom - step),
            QPoint(right - step, bottom),
            QPoint(x + step, bottom),
            QPoint(x + step, bottom - step),
            QPoint(x, bottom - step),
            QPoint(x, y + step),
            QPoint(x + step, y + step),
        ]
    )


@cache
def _dwm_setter():
    try:
        setter = ctypes.WinDLL("dwmapi").DwmSetWindowAttribute
    except (OSError, AttributeError):
        return None
    setter.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
    setter.restype = ctypes.c_long
    return setter


def style_native_caption(window: QWidget) -> None:
    """Apply the palette where DWM supports caption colors."""
    window.setWindowIcon(desktop_icon())
    if sys.platform != "win32" or QApplication.platformName() != "windows":
        return
    setter = _dwm_setter()
    if setter is None:
        return
    hwnd = int(window.winId())
    # An unsupported attribute leaves that part of the native frame unchanged.
    square_corners = ctypes.c_uint32(1)
    setter(hwnd, 33, ctypes.byref(square_corners), ctypes.sizeof(square_corners))
    for attribute, value in ((34, EDGE), (35, ACCENT), (36, "#fff9ed")):
        color = QColor(value)
        colorref = ctypes.c_uint32(color.red() | (color.green() << 8) | (color.blue() << 16))
        setter(hwnd, attribute, ctypes.byref(colorref), ctypes.sizeof(colorref))


class PixelButton(QPushButton):
    """A standard push button with a stepped, high-contrast face."""

    def __init__(self, text: str, parent: QWidget, *, tone: str = "gold") -> None:
        super().__init__(text, parent)
        self._tone = tone

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        rect = self.rect().adjusted(1, 1, -2, -2)
        enabled = self.isEnabled()
        active = self.underMouse() or self.hasFocus()
        if not enabled:
            fill, light, shade, text = "#eee5d4", "#f8efdf", "#c3b5a3", "#716454"
        elif self._tone == "rust":
            fill = "#943a23" if self.isDown() else "#a94326" if active else ACCENT
            light, shade, text = "#df8767", "#81331d", "#fff9ef"
        else:
            fill = "#f2b932" if self.isDown() else "#ffdc68" if active else GOLD
            light, shade, text = "#fff2ac", "#cf861c", INK
        if self.isDown():
            light, shade = shade, light
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(EDGE if enabled else BORDER))
        painter.drawPolygon(pixel_outline(rect, step=5))
        layers = ((light, (2, 2, -2, -2)), (shade, (2, 4, -2, -2)), (fill, (4, 4, -4, -4)))
        for color, insets in layers:
            painter.setBrush(QColor(color))
            painter.drawPolygon(pixel_outline(rect.adjusted(*insets), step=3))
        painter.setFont(self.font())
        painter.setPen(QColor(text))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.text())
        if self.hasFocus():
            painter.setPen(QPen(QColor(text), 1, Qt.PenStyle.DotLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPolygon(pixel_outline(rect.adjusted(6, 6, -6, -6), step=2))


WIDGET_STYLE = f"""
QWidget {{ color: {INK}; font-size: 14px; }}
QDialog, QWidget#mainWindow {{ background: {PAPER}; }}
QLabel[role="title"] {{ font-size: 27px; font-weight: 700; }}
QLabel[role="heading"] {{ font-size: 15px; font-weight: 700; }}
QLabel[role="muted"] {{ color: {MUTED}; }}
QLabel[role="key"] {{
    background: {WHITE}; border: 1px solid {BORDER}; border-bottom: 2px solid {EDGE};
    font-weight: 650; min-width: 20px; padding: 4px 7px; border-radius: 3px;
}}
QPushButton {{
    background: {WHITE}; border: 1px solid {BORDER}; border-radius: 4px;
    padding: 7px 12px;
}}
QPushButton:hover {{ background: #fff0c9; border-color: #96733d; }}
QPushButton:checked {{ background: {HONEY}; border-color: #87602c; }}
QPushButton:pressed {{ background: #ffd67b; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: #716454; background: #f0e7d7; border-color: #cdbfae; }}
QPushButton[role="primary"], QPushButton[role="hero"], QPushButton[role="confirm"] {{
    border: 1px solid {EDGE}; font-weight: 700; padding: 7px 16px;
}}
QPushButton[role="primary"] {{ background: {GOLD}; }}
QPushButton[role="primary"]:hover, QPushButton[role="primary"]:focus {{ background: #ffdc68; }}
QPushButton[role="primary"]:pressed {{ background: #f2b932; }}
QPushButton[role="primary"]:disabled {{ color: #716454; background: #eee5d4; }}
QPushButton[role="hero"] {{ font-size: 27px; min-width: 183px; min-height: 52px; }}
QPushButton[role="nav"] {{
    text-align: left; padding: 10px 12px; font-weight: 650; background: {PAPER};
}}
QPushButton[role="nav"]:hover {{ background: #fff0c9; }}
QPushButton[role="nav"]:checked {{ background: {GOLD}; border-color: {EDGE}; }}
QPushButton[role="option"] {{ text-align: left; padding: 10px 14px; }}
QPushButton[role="link"] {{ background: transparent; border-color: transparent; padding: 7px; }}
QPushButton[role="link"]:hover, QPushButton[role="link"]:focus {{
    color: {ACCENT}; border-color: {BORDER};
}}
QPushButton[role="popupAction"] {{
    text-align: left; font-weight: 650; background: transparent;
    border-color: transparent; padding: 8px 12px;
}}
QPushButton[role="popupAction"]:hover, QPushButton[role="popupAction"]:focus {{
    background: {HONEY}; border-color: #d6a949;
}}
QPushButton[role="popupAction"]:disabled {{ color: #716454; }}
QPlainTextEdit, QTextBrowser, QListWidget, QLineEdit {{
    background: {WHITE}; border: 1px solid {BORDER}; border-radius: 4px; padding: 6px;
    selection-color: {INK}; selection-background-color: {HONEY};
}}
QPlainTextEdit[role="editor"] {{ border-color: #726452; font-size: 15px; padding: 9px; }}
QPlainTextEdit:focus, QPlainTextEdit[role="editor"]:focus, QLineEdit:focus {{
    border-color: {ACCENT};
}}
QFrame#sidebar {{ background: #faf0dd; border-right: 1px solid #e2d3bc; }}
QFrame#navDivider {{ color: #e2d3bc; }}
"""
