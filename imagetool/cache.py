"""Temporary export staging. No source images, OCR or history are cached on disk."""

import os
import re
import tempfile
from pathlib import Path

NAME = re.compile(r"imagetool-[a-z0-9_]{8}\.tmp")


def export_temp(folder, cache):
    # Keep the final rename on one volume. Fall back to the destination when
    # running from a read-only device or exporting to a different drive.
    if cache and cache.drive.lower() == folder.drive.lower():
        try:
            if not cache.is_symlink() and not cache.is_junction():
                cache.mkdir(exist_ok=True, parents=True)
                if cache.stat().st_dev == folder.stat().st_dev:
                    return tempfile.NamedTemporaryFile(
                        dir=cache, prefix="imagetool-", suffix=".tmp", delete=False
                    )
        except OSError:
            pass
    return tempfile.NamedTemporaryFile(
        dir=folder, prefix=".imagetool-", suffix=".tmp", delete=False
    )


def cache_files(cache):
    if not cache.is_dir() or cache.is_symlink() or cache.is_junction():
        return
    with os.scandir(cache) as entries:
        for entry in entries:
            if NAME.fullmatch(entry.name) and entry.is_file(follow_symlinks=False):
                yield Path(entry.path)


def size_label(n):
    for unit in ("B", "KiB", "MiB", "GiB"):
        if n < 1024 or unit == "GiB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024


def clear_cache(cache):
    skipped = 0
    for p in cache_files(cache):
        try:
            p.unlink(missing_ok=True)
        except OSError:
            skipped += 1
    return skipped
