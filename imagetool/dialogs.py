from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QSlider,
    QSpinBox,
    QVBoxLayout,
)

from .images import FORMATS, local, tone
from .style import box, button, label


def controls(d, layout, ok):
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText(ok)
    buttons.button(QDialogButtonBox.Ok).setObjectName("primary")
    buttons.button(QDialogButtonBox.Cancel).setText("取消")
    buttons.accepted.connect(d.accept)
    buttons.rejected.connect(d.reject)
    layout.addWidget(buttons)


def spin(value, minimum=1, maximum=65535):
    s = QSpinBox()
    s.setRange(minimum, maximum)
    s.setValue(value)
    return s


def show_text(parent, title, text):
    d = QDialog(parent)
    d.setWindowTitle(title)
    d.resize(500, 425)
    layout = QVBoxLayout(d)
    field = QPlainTextEdit()
    field.setPlainText(text)
    field.setReadOnly(True)
    layout.addWidget(field)
    layout.addWidget(
        button(
            "copy",
            " 复制全部",
            lambda: QApplication.clipboard().setText(field.toPlainText()),
            kind="primary",
        )
    )
    d.exec()


class ResizeDialog(QDialog):
    def __init__(self, parent, q):
        super().__init__(parent)
        self.setWindowTitle("调整尺寸")
        self.setMinimumWidth(320)
        layout = QVBoxLayout(self)
        f = QFormLayout()
        layout.addLayout(f)
        self.w = spin(q.width())
        self.h = spin(q.height())
        self.lock = QCheckBox("锁定宽高比")
        self.lock.setChecked(True)
        f.addRow("宽度 (px)", self.w)
        f.addRow("高度 (px)", self.h)
        f.addRow(self.lock)
        ratio = q.width() / q.height()

        def update(target, value):
            if self.lock.isChecked():
                target.blockSignals(True)
                target.setValue(round(value))
                target.blockSignals(False)

        self.w.valueChanged.connect(lambda v: update(self.h, v / ratio))
        self.h.valueChanged.connect(lambda v: update(self.w, v * ratio))
        self.lock.toggled.connect(lambda _: update(self.h, self.w.value() / ratio))
        controls(self, layout, "调整")


class ToneDialog(QDialog):
    def __init__(self, parent, q):
        super().__init__(parent)
        self.setWindowTitle("色彩调整")
        layout = QVBoxLayout(self)
        self.thumb = q.scaled(510, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.image = QLabel()
        self.image.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.image)
        self.sliders = []
        for name in ("亮度", "对比度", "饱和度"):
            row, h = box()
            slider = QSlider(Qt.Horizontal)
            slider.setRange(0, 200)
            slider.setValue(100)
            slider.setMinimumWidth(315)
            value = label("100%", "accent")
            value.setFixedWidth(48)
            h.addWidget(label(name))
            h.addWidget(slider)
            h.addWidget(value)
            self.sliders.append(slider)
            layout.addWidget(row)
            slider.valueChanged.connect(
                lambda v, txt=value: (txt.setText(f"{v}%"), self.render())
            )
        self.render()
        layout.addWidget(
            button(None, "还原", lambda: [s.setValue(100) for s in self.sliders])
        )
        controls(self, layout, "应用")

    def values(self):
        return [s.value() for s in self.sliders]

    def render(self):
        self.image.setPixmap(QPixmap.fromImage(tone(self.thumb, self.values())))


def formats(form, default="PNG"):
    fmt = QComboBox()
    fmt.addItems(list(FORMATS))
    fmt.setCurrentText(default)
    quality = spin(90, 1, 100)
    quality.setSuffix(" %")

    def enable(value):
        quality.setEnabled(value in ("JPEG", "WebP", "AVIF"))

    fmt.currentTextChanged.connect(enable)
    enable(fmt.currentText())
    form.addRow("格式", fmt)
    form.addRow("有损质量", quality)
    return fmt, quality


def export_options(parent, source):
    d = QDialog(parent)
    d.setWindowTitle("另存为 · 导出当前画面")
    layout = QVBoxLayout(d)
    layout.setContentsMargins(18, 18, 18, 18)
    f = QFormLayout()
    layout.addLayout(f)
    pref = parent.pref
    fmt, quality = formats(f, pref.format if source is None else "PNG")
    if source is None:
        quality.setValue(pref.quality)
    layout.addWidget(label("JPEG / BMP 的透明区域填白。导出为单帧，不保留 EXIF。"))
    controls(d, layout, "选择位置…")
    if not d.exec():
        return
    name = fmt.currentText()
    ext = FORMATS[name]
    initial = (
        source.with_name(source.stem + "-编辑." + ext)
        if source
        else Path(pref.folder)
        / pref.filename(
            parent.shot_mode, parent.q.size().toTuple(), parent.shot_time, ext
        )
    )
    filename, _ = QFileDialog.getSaveFileName(
        parent,
        "另存为",
        str(initial),
        f"{name} (*.{ext})",
        options=QFileDialog.DontConfirmOverwrite,
    )
    if not filename:
        return
    path = local(filename)
    if path.suffix.lower() != "." + ext:
        path = path.with_suffix("." + ext)
    exists = path.exists()
    if (
        exists
        and QMessageBox.question(
            parent,
            "确认覆盖",
            f"文件已存在，确定覆盖吗？\n{path}",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        != QMessageBox.Yes
    ):
        return
    return path, name, quality.value(), exists
