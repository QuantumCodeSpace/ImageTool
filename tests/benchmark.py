"""Reproducible local JPEG decode and zoom timings. Run separately from pytest."""

import ctypes as C
from pathlib import Path
from statistics import median
from time import perf_counter

from PIL import Image
from PySide6.QtWidgets import QApplication

from imagetool.canvas import Canvas
from imagetool.images import load_image


def memory():
    counts = (C.c_size_t * 10)()
    assert C.windll.psapi.GetProcessMemoryInfo(
        C.c_void_p(-1), C.byref(counts), C.sizeof(counts)
    )
    return round(counts[1] / (1024 * 1024), 1)


p = Path(".tmp/perf.jpg")
p.parent.mkdir(exist_ok=True)
if not p.exists():
    im = Image.linear_gradient("L").resize((6000, 4000)).convert("RGB")
    im.save(p, quality=90)
    del im
app = QApplication([])
canvas = Canvas()
canvas.resize(1200, 800)
canvas.show()
app.processEvents()
start = perf_counter()
pic = load_image(p, True)
duration = perf_counter() - start
canvas.set_image(pic.image, pic.preview, True)
app.processEvents()
frames = []
for i in range(30):
    t = perf_counter()
    canvas.zoom(1.15 if i % 20 < 10 else 1 / 1.15)
    app.processEvents()
    frames.append((perf_counter() - t) * 1000)
print(
    "24MP JPEG",
    p.stat().st_size,
    "bytes; load + preview",
    round(duration * 1000),
    "ms; peak working set",
    memory(),
    "MiB; median zoom",
    round(median(frames), 1),
    "ms; max",
    round(max(frames), 1),
    "ms",
)
