"""Settings are a draft until Save. Cache cleanup is an immediate, explicit action."""

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QKeySequence, QPixmapCache
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QKeySequenceEdit,
    QLineEdit,
    QMessageBox,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
)

from .cache import cache_files, clear_cache, size_label
from .dialogs import spin
from .ocr import languages
from .preferences import ACTIONS, KEYS, Preferences
from .style import box, button, label


def field_row(caption):
    row, h = box(spacing=7)
    edit = QLineEdit()
    edit.setClearButtonEnabled(True)
    edit.setMinimumWidth(250)

    def browse():
        path = QFileDialog.getExistingDirectory(row, caption, edit.text())
        if path:
            edit.setText(path)

    h.addWidget(edit, 1)
    h.addWidget(button("folder", " 浏览", browse, kind="normal"))
    return row, edit


def note(text):
    w = label(text)
    w.setWordWrap(True)
    return w


class SettingsDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.owner = parent
        self.setWindowTitle("ImageTool · 设置")
        self.resize(680, 560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(label("设置", "title"))
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self.capture_page()
        self.key_page()
        self.tools_page()
        self.general_page()
        self.tabs.currentChanged.connect(self.on_page)
        self.populate(parent.pref)
        row, h = box()
        self.reset_button = button(None, "恢复默认", self.reset, kind="normal")
        h.addWidget(self.reset_button)
        h.addStretch()
        h.addWidget(button(None, "取消", self.reject, kind="normal"))
        self.save_button = button(None, "保存设置", self.accept, kind="primary")
        self.save_button.setDefault(True)
        h.addWidget(self.save_button)
        layout.addWidget(row)

    def page(self, title):
        page, col = box(False, margin=18, spacing=12)
        self.tabs.addTab(page, title)
        return col

    @staticmethod
    def form(col):
        f = QFormLayout()
        f.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        f.setHorizontalSpacing(18)
        f.setVerticalSpacing(10)
        f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        col.addLayout(f)
        return f

    def capture_page(self):
        col = self.page("截图与保存")
        f = self.form(col)
        row, self.folder = field_row("截图保存位置")
        f.addRow("保存位置", row)
        self.pattern = QLineEdit()
        f.addRow("命名规则", self.pattern)
        f.addRow(
            "",
            note("可用 {date}  {time}  {ms}  {mode}  {width}  {height}，无需扩展名。"),
        )
        self.example = label("", "accent")
        self.example.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        f.addRow("文件预览", self.example)
        row, h = box()
        self.fmt = QComboBox()
        self.fmt.addItem("PNG", "PNG")
        self.fmt.addItem("JPG", "JPEG")
        self.quality = spin(90, 1, 100)
        self.quality.setSuffix(" %")
        h.addWidget(self.fmt, 1)
        h.addSpacing(14)
        h.addWidget(label("JPG 质量"))
        h.addWidget(self.quality, 1)
        f.addRow("默认格式", row)
        self.pattern.textChanged.connect(self.preview)
        self.fmt.currentIndexChanged.connect(self.preview)
        col.addWidget(label("截图后执行 · 可多选", "section"))
        grid = QGridLayout()
        grid.setVerticalSpacing(12)
        self.actions = {}
        for i, (k, title) in enumerate(ACTIONS.items()):
            self.actions[k] = QCheckBox(title)
            grid.addWidget(self.actions[k], i // 2, i % 2)
        col.addLayout(grid)
        col.addWidget(
            note(
                "同时勾选时，保存、复制和贴图使用未标注的截图。直接保存遇到同名文件会自动编号。"
            )
        )
        col.addStretch()

    def key_page(self):
        col = self.page("全局快捷键")
        col.addWidget(label("在其他应用中也能使用", "section"))
        form = self.form(col)
        self.keys = {}
        for key, title in KEYS.items():
            edit = QKeySequenceEdit()
            edit.setMaximumSequenceLength(1)
            edit.setClearButtonEnabled(True)
            self.keys[key] = edit
            form.addRow(title, edit)
        col.addWidget(
            note(
                "点击输入框后按键，清空即可停用。可用 Ctrl / Alt / Win 搭配字母或数字，或功能键。请避开其他程序的常用键。"
            )
        )
        col.addWidget(
            note("贴图优先使用编辑区当前画面。没有打开图片时，用剪贴板中的图片。")
        )
        col.addStretch()

    def tools_page(self):
        col = self.page("工具与缓存")
        form = self.form(col)
        self.language = QComboBox()
        self.language.addItem("自动 · 中文优先", "auto")
        self.language.addItem("中文", "zh")
        self.language.addItem("英文", "en")
        self.detected = False
        form.addRow("OCR 语言", self.language)
        row, self.batch = field_row("批量转换默认输出文件夹")
        self.batch.setPlaceholderText("留空则输出到原目录下的 ImageTool-输出")
        form.addRow("批量输出", row)
        col.addSpacing(5)
        col.addWidget(label("临时文件与预览缓存", "section"))
        self.location = QLineEdit(str(self.owner.cache))
        self.location.setReadOnly(True)
        self.location.setCursorPosition(0)
        self.location.setToolTip(self.location.text())
        col.addWidget(self.location)
        row, h = box()
        self.usage = label("", "accent")
        self.usage.setWordWrap(True)
        h.addWidget(self.usage, 1)
        self.clean_button = button(None, "清理缓存", self.clean, kind="normal")
        self.clean_button.setAutoDefault(False)
        h.addWidget(self.clean_button)
        col.addWidget(row)
        col.addWidget(
            note(
                "只清理此目录的导出临时文件和内存预览，保留图片、设置与撤销记录。跨盘或此处不可写时，导出会临时使用目标目录。清理立即生效。"
            )
        )
        col.addStretch()
        self.refresh_size()

    def general_page(self):
        col = self.page("常规")
        form = self.form(col)
        self.theme = QComboBox()
        self.theme.addItems(["深色", "浅色"])
        form.addRow("主题", self.theme)
        self.startup = QCheckBox("登录 Windows 时自动启动")
        self.tray = QCheckBox("显示托盘图标，关闭窗口时最小化到托盘")
        col.addWidget(self.startup)
        col.addWidget(self.tray)
        col.addWidget(
            note(
                "两项都开启时，登录后在托盘运行。单击托盘图标恢复窗口，右键可截图、打开设置或退出。"
            )
        )
        col.addWidget(
            note(
                "自启只作用于当前 Windows 用户。移动或删除便携目录前，请先关闭自启并保存设置。"
            )
        )
        col.addStretch()
        col.addWidget(
            note("恢复默认会重置所有选项。点击「保存设置」后生效，取消可放弃本次更改。")
        )

    def on_page(self, index):
        if index == 2:
            self.refresh_size()
            if not self.detected:
                self.detected = True
                for tag in languages():
                    if self.language.findData(tag) < 0:
                        native = QLocale(tag).nativeLanguageName()
                        self.language.addItem(f"{native} · {tag}", tag)

    def refresh_size(self):
        small = self.owner.canvas.small
        memory = small.sizeInBytes() if small is not None else 0
        try:
            disk = size_label(
                sum(p.stat().st_size for p in cache_files(self.owner.cache))
            )
        except OSError:
            disk = "无法读取"
        self.usage.setText(f"临时文件 {disk}     内存预览 {size_label(memory)}")

    def clean(self):
        try:
            skipped = clear_cache(self.owner.cache)
            self.owner.canvas.small = None
            self.owner.canvas.update()
            QPixmapCache.clear()
            self.refresh_size()
            self.usage.setText(
                ("已清理  " if not skipped else f"跳过 {skipped} 项  ")
                + self.usage.text()
            )
        except OSError as e:
            QMessageBox.warning(self, "清理失败", str(e))

    def preview(self):
        self.quality.setEnabled(self.fmt.currentData() == "JPEG")
        try:
            sample = Preferences(
                pattern=self.pattern.text(), format=self.fmt.currentData()
            ).filename()
        except ValueError as exc:
            sample = str(exc)
        self.example.setText(sample)
        self.example.setToolTip(sample)

    def populate(self, pref):
        self.folder.setText(pref.folder)
        self.pattern.setText(pref.pattern)
        self.fmt.setCurrentIndex(self.fmt.findData(pref.format))
        self.quality.setValue(pref.quality)
        for k, check in self.actions.items():
            check.setChecked(k in pref.actions)
        for k, edit in self.keys.items():
            edit.setKeySequence(QKeySequence(getattr(pref, k)))
        if self.language.findData(pref.language) < 0:
            self.language.addItem(pref.language, pref.language)
        self.language.setCurrentIndex(self.language.findData(pref.language))
        self.batch.setText(pref.batch_folder)
        self.startup.setChecked(pref.startup)
        self.tray.setChecked(pref.tray)
        self.theme.setCurrentIndex(int(pref.light))
        self.preview()

    def reset(self):
        self.populate(Preferences())
        self.tabs.setCurrentIndex(0)
        self.setWindowTitle("已恢复默认 · 保存后生效")

    def values(self):
        return Preferences(
            folder=self.folder.text().strip(),
            pattern=self.pattern.text().strip(),
            format=self.fmt.currentData(),
            quality=self.quality.value(),
            actions=tuple(k for k, c in self.actions.items() if c.isChecked()),
            language=self.language.currentData(),
            batch_folder=self.batch.text().strip(),
            startup=self.startup.isChecked(),
            tray=self.tray.isChecked(),
            light=bool(self.theme.currentIndex()),
            **{k: e.keySequence().toString() for k, e in self.keys.items()},
        )

    def accept(self):
        try:
            self.owner.apply_preferences(self.values())
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "设置未保存", str(exc))
            return
        super().accept()
