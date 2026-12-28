"""Two independent Windows processes exercise portable settings, tray and hotkeys.
No startup registry writes, screenshots or clipboard accesses.
"""

import ctypes
import subprocess
import sys
import tempfile
from pathlib import Path

from conftest import wait_for
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from imagetool import capture
from imagetool.preferences import KEYS, Preferences
from imagetool.settings_ui import SettingsDialog
from imagetool.style import theme
from imagetool.window import Window


def verify(stage, root):
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme(app)
    w = Window(root)
    w.show()
    QTest.qWait(120)
    keys = {name: f"Ctrl+Shift+F{17 + i}" for i, name in enumerate(KEYS)}
    expected = Preferences(
        **keys,
        folder=str(root / "截图"),
        pattern="测试_{mode}_{date}",
        format="JPEG",
        quality=71,
        actions=("edit", "save"),
        language="en",
        batch_folder=str(root / "转换"),
        light=True,
        tray=True,
    )
    if stage == "write":

        def choose():
            d = app.activeModalWidget()
            assert isinstance(d, SettingsDialog)
            for idx in range(d.tabs.count()):
                d.tabs.setCurrentIndex(idx)
                page = d.tabs.widget(idx)
                assert page.size().width() >= page.minimumSizeHint().width()
                assert page.size().height() >= page.minimumSizeHint().height()
            d.populate(expected)
            d.save_button.click()

        QTimer.singleShot(120, choose)
        w.show_settings()
    assert w.pref == expected and w.desktop.bindings() == keys and w.canvas.light
    assert w.desktop.tray.isVisible() and QSystemTrayIcon.isSystemTrayAvailable()
    w.close()
    assert not w.isVisible()
    w.desktop.tray.activated.emit(QSystemTrayIcon.Trigger)
    assert w.isVisible()
    events = []
    w.desktop.trigger = events.append
    for hotkey in w.desktop.keys.values():
        assert ctypes.windll.user32.PostThreadMessageW(
            ctypes.windll.kernel32.GetCurrentThreadId(),
            capture.WM_HOTKEY,
            hotkey.ident,
            0,
        )
    wait_for(lambda: len(events) == 4, 3)
    assert events == list(KEYS)
    print(
        stage,
        "OK: all settings, 4 key bindings, message routing, tray hide and restore",
    )
    if stage == "read":
        d = SettingsDialog(w)
        assert d.values() == expected
        d.reset()
        d.accept()
        assert w.pref == Preferences() == Preferences.read(root)
        assert not w.desktop.tray.isVisible() and not w.canvas.light
        print("reset OK")
    w.closing = True
    w.close()


if __name__ == "__main__":
    if len(sys.argv) == 1:
        with tempfile.TemporaryDirectory(dir=".tmp") as folder:
            for stage in ("write", "read"):
                subprocess.run(
                    [sys.executable, __file__, stage, str(Path(folder).resolve())],
                    check=True,
                    timeout=25,
                )
    else:
        verify(sys.argv[1], Path(sys.argv[2]))
