from dataclasses import replace
from datetime import datetime
from itertools import combinations
from pathlib import Path

import pytest
from conftest import wait_for
from PIL import Image
from PySide6.QtCore import QSettings, QTimer
from PySide6.QtGui import QColor, QImage, QKeySequence
from PySide6.QtWidgets import QApplication, QFileDialog, QSystemTrayIcon

from imagetool import images, preferences
from imagetool.batch import Batch
from imagetool.cache import export_temp
from imagetool.ocr import languages
from imagetool.preferences import ACTIONS, Preferences
from imagetool.settings_ui import SettingsDialog
from imagetool.window import Window


def sample(color="#33aabb"):
    q = QImage(63, 47, QImage.Format_RGB32)
    q.fill(QColor(color))
    return q


def test_legacy(tmp_path):
    ini = QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)
    ini.setValue("region", "Ctrl+Shift+F20")
    ini.sync()
    assert Preferences.read(tmp_path) == Preferences(region="Ctrl+Shift+F20")


def test_naming():
    pref = Preferences(
        pattern="{mode}-{date}_{time}_{ms}-{width}x{height}", format="JPEG"
    )
    stamp = datetime(2026, 1, 2, 3, 4, 5, 6000)
    assert (
        pref.filename("window", (44, 88), stamp)
        == "窗口截图-20260102_030405_006-44x88.jpg"
    )


@pytest.mark.parametrize(
    "pattern",
    [
        "",
        "  ",
        "../shot",
        r"a\b",
        "{bad}",
        "{date",
        "CON",
        "aux.txt",
        "a:b",
        "end.",
        "test?",
        "A" * 181,
    ],
)
def test_illegal_names(pattern):
    with pytest.raises(ValueError):
        Preferences(pattern=pattern).validate()


def test_checks(win, tmp_path):
    for invalid in (
        {"region": "A"},
        {"actions": ()},
        {"format": "BMP"},
        {"folder": "relative"},
        {"full": "Ctrl+Shift+A"},
        {"quality": 0},
        {"batch_folder": r"\\offline.invalid\share"},
    ):
        with pytest.raises(ValueError):
            win.apply_preferences(Preferences(**invalid))
    assert not (tmp_path / "settings.ini").exists()


def test_all_fields_restart_and_reset(win, tmp_path, app, monkeypatch):
    registered = []
    monkeypatch.setattr(
        preferences, "login_value", lambda: registered[-1] if registered else None
    )
    monkeypatch.setattr(preferences, "write_login", registered.append)
    d = SettingsDialog(win)
    d.folder.setText(str(tmp_path / "截图"))
    d.pattern.setText("演示_{date}_{mode}")
    d.fmt.setCurrentIndex(1)
    assert d.quality.isEnabled() and d.example.text().endswith(".jpg")
    d.quality.setValue(62)
    for check in d.actions.values():
        check.setChecked(True)
    for i, edit in enumerate(d.keys.values()):
        edit.setKeySequence(QKeySequence(f"Ctrl+Shift+F{17 + i}"))
    d.batch.setText(str(tmp_path / "批量"))
    d.language.setCurrentIndex(2)
    d.startup.setChecked(True)
    d.theme.setCurrentIndex(1)
    expect = d.values()
    d.accept()
    assert win.pref == expect and win.canvas.light and app.property("light")
    assert registered == [preferences.login_command()]
    assert win.desktop.bindings() == expect.keys()
    win.close()
    w = Window(tmp_path)
    try:
        assert (
            w.pref == expect
            and w.desktop.bindings() == expect.keys()
            and w.canvas.light
        )
        assert Batch(w).out.text() == str(tmp_path / "批量")
        d2 = SettingsDialog(w)
        assert d2.values() == expect
        d2.reset_button.click()
        assert d2.values() == Preferences()
        d2.reject()
        assert Preferences.read(tmp_path) == expect
        d3 = SettingsDialog(w)
        d3.reset()
        d3.accept()
        assert w.pref == Preferences.read(tmp_path) == Preferences()
        assert (
            not w.canvas.light and not app.property("light") and registered[-1] is None
        )
    finally:
        w.close()


def test_failure_rolls_back(win, monkeypatch, tmp_path):
    original = Preferences(region="Ctrl+Shift+F17")
    win.apply_preferences(original)
    events = []
    monkeypatch.setattr(preferences, "login_value", lambda: None)
    monkeypatch.setattr(preferences, "write_login", events.append)

    def denied(*args):
        raise OSError("Read-only")

    monkeypatch.setattr(Preferences, "write", denied)
    with pytest.raises(OSError):
        win.apply_preferences(replace(original, region="Ctrl+Shift+F21", startup=True))
    assert win.desktop.bindings() == original.keys()
    assert Preferences.read(tmp_path) == original
    assert events == [preferences.login_command(), None]


def test_key_conflict(win, monkeypatch):
    p = Preferences(region="Ctrl+Shift+F18", window="Ctrl+Shift+F19")
    win.apply_preferences(p)
    win.apply_preferences(replace(p, region=p.window, window=p.region))
    from imagetool.capture import user

    original = user.RegisterHotKey
    monkeypatch.setattr(
        user,
        "RegisterHotKey",
        lambda handle, ident, mod, k: (
            False if k == 131 else original(handle, ident, mod, k)
        ),
    )
    with pytest.raises(ValueError):
        win.apply_preferences(replace(p, full="Ctrl+Shift+F20"))
    assert win.desktop.bindings() == win.pref.keys()


