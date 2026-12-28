import io

import pytest
from conftest import wait_for
from PIL import Image
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QMovie
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

from imagetool import capture
from imagetool import images as op
from imagetool.dialogs import ResizeDialog, ToneDialog


def sample():
    im = Image.new("RGBA", (80, 50), (61, 125, 187, 255))
    im.putpixel((0, 0), (255, 255, 255, 0))
    im.putpixel((2, 2), (255, 0, 0, 255))
    return op.to_qimage(im)


@pytest.mark.parametrize("fmt", op.FORMATS)
def test_roundtrip(fmt, tmp_path):
    path = tmp_path / ("出图." + op.FORMATS[fmt])
    op.write_image(sample(), path, fmt, 85)
    q = op.load_image(path, True).image
    assert q.width() == 80
    assert q.height() == (80 if fmt == "ICO" else 50)
    if fmt in ("PNG", "TIFF"):
        assert q.pixelColor(0, 0).alpha() == 0
        assert q.pixelColor(2, 2).name() == "#ff0000"
    if fmt == "BMP":
        assert q.pixelColor(0, 0).name() == "#ffffff"


def test_svg(tmp_path):
    p = tmp_path / "test.svg"
    p.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="37" height="40"><rect width="37" height="40" fill="red"/></svg>'
    )
    assert op.load_image(p).image.pixelColor(10, 11).red() == 255
    p.write_text('<svg><image href="external"/></svg>')
    with pytest.raises(ValueError):
        op.load_image(p)


def test_wic_pipe():
    from imagetool.system import heic_png

    buf = io.BytesIO()
    Image.new("RGB", (31, 32), "blue").save(buf, "PNG")
    assert Image.open(io.BytesIO(heic_png(buf.getvalue()))).size == (31, 32)


def test_exif(tmp_path):
    p = tmp_path / "1.jpg"
    meta = Image.Exif()
    meta[274] = 6
    meta[271] = "UnitTest"
    Image.new("RGB", (60, 32)).save(p, exif=meta)
    picture = op.load_image(p, True)
    assert picture.image.width() == 32
    assert "UnitTest" in picture.info


def test_protect(tmp_path, monkeypatch):
    path = tmp_path / "source.png"
    path.write_bytes(b"original")
    with pytest.raises(FileExistsError):
        op.write_image(sample(), path, "PNG")
    assert path.read_bytes() == b"original"
    with pytest.raises(KeyError):
        op.write_image(sample(), path, "invalid", overwrite=True)
    assert path.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [path]
    op.write_image(sample(), path, "PNG", overwrite=True)
    assert Image.open(path).size == (80, 50)


def test_annotations():
    q = sample()
    for mode in ["text", "rect", "arrow", "mosaic", "crop"]:
        out = op.annotate(q, mode, QPoint(0, 0), QPoint(61, 35), "#ff0000", 3, "测试")
        assert out != q, mode
    assert out.width() == 62 and out.height() == 36
    assert q.pixelColor(0, 0).alpha() == 0


def test_adjust_size(win):
    q = sample()
    assert op.rotate(q, 90).width() == 50
    assert op.resize(q, 42, 52).width() == 42
    with pytest.raises(ValueError):
        op.resize(q, 40000, 40000)
    for adjust in ([0, 100, 100], [100, 0, 100], [100, 100, 0]):
        out = op.tone(q, adjust)
        assert q != out and out.pixelColor(0, 0).alpha() == 0
    d = ToneDialog(win, q)
    d.sliders[1].setValue(66)
    assert d.values() == [100, 66, 100]
    r = ResizeDialog(win, q)
    r.w.setValue(160)
    assert r.h.value() == 100


def test_canvas(win, app, monkeypatch):
    win.install(op.Picture(sample()))
    c = win.canvas
    c.zoom(3)
    old = c.factor
    c.actual()
    assert c.factor < old
    c.zoom(4)
    start = c.target().topLeft().toPoint() + QPoint(5, 5)
    win.choose("crop")
    QTest.mousePress(c, Qt.LeftButton, pos=start)
    QTest.mouseMove(c, start + QPoint(110, 69))
    QTest.mouseRelease(c, Qt.LeftButton, pos=start + QPoint(110, 69))
    assert win.q.width() < 80 and win.canvas.mode == "move"
    win.history(False)
    assert win.q == sample()
    win.history(True)
    assert win.q.width() < 80
    win.flip(Qt.Horizontal)
    win.flip(Qt.Vertical)
    win.full_screen()
    assert win.isFullScreen()
    win.escape()
    assert not win.isFullScreen()
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.No)
    assert not win.safe()


def test_folder(win, tmp_path):
    for name in ["10.png", "2.png", "1.png"]:
        op.write_image(sample(), tmp_path / name, "PNG")
    win.open_path(tmp_path)
    wait_for(lambda: not win.job)
    assert win.path.name == "1.png"
    win.step(1)
    wait_for(lambda: not win.job)
    assert win.path.name == "2.png"
    win.step(-1)
    wait_for(lambda: not win.job)
    assert win.path.name == "1.png"


def test_gif(win, tmp_path):
    path = tmp_path / "动.gif"
    Image.new("RGB", (64, 32), "red").save(
        path,
        save_all=True,
        append_images=[Image.new("RGB", (64, 32), "blue")],
        loop=0,
        duration=100,
    )
    win.open_path(path)
    wait_for(lambda: not win.job)
    wait_for(lambda: win.movie.currentFrameNumber() == 1)
    win.pause()
    assert win.movie.state() == QMovie.Paused
    win.toggle_movie()
    assert win.movie.state() == QMovie.Running
    win.rotate()
    assert not win.movie and win.q.width() == 32


def test_screens(app, monkeypatch):
    left = sample()
    right = sample()
    right.fill(QColor("green"))
    tiles = [
        (app.primaryScreen(), QPoint(-80, 0), left),
        (app.primaryScreen(), QPoint(0, 0), right),
    ]
    monkeypatch.setattr(capture, "grab_tiles", lambda: tiles)
    monkeypatch.setattr(capture, "windows", lambda: [QRect(-10, 10, 20, 18)])
    results = []
    for mode in ["full", "region", "window"]:
        sel = capture.Selection(mode, results.append)
        if mode == "full":
            sel.start()
            assert results[-1].width() == 160
        else:
            sel.origin = QPoint(-10, 10)
            sel.track(QPoint(9, 27))
            sel.finish(True)
            assert results[-1].width() == 20
        assert results[-1].pixelColor(results[-1].width() - 1, 8).name() == "#008000"
    sel = capture.Selection("region", results.append)
    sel.finish(False)
    assert results[-1] is None


def test_hotkey(win):
    assert capture.parse_hotkey("Ctrl+Shift+A") == (0x4006, 65)
    with pytest.raises(ValueError):
        capture.parse_hotkey("A")
    win.set_key("Ctrl+Shift+F19")
    assert win.hotkey.key
    win.set_key("")
    assert win.hotkey.key == ""


def test_large(tmp_path):
    file = tmp_path / "big.jpg"
    Image.new("RGB", (5400, 4000), "red").save(file)
    pic = op.load_image(file, True)
    assert pic.preview.width() == 1920 and pic.image.width() == 5400
