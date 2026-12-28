"""A local smoke check for frozen installations, using generated content only."""

from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFont, QImage, QPainter

from . import images as ops
from .ocr import recognize
from .preferences import Preferences
from .settings_ui import SettingsDialog
from .style import ASSETS
from .window import Window


def self_test():
    step = 1
    try:
        with TemporaryDirectory(prefix="ImageTool-") as tmp:
            root = Path(tmp)
            w = Window(root, False)
            w.install(ops.load_image(ASSETS / "mark.png", True))
            w.rotate()
            w.flip(Qt.Horizontal)
            w.annotate("arrow", QPoint(5, 5), QPoint(100, 100))
            if w.q.isNull():
                return step
            for step, fmt in enumerate(ops.FORMATS, 2):
                out = ops.write_image(w.q, root / ("test." + ops.FORMATS[fmt]), fmt)
                if ops.load_image(out).image.isNull():
                    return step
            step = 10
            if (
                ops.read_svg(
                    b'<svg xmlns="http://www.w3.org/2000/svg" width="4" height="3"><path d="M0 0h3v3"/></svg>'
                ).width()
                != 4
            ):
                return step
            w.dirty = False
            w.close()
            step = 11
            q = QImage(900, 200, QImage.Format_RGB32)
            q.fill(Qt.white)
            with QPainter(q) as p:
                font = QFont("Segoe UI")
                font.setPixelSize(54)
                p.setFont(font)
                p.drawText(q.rect(), Qt.AlignCenter, "OFFLINE 2026")
            if "2026" not in recognize(q):
                return step
            step = 12
            if ops.load_image(ASSETS / "check.heic").image.size().toTuple() != (
                512,
                384,
            ):
                return step
            step = 13
            check = Window(root, False)
            d = SettingsDialog(check)
            prefs = Preferences(
                region="",
                light=True,
                folder=str(root),
                pattern="test_{date}",
                format="JPEG",
                quality=73,
            )
            d.populate(prefs)
            check.apply_preferences(d.values())
            check.close()
            restart = Window(root, False)
            if restart.pref != prefs or not restart.canvas.light:
                return step
            step = 14
            out = ops.write_image(
                q,
                root / prefs.filename(),
                prefs.format,
                prefs.quality,
                cache=restart.cache,
            )
            if not out.exists() or list(restart.cache.glob("*.tmp")):
                return step
            restart.close()
        return 0
    except Exception:  # noqa: BLE001
        return step
