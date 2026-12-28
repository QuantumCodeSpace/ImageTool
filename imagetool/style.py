import re
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

ASSETS = Path(__file__).resolve().parent.parent / "assets"
PATHS = {
    "open": "M4 19h15l3-11H7L4 19 2 5h7l2 3",
    "folder": "M2 6q0-2 2-2h6l2 3h8q2 0 2 2v9q0 2-2 2H4q-2 0-2-2zM3 11h18",
    "shot": "M3 9V4h5m8 0h5v5m0 6v5h-5m-8 0H3v-5M8 9h8v6H8z",
    "batch": "M12 3 2 8l10 5 10-5zM2 12l10 5 10-5M2 16l10 5 10-5",
    "settings": "M3 6h5m4 0h9M8 4h4v4H8zM3 12h11m4 0h3m-7-2h4v4h-4zM3 18h3m4 0h11M6 16h4v4H6z",
    "copy": "M8 8h12v13H8zM4 16V3h12v2",
    "save": "M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5",
    "prev": "M15 5l-7 7 7 7",
    "next": "M9 5l7 7-7 7",
    "undo": "M9 5 3 11l6 6M3 11h12q6 0 6 8",
    "redo": "M15 5l6 6-6 6m6-6H9q-6 0-6 8",
    "info": "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v6m0-10v.5",
    "fit": "M4 9V5h4m8 0h4v4m0 6v4h-4m-8 0H4v-4M8 9h8v6H8z",
    "full": "M4 10V4h6m4 0h6v6m0 4v6h-6m-4 0H4v-6",
    "plus": "M4 12h16M12 4v16",
    "minus": "M4 12h16",
    "move": "M12 2v20m-4-16 4-4 4 4M8 18l4 4 4-4M2 12h20M6 8l-4 4 4 4m12-8 4 4-4 4",
    "crop": "M6 2v16h16M2 6h16v16M10 14 22 2",
    "rotate": "M19 9V3m0 6h-6m6 0a8 8 0 1 0 1 6",
    "flipH": "M12 2v20M8 5 2 19h6zM16 5l6 14h-6z",
    "flipV": "M2 12h20M5 8l14-6v6zM5 16l14 6v-6z",
    "resize": "M14 3H3v18h18V10M12 12 21 3m-5 0h5v5",
    "tone": "M12 2a10 10 0 1 1 0 20 10 10 0 1 1 0-20v20m3-18v16m3-13v10",
    "text": "M4 8V4h16v4M12 4v16M8 20h8",
    "arrow": "M4 20 20 4m-9 0h9v9",
    "rect": "M3 5h18v14H3z",
    "mosaic": "M3 3h18v18H3zM3 9h18M3 15h18M9 3v18m6-18v18M5 5l2 2m4 4 2 2m4 4 2 2M5 17l2 2M17 5l2 2",
    "pick": "m14 6 4-4 4 4-4 4M12 5l7 7M4 17 14 7l3 3L7 20l-5 2z",
    "pin": "M7 3h10m-9 0v7l-4 5h16l-4-5V3M12 15v7",
    "ocr": "M3 9V3h5m8 0h5v6m0 6v6h-5m-8 0H3v-6M7 8h10m-5 0v9M9 17h6",
    "play": "M7 4 20 12 7 20z",
    "pause": "M8 5v14M16 5v14",
}


def icon(name, color=None):
    if color is None:
        color = "#2760bb" if QApplication.instance().property("light") else "#acccff"
    pix = QPixmap(80, 80)
    pix.fill(Qt.transparent)
    with QPainter(pix) as p:
        QSvgRenderer(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="none" stroke="{color}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" d="{PATHS[name]}"/></svg>'.encode()
        ).render(p)
    return QIcon(pix)


def button(name, caption, fn=None, tip="", kind="flat"):
    b = QPushButton(caption)
    b.setObjectName(kind)
    if name:
        b.setProperty("iconName", name)
        b.setIcon(icon(name, "white" if kind == "primary" else None))
        b.setIconSize(QSize(18, 18))
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(tip)
    b.setCursor(Qt.PointingHandCursor)
    if fn:
        b.clicked.connect(lambda checked=False: fn())
    return b


def label(text, kind="muted"):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(kind)
    return w


def box(horizontal=True, kind="", margin=0, spacing=6):
    w = QWidget()
    w.setObjectName(kind)
    l = (QHBoxLayout if horizontal else QVBoxLayout)(w)
    l.setContentsMargins(margin, margin, margin, margin)
    l.setSpacing(spacing)
    return w, l


LIGHT = {
    "#17191f": "#f5f7fb",
    "#1b1f27": "#fdfefe",
    "#222630": "#ffffff",
    "#262c37": "#f8faff",
    "#f1f4ff": "#19263d",
    "#acb7cb": "#56647c",
    "#91bdff": "#1757b6",
    "#343a46": "#d9e0ed",
    "#383e4b": "#dfe5ee",
    "#414959": "#cbd5e1",
    "#303a49": "#eaf2ff",
    "#465469": "#a9bad3",
    "#223b64": "#dceaff",
    "#a5caff": "#1556b4",
    "#788498": "#8590a2",
    "#303743": "#dbe3ef",
    "#98a4b8": "#667588",
    "#40495a": "#d3dcea",
    "#414b5c": "#b7c4d8",
    "#a6caff": "#2865c9",
}


