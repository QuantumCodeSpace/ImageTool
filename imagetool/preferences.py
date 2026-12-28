"""Portable ImageTool preferences and Windows login integration."""

import os
import re
import subprocess
import sys
import tempfile
import winreg
from dataclasses import dataclass, field, fields
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths

from .capture import parse_hotkey
from .images import local

ACTIONS = {
    "edit": "打开编辑",
    "save": "直接保存",
    "copy": "复制到剪贴板",
    "pin": "贴图",
}
KEYS = {"region": "区域截图", "full": "全屏截图", "window": "窗口截图", "pin": "贴图"}
RUN_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "ImageTool"


def pictures():
    return str(
        Path(
            QStandardPaths.writableLocation(QStandardPaths.PicturesLocation)
            or Path.home() / "Pictures"
        )
    )


def check_directory(path):
    if not path or not Path(path).is_absolute():
        raise ValueError("请选择本机文件夹，或输入完整的本地路径。")
    p = local(path)
    if any(
        re.search(r'[<>:"|?*\x00-\x1f]', part)
        or part.endswith((" ", "."))
        or Path(part).is_reserved()
        for part in p.parts[1:]
    ):
        raise ValueError("文件夹名称包含 Windows 不允许的字符。")
    if p.exists() and not p.is_dir():
        raise ValueError("该路径指向文件，请改选文件夹。")
    return p


@dataclass(frozen=True)
class Preferences:
    folder: str = field(default_factory=pictures)
    pattern: str = "截图_{date}_{time}_{ms}"
    format: str = "PNG"
    quality: int = 90
    actions: tuple = ("edit",)
    region: str = "Ctrl+Shift+A"
    full: str = ""
    window: str = ""
    pin: str = ""
    language: str = "auto"
    batch_folder: str = ""
    startup: bool = False
    tray: bool = False
    light: bool = False

    def keys(self):
        return {name: getattr(self, name) for name in KEYS}

    def filename(self, mode="region", size=(1280, 720), when=None, extension=None):
        when = when or datetime.now()
        values = {
            "date": when.strftime("%Y%m%d"),
            "time": when.strftime("%H%M%S"),
            "ms": f"{when.microsecond // 1000:03d}",
            "mode": KEYS[mode],
            "width": str(size[0]),
            "height": str(size[1]),
        }
        stem = re.sub(r"\{(\w+)\}", lambda m: values.get(m[1], m[0]), self.pattern)
        if (
            not stem.strip()
            or re.search(r'[{}\\/:*?"<>|\x00-\x1f]', stem)
            or stem.endswith((".", " "))
            or Path(stem).is_reserved()
            or len(stem) > 180
        ):
            raise ValueError(
                "命名规则无效，请检查占位符、保留名和特殊字符。文件名最长 180 字。"
            )
        return stem + "." + (extension or ("jpg" if self.format == "JPEG" else "png"))

    def validate(self):
        check_directory(self.folder)
        if self.batch_folder:
            check_directory(self.batch_folder)
        if self.format not in ("PNG", "JPEG") or not 1 <= self.quality <= 100:
            raise ValueError("请选择 PNG 或 JPG，质量范围 1–100。")
        self.filename()
        if not self.actions or not set(self.actions) <= ACTIONS.keys():
            raise ValueError("请至少勾选一个截图后操作。")
        if not re.fullmatch(r"[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*", self.language):
            raise ValueError("请选择有效的 OCR 语言。")
        used = {}
        for name, text in self.keys().items():
            if text:
                combination = parse_hotkey(text)
                if combination in used:
                    raise ValueError(f"{KEYS[name]}与{used[combination]}的快捷键重复。")
                used[combination] = KEYS[name]

    @classmethod
    def read(cls, data):
        source = QSettings(str(data / "settings.ini"), QSettings.IniFormat)
        defaults = cls()
        result = {}
        for item in fields(cls):
            default = getattr(defaults, item.name)
            if not source.contains(item.name):
                continue
            raw = source.value(item.name)
            if isinstance(default, bool):
                result[item.name] = str(raw).lower() in ("true", "1")
            elif item.name == "actions":
                result[item.name] = (
                    tuple(k for k in ACTIONS if k in str(raw).split("|"))
                    or defaults.actions
                )
            elif item.name == "quality":
                try:
                    result[item.name] = max(1, min(100, int(raw)))
                except (ValueError, TypeError):
                    pass
            else:
                result[item.name] = str(raw or "")
        pref = cls(**result)
        if pref.format not in ("PNG", "JPEG"):
            result.pop("format", None)
        if not re.fullmatch(r"[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*", pref.language):
            result.pop("language", None)
        if not pref.folder:
            result.pop("folder", None)
        try:
            pref.filename()
        except ValueError:
            result.pop("pattern", None)
        return cls(**result)

    def write(self, data):
        self.validate()
        data.mkdir(exist_ok=True, parents=True)
        # Build a complete INI beside the old one. A failed save leaves the old file intact.
        with tempfile.NamedTemporaryFile(dir=data, suffix=".ini", delete=False) as f:
            temp = Path(f.name)
        try:
            dst = QSettings(str(temp), QSettings.IniFormat)
            for item in fields(self):
                value = getattr(self, item.name)
                # Keep the Windows default portable across different users.
                if item.name == "folder" and value == pictures():
                    value = ""
                dst.setValue(
                    item.name, "|".join(value) if isinstance(value, tuple) else value
                )
            dst.sync()
            if dst.status() != QSettings.NoError:
                raise OSError("设置文件写入失败，请检查便携目录权限。")
            del dst
            os.replace(temp, data / "settings.ini")
        finally:
            temp.unlink(missing_ok=True)


def login_command():
    if getattr(sys, "frozen", False):
        args = [sys.executable]
    else:
        python = Path(sys.executable).with_name("pythonw.exe")
        args = [
            str(python if python.exists() else sys.executable),
            str(Path(__file__).resolve().parent.parent / "main.py"),
        ]
    return subprocess.list2cmdline([*args, "--autostart"])


def login_value():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_PATH) as key:
            return winreg.QueryValueEx(key, RUN_NAME)[0]
    except FileNotFoundError:
        return None


def write_login(command):
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER, RUN_PATH, 0, winreg.KEY_SET_VALUE
    ) as key:
        if command is None:
            try:
                winreg.DeleteValue(key, RUN_NAME)
            except FileNotFoundError:
                pass
        else:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, command)


def save_preferences(data, previous, new):
    new.validate()
    changed = False
    if previous.startup or new.startup:
        original = login_value()
        own = login_command()
        desired = own if new.startup else None
        # A portable copy must never silently remove a different copy's startup item.
        if original not in (None, own) and new.startup:
            raise ValueError("已有其他位置的 ImageTool 启动项，请先在原位置关闭自启。")
        if original in (None, own) and original != desired:
            write_login(desired)
            changed = True
    try:
        new.write(data)
    except (OSError, ValueError):
        if changed:
            write_login(original)
        raise
