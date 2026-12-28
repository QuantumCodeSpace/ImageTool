"""All edit operations return new images. Display, crop and sampling share pixel coordinates."""

import ctypes
import io
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from math import hypot
from pathlib import Path

from PIL import ExifTags, Image, ImageEnhance, ImageOps
from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QImageReader,
    QPainter,
    QPen,
    QPolygonF,
    QTransform,
)
from PySide6.QtSvg import QSvgRenderer, QtSvg

from .cache import export_temp
from .system import heic_png

EXTS = {
    "jpg",
    "jpeg",
    "jfif",
    "jpe",
    "png",
    "apng",
    "webp",
    "bmp",
    "dib",
    "gif",
    "tif",
    "tiff",
    "ico",
    "heic",
    "heif",
    "avif",
    "svg",
}
FORMATS = {
    "PNG": "png",
    "JPEG": "jpg",
    "WebP": "webp",
    "AVIF": "avif",
    "TIFF": "tif",
    "BMP": "bmp",
    "GIF": "gif",
    "ICO": "ico",
}
LIMIT = 80_000_000
ARGB = QImage.Format.Format_ARGB32


def local(path):
    path = Path(path).absolute()
    if (
        str(path).startswith("\\\\")
        or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) == 4
    ):
        raise ValueError("离线模式仅支持本地路径")
    return path


def folder_images(folder):
    def key(p):
        return [
            int(x) if x.isdecimal() and len(x) < 20 else x
            for x in re.split(r"(\d+)", p.name.casefold())
        ]

    return sorted(
        (
            p
            for p in local(folder).iterdir()
            if p.suffix[1:].lower() in EXTS and p.is_file()
        ),
        key=key,
    )


def size_ok(w, h):
    if min(w, h) < 1 or max(w, h) > 65535 or w * h > LIMIT:
        raise ValueError("图像尺寸超限，最多 8000 万像素，单边不超过 65535 像素")


def to_qimage(im):
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGBA")
    fmt = "BGRA" if im.mode == "RGBA" else "BGRX"
    raw = im.tobytes("raw", fmt)
    return QImage(
        raw,
        im.width,
        im.height,
        im.width * 4,
        ARGB if fmt == "BGRA" else QImage.Format_RGB32,
    ).copy()


def to_pil(q):
    if q.format() not in (ARGB, QImage.Format_RGB32):
        q = q.convertToFormat(ARGB)
    if q.format() == QImage.Format_RGB32:
        return Image.frombytes(
            "RGB", (q.width(), q.height()), q.constBits(), "raw", "BGRX"
        ).convert("RGBA")
    return Image.frombytes(
        "RGBA", (q.width(), q.height()), q.constBits(), "raw", "BGRA"
    )


def read_svg(raw):
    if len(raw) > 16_000_000 or b"<!ENTITY" in raw.upper():
        raise ValueError("SVG 太大或含外部实体")
    root = ET.fromstring(raw)
    for node in root.iter():
        if node.tag.rsplit("}", 1)[-1] in ("image", "script", "foreignObject"):
            raise ValueError("仅支持不含外部资源或嵌入图像的矢量 SVG")
        for k, v in node.attrib.items():
            if k.rsplit("}", 1)[-1] == "href" and not v.strip().startswith("#"):
                raise ValueError("SVG 含外部引用")
    renderer = QSvgRenderer()
    renderer.setOptions(
        QtSvg.Option.DisableSMILAnimations | QtSvg.Option.DisableCSSAnimations
    )
    if not renderer.load(raw):
        raise ValueError("无法解析 SVG")
    size = renderer.defaultSize()
    size_ok(size.width(), size.height())
    image = QImage(size, ARGB)
    image.fill(Qt.transparent)
    with QPainter(image) as p:
        renderer.render(p)
    return image


def details(im):
    result = []
    try:
        tags = im.getexif()
        fields = dict(tags)
        if 34665 in tags:
            fields.update(tags.get_ifd(34665))
        if 34853 in tags:
            for code, value in tags.get_ifd(34853).items():
                result.append(
                    f"{ExifTags.GPSTAGS.get(code, code)}   {str(value)[:250]}"
                )
        for code, value in fields.items():
            if not isinstance(value, bytes) and code not in (34665, 34853):
                result.append(f"{ExifTags.TAGS.get(code, code)}   {str(value)[:500]}")
    except Exception:  # noqa: BLE001
        result.append("部分 EXIF 无法解析")
    return "\n".join(result) or "没有可读的 EXIF 信息"


@dataclass
class Picture:
    image: QImage
    info: str = ""
    animated: bool = False
    preview: QImage | None = None


