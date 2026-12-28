"""Use real desktop geometry. No screenshot is written, logged or copied."""

import ctypes
from pathlib import Path

from conftest import wait_for
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from imagetool import capture
from imagetool.style import theme
from imagetool.window import Window

app = QApplication([])
app.setQuitOnLastWindowClosed(False)
theme(app)
w = Window(Path(".tmp/native"), False)
w.show()
QTest.qWait(160)
w.set_key("Ctrl+Shift+F21")
assert w.hotkey.key
fired = []
w.hotkey.callback = lambda: fired.append(True)
assert ctypes.windll.user32.PostThreadMessageW(
    ctypes.windll.kernel32.GetCurrentThreadId(), capture.WM_HOTKEY, w.hotkey.ident, 0
)
wait_for(lambda: fired, 3)
print("Hotkey registration and message dispatch OK")
assert capture.windows()
target = QWidget(None, Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
target.setFixedSize(520, 335)
target.setStyleSheet("background:#1260b3")
target.move(140, 150)
target.show()
target.raise_()
QTest.qWait(120)
point = target.frameGeometry().center()
screen = target.screen()
target_center = screen.geometry().topLeft() + (
    (point - screen.geometry().topLeft()) * screen.devicePixelRatio()
)
for mode in ("full", "window", "region"):
    w.dirty = False
    w.shoot(mode)
    if mode != "full":
        wait_for(lambda: isinstance(w.capture, capture.Selection))
        sel = w.capture
        QTest.qWait(150)
        for layer in sel.layers:
            assert layer.geometry().topLeft() == layer.origin, (
                layer.geometry(),
                layer.origin,
            )
            assert (
                abs(layer.width() * layer.devicePixelRatioF() - layer.photo.width()) < 2
            )
        if mode == "window":
            assert sel.windows
            sel.track(target_center)
            expected = sel.rect.size()
        else:
            sel.origin = sel.bounds.topLeft() + QPoint(12, 12)
            sel.track(sel.origin + QPoint(255, 143))
            expected = sel.rect.size()
        sel.finish(True)
    wait_for(lambda: not w.capture)
    assert w.canvas.mode == "arrow" and w.dirty and not w.q.isNull()
    if mode != "full":
        assert w.q.size() == expected
    if mode == "window":
        assert w.q.width() > 500 and w.q.height() > 300
        print(
            "target point",
            target_center,
            "selected",
            expected,
            "matches synthetic blue",
            w.q.pixelColor(w.q.rect().center()).name() == "#1260b3",
        )
        assert w.q.pixelColor(w.q.rect().center()).name() == "#1260b3"
    print(mode, w.q.width(), w.q.height(), "OK")
w.dirty = False
w.close()
target.close()
print("Native smoke passed")
