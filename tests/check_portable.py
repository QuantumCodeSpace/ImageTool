"""Verify the extracted app including actual foreground document load and clean exit."""

import ctypes as c
import os
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes as wt
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

user = c.windll.user32
enum = c.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def launch(exe, image):
    # Only query and close the main window belonging to this test process.
    process = subprocess.Popen([str(exe), str(image)], cwd=exe.parent)
    matches = []

    @enum
    def check(hwnd, _):
        owner = wt.DWORD()
        handle = wt.HWND(hwnd)
        user.GetWindowThreadProcessId(handle, c.byref(owner))
        if owner.value == process.pid and user.IsWindowVisible(handle):
            buf = c.create_unicode_buffer(200)
            user.GetWindowTextW(handle, buf, 200)
            if image.name in buf.value and "ImageTool" in buf.value:
                matches.append(handle)
        return True

    try:
        end = time.monotonic() + 20
        while time.monotonic() < end and not matches and process.poll() is None:
            user.EnumWindows(check, 0)
            time.sleep(0.08)
        assert matches, "Document did not open"
        time.sleep(0.28)
        assert user.PostMessageW(matches[0], 0x10, 0, 0)
        assert process.wait(10) == 0
        print("open + close", image.suffix, "OK")
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(10)


def check_app(exe, root):
    result = subprocess.run(
        [str(exe), "--self-test"], cwd=root, timeout=100, check=False
    )
    print("EXE --self-test", result.returncode)
    assert result.returncode == 0
    for ext in ("jpg", "gif", "avif", "heic"):
        image = root / ("样图." + ext)
        if ext == "heic":
            image.write_bytes(Path("assets/check.heic").read_bytes())
        else:
            im = Image.new("RGB", (300, 200), "#2684ef")
            if ext == "gif":
                im.save(
                    image,
                    save_all=True,
                    append_images=[Image.new("RGB", im.size, "#236f9d")],
                    loop=0,
                    duration=100,
                )
            else:
                im.save(image)
        launch(exe, image)
    assert not (exe.parent / "data").exists()


if __name__ == "__main__":
    artifact = Path(sys.argv[1]).resolve()
    os.environ["TMP"] = os.environ["TEMP"] = str(Path(".tmp").resolve())
    with tempfile.TemporaryDirectory(
        dir=Path(".tmp").resolve(), prefix="解压 测试-"
    ) as tmp:
        root = Path(tmp)
        if artifact.suffix == ".zip":
            with ZipFile(artifact) as z:
                assert not z.testzip()
                z.extractall(root)
            artifact = root / "ImageTool" / "ImageTool.exe"
        check_app(artifact, root)
    print("All portable checks passed")
