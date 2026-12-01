"""Shared colors and widget styles for the desktop surfaces."""

PAPER = "#f8f7f2"
WHITE = "#fffefb"
INK = "#25362f"
MUTED = "#53685e"
BORDER = "#d8e3da"
PINE = "#25654e"
MINT = "#a5dfbd"

WIDGET_STYLE = f"""
QWidget {{ color: {INK}; font-size: 14px; }}
QDialog, QWidget#mainWindow {{ background: {PAPER}; }}
QLabel[role="title"] {{ font-size: 25px; font-weight: 700; }}
QLabel[role="muted"] {{ color: {MUTED}; }}
QPushButton {{
    background: {WHITE}; border: 1px solid {BORDER}; border-radius: 8px;
    padding: 6px 11px;
}}
QPushButton:hover, QPushButton:checked {{ background: #e4f1e8; border-color: #98bca8; }}
QPushButton:pressed {{ background: #cfebd9; }}
QPushButton:focus {{ border-color: {PINE}; }}
QPushButton:disabled {{ color: #62766a; background: #f0f1ed; }}
QPushButton[role="primary"] {{ background: {PINE}; color: white; font-weight: 600; }}
QPushButton[role="primary"]:hover {{ background: #1c513d; }}
QPushButton[role="primary"]:focus {{ border: 2px solid #a5dfbd; padding: 5px 10px; }}
QPushButton[role="primary"]:disabled {{ color: #62766a; background: #e6ebe5; }}
QPushButton[role="nav"] {{ text-align: left; padding: 10px 12px; background: transparent; }}
QPushButton[role="nav"]:hover, QPushButton[role="nav"]:checked {{ background: #d9ebdf; }}
QPushButton[role="option"] {{ text-align: left; padding: 10px 14px; }}
QPlainTextEdit, QTextBrowser, QListWidget {{
    background: {WHITE}; border: 1px solid {BORDER}; border-radius: 9px; padding: 6px;
}}
QPlainTextEdit:focus {{ border-color: {PINE}; }}
QFrame#sidebar {{ background: #edf2ea; border-right: 1px solid {BORDER}; }}
"""
