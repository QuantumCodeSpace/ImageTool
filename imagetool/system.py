"""Local Windows codecs. Pipe data in memory, never pass paths to a command."""

import base64
import os
import subprocess
from pathlib import Path

PREAMBLE = r"""
$ErrorActionPreference = 'Stop'
try {
    $inputStream = [Console]::OpenStandardInput()
    $buffer = New-Object IO.MemoryStream
    $inputStream.CopyTo($buffer)
    $buffer.Position = 0
    $outStream = [Console]::OpenStandardOutput()
"""
END = r"""
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
"""


def windows_codec(script, data, message, timeout=40):
    shell = (
        Path(os.environ["SystemRoot"])
        / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    code = base64.b64encode((PREAMBLE + script + END).encode("utf-16le")).decode(
        "ascii"
    )
    try:
        proc = subprocess.run(
            [
                str(shell),
                "-NoLogo",
                "-NonInteractive",
                "-NoProfile",
                "-EncodedCommand",
                code,
            ],
            input=data,
            capture_output=True,
            check=False,
            timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(message) from exc
    if proc.returncode:
        raise ValueError(message)
    return proc.stdout


def heic_png(data):
    return windows_codec(
        r"""
    Add-Type -AssemblyName PresentationCore
    $dec = [Windows.Media.Imaging.BitmapDecoder]::Create($buffer,
        [Windows.Media.Imaging.BitmapCreateOptions]::IgnoreColorProfile,
        [Windows.Media.Imaging.BitmapCacheOption]::OnDemand)
    $first = $dec.Frames[0]
    if ([long]$first.PixelWidth * $first.PixelHeight -gt 80000000) { throw 'size' }
    $enc = New-Object Windows.Media.Imaging.PngBitmapEncoder
    $enc.Frames.Add($first)
    $png = New-Object IO.MemoryStream
    $enc.Save($png)
    $png.WriteTo($outStream)
""",
        data,
        "HEIC 解码失败。需要 Windows HEIF 图像扩展、对应的 HEVC 解码器及 Windows PowerShell。",
    )
