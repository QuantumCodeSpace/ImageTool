from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Slot
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QProgressBar,
    QVBoxLayout,
)

from .dialogs import formats, spin
from .images import (
    EXTS,
    FORMATS,
    folder_images,
    load_image,
    local,
    resize,
    size_ok,
    write_image,
)
from .jobs import Job
from .style import box, button, label


@dataclass(frozen=True)
class Plan:
    files: tuple
    folder: Path
    fmt: str
    quality: int
    sizing: int
    width: int
    height: int
    cache: Path | None = None


def convert(plan, job):
    saved = []
    errors = []
    folder = local(plan.folder)
    folder.mkdir(exist_ok=True, parents=True)
    if plan.sizing:
        size_ok(plan.width, plan.height)
    for i, path in enumerate(plan.files):
        if job.isInterruptionRequested():
            break
        try:
            q = load_image(path).image
            if plan.sizing == 2 or (
                plan.sizing == 1
                and (q.width() > plan.width or q.height() > plan.height)
            ):
                q = resize(q, plan.width, plan.height, plan.sizing == 1)
            target = folder / (path.stem + "." + FORMATS[plan.fmt])
            saved.append(
                write_image(
                    q, target, plan.fmt, plan.quality, unique=True, cache=plan.cache
                )
            )
            del q
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{path.name}   {exc}")
        job.progress.emit(i + 1, path.name)
    return saved, errors, len(plan.files) - len(saved) - len(errors)


class Batch(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("批量转换")
        self.setAcceptDrops(True)
        self.resize(650, 645)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        self.job = None
        self.inputs, tools = box(False, spacing=9)
        layout.addWidget(self.inputs, 1)
        files, buttons = box()
        buttons.addWidget(button("open", " 添加图片", self.pick, kind="normal"))
        buttons.addWidget(button("folder", " 添加目录", self.folder, kind="normal"))
        buttons.addStretch()
        buttons.addWidget(button(None, "移除所选", self.remove))
        buttons.addWidget(button(None, "清空", self.clear))
        tools.addWidget(files)
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setAcceptDrops(False)
        tools.addWidget(self.list, 1)
        self.paths = {}
        self.count = label("拖放图片或文件夹，可多次添加。仅处理当前目录，动画取首帧。")
        tools.addWidget(self.count)
        f = QFormLayout()
        self.fmt, self.quality = formats(f, "JPEG")
        self.sizing = QComboBox()
        self.sizing.addItems(
            ["保留尺寸", "等比缩小至范围内（不放大）", "精确宽高（可能拉伸）"]
        )
        f.addRow("尺寸", self.sizing)
        self.dims, wh = box()
        self.w = spin(1920)
        self.h = spin(1080)
        wh.addWidget(self.w)
        wh.addWidget(label("×"))
        wh.addWidget(self.h)
        wh.addWidget(label("px"))
        self.dims.setEnabled(False)
        self.sizing.currentIndexChanged.connect(lambda i: self.dims.setEnabled(i != 0))
        f.addRow("宽 × 高", self.dims)
        dest, dl = box()
        self.out = QLineEdit(parent.pref.batch_folder)
        self.out.setPlaceholderText("指定本地文件夹")
        dl.addWidget(self.out)
        dl.addWidget(button("folder", " 选择", self.destination, kind="normal"))
        f.addRow("输出目录", dest)
        tools.addLayout(f)
        layout.addWidget(label("同名自动编号，保留所有原图。输出不含 EXIF。"))
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        bottom, row = box()
        self.status = label("等待开始", "accent")
        self.status.setWordWrap(True)
        row.addWidget(self.status, 1)
        self.start = button("batch", " 开始转换", self.run, kind="primary")
        self.cancel = button(None, "关闭", self.reject, kind="normal")
        row.addWidget(self.cancel)
        row.addWidget(self.start)
        layout.addWidget(bottom)

    def dragEnterEvent(self, e):
        if not self.job and e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        if not self.job:
            self.add(
                [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()]
            )

    def add(self, paths):
        try:
            for item in paths:
                item = local(item)
                for path in folder_images(item) if item.is_dir() else [item]:
                    if path.suffix[1:].lower() in EXTS and path not in self.paths:
                        self.paths[path] = None
                        self.list.addItem(str(path))
                        if not self.out.text():
                            self.out.setText(str(path.parent / "ImageTool-输出"))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "添加失败", str(exc))
        self.update_count()

    def update_count(self):
        self.count.setText(f"共 {len(self.paths)} 张 · 仅当前目录 · 动画取首帧")

    def remove(self):
        for item in self.list.selectedItems():
            self.paths.pop(Path(item.text()))
            self.list.takeItem(self.list.row(item))
        self.update_count()

    def clear(self):
        self.list.clear()
        self.paths.clear()
        self.update_count()

    def pick(self):
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "选择图片",
            "",
            "图片 (" + " ".join("*." + ext for ext in sorted(EXTS)) + ")",
        )
        self.add([Path(p) for p in files])

    def folder(self):
        path = QFileDialog.getExistingDirectory(self, "选择输入文件夹")
        if path:
            self.add([Path(path)])

    def destination(self):
        path = QFileDialog.getExistingDirectory(self, "选择输出文件夹")
        if path:
            self.out.setText(path)

    def run(self):
        if self.job:
            return
        if not self.paths or not self.out.text().strip():
            self.status.setText("请添加图片并指定输出目录")
            return
        plan = Plan(
            tuple(self.paths),
            Path(self.out.text().strip()),
            self.fmt.currentText(),
            self.quality.value(),
            self.sizing.currentIndex(),
            self.w.value(),
            self.h.value(),
            self.parent().cache,
        )
        self.inputs.setEnabled(False)
        self.start.setEnabled(False)
        self.cancel.setText("停止")
        self.progress.setRange(0, len(self.paths))
        self.progress.setValue(0)
        self.status.setText("处理中…")
        self.job = Job(lambda job: convert(plan, job), self)
        self.job.progress.connect(self.advance)
        self.job.result.connect(self.done_files)
        self.job.failed.connect(self.status.setText)
        self.job.finished.connect(self.finished_job)
        self.job.start()

    @Slot(int, str)
    def advance(self, n, name):
        self.status.setText(f"已处理 {n} / {len(self.paths)}")
        self.progress.setValue(n)

    @Slot(object)
    def done_files(self, result):
        saved, errors, left = result
        self.status.setText(
            f"完成 {len(saved)} 张，失败 {len(errors)} 张，未处理 {left} 张"
        )
        if errors:
            QMessageBox.warning(self, "转换失败 · 前 10 项", "\n".join(errors[:10]))

    @Slot()
    def finished_job(self):
        self.job.deleteLater()
        self.job = None
        self.start.setEnabled(True)
        self.cancel.setText("关闭")
        self.inputs.setEnabled(True)

    def reject(self):
        if self.job:
            self.job.requestInterruption()
            self.status.setText("正在完成当前图片…")
        else:
            super().reject()

    def closeEvent(self, e):
        if self.job:
            self.reject()
            e.ignore()
        else:
            super().closeEvent(e)
