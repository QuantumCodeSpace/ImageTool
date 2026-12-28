from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .images import shape
from .style import button, label

MODES = {
    "pick": "单击复制 HEX · 侧栏可复制 RGB",
    "move": "拖动平移 · 滚轮缩放",
    "crop": "框选裁剪区域，松开应用",
    "arrow": "拖动绘制箭头",
    "rect": "拖动绘制矩形",
    "text": "点击文字起点",
    "mosaic": "框选要打码的区域",
}


class Canvas(QWidget):
    opened = Signal()
    acted = Signal(str, QPoint, QPoint)
    zoomed = Signal(float)
    full = Signal()
    touched = Signal()
    sampled = Signal(QColor)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(260, 210)
        self.setMouseTracking(True)
        self.q = QImage()
        self.small = None
        self.offset = QPointF()
        self.factor = 1.0
        self.auto = True
        self.color = "#ff635e"
        self.stroke = 4
        self.mode = "move"
        self.start = None
        self.set_light(False)
        self.welcome = QWidget(self)
        layout = QVBoxLayout(self.welcome)
        layout.setSpacing(12)
        art = label("")
        pix = QPixmap(132, 104)
        pix.fill(Qt.transparent)
        with QPainter(pix) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.translate(66, 52)
            p.rotate(-12)
            p.setBrush(QColor("#1c3152"))
            p.setPen(QPen(QColor("#4b78bd"), 2))
            p.drawRoundedRect(QRectF(-49, -37, 91, 70), 10, 10)
            p.rotate(16)
            p.setPen(QPen(QColor("#94bfff"), 2.5))
            p.setBrush(QColor("#243857"))
            p.drawRoundedRect(QRectF(-39, -30, 90, 68), 9, 9)
            p.setBrush(QColor("#ffce68"))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(24, -10), 7, 7)
            p.setPen(
                QPen(QColor("#94bfff"), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            )
            p.drawPolyline(
                [
                    QPointF(-29, 21),
                    QPointF(-8, -2),
                    QPointF(10, 17),
                    QPointF(24, 6),
                    QPointF(40, 23),
                ]
            )
        art.setPixmap(pix)
        for w in [
            art,
            label("拖放图片或文件夹到这里", "title"),
            label("也可以打开本地图片，或截取屏幕进行标注"),
        ]:
            layout.addWidget(w, alignment=Qt.AlignCenter)
        layout.addSpacing(6)
        layout.addWidget(
            button("open", " 打开图片", self.opened.emit, kind="primary"),
            alignment=Qt.AlignCenter,
        )
        self.welcome.adjustSize()

    def set_image(self, q, small=None, reset=False):
        self.q = q
        self.small = small
        self.welcome.hide()
        if reset or self.auto:
            self.fit()
        self.update()

    def set_mode(self, mode):
        self.start = None
        self.mode = mode
        self.setCursor(Qt.OpenHandCursor if mode == "move" else Qt.CrossCursor)
        self.update()

    def fit(self):
        if self.q.isNull():
            return
        self.auto = True
        self.factor = min(
            (self.width() - 24) / self.q.width(),
            (self.height() - 24) / self.q.height(),
            1 / self.devicePixelRatioF(),
        )
        self.offset = QPointF()
        self.changed()

    def changed(self):
        self.zoomed.emit(self.factor * self.devicePixelRatioF())
        self.update()

    def zoom(self, ratio, point=None):
        if self.q.isNull():
            return
        self.auto = False
        center = QPointF(self.width() / 2, self.height() / 2)
        point = point or center
        old = self.factor
        self.factor = max(
            min(0.002, 50 / max(self.q.width(), self.q.height())),
            min(64.0, old * ratio),
        )
        self.offset = (point - center) - (point - center - self.offset) * (
            self.factor / old
        )
        self.changed()

    def actual(self):
        self.offset = QPointF()
        self.zoom(1 / self.devicePixelRatioF() / self.factor)

    def resizeEvent(self, event):
        self.welcome.move(self.rect().center() - self.welcome.rect().center())
        if self.auto:
            self.fit()

    def target(self):
        w = self.q.width() * self.factor
        h = self.q.height() * self.factor
        return QRectF(
            (self.width() - w) / 2 + self.offset.x(),
            (self.height() - h) / 2 + self.offset.y(),
            w,
            h,
        )

    def pixel(self, pos):
        pt = (QPointF(pos) - self.target().topLeft()) / self.factor
        return QPoint(
            max(0, min(int(pt.x()), self.q.width() - 1)),
            max(0, min(int(pt.y()), self.q.height() - 1)),
        )

    def set_light(self, light):
        self.light = light
        self.checker = QPixmap(22, 22)
        self.checker.fill(QColor("#e3e8f0" if light else "#29303b"))
        with QPainter(self.checker) as p:
            for i in [0, 11]:
                p.fillRect(i, i, 11, 11, QColor("#ffffff" if light else "#303946"))
        self.update()

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.fillRect(self.rect(), QColor("#e9eef6" if self.light else "#101218"))
            if self.q.isNull():
                r = self.rect().adjusted(26, 26, -26, -26)
                p.setRenderHint(QPainter.Antialiasing)
                p.setPen(
                    QPen(QColor("#a6b7cf" if self.light else "#384355"), 1, Qt.DashLine)
                )
                p.drawRoundedRect(r, 15, 15)
                return
            dest = self.target()
            if self.q.hasAlphaChannel():
                p.fillRect(dest.intersected(QRectF(self.rect())), QBrush(self.checker))
            scale = self.factor * self.devicePixelRatioF()
            im = (
                self.small
                if self.small
                and dest.width() * self.devicePixelRatioF() <= self.small.width()
                else self.q
            )
            p.setRenderHint(QPainter.SmoothPixmapTransform, scale < 2)
            p.drawImage(dest, im)
            if self.start is not None and self.mode not in ("move", "pick"):
                p.translate(dest.topLeft())
                p.scale(self.factor, self.factor)
                if self.mode in ("rect", "arrow"):
                    shape(
                        p,
                        self.mode,
                        self.start,
                        self.end,
                        QColor(self.color),
                        self.stroke,
                    )
                else:
                    r = QRect(self.start, self.end).normalized()
                    p.setPen(QPen(QColor("#93caff"), 1.5 / self.factor, Qt.DashLine))
                    p.fillRect(r, QColor(68, 146, 255, 65))
                    p.drawRect(r)
                    p.resetTransform()
                    xy = dest.topLeft() + QPointF(r.topLeft()) * self.factor
                    badge = QRectF(max(1, xy.x()), max(1, xy.y() - 28), 142, 26)
                    p.fillRect(badge, QColor("#2365dc"))
                    p.setPen(Qt.white)
                    p.drawText(badge, Qt.AlignCenter, f"{r.width()} × {r.height()} px")

    def wheelEvent(self, e):
        self.zoom(1.2 ** (e.angleDelta().y() / 120), e.position())
        e.accept()

    def mouseDoubleClickEvent(self, e):
        if self.mode == "move":
            if self.q.isNull():
                self.opened.emit()
            else:
                self.full.emit()

    def mousePressEvent(self, e):
        if self.q.isNull() or e.button() != Qt.LeftButton:
            return
        if self.mode == "move":
            self.start = e.position()
            self.old = self.offset
            self.setCursor(Qt.ClosedHandCursor)
        elif self.target().contains(e.position()):
            self.touched.emit()
            self.start = self.end = self.pixel(e.position())

    def mouseMoveEvent(self, e):
        if self.mode == "pick" and self.target().contains(e.position()):
            self.sampled.emit(self.q.pixelColor(self.pixel(e.position())))
            return
        if self.start is None:
            return
        if self.mode == "move":
            self.offset = self.old + e.position() - self.start
            self.auto = False
        else:
            self.end = self.pixel(e.position())
        self.update()

    def mouseReleaseEvent(self, e):
        if self.start is None:
            return
        start = self.start
        self.start = None
        if self.mode == "move":
            self.setCursor(Qt.OpenHandCursor)
        elif self.mode in ("text", "pick") or self.pixel(e.position()) != start:
            self.acted.emit(self.mode, start, self.pixel(e.position()))
        self.update()
