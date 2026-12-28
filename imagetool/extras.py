from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QCursor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QMenu, QWidget


class Pin(QWidget):
    """Independent view of an immutable frame. Coordinates here are logical pixels."""

    def __init__(self, q):
        super().__init__(
            None, Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.q = q
        self.drag = None
        self.setMouseTracking(True)
        self.setCursor(Qt.OpenHandCursor)
        area = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        self.setScreen(area)
        rect = area.availableGeometry()
        self.scale = min(
            1 / area.devicePixelRatio(),
            rect.width() * 0.55 / q.width(),
            rect.height() * 0.55 / q.height(),
        )
        self.zoom(1)
        self.move(rect.center() - self.rect().center())
        self.setToolTip(
            "拖动移动 · 滚轮缩放 · Ctrl + 滚轮调透明度 · 右键菜单 · 双击关闭"
        )

    def zoom(self, factor):
        self.scale = max(
            72 / max(self.q.width(), self.q.height()),
            min(8192 / max(self.q.width(), self.q.height()), self.scale * factor),
        )
        self.resize(
            max(36, round(self.q.width() * self.scale)),
            max(36, round(self.q.height() * self.scale)),
        )

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.fillRect(self.rect(), QColor("#17191f"))
            size = self.q.size().scaled(self.size(), Qt.KeepAspectRatio)
            target = QRectF(0, 0, size.width(), size.height())
            target.moveCenter(QRectF(self.rect()).center())
            p.setRenderHint(QPainter.SmoothPixmapTransform, True)
            p.drawImage(target, self.q)
            p.setPen(QPen(QColor("#82b4ff"), 1))
            p.drawRect(self.rect().adjusted(0, 0, -1, -1))
            if self.underMouse():
                p.fillRect(self.width() - 28, 0, 28, 28, QColor(16, 22, 32, 205))
                p.setPen(QPen(Qt.white, 2))
                p.drawLine(self.width() - 19, 9, self.width() - 9, 19)
                p.drawLine(self.width() - 19, 19, self.width() - 9, 9)

    def enterEvent(self, e):
        self.update()

    def leaveEvent(self, e):
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            if e.position().x() >= self.width() - 28 and e.position().y() < 28:
                self.close()
                return
            self.drag = e.globalPosition().toPoint() - self.pos()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self.drag is not None:
            self.move(e.globalPosition().toPoint() - self.drag)

    def mouseReleaseEvent(self, e):
        self.drag = None
        self.setCursor(Qt.OpenHandCursor)

    def mouseDoubleClickEvent(self, e):
        self.close()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()

    def wheelEvent(self, e):
        steps = e.angleDelta().y() / 120
        if e.modifiers() & Qt.ControlModifier:
            self.setWindowOpacity(
                max(0.15, min(1.0, self.windowOpacity() + 0.08 * steps))
            )
        else:
            old = self.scale
            self.zoom(1.15**steps)
            self.move(
                (e.globalPosition() - e.position() * (self.scale / old)).toPoint()
            )

    def contextMenuEvent(self, e):
        menu = QMenu(self)
        menu.addAction("复制图片", lambda: QApplication.clipboard().setImage(self.q))
        sub = menu.addMenu("透明度")
        for n in [100, 85, 70, 50, 30]:
            sub.addAction(
                f"不透明度 {n}%",
                lambda checked=False, k=n: self.setWindowOpacity(k / 100),
            )
        menu.addAction("放大", lambda: self.zoom(1.25))
        menu.addAction("缩小", lambda: self.zoom(0.8))
        menu.addAction("关闭贴图", self.close)
        menu.exec(e.globalPos())


def pixel_text(color):
    return color.name().upper(), f"RGB({color.red()}, {color.green()}, {color.blue()})"
