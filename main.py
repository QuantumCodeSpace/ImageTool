import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from imagetool.style import ASSETS, theme
from imagetool.window import Window


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("ImageTool")
    app.setWindowIcon(QIcon(str(ASSETS / "ImageTool.ico")))
    theme(app)
    data = (
        Path(sys.executable if getattr(sys, "frozen", False) else __file__)
        .resolve()
        .parent
        / "data"
    )
    if sys.argv[1:] == ["--self-test"]:
        from imagetool.verify import self_test

        return self_test()
    win = Window(data)
    login = sys.argv[1:] == ["--autostart"]
    if not (login and win.desktop.tray.isVisible()):
        win.show()
    if len(sys.argv) > 1 and not login:
        win.open_path(Path(sys.argv[1]))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