def preview(q):
    if max(q.width(), q.height()) > 2600:
        return q.scaled(1920, 1920, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return None


def load_image(path, viewing=False):
    path = local(path)
    ext = path.suffix.lower()
    if ext == ".svg":
        q = read_svg(path.read_bytes())
        result = Picture(q, "SVG · 按默认尺寸栅格化")
    else:
        heic = ext in (".heic", ".heif")
        with Image.open(
            io.BytesIO(heic_png(path.read_bytes())) if heic else path
        ) as im:
            size_ok(*im.size)
            info = details(im) if viewing else ""
            animated = im.format == "GIF" and im.is_animated
            # Decode common photographs straight into a Qt buffer. Skip the
            # extra full-resolution Python bytes and Pillow pixel copies.
            q = QImage()
            if im.format == "JPEG" and im.mode == "RGB" and not heic:
                reader = QImageReader(str(path), b"jpg")
                reader.setAutoTransform(True)
                q = reader.read()
            if q.isNull():
                ImageOps.exif_transpose(im, in_place=True)
                q = to_qimage(im)
            result = Picture(q, info, animated)
    if q.isNull():
        raise ValueError("图像解码失败")
    if viewing:
        result.preview = preview(q)
    return result


def encode(q, stream, fmt, quality):
    im = to_pil(q)
    opts = {}
    if fmt in ("JPEG", "BMP"):
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.getchannel("A"))
        im = bg
    if fmt in ("JPEG", "WebP", "AVIF"):
        opts["quality"] = quality
    if fmt == "AVIF":
        opts.update(speed=7, max_threads=4)
    if fmt == "PNG":
        opts["compress_level"] = 6
    if fmt == "TIFF":
        opts["compression"] = "tiff_deflate"
    if fmt == "ICO":
        size = min(256, max(im.size))
        im.thumbnail((size, size), Image.Resampling.LANCZOS)
        icon = Image.new("RGBA", (size, size))
        icon.paste(im, ((size - im.width) // 2, (size - im.height) // 2))
        im = icon
        opts["sizes"] = [
            (n, n) for n in sorted({16, 24, 32, 48, 64, 128, size}) if n <= size
        ]
    im.save(stream, format=fmt.upper(), **opts)


def write_image(q, path, fmt, quality=90, overwrite=False, unique=False, cache=None):
    """Encode fully, then move on the same volume. Windows rename refuses collisions."""
    path = local(path)
    tmp = export_temp(path.parent, cache)
    name = Path(tmp.name)
    try:
        with tmp:
            encode(q, tmp, fmt, quality)
        if overwrite:
            os.replace(name, path)
            return path
        candidate = path
        index = 1
        while True:
            try:
                name.rename(candidate)
                return candidate
            except FileExistsError:
                if not unique:
                    raise
                candidate = path.with_name(f"{path.stem} ({index}){path.suffix}")
                index += 1
    finally:
        name.unlink(missing_ok=True)


def resize(q, w, h, fit=False):
    size_ok(w, h)
    return q.scaled(
        w,
        h,
        Qt.KeepAspectRatio if fit else Qt.IgnoreAspectRatio,
        Qt.SmoothTransformation,
    )


def tone(q, values):
    im = to_pil(q)
    for op, v in zip(
        (ImageEnhance.Brightness, ImageEnhance.Contrast, ImageEnhance.Color), values
    ):
        if v != 100:
            im = op(im).enhance(v / 100)
    return to_qimage(im)


def rotate(q, degrees):
    return q.transformed(QTransform().rotate(degrees))


def shape(p, mode, a, b, color, width):
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if mode == "rect":
        p.drawRect(QRectF(a, b).normalized())
    if mode == "arrow":
        d = QPointF(b - a)
        length = hypot(d.x(), d.y())
        if length < 1:
            return
        d *= min(5 * width + 5, length * 0.55) / length
        perp = QPointF(-d.y(), d.x()) * 0.44
        tip = QPointF(b)
        p.drawLine(QPointF(a), tip - d * 0.72)
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawPolygon(QPolygonF([tip, tip - d + perp, tip - d - perp]))


def annotate(q, mode, a, b, color, width, text="", font_size=32):
    rect = QRect(a, b).normalized().intersected(q.rect())
    if mode == "crop":
        return q.copy(rect)
    out = q.convertToFormat(ARGB)
    with QPainter(out) as p:
        if mode == "mosaic":
            block = max(5, width * 4)
            tile = q.copy(rect).scaled(
                max(1, rect.width() // block), max(1, rect.height() // block)
            )
            p.setCompositionMode(QPainter.CompositionMode_Source)
            p.drawImage(rect, tile)
        elif mode == "text":
            font = QFont("Microsoft YaHei UI")
            font.setPixelSize(font_size)
            font.setWeight(QFont.DemiBold)
            p.setFont(font)
            p.setPen(QColor(color))
            p.drawText(
                QRect(a, q.rect().bottomRight()), Qt.AlignLeft | Qt.AlignTop, text
            )
        else:
            shape(p, mode, a, b, QColor(color), width)
    return out
