from dataclasses import replace
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Slot
from PySide6.QtGui import QColor, QKeySequence, QMovie, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QColorDialog,
    QFileDialog,
    QGridLayout,
    QInputDialog,
    QMainWindow,
    QMenu,
    QMessageBox,
    QScrollArea,
    QSizePolicy,
)

from . import images as ops
from .batch import Batch
from .canvas import MODES, Canvas
from .capture import Selection
from .desktop import Desktop
from .dialogs import (
    ResizeDialog,
    ToneDialog,
    export_options,
    show_text,
    spin,
)
from .extras import Pin, pixel_text
from .jobs import Job
from .ocr import recognize
from .preferences import KEYS, Preferences, check_directory, save_preferences
from .settings_ui import SettingsDialog
from .style import ASSETS, box, button, icon, label, theme

HISTORY_BYTES = 192 * 1024 * 1024


class Window(QMainWindow):
    def __init__(self, data, register=True):
        super().__init__()
        self.data = Path(data)
        self.cache = self.data / "cache"
        self.pref = Preferences.read(self.data)
        self.shot_time = None
        self.shot_mode = "region"
        self.previous_state = "visible"
        self.closing = False
        self.shot_actions = {}
        self.desktop = Desktop(self)
        self.hotkey = self.desktop.keys["region"]
        self.setAcceptDrops(True)
        self.resize(1190, 780)
        self.setMinimumSize(820, 560)
        self.path = None
        self.info = ""
        self.files = []
        self.dirty = False
        self.movie = None
        self.undo = []
        self.redo = []
        self.capture = None
        self.job = None
        self.document_buttons = []
        self.pins = set()
        self.build()
        self.shortcuts()
        self.choose("move")
        self.refresh()
        if register:
            self.desktop.bind(self.pref.keys(), False)
        self.apply_appearance()

    @property
    def q(self):
        return self.canvas.q

    def build(self):
        root, stack = box(False, spacing=0)
        self.setCentralWidget(root)
        self.header, h = box(True, "header", 10, 5)
        h.setContentsMargins(16, 11, 16, 11)
        mark = label("")
        mark.setPixmap(
            QPixmap(str(ASSETS / "mark.png")).scaled(
                32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
        )
        h.addWidget(mark)
        h.addWidget(label("ImageTool", "brand"))
        h.addWidget(button("open", " 打开", self.open_dialog, "打开图片  Ctrl+O"))
        h.addWidget(button("folder", "", self.open_folder, "浏览文件夹  Ctrl+Shift+O"))
        self.shot_button = button("shot", " 截图  ▾", kind="normal")
        menu = QMenu(self)
        for mode, title in [
            ("region", "区域截图"),
            ("full", "全屏截图 · 所有显示器"),
            ("window", "窗口截图"),
        ]:
            action = menu.addAction(title)
            self.shot_actions[mode] = action
            action.triggered.connect(lambda _, m=mode: self.shoot(m))
        self.shot_button.setMenu(menu)
        h.addWidget(self.shot_button)
        h.addWidget(button("batch", " 批量转换", self.batch, "多选文件或添加文件夹"))
        h.addWidget(button("settings", " 设置", self.show_settings, "设置  Ctrl+,"))
        h.addStretch()
        self.copy_btn = button(
            "copy", " 复制", self.copy, "复制当前画面  Ctrl+C", "normal"
        )
        self.save_btn = button(
            "save", " 另存为", self.save, "另存为  Ctrl+S", "primary"
        )
        h.addWidget(self.copy_btn)
        h.addWidget(self.save_btn)
        stack.addWidget(self.header)
        center, row = box(spacing=0)
        stage, col = box(False, spacing=0)
        self.nav, n = box(margin=6, spacing=3)
        self.prev = button("prev", "", lambda: self.step(-1), "上一张  ←")
        self.next_btn = button("next", "", lambda: self.step(1), "下一张  →")
        n.addWidget(self.prev)
        self.count = label("—")
        n.addWidget(self.count)
        n.addWidget(self.next_btn)
        self.name = label("", "section")
        self.name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        n.addWidget(self.name, 1)
        self.play = button("pause", "", self.toggle_movie, "播放 / 暂停 GIF  空格")
        self.details = button("info", "", self.exif, "图片信息与 EXIF  I")
        self.undo_btn = button("undo", "", lambda: self.history(False), "撤销  Ctrl+Z")
        self.redo_btn = button("redo", "", lambda: self.history(True), "重做  Ctrl+Y")
        for b in (self.play, self.details, self.undo_btn, self.redo_btn):
            n.addWidget(b)
        col.addWidget(self.nav)
        self.canvas = Canvas()
        self.canvas.opened.connect(self.open_dialog)
        self.canvas.acted.connect(self.annotate)
        self.canvas.touched.connect(self.pause)
        self.canvas.full.connect(self.full_screen)
        self.canvas.sampled.connect(self.sample_color)
        col.addWidget(self.canvas, 1)
        self.bottom, b = box(margin=6, spacing=1)
        self.status = label("")
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hint)
        b.addWidget(self.status, 1)
        self.percent = label("100%", "accent")
        self.percent.setAlignment(Qt.AlignCenter)
        self.percent.setFixedWidth(60)
        self.canvas.zoomed.connect(
            lambda z: self.percent.setText(
                f"{z * 100:.1f}%" if z < 0.1 else f"{z * 100:.0f}%"
            )
        )
        b.addWidget(button("minus", "", lambda: self.canvas.zoom(1 / 1.25), "缩小"))
        b.addWidget(self.percent)
        b.addWidget(button("plus", "", lambda: self.canvas.zoom(1.25), "放大"))
        b.addWidget(button("fit", "", self.canvas.fit, "适应窗口  0"))
        b.addWidget(button(None, "1:1", self.canvas.actual, "实际大小  1"))
        b.addWidget(button("full", "", self.full_screen, "全屏  F11"))
        col.addWidget(self.bottom)
        row.addWidget(stage, 1)
        self.side = QScrollArea()
        self.side.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.side.setWidgetResizable(True)
        self.side.setFixedWidth(274)
        panel, right = box(False, "side", 13, 10)
        self.side.setWidget(panel)
        row.addWidget(self.side)
        self.tools = {}

        def group(title, items):
            right.addWidget(label(title, "section"))
            card, layout = box(False, "group", 9)
            grid = QGridLayout()
            grid.setSpacing(6)
            for i, (key, caption, func) in enumerate(items):
                tool = button(
                    key,
                    " " + caption,
                    func or (lambda k=key: self.choose(k)),
                    kind="tool",
                )
                if not func:
                    tool.setCheckable(True)
                    self.tools[key] = tool
                grid.addWidget(tool, i // 2, i % 2)
                self.document_buttons.append(tool)
            layout.addLayout(grid)
            right.addWidget(card)

        group(
            "图像",
            [
                ("move", "平移", None),
                ("crop", "裁剪", None),
                ("rotate", "旋转", self.rotate),
                ("resize", "尺寸", self.resize_image),
                ("flipH", "水平翻转", lambda: self.flip(Qt.Horizontal)),
                ("flipV", "垂直翻转", lambda: self.flip(Qt.Vertical)),
                ("tone", "色彩", self.adjust),
                ("info", "信息", self.exif),
            ],
        )
        group(
            "标注",
            [
                (k, t, None)
                for k, t in [
                    ("text", "文字"),
                    ("arrow", "箭头"),
                    ("rect", "矩形"),
                    ("mosaic", "马赛克"),
                ]
            ],
        )
        colors, c = box(spacing=5)
        c.addWidget(label("颜色"))
        self.swatches = []
        for color in ("#ff635e", "#ffcc4b", "#47d6a0", "#65acff", "#ffffff"):
            item = button(None, "", lambda value=color: self.set_color(value), color)
            item.setFixedSize(23, 23)
            self.swatches.append((item, color))
            c.addWidget(item)
        self.more = button("plus", "", self.more_color, "自定义颜色")
        self.more.setFixedWidth(42)
        c.addWidget(self.more)
        right.addWidget(colors)
        self.set_color(self.canvas.color)
        styles, st = box()
        self.stroke = spin(4, 1, 96)
        self.stroke.valueChanged.connect(lambda v: setattr(self.canvas, "stroke", v))
        self.font_size = spin(32, 6, 600)
        st.addWidget(label("线宽"))
        st.addWidget(self.stroke, 1)
        st.addWidget(label("字号"))
        st.addWidget(self.font_size, 1)
        right.addWidget(styles)
        group("辅助工具", [("pin", "贴图", self.pin), ("pick", "取色", None)])
        self.color_row, palette = box(spacing=3)
        self.hex_btn = button(
            None, "", lambda: self.copy_color(self.hex_btn), "点击复制 HEX", "normal"
        )
        self.rgb_btn = button(
            None, "", lambda: self.copy_color(self.rgb_btn), "点击复制 RGB", "normal"
        )
        palette.addWidget(self.hex_btn)
        palette.addWidget(self.rgb_btn)
        self.color_row.hide()
        right.addWidget(self.color_row)
        self.ocr_btn = button("ocr", " 提取文字  OCR   ▾", kind="normal")
        menu = QMenu(self)
        self.default_ocr = menu.addAction("默认语言", self.ocr_default)
        menu.addAction("中文", lambda: self.ocr("zh"))
        menu.addAction("英文", lambda: self.ocr("en"))
        self.ocr_btn.setMenu(menu)
        self.document_buttons.append(self.ocr_btn)
        right.addWidget(self.ocr_btn)
        right.addStretch()
        self.dim = label("", "accent")
        self.dim.setAlignment(Qt.AlignCenter)
        right.addWidget(self.dim)
        stack.addWidget(center, 1)
        self.document_buttons.extend([self.copy_btn, self.save_btn, self.details])

    def shortcuts(self):
        for seq, fn in {
            "Ctrl+O": self.open_dialog,
            "Ctrl+Shift+O": self.open_folder,
            "Ctrl+S": self.save,
            "Ctrl+Shift+S": self.save,
            "Ctrl+C": self.copy,
            "Ctrl+Z": lambda: self.history(False),
            "Ctrl+Y": lambda: self.history(True),
            "Right": lambda: self.step(1),
            "Left": lambda: self.step(-1),
            "F11": self.full_screen,
            "Esc": self.escape,
            "0": self.canvas.fit,
            "1": self.canvas.actual,
            "I": self.exif,
            "R": self.rotate,
            "Ctrl+P": self.pin,
            "Ctrl+B": self.batch,
            "Ctrl+T": self.ocr_default,
            "Ctrl+,": self.show_settings,
            "Space": self.toggle_movie,
            "+": lambda: self.canvas.zoom(1.25),
            "-": lambda: self.canvas.zoom(0.8),
        }.items():
            QShortcut(
                QKeySequence(seq), self, activated=lambda action=fn: self.guard(action)
            )

    def guard(self, fn):
        if not self.job and not self.capture:
            fn()

    def set_key(self, key):
        try:
            self.apply_preferences(replace(self.pref, region=key))
        except (ValueError, OSError) as exc:
            self.note(str(exc), 15000)

    def show_settings(self):
        if self.capture or self.job or QApplication.activeModalWidget():
            return
        self.reveal()
        self.pause()
        active = self.desktop.bindings()
        self.desktop.bind({})
        dialog = SettingsDialog(self)
        try:
            if not dialog.exec():
                self.desktop.bind(active, False)
        finally:
            dialog.deleteLater()

    def apply_preferences(self, pref):
        pref.validate()
        active = self.desktop.bindings()
        self.desktop.bind(pref.keys())
        try:
            save_preferences(self.data, self.pref, pref)
        except (OSError, ValueError):
            self.desktop.bind(active, False)
            raise
        self.pref = pref
        self.note("设置已保存")
        self.apply_appearance()

    def apply_appearance(self):
        app = QApplication.instance()
        if app.property("light") != self.pref.light:
            theme(app, self.pref.light)
        self.canvas.set_light(self.pref.light)
        self.set_color(self.canvas.color)
        self.desktop.set_tray(self.pref.tray)
        for k, a in self.shot_actions.items():
            key = self.desktop.keys[k].key
            a.setText(
                KEYS[k]
                + (" · 所有显示器" if k == "full" else "")
                + ("\t" + key if key else "")
            )
        name = {"auto": "自动 · 中文优先", "zh": "中文", "en": "英文"}.get(
            self.pref.language, self.pref.language
        )
        self.default_ocr.setText(f"默认 · {name}   Ctrl+T")
        if self.movie:
            self.play.setIcon(
                icon("pause" if self.movie.state() == QMovie.Running else "play")
            )

    def reveal(self):
        if self.capture:
            return
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()

    def notify(self, text):
        self.note(text)
        if not self.isVisible() and self.desktop.tray.isVisible():
            self.desktop.tray.showMessage("ImageTool", text)

    def set_color(self, value):
        self.canvas.color = value
        for item, color in self.swatches:
            edge = (
                "#4d91fc"
                if value == color
                else ("#dae2ee" if self.pref.light else "#1b1f27")
            )
            item.setStyleSheet(
                f"QPushButton#flat {{background:{color};border:3px solid {edge};border-radius:11px;padding:0;min-height:0;}}"
            )
        self.more.setIcon(icon("plus", value))

    def more_color(self):
        color = QColorDialog.getColor(QColor(self.canvas.color), self, "标注颜色")
        if color.isValid():
            self.set_color(color.name())

    def refresh(self):
        has = not self.q.isNull()
        for b in self.document_buttons:
            b.setEnabled(has)
        self.undo_btn.setEnabled(bool(self.undo))
        self.redo_btn.setEnabled(bool(self.redo))
        self.play.setVisible(self.movie is not None)
        self.prev.setEnabled(len(self.files) > 1)
        self.next_btn.setEnabled(len(self.files) > 1)
        self.count.setText(
            f"{self.files.index(self.path) + 1} / {len(self.files)}"
            if self.path in self.files
            else "—"
        )
        title = self.path.name if self.path else ("截图" if has else "图片工作区")
        self.name.setText(title + ("  •" if self.dirty else ""))
        self.name.setToolTip(str(self.path or title))
        self.setWindowTitle(f"{self.name.text()}  ·  ImageTool")
        self.dim.setText(f"{self.q.width()} × {self.q.height()} px" if has else "")
        self.hint()

    def hint(self):
        self.status.setText(
            "  "
            + (
                MODES[self.canvas.mode]
                if not self.q.isNull()
                else "本地处理 · 离线运行"
            )
        )
        self.status.setToolTip(self.status.text())

    def note(self, text, ms=4500):
        self.status.setText("  " + text)
        self.status.setToolTip(text)
        self.timer.start(ms)

    def warn(self, error):
        QMessageBox.warning(self, "ImageTool", str(error))

    def safe(self):
        return (
            not self.dirty
            or QMessageBox.question(
                self,
                "尚未保存",
                "当前画面尚未另存。确定放弃更改吗？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        )

    def run(self, message, fn, on_result, on_failure=None):
        if self.job:
            return
        self.centralWidget().setEnabled(False)
        self.note(message, 120000)
        self.on_result = on_result
        self.job = Job(fn, self)
        self.job.result.connect(self.receive)
        self.job.failed.connect(on_failure or self.failure, Qt.QueuedConnection)
        self.job.finished.connect(self.finished)
        self.job.start()

    @Slot(object)
    def receive(self, value):
        self.on_result(value)

    @Slot(str)
    def failure(self, error):
        self.hint()
        self.warn(error)

    @Slot()
    def finished(self):
        self.job.deleteLater()
        self.job = None
        self.on_result = None
        self.centralWidget().setEnabled(True)

    def dragEnterEvent(self, e):
        if (
            not self.job
            and e.mimeData().hasUrls()
            and e.mimeData().urls()[0].isLocalFile()
        ):
            e.acceptProposedAction()

    def dropEvent(self, e):
        if not self.job:
            self.open_path(Path(e.mimeData().urls()[0].toLocalFile()))
            e.acceptProposedAction()

    def open_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "打开图片",
            str(self.path.parent if self.path else ""),
            "图片 ("
            + " ".join("*." + ext for ext in sorted(ops.EXTS))
            + ");;所有文件 (*)",
        )
        if path:
            self.open_path(Path(path))

    def open_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "浏览文件夹")
        if folder:
            self.open_path(Path(folder))

    def open_path(self, path, known=None):
        if self.job or not self.safe():
            return

        def read(_):
            file = ops.local(path)
            if file.is_dir():
                files = ops.folder_images(file)
                if not files:
                    raise ValueError("此目录中没有支持的图片")
                file = files[0]
            else:
                files = known if known is not None else ops.folder_images(file.parent)
            return ops.load_image(file, True), file, files

        self.run("正在打开…", read, lambda value: self.install(*value))

    def install(self, picture, path=None, files=None):
        self.stop_movie()
        self.path = path
        self.files = files or []
        self.info = picture.info
        self.dirty = path is None
        self.undo.clear()
        self.redo.clear()
        self.canvas.set_image(picture.image, picture.preview, True)
        self.choose("move")
        if picture.animated:
            self.movie = QMovie(str(path), parent=self)
            self.movie.setCacheMode(QMovie.CacheNone)
            self.movie.frameChanged.connect(self.movie_frame)
            self.movie.finished.connect(lambda: self.play.setIcon(icon("play")))
            self.play.setIcon(icon("pause"))
            self.movie.start()
        self.refresh()

    def movie_frame(self, index):
        if self.movie:
            frame = self.movie.currentImage()
            if not frame.isNull():
                self.canvas.set_image(frame)

    def stop_movie(self):
        if self.movie:
            self.movie.stop()
            self.movie.deleteLater()
            self.movie = None

    def pause(self):
        if self.movie:
            self.movie.setPaused(True)
            self.play.setIcon(icon("play"))

    def toggle_movie(self):
        if not self.movie:
            return
        if self.movie.state() == QMovie.Running:
            self.pause()
        else:
            self.movie.start()
            self.play.setIcon(icon("pause"))

    def step(self, delta):
        if len(self.files) > 1 and self.path in self.files:
            self.open_path(
                self.files[(self.files.index(self.path) + delta) % len(self.files)],
                self.files,
            )

    def choose(self, mode):
        for key, b in self.tools.items():
            b.setChecked(mode == key)
        self.canvas.set_mode(mode)
        self.color_row.setVisible(mode == "pick")
        if mode == "pick":
            self.pause()
            self.sample_color(self.q.pixelColor(0, 0))
            QTimer.singleShot(0, lambda: self.side.ensureWidgetVisible(self.color_row))
        self.hint()

    def pin(self, q=None):
        if q is None:
            q = self.q
        if q.isNull():
            return
        pin = Pin(q)
        self.pins.add(pin)
        pin.destroyed.connect(lambda: self.pins.discard(pin))
        pin.show()
        self.note("已贴图 · 滚轮缩放，Ctrl + 滚轮调透明度")

    def sample_color(self, color):
        hx, rgb = pixel_text(color)
        self.hex_btn.setText(hx)
        self.rgb_btn.setText(rgb)
        fg = "#111520" if color.lightness() > 145 else "#ffffff"
        self.hex_btn.setStyleSheet(f"background:{hx};color:{fg};padding:4px;")
        self.rgb_btn.setStyleSheet("padding:4px;font-size:12px;")

    def copy_color(self, btn):
        QApplication.clipboard().setText(btn.text())
        self.note("已复制 " + btn.text())

    def batch(self):
        self.pause()
        d = Batch(self)
        d.exec()
        d.deleteLater()

    def ocr_default(self):
        self.ocr(self.pref.language)

    def ocr(self, language):
        if self.q.isNull():
            return
        self.pause()
        q = self.q
        self.run(
            "正在使用 Windows 离线识别…",
            lambda _: recognize(q, language),
            self.ocr_result,
        )

    def ocr_result(self, text):
        self.hint()
        show_text(self, "识别结果 · 请核对文字", text)

    def apply(self, new):
        if new.isNull():
            self.warn("图像处理失败")
            return
        self.stop_movie()
        self.undo.append((self.q, self.dirty))
        self.redo.clear()
        while len(self.undo) > 1 and (
            len(self.undo) > 30
            or sum(q.sizeInBytes() for q, _ in self.undo) > HISTORY_BYTES
        ):
            self.undo.pop(0)
        self.update_image(new, True)

    def update_image(self, new, dirty):
        reset = new.size() != self.q.size()
        self.dirty = dirty
        self.canvas.set_image(new, ops.preview(new), reset)
        self.refresh()

    def history(self, forward):
        src, dst = (self.redo, self.undo) if forward else (self.undo, self.redo)
        if src:
            dst.append((self.q, self.dirty))
            self.update_image(*src.pop())

    def annotate(self, mode, a, b):
        if mode == "pick":
            self.sample_color(self.q.pixelColor(b))
            self.copy_color(self.hex_btn)
            return
        text = ""
        if mode == "text":
            text, ok = QInputDialog.getMultiLineText(self, "文字标注", "输入文字")
            if not ok or not text:
                return
        self.apply(
            ops.annotate(
                self.q,
                mode,
                a,
                b,
                self.canvas.color,
                self.stroke.value(),
                text,
                self.font_size.value(),
            )
        )
        if mode == "crop":
            self.choose("move")

    def rotate(self):
        if not self.q.isNull():
            self.apply(ops.rotate(self.q, 90))

    def flip(self, axis):
        self.apply(self.q.flipped(axis))

    def resize_image(self):
        self.pause()
        d = ResizeDialog(self, self.q)
        if d.exec():
            try:
                self.apply(ops.resize(self.q, d.w.value(), d.h.value()))
            except ValueError as e:
                self.warn(e)

    def adjust(self):
        self.pause()
        d = ToneDialog(self, self.q)
        if d.exec():
            q, values = self.q, d.values()
            self.run("正在调色…", lambda _: ops.tone(q, values), self.apply)

    def exif(self):
        if not self.q.isNull():
            show_text(
                self,
                "图片信息",
                f"{self.name.text()}\n当前尺寸   {self.q.width()} × {self.q.height()} px\n\n{self.info or '截图没有 EXIF'}",
            )

    def save(self):
        if self.q.isNull():
            return
        self.pause()
        try:
            options = export_options(self, self.path)
        except ValueError as e:
            self.warn(e)
            return
        if options:
            q = self.q
            self.run(
                "正在导出…",
                lambda _: ops.write_image(q, *options, cache=self.cache),
                self.saved,
            )

    def saved(self, path):
        self.dirty = False
        self.undo = [(q, True) for q, _ in self.undo]
        self.redo = [(q, True) for q, _ in self.redo]
        self.refresh()
        self.note("已保存到 " + str(path))

    def copy(self):
        if not self.q.isNull():
            QApplication.clipboard().setImage(self.q)
            self.note("画面已复制到剪贴板")

    def full_screen(self):
        if self.isFullScreen():
            if self.was_max:
                self.showMaximized()
            else:
                self.showNormal()
        else:
            self.was_max = self.isMaximized()
            self.showFullScreen()
        for item in (self.header, self.side, self.nav, self.bottom):
            item.setVisible(not self.isFullScreen())

    def escape(self):
        if self.isFullScreen():
            self.full_screen()
        else:
            self.choose("move")

    def shoot(self, mode):
        if self.capture or self.job or QApplication.activeModalWidget():
            return
        if "edit" in self.pref.actions and not self.safe():
            return
        self.previous_state = (
            "hidden"
            if not self.isVisible()
            else "minimized"
            if self.isMinimized()
            else "visible"
        )
        if self.isFullScreen():
            self.full_screen()
        self.capture = True
        self.hide()
        QTimer.singleShot(230, lambda: self.begin_capture(mode))

    def begin_capture(self, mode):
        try:
            self.capture = Selection(mode, lambda q: self.after_capture(q, mode))
            self.capture.start()
        except Exception as exc:  # noqa: BLE001
            self.after_capture(None, mode)
            self.warn(exc)

    def after_capture(self, q, mode="region"):
        self.capture = None
        actions = self.pref.actions
        editing = q is not None and "edit" in actions
        if editing or self.previous_state == "visible":
            self.reveal()
        elif self.previous_state == "minimized":
            self.showMinimized()
        if q is None or q.isNull():
            return
        stamp = datetime.now()
        if editing:
            self.install(ops.Picture(q, preview=ops.preview(q)))
            self.shot_time = stamp
            self.shot_mode = mode
            self.choose("arrow")
        if "copy" in actions:
            QApplication.clipboard().setImage(q)
        if "pin" in actions:
            self.pin(q)
        if "save" in actions:
            pref = self.pref

            def save_shot(_):
                folder = check_directory(pref.folder)
                folder.mkdir(exist_ok=True, parents=True)
                name = pref.filename(mode, q.size().toTuple(), stamp)
                return ops.write_image(
                    q,
                    folder / name,
                    pref.format,
                    pref.quality,
                    unique=True,
                    cache=self.cache,
                )

            self.run(
                "正在保存截图…",
                save_shot,
                self.shot_saved,
                lambda message: self.shot_failed(q, message),
            )
        else:
            self.note(
                "截图完成"
                + (" · 已复制" if "copy" in actions else "")
                + (" · 已贴图" if "pin" in actions else "")
                + (" · 拖动标箭头" if editing else "")
            )

    def shot_saved(self, path):
        if "edit" in self.pref.actions:
            self.dirty = False
            self.refresh()
        self.notify("截图已保存到 " + str(path))

    def shot_failed(self, q, message):
        recovery = ""
        if "edit" not in self.pref.actions and "pin" not in self.pref.actions:
            self.pin(q)
            recovery = "已保留为贴图，右键可复制。"
        self.reveal()
        self.hint()
        self.warn("截图未保存。" + recovery + "\n" + message)

    def quit_program(self):
        if QApplication.activeModalWidget() or self.job or self.capture:
            return
        self.closing = True
        if not self.close():
            self.closing = False
        else:
            QApplication.quit()

    def closeEvent(self, e):
        if self.job or self.capture:
            e.ignore()
            return
        if not self.closing and self.desktop.tray.isVisible():
            e.ignore()
            self.hide()
            return
        if not self.safe():
            e.ignore()
            return
        self.stop_movie()
        for pin in list(self.pins):
            pin.close()
        self.desktop.close()
        e.accept()