def theme(app, light=False):
    if app.style().objectName().lower() != "fusion":
        app.setStyle("Fusion")
    app.setProperty("light", light)
    pal = app.palette()
    for role, hexcolor in [
        (QPalette.Window, "#17191f"),
        (QPalette.Base, "#222630"),
        (QPalette.Button, "#222630"),
        (QPalette.WindowText, "#f1f4ff"),
        (QPalette.ButtonText, "#f1f4ff"),
        (QPalette.Text, "#f1f4ff"),
        (QPalette.Highlight, "#2365dc"),
        (QPalette.HighlightedText, "#ffffff"),
        (QPalette.ToolTipBase, "#222630"),
        (QPalette.ToolTipText, "#f1f4ff"),
    ]:
        pal.setColor(role, QColor(LIGHT.get(hexcolor, hexcolor) if light else hexcolor))
    app.setPalette(pal)
    css = """
    QTabWidget::pane {background:#1b1f27;border:1px solid #383e4b;border-radius:8px;}
    QTabBar::tab {padding:10px 18px;color:#acb7cb;background:#17191f;border-bottom:2px solid transparent;}
    QTabBar::tab:selected {color:#91bdff;border-bottom:2px solid #508bf3;font-weight:600;}
    QTabBar::tab:hover {background:#303a49;}
    QCheckBox {spacing:8px;padding:4px 0;}
    QCheckBox::indicator {width:16px;height:16px;}
    QLineEdit:focus,QComboBox:focus,QKeySequenceEdit:focus,QSpinBox:focus {border:1px solid #508bf3;}
    QWidget {font-family:'Microsoft YaHei UI';font-size:13px;color:#f1f4ff;}
    QMainWindow,QDialog,QMessageBox,QScrollArea {background:#17191f;border:0;}
    QWidget#header {background:#1b1f27;border-bottom:1px solid #343a46;}
    QWidget#side {background:#1b1f27;border-left:1px solid #343a46;}
    QWidget#group {background:#222630;border:1px solid #383e4b;border-radius:12px;}
    QLabel#brand {font:700 19px 'Segoe UI';padding-right:12px;}
    QLabel#section {font-size:14px;font-weight:600;padding:3px;}
    QLabel#title {font-size:21px;font-weight:600;}
    QLabel#muted {color:#acb7cb;}
    QLabel#accent {color:#91bdff;font-weight:600;}
    QLabel#line {background:#383e4b;}
    QPushButton,QComboBox,QSpinBox,QLineEdit,QKeySequenceEdit {padding:5px 9px;border:1px solid #414959;
       border-radius:6px;background:#262c37;min-height:21px;}
    QKeySequenceEdit QLineEdit {border:0;padding:0;}
    QPushButton#flat {background:transparent;border-color:transparent;}
    QPushButton#tool {text-align:left;padding:6px 9px;}
    QPushButton#flat:hover,QPushButton:hover,QComboBox:hover {background:#303a49;border-color:#465469;}
    QPushButton#primary {background:#2365dc;border-color:#2365dc;padding:6px 16px;font-weight:600;}
    QPushButton#primary:hover {background:#397bef;}
    QPushButton#tool:checked,QPushButton#flat:checked {background:#223b64;color:#a5caff;border-color:#508bf3;}
    QPushButton:disabled,QPushButton#flat:disabled,QPushButton#tool:disabled {color:#788498;}
    QPushButton#primary:disabled {background:#303743;border-color:#383e4b;color:#98a4b8;}
    QPushButton::menu-indicator {width:0px;}
    QMenu,QComboBox QAbstractItemView,QPlainTextEdit,QListWidget {background:#222630;border:1px solid #383e4b;
       padding:4px;selection-background-color:#223b64;selection-color:#f1f4ff;}
    QMenu::item {padding:8px 22px;}
    QMenu::item:selected {background:#223b64;}
    QToolTip {padding:5px;background:#222630;border:1px solid #465469;}
    QSlider::groove:horizontal {background:#40495a;height:4px;border-radius:2px;}
    QSlider::sub-page:horizontal {background:#659dff;border-radius:2px;}
    QSlider::handle:horizontal {width:14px;margin:-5px 0;border-radius:7px;background:#a6caff;}
    QProgressBar {border:0;background:#303743;max-height:6px;}
    QProgressBar::chunk {background:#659dff;}
    QScrollBar:vertical {width:9px;background:#1b1f27;}
    QScrollBar::handle:vertical {background:#414b5c;min-height:30px;border-radius:4px;}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
    """
    if light:
        css = re.sub(r"#[a-f0-9]{6}", lambda m: LIGHT.get(m[0], m[0]), css)
    app.setStyleSheet(css)
    for b in app.allWidgets():
        if (
            isinstance(b, QPushButton)
            and b.property("iconName")
            and b.objectName() != "primary"
        ):
            b.setIcon(icon(b.property("iconName")))
