"""Verify or reproduce the offline QR codec from the pinned npm archive, without running any npm code."""
import argparse
import base64
import hashlib
import re
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.7.2"
ARCHIVE = "yovYRuacJBJkG9fWSwcB2bKZhr58c04DpOXguDU+rAAoJZdi6/J3DtlomkKqdd1MutIptIK+kigWmT7LKz8y7A=="
FILES = [
    ("index.js", "qr-code.js", "3e3d38c37ecc5691b1edcc5b0dd6882b78280dc7f2130168bd7df074d1b21e47"),
    (
        "decode.js",
        "../engineering/qr-compare.mjs",
        "9a92906af2ea3490dc99107cdd9d41fa35891aaf2e0e7766440ed4c37fe93ef0",
    ),
    (
        "LICENSE-MIT",
        "qr-license.txt",
        "07a9f887e9215644439b808628b09f8eece932d79130ff563f958f3a1783e684",
    ),
]


ZX_ARCHIVE = (
    "JcAPYEebzxAg739eg3d3x9CQEFFDL/kjeFExjAT976w2ULqdOz5spxSZhi+QC/Ge8vF6Q8jGHhNsjGtoNSeu/Q=="
)
ZX_FILES = [
    (
        "dist/reader/zxing_reader.wasm",
        "zxing_reader.wasm",
        "98354cd653ca45dd875673c34ab4b0e995672f3eda758d6ab79a1ed8b77811f1",
    ),
    (
        "dist/es/share.js",
        "qr-zx-shared.js",
        "871c7d1db3de29a5a134c964b412f8348650e856645043586a9a550f5ca52b09",
    ),
    (
        "dist/es/reader/index.js",
        "qr-zx-reader.js",
        "52d4fd2545732fdcb49879e7b81d6b822b63dbf1135030c8af74369dc67f2828",
    ),
    (
        "LICENSE",
        "qr-zx-license.txt",
        "fb506e4ade12d7a9efa67c9d76a9a28c8e15d347ca49a69e48e29b40b34ad2ab",
    ),
]


def verify(data, digest):
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit("Unexpected QR library contents")


def run(path, archive, files):
    if path:
        if hashlib.sha512(path.read_bytes()).digest() != base64.b64decode(archive):
            raise SystemExit("Unexpected npm tarball integrity")
        with tarfile.open(path, "r:gz") as tgz:
            for name, out, digest in files:
                data = tgz.extractfile("package/" + name).read()
                if name == "decode.js":
                    data = data.replace(b"'./index.js'", b"'../web/qr-code.js'")
                elif name == "dist/es/share.js":
                    data = re.sub(
                        b"\x60https://fastly[^\x60]+\x60",
                        b'new URL("./zxing_reader.wasm", import.meta.url).href',
                        data,
                    )
                elif name == "dist/es/reader/index.js":
                    data = data.replace(b'"../share.js"', b'"./qr-zx-shared.js"')
                verify(data, digest)
                (ROOT / "web" / out).write_bytes(data)
    for _, out, digest in files:
        verify((ROOT / "web" / out).read_bytes(), digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--from-archive", type=Path)
    parser.add_argument("--zx", type=Path)
    args = parser.parse_args()
    run(args.from_archive, ARCHIVE, FILES)
    run(args.zx, ZX_ARCHIVE, ZX_FILES)
    verify(
        (ROOT / "web/qr-zx-notices.txt").read_bytes(),
        "dce0f763f9303d6b886ce10a2e1269bf4d623cec13959822466edbf26d2fe00c",
    )
    print(
        "PASS qr@" + VERSION + ", zxing-wasm@3.1.9 offline assets, regression baseline and licenses"
    )
