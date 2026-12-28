from pathlib import Path

import pytest
from conftest import wait_for
from PIL import Image
from PySide6.QtCore import QMimeData, QPointF, QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox

from imagetool import images


def test_drop_edit_save(win, tmp_path, monkeypatch):
    src = tmp_path / "原图.png"
    dst = tmp_path / "导出.png"
    Image.new("RGB", (200, 150), "red").save(src)
    original = src.read_bytes()
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(src))])
    for event, pos in [
        (QDragEnterEvent, QPointF(20, 20)),
        (QDropEvent, QPointF(20, 20)),
    ]:
        e = event(pos, Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(win, e)
        assert e.isAccepted()
    wait_for(lambda: win.job is None)
    assert win.path == src
    win.rotate()
    assert win.dirty

    def choose(path):
        monkeypatch.setattr(
            QFileDialog, "getSaveFileName", lambda *args, **kw: (str(path), "PNG")
        )

        def accept():
            dlg = QApplication.activeModalWidget()
            assert isinstance(dlg, QDialog)
            dlg.accept()

        QTimer.singleShot(5, accept)
        win.save()
        wait_for(lambda: win.job is None)

    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.No)
    choose(src)
    assert src.read_bytes() == original and win.dirty
    choose(dst)
    assert src.read_bytes() == original and not win.dirty
    with Image.open(dst) as out:
        assert out.size == (150, 200)
    win.rotate()
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Yes)
    choose(dst)
    with Image.open(dst) as out:
        assert out.size == (200, 150)


def test_settings(win, tmp_path):
    win.set_key("Ctrl+Shift+F20")
    ini = tmp_path / "settings.ini"
    assert ini.exists()
    assert QSettings(str(ini), QSettings.IniFormat).value("region") == "Ctrl+Shift+F20"
    win.set_key("X")
    assert win.hotkey.key == "Ctrl+Shift+F20"
    win.set_key("")
    assert not win.hotkey.key


def test_unc_is_rejected_before_io():
    with pytest.raises(ValueError):
        images.local(Path(r"\\offline.invalid\share\test.png"))


def test_capture_cancellation(win):
    from PySide6.QtTest import QTest

    from imagetool.capture import Selection

    win.install(images.load_image(Path("assets/mark.png")), Path("assets/mark.png"))
    before = win.q
    win.shoot("region")
    wait_for(lambda: isinstance(win.capture, Selection))
    QTest.keyClick(win.capture.layers[0], Qt.Key_Escape)
    wait_for(lambda: win.capture is None)
    assert win.isVisible() and win.q == before


def test_batch_size_guard(tmp_path):
    from imagetool.batch import Plan, convert

    plan = Plan((), tmp_path, "JPEG", 90, 2, 50000, 50000)
    with pytest.raises(ValueError):
        convert(plan, None)
