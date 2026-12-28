"""Per-monitor overlays share one physical desktop coordinate space."""

from ctypes import WINFUNCTYPE, byref, c_int, sizeof, windll
from ctypes import wintypes as wt

from PySide6.QtCore import QAbstractNativeEventFilter, QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

user = windll.user32
dwm = windll.dwmapi
WM_HOTKEY = 0x312
ENUM = WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def windows():
    areas = []

    @ENUM
    def visit(hwnd, _):
        handle = wt.HWND(hwnd)
        if user.IsWindowVisible(handle) and not user.IsIconic(handle):
            cloaked = c_int()
            dwm.DwmGetWindowAttribute(handle, 14, byref(cloaked), sizeof(cloaked))
            if not cloaked.value:
                r = wt.RECT()
                if dwm.DwmGetWindowAttribute(handle, 9, byref(r), sizeof(r)) != 0:
                    user.GetWindowRect(handle, byref(r))
                if r.right > r.left and r.bottom > r.top:
                    areas.append(
                        QRect(r.left, r.top, r.right - r.left, r.bottom - r.top)
                    )
        return True

    user.EnumWindows(visit, 0)
    return areas


def cursor_pos():
    pt = wt.POINT()
    user.GetCursorPos(byref(pt))
    return QPoint(pt.x, pt.y)


def desktop_image(tiles, rect):
    result = QImage(rect.size(), QImage.Format_RGB32)
    result.fill(Qt.black)
    with QPainter(result) as painter:
        for position, photo in tiles:
            part = QRect(position, photo.size()).intersected(rect)
            if not part.isEmpty():
                painter.drawImage(
                    part.topLeft() - rect.topLeft(), photo, part.translated(-position)
                )
    return result


def grab_tiles():
    tiles = []
    for screen in QApplication.screens():
        im = screen.grabWindow(0).toImage()
        if im.isNull():
            raise ValueError("屏幕捕获失败")
        im.setDevicePixelRatio(1)
        tiles.append((screen, screen.geometry().topLeft(), im))
    return tiles


class Selection:
    def __init__(self, mode, done):
        self.mode = mode
        self.done = done
        self.windows = windows() if mode == "window" else []
        self.origin = None
        self.rect = QRect()
        self.layers = []
        self.tiles = []
        self.bounds = QRect()
        for screen, position, im in grab_tiles():
            self.bounds = self.bounds.united(QRect(position, im.size()))
            self.tiles.append((position, im))
            if mode != "full":
                self.layers.append(Layer(self, screen, position, im))

    def start(self):
        if self.mode == "full":
            self.rect = self.bounds
            self.finish(True)
            return
        self.track(cursor_pos())
        for layer in self.layers:
            layer.show()
            layer.raise_()
        self.layers[0].activateWindow()

    def track(self, pos):
        if self.mode == "window":
            self.rect = next(
                (rect for rect in self.windows if rect.contains(pos)), QRect()
            ).intersected(self.bounds)
        elif self.origin is not None:
            self.rect = QRect(self.origin, pos).normalized().intersected(self.bounds)
        for layer in self.layers:
            layer.update()

    def finish(self, accept):
        if self.done is None:
            return
        callback, self.done = self.done, None
        for layer in self.layers:
            layer.hide()
            layer.deleteLater()
        self.layers.clear()
        result = (
            desktop_image(self.tiles, self.rect)
            if accept and not self.rect.isEmpty()
            else None
        )
        self.tiles.clear()
        callback(result)


class Layer(QWidget):
    def __init__(self, selection, screen, origin, photo):
        super().__init__(
            None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        )
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        self.selection = selection
        self.origin = origin
        self.photo = photo
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)

    def paintEvent(self, e):
        s = self.selection
        scale = self.devicePixelRatioF()
        rect = s.rect.translated(-self.origin)
        box = QRectF(
            rect.x() / scale,
            rect.y() / scale,
            rect.width() / scale,
            rect.height() / scale,
        )
        with QPainter(self) as p:
            p.drawImage(self.rect(), self.photo)
            p.fillRect(self.rect(), QColor(0, 6, 20, 112))
            if not rect.isEmpty():
                p.save()
                p.setClipRect(box)
                p.drawImage(self.rect(), self.photo)
                p.restore()
                p.setPen(QPen(QColor("#60b2ff"), 2))
                p.drawRect(box)
            msg = "单击选择窗口" if s.mode == "window" else "拖动框选区域"
            hint = QRect(self.width() // 2 - 214, 32, 428, 40)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(20, 27, 41, 235))
            p.drawRoundedRect(hint, 9, 9)
            p.setPen(Qt.white)
            p.drawText(
                hint,
                Qt.AlignCenter,
                f"{msg}     {rect.width()} × {rect.height()} px     右键 / Esc 取消",
            )

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.selection.finish(False)
        elif e.button() == Qt.LeftButton:
            self.selection.origin = cursor_pos()
            self.selection.track(self.selection.origin)

    def mouseMoveEvent(self, e):
        self.selection.track(cursor_pos())

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.selection.origin is not None:
            self.selection.track(cursor_pos())
            self.selection.finish(
                self.selection.rect.width() > 1 and self.selection.rect.height() > 1
            )

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.selection.finish(False)

    def closeEvent(self, e):
        self.selection.finish(False)


def parse_hotkey(text):
    key = QKeySequence(text)
    if key.count() != 1:
        raise ValueError("请设置一组快捷键")
    combo = key[0]
    mod = combo.keyboardModifiers()
    mods = sum(
        n
        for flag, n in [
            (Qt.AltModifier, 1),
            (Qt.ControlModifier, 2),
            (Qt.ShiftModifier, 4),
            (Qt.MetaModifier, 8),
        ]
        if mod & flag
    )
    k = combo.key().value
    if Qt.Key_F1 <= k <= Qt.Key_F24:
        k = k - Qt.Key_F1 + 112
    elif not (65 <= k <= 90 or 48 <= k <= 57) or not (mods & 11):
        raise ValueError("请使用 Ctrl / Alt / Win 加字母或数字，或 F1–F24")
    return mods | 0x4000, k


class Hotkey(QAbstractNativeEventFilter):
    def __init__(self, callback, slot=0):
        super().__init__()
        self.callback = callback
        self.key = ""
        self.ident = 0x4A10 + 2 * slot
        QApplication.instance().installNativeEventFilter(self)

    def change(self, text):
        if text == self.key:
            return
        new_id = self.ident ^ 1
        if text and not user.RegisterHotKey(None, new_id, *parse_hotkey(text)):
            raise ValueError(f"{text} 已被占用或无法注册，请在设置中更换")
        if self.key:
            user.UnregisterHotKey(None, self.ident)
        self.key = text
        self.ident = new_id

    def nativeEventFilter(self, kind, message):
        msg = wt.MSG.from_address(int(message))
        if self.key and msg.message == WM_HOTKEY and msg.wParam == self.ident:
            QTimer.singleShot(0, self.callback)
            return True, 0
        return False, 0
