"""Fetch the exact GitHub source archives and (optionally) Windows Arm toolchain.

No global SDK install or ambient PATH changes. Only previously verified archives
are extracted. For CI or an offline cache, put the archives into --cache first.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen
import zipfile

ROOT = Path(__file__).absolute().parents[1]
DEFAULT_CACHE = ROOT / ".work/tools"
LOCK = json.loads(Path(__file__).with_name("deps.lock.json").read_bytes())


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as source:
        for data in iter(lambda: source.read(1024 * 1024), b""):
            h.update(data)
    return h.hexdigest()


def local(item, cache, offline):
    file = cache / item["archive"]
    if file.is_file():
        if sha(file) != item["sha256"]:
            raise ValueError(f"Checksum mismatch, inspect manually: {file}")
        return file
    if offline:
        raise FileNotFoundError(file)
    file.parent.mkdir(parents=True, exist_ok=True)
    req = Request(
        item["url"], headers={"User-Agent": "YAAR-sdk-bootstrap/1", "Accept-Encoding": "identity"}
    )
    temp = None
    try:
        with urlopen(req, timeout=120) as response, NamedTemporaryFile(
            dir=file.parent, delete=False
        ) as dst:
            temp = Path(dst.name)
            if response.status != 200:
                raise IOError("Partial or unexpected response")
            shutil.copyfileobj(response, dst)
        if sha(temp) != item["sha256"]:
            raise ValueError("Unverified download: " + item["archive"])
        temp.replace(file)
        return file
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def install(item, source, base):
    dest = base / item["path"]
    sentinel = dest / ".yaar-archive"
    if sentinel.is_file() and sentinel.read_text().strip() == item["sha256"]:
        return
    if dest.exists() and any(dest.iterdir()):
        raise FileExistsError(f"Will not overwrite existing SDK checkout {dest}")
    dest.mkdir(parents=True, exist_ok=True)

    def member(relative, stream, mode):
        if (
            ".." in relative.split("/")
            or "\\" in relative
            or ":" in relative
            or relative.startswith("/")
        ):
            raise ValueError(relative)
        out = dest / relative
        if not out.resolve().is_relative_to(dest.resolve()):
            raise ValueError(relative)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("xb") as file:
            shutil.copyfileobj(stream, file)
        if os.name != "nt" and mode & 0o111:
            out.chmod(0o755)

    if source.suffix == ".zip":
        with zipfile.ZipFile(source) as archive:
            for p in archive.infolist():
                if not p.is_dir():
                    with archive.open(p) as f:
                        member(p.filename, f, 0)
    else:
        with tarfile.open(source, "r|gz") as archive:
            for p in archive:
                if p.isfile() and "/" in p.name:
                    with archive.extractfile(p) as f:
                        member(p.name.split("/", 1)[1], f, p.mode)
    sentinel.write_text(item["sha256"] + "\n", encoding="ascii")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    ap.add_argument("--base", type=Path, default=ROOT / ".work")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--verify-only", action="store_true")
    ap.add_argument("--arm-windows", action="store_true")
    args = ap.parse_args()
    for item in LOCK:
        if item["path"] == "tools/arm" and not args.arm_windows:
            continue
        print(item["archive"], flush=True)
        src = local(item, args.cache, args.offline)
        if not args.verify_only:
            install(item, src, args.base)
    print("All selected SDK archives verified")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
