"""Global key and tray lifetime for one ImageTool application."""

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .capture import Hotkey
from .preferences import KEYS
from .style import ASSETS


class Desktop:
    def __init__(self, window):
        self.window = window
        self.keys = {
            k: Hotkey(lambda name=k: self.trigger(name), i) for i, k in enumerate(KEYS)
        }
        self.tray = QSystemTrayIcon(QIcon(str(ASSETS / "ImageTool.ico")), window)
        self.tray.setToolTip("ImageTool")
        self.menu = QMenu(window)
        self.menu.addAction("打开 ImageTool", window.reveal)
        self.menu.addSeparator()
        for k, caption in KEYS.items():
            self.menu.addAction(
                caption, lambda checked=False, name=k: self.trigger(name)
            )
        self.menu.addSeparator()
        self.menu.addAction("设置…", window.show_settings)
        self.menu.addAction("退出", window.quit_program)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.activated)

    def activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.window.reveal()

    def trigger(self, name):
        w = self.window
        if w.job or w.capture or QApplication.activeModalWidget():
            return
        if name == "pin":
            q = w.q if not w.q.isNull() else QApplication.clipboard().image()
            if q.isNull():
                w.notify("请先打开或复制一张图片")
            else:
                w.pin(q)
        else:
            w.shoot(name)

    def bindings(self):
        return {k: h.key for k, h in self.keys.items()}

    def bind(self, bindings, strict=True):
        # First release just the changed bindings so two actions can swap keys.
        old = self.bindings()
        for k, h in self.keys.items():
            if old[k] != bindings.get(k, ""):
                h.change("")
        errors = []
        for k, text in bindings.items():
            try:
                self.keys[k].change(text)
            except ValueError as exc:
                if strict:
                    self.bind(old, False)
                    raise ValueError(f"{KEYS[k]} · {exc}") from exc
                errors.append(f"{KEYS[k]} · {exc}")
        if errors:
            self.window.note("  ".join(errors), 15000)

    def set_tray(self, enabled):
        available = QSystemTrayIcon.isSystemTrayAvailable()
        self.tray.setVisible(enabled and available)
        if enabled and not available:
            self.window.note("系统托盘不可用，关闭窗口将退出应用。", 12000)

    def close(self):
        self.tray.hide()
        self.bind({})
        for key in self.keys.values():
            QApplication.instance().removeNativeEventFilter(key)
