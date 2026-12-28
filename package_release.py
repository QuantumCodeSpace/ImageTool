"""Package the onedir build, check contents and generate SHA-256 checksums."""

import hashlib
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from imagetool import VERSION

root = Path(__file__).resolve().parent
dist = root / "dist" / VERSION / "ImageTool"
out = root / "release"
out.mkdir(exist_ok=True)
if (dist / "data").exists():
    raise SystemExit("Do not package local settings. Start from a clean build.")
for doc in ("README.md", "TEST_REPORT.md"):
    shutil.copy2(root / doc, dist / doc)
exe = dist / "ImageTool.exe"
assert exe.is_file() and (dist / "_internal/python312.dll").exists()
archive = out / f"ImageTool-{VERSION}-win-x64.zip"
with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=6) as z:
    for path in sorted(dist.rglob("*")):
        if path.is_file():
            if path.relative_to(dist).parts[0] not in {
                "_internal",
                "ImageTool.exe",
                "licenses",
                "README.md",
                "TEST_REPORT.md",
            }:
                raise ValueError("Unexpected file in portable folder")
            z.write(path, path.relative_to(dist.parent))
with ZipFile(archive) as z:
    assert z.testzip() is None
    for f in [
        "ImageTool.exe",
        "README.md",
        "TEST_REPORT.md",
        "licenses/Pillow.txt",
        "_internal/python312.dll",
        "_internal/assets/check.heic",
    ]:
        assert z.read("ImageTool/" + f) == (dist / f).read_bytes()
    assert not any(name.startswith("ImageTool/data/") for name in z.namelist())
    print(len(z.namelist()), "files", archive.stat().st_size, "bytes, verified")
sums = []
for p in [archive, exe]:
    with p.open("rb") as f:
        sums.append(f"{hashlib.file_digest(f, 'sha256').hexdigest()}  {p.name}\n")
(out / f"SHA256SUMS-{VERSION}.txt").write_text("".join(sums), encoding="ascii")
