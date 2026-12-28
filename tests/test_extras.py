from pathlib import Path

import pytest
from conftest import wait_for
from PIL import Image
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from imagetool import images as ops
from imagetool.batch import Batch, Plan, convert
from imagetool.extras import pixel_text
from imagetool.jobs import Job
from imagetool.ocr import recognize


def test_heic():
    q = ops.load_image(Path("tests/fixture.heic")).image
    assert q.size().toTuple() == (512, 384)
    r, g, b, _ = q.pixelColor(20, 20).getRgb()
    assert r > 85 and g < 30 and b > 85


def test_pin(win, app):
    win.install(ops.load_image(Path("assets/mark.png")))
    win.pin()
    pin = next(iter(win.pins))
    app.processEvents()
    assert pin.windowFlags() & Qt.WindowStaysOnTopHint
    old = pin.size()
    pos = pin.pos()
    p = QPoint(20, 35)
    QTest.mousePress(pin, Qt.LeftButton, pos=p)
    QTest.mouseMove(pin, p + QPoint(20, 22))
    QTest.mouseRelease(pin, Qt.LeftButton, pos=p)
    assert pin.pos() != pos
    for dy, mod in [(120, Qt.NoModifier), (-120, Qt.ControlModifier)]:
        event = QWheelEvent(
            QPointF(p),
            QPointF(pin.mapToGlobal(p)),
            QPoint(),
            QPoint(0, dy),
            Qt.NoButton,
            mod,
            Qt.ScrollUpdate,
            False,
        )
        QApplication.sendEvent(pin, event)
    assert pin.width() > old.width() and pin.windowOpacity() < 1
    QTest.keyClick(pin, Qt.Key_Escape)
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not win.pins


def test_color(win, app):
    if app.platformName() != "offscreen":
        pytest.skip("Use offscreen clipboard for tests")
    q = QImage(62, 51, QImage.Format_RGB32)
    q.fill(QColor("#9DCD81"))
    win.install(ops.Picture(q))
    win.choose("pick")
    app.processEvents()
    QTest.mouseClick(win.canvas, Qt.LeftButton, pos=win.canvas.rect().center())
    assert app.clipboard().text() == "#9DCD81"
    assert pixel_text(q.pixelColor(0, 0)) == ("#9DCD81", "RGB(157, 205, 129)")
    win.rgb_btn.click()
    assert app.clipboard().text() == "RGB(157, 205, 129)"
    win.copy()
    assert app.clipboard().image() == q


@pytest.mark.parametrize(
    "sizing,expected", [(0, (100, 60)), (1, (50, 30)), (2, (50, 45))]
)
def test_batch(tmp_path, sizing, expected):
    file = tmp_path / "Photo.png"
    Image.new("RGB", (100, 60), "orange").save(file)
    orig = file.read_bytes()
    other = tmp_path / "photo.bmp"
    Image.new("RGB", (100, 60), "red").save(other)
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"bad")
    task = Plan((file, other, broken), tmp_path, "PNG", 80, sizing, 50, 45)
    job = Job(lambda _: None, None)
    out, errors, left = convert(task, job)
    assert len(out) == 2 and len(errors) == 1 and left == 0
    assert file.read_bytes() == orig and len(set(out)) == 2 and file not in out
    for p in out:
        assert Image.open(p).size == expected


def test_cancel(tmp_path):
    paths = [tmp_path / (str(i) + ".png") for i in range(4)]
    for p in paths:
        Image.new("RGB", (10, 10), "blue").save(p)

    class Stop:
        n = 0
        progress = Job(lambda _: None, None)

        def isInterruptionRequested(self):
            self.n += 1
            return self.n > 1

    job = Stop()
    worker = job.progress
    job.progress = worker.progress
    saved, errors, left = convert(
        Plan(tuple(paths), tmp_path, "WebP", 75, 0, 20, 20), job
    )
    assert len(saved) == 1 and not errors and left == 3


def test_batch_dialog(win, tmp_path):
    d = Batch(win)
    p = tmp_path / "a.png"
    Image.new("RGB", (100, 60), "red").save(p)
    d.add([p, tmp_path])
    assert len(d.paths) == 1
    d.sizing.setCurrentIndex(1)
    d.w.setValue(50)
    d.run()
    wait_for(lambda: not d.job)
    assert Image.open(tmp_path / "ImageTool-输出/a.jpg").size == (50, 30)


@pytest.mark.parametrize(
    "english,text", [(True, "OFFLINE TEST 2026"), (False, "中文图片工具 2026")]
)
def test_ocr(english, text):
    import os

    from PIL import ImageDraw, ImageFont

    im = Image.new("RGB", (980, 200), "white")
    font = ImageFont.truetype(
        str(Path(os.environ["SystemRoot"]) / "Fonts/msyh.ttc"), 58
    )
    ImageDraw.Draw(im).text((40, 44), text, font=font, fill="black")
    q = ops.to_qimage(im)
    result = recognize(q, english)
    assert "2026" in result and ("OFFLINE" if english else "中文") in result, result


def test_export_quality(tmp_path):
    q = ops.to_qimage(Image.effect_noise((256, 256), 80))
    low, high = [
        ops.write_image(q, tmp_path / f"{i}.jpg", "JPEG", i).stat().st_size
        for i in (20, 95)
    ]
    assert high > low


def test_shortcut_guard(win):
    win.install(ops.load_image(Path("assets/mark.png")))
    QTest.keyClick(win, Qt.Key_R)
    assert win.undo
    QTest.keyClick(win, Qt.Key_Z, Qt.ControlModifier)
    assert not win.undo
