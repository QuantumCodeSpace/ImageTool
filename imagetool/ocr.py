"""Windows Runtime OCR, no downloads, no temporary photos."""

import io
import re

from PySide6.QtCore import Qt

from .images import to_pil
from .system import windows_codec

WINRT = r"""
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime]
    $null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
    $null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
    $null = [Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]
    $async = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation' + [char]96 + '1'
    } | Select-Object -First 1
    function Await-Operation($operation, $type) {
        $task = $async.MakeGenericMethod($type).Invoke($null, @($operation))
        $task.GetAwaiter().GetResult()
    }
    $random = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
    $stream = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForWrite($random)
    $buffer.CopyTo($stream)
    $stream.Flush()
    $random.Seek(0)
    $decoder = Await-Operation ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($random)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bmp = Await-Operation ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $allLanguages = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages
    $language = $allLanguages | Where-Object { $_.LanguageTag -like 'LANGUAGE*' } | Select-Object -First 1
    if (!$language -and FALLBACK) { $language = $allLanguages | Select-Object -First 1 }
    if (!$language) { throw 'No matching language' }
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($language)
    $result = Await-Operation ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
    $lines = foreach ($line in $result.Lines) { $line.Text }
    $bytes = [Text.Encoding]::UTF8.GetBytes([string]($lines -join [Environment]::NewLine))
    $outStream.Write($bytes,0,$bytes.Length)
"""


def languages():
    query = r"""
    $packs = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]::AvailableRecognizerLanguages
    $bytes = [Text.Encoding]::UTF8.GetBytes([string]($packs.LanguageTag -join ','))
    $outStream.Write($bytes,0,$bytes.Length)
"""
    try:
        output = windows_codec(query, b"", "无法获取系统语言", timeout=5).decode("utf8")
    except ValueError:
        return []
    return [
        tag
        for tag in output.split(",")
        if re.fullmatch(r"[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*", tag)
    ]


def recognize(q, language="auto"):
    if isinstance(language, bool):
        language = "en" if language else "auto"
    if not re.fullmatch(r"[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*", language):
        raise ValueError("OCR 语言无效")
    if max(q.width(), q.height()) > 4000:
        q = q.scaled(4000, 4000, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    elif max(q.width(), q.height()) < 1200:
        q = q.scaled(q.size() * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    im = to_pil(q)
    from PIL import Image

    bg = Image.new("RGB", im.size, "white")
    bg.paste(im, mask=im.getchannel("A"))
    data = io.BytesIO()
    bg.save(data, "PNG", compress_level=1)
    code = WINRT.replace("LANGUAGE", "zh" if language == "auto" else language).replace(
        "FALLBACK", "$true" if language == "auto" else "$false"
    )
    message = "离线 OCR 不可用。请检查 Windows OCR 语言包和 Windows PowerShell 5.1，或尝试裁剪后重试。"
    text = (
        windows_codec(code, data.getvalue(), message, timeout=60).decode("utf8").strip()
    )
    if not text:
        raise ValueError("没有识别到文字。可尝试裁剪文字区域、提高对比度或切换语言。")
    return re.sub(r"(?<=[\u3400-\u9fff]) +(?=[\u3400-\u9fff])", "", text)