def test_cancel_settings(win):
    win.apply_preferences(Preferences(region="Ctrl+Shift+F20"))

    def cancel():
        d = QApplication.activeModalWidget()
        assert not any(win.desktop.bindings().values())
        d.reset()
        d.reject()

    QTimer.singleShot(20, cancel)
    win.show_settings()
    assert win.hotkey.key == "Ctrl+Shift+F20"


@pytest.mark.parametrize(
    "actions", [a for n in range(1, 5) for a in combinations(ACTIONS, n)]
)
def test_post_capture_actions(actions, win, tmp_path, app):
    if app.platformName() != "offscreen":
        pytest.skip("Isolated clipboard only")
    app.clipboard().clear()
    before = sample("red")
    win.install(images.Picture(before))
    win.pref = Preferences(
        actions=actions,
        folder=str(tmp_path / "图"),
        pattern="{mode}_{width}_{height}",
        format="JPEG",
        quality=67,
    )
    shot = sample()
    win.after_capture(shot, "full")
    wait_for(lambda: not win.job)
    assert win.q == (shot if "edit" in actions else before)
    assert win.dirty == ("edit" not in actions or "save" not in actions)
    assert bool(win.pins) == ("pin" in actions)
    if win.pins:
        assert next(iter(win.pins)).q == shot
    if "copy" in actions:
        assert app.clipboard().image() == shot
    else:
        assert app.clipboard().image().isNull()
    result = tmp_path / "图/全屏截图_63_47.jpg"
    assert result.exists() == ("save" in actions)
    if result.exists():
        with Image.open(result) as im:
            assert im.format == "JPEG" and im.size == (63, 47)
        assert not list(win.cache.glob("*.tmp"))


def test_collision(win, tmp_path):
    dest = tmp_path / "截屏.png"
    win.pref = Preferences(actions=("save",), folder=str(tmp_path), pattern="截屏")
    dest.write_bytes(b"existing")
    win.after_capture(sample())
    wait_for(lambda: not win.job)
    assert dest.read_bytes() == b"existing"
    assert (
        images.load_image(tmp_path / "截屏 (1).png").image.pixelColor(0, 0).name()
        == "#33aabb"
    )


def test_export_defaults(win, tmp_path, monkeypatch):
    win.pref = Preferences(
        pattern="{mode}_{width}", folder=str(tmp_path), format="JPEG", quality=23
    )
    win.after_capture(sample(), "region")
    starts = []

    def target(parent, title, initial, *args, **kwargs):
        starts.append(Path(initial))
        return initial, "JPEG"

    monkeypatch.setattr(QFileDialog, "getSaveFileName", target)
    QTimer.singleShot(20, lambda: QApplication.activeModalWidget().accept())
    win.save()
    wait_for(lambda: not win.job)
    assert starts == [tmp_path / "区域截图_63.jpg"]
    ref = images.write_image(sample(), tmp_path / "reference.jpg", "JPEG", 23)
    assert starts[0].read_bytes() == ref.read_bytes()


def test_failed_autosave_retains_shot(win, tmp_path, monkeypatch):
    blocked = tmp_path / "file"
    blocked.write_bytes(b"safe")
    win.pref = Preferences(actions=("save",), folder=str(blocked))
    before = sample("red")
    win.install(images.Picture(before))
    warnings = []
    monkeypatch.setattr(win, "warn", warnings.append)
    win.after_capture(sample())
    wait_for(lambda: not win.job)
    assert warnings and win.q == before and win.dirty
    assert next(iter(win.pins)).q == sample() and blocked.read_bytes() == b"safe"


def test_cache_safety(win, tmp_path):
    folder = win.cache
    with export_temp(tmp_path, folder) as tmp:
        assert Path(tmp.name).parent == folder
        orphan = Path(tmp.name)
        tmp.write(b"tmp")
    keep = [
        folder / "photo.png",
        folder / "other.tmp",
        tmp_path / "imagetool-12345678.tmp",
        folder / "subdir" / "imagetool-12345678.tmp",
    ]
    for p in keep:
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(b"safe")
    win.install(images.Picture(sample()))
    win.rotate()
    win.canvas.small = sample()
    d = SettingsDialog(win)
    assert d.location.text() == str(folder)
    assert "3 B" in d.usage.text()
    d.clean_button.click()
    assert not orphan.exists() and all(p.read_bytes() == b"safe" for p in keep)
    assert win.canvas.small is None and win.undo and win.dirty


def test_ocr_prefs(win, monkeypatch):
    calls = []
    win.install(images.Picture(sample()))
    win.pref = Preferences(language="en")
    monkeypatch.setattr(win, "ocr", calls.append)
    win.default_ocr.trigger()
    assert calls == ["en"]
    assert any(x.startswith("zh") for x in languages())


def test_tray(win, monkeypatch, app):
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: True)
    win.apply_preferences(Preferences(region="", tray=True))
    assert win.desktop.tray.isVisible()
    win.close()
    assert not win.isVisible()
    win.desktop.activated(QSystemTrayIcon.Trigger)
    assert win.isVisible()
    win.apply_preferences(Preferences(region="", tray=False))
    assert not win.desktop.tray.isVisible()


def test_empty_pin_clipboard(win, app):
    if app.platformName() != "offscreen":
        pytest.skip("Isolated clipboard only")
    app.clipboard().setImage(sample())
    win.desktop.trigger("pin")
    assert next(iter(win.pins)).q == sample()
