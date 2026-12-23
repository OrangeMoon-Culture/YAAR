"""Validate the locally trusted firmware bundle and make one private SWD image.

This program does not connect to a probe or program any physical device. The
output includes a factory secret and must never be published or used twice.
"""
import argparse
import binascii
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import struct
import sys
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils
from cryptography.exceptions import InvalidSignature
from intelhex import IntelHex
import segno

ROOT = Path(__file__).absolute().parents[1]
sys.path.insert(0, str(ROOT))
from client.models import HARDWARE, IDS as MODELS, IMAGE_TAGS

OWNER_PAGE = 0xFF000
PSELRESET = 0x10001200
PIN_PAIR = struct.pack("<II", 18, 18)


def check(value, reason):
    if not value:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def validate(folder):
    meta = json.loads((folder / "manifest.json").read_text("utf8"))
    model = meta["model"]
    check(
        model in MODELS
        and meta["schema"] == 1
        and meta["provisioned"] is False
        and meta.get("hardware") == HARDWARE[model],
        "wrong factory manifest",
    )
    payload = (folder / "update.bin").read_bytes()
    public = (folder / "public.der").read_bytes()
    factory = (folder / "factory.hex").read_bytes()
    for data, key in [(public, "public"), (factory, "factory"), (payload, "update")]:
        check(sha(data) == meta[key + "_sha256"], key + " digest mismatch")
    check(len(public) == 91 and 512 < len(payload) <= 0x61000, "size out of range")
    check(len(payload) == meta["application_bytes"], "image size mismatch")
    check(
        struct.unpack_from("<IIHH", payload) == (0x96F3B83D, 0, 512, 16),
        "not a supported signed image",
    )
    app_len = struct.unpack_from("<I", payload, 12)[0]
    check(
        ".".join(map(str, struct.unpack_from("<BBH", payload, 20))) == meta["version"],
        "wrong version",
    )
    tag = 512 + app_len
    check(
        payload[tag : tag + 16]
        == struct.pack("<HHHH8s", 0x6908, 16, 0xA0, 8, IMAGE_TAGS[model].encode()),
        "wrong model tag",
    )
    end = tag + 16
    magic, total = struct.unpack_from("<HH", payload, end)
    check(magic == 0x6907 and total == len(payload) - end, "truncated metadata")
    tlvs = {}
    off = end + 4
    while off < len(payload):
        kind, n = struct.unpack_from("<HH", payload, off)
        off += 4
        check(kind not in tlvs and n <= len(payload) - off, "invalid metadata")
        tlvs[kind] = payload[off : off + n]
        off += n
    digest = hashlib.sha256(payload[:end]).digest()
    check(
        set(tlvs) == {1, 16, 34}
        and tlvs[16] == digest
        and tlvs[1] == hashlib.sha256(public).digest(),
        "wrong image digest",
    )
    key = serialization.load_der_public_key(public)
    check(
        isinstance(key, ec.EllipticCurvePublicKey) and isinstance(key.curve, ec.SECP256R1),
        "wrong key type",
    )
    key.verify(tlvs[34], digest, ec.ECDSA(utils.Prehashed(hashes.SHA256())))
    hexfile = IntelHex(io.StringIO(factory.decode("ascii")))
    b = meta["boot_bytes"]
    check(
        0 < b <= 65536 and hexfile.segments() == [
            (0, b), (0x10000, 0x10000 + len(payload)), (PSELRESET, PSELRESET+8)
        ],
        "unexpected HEX layout",
    )
    check(meta.get("nreset") == "P0.18" and hexfile.gets(PSELRESET, 8) == PIN_PAIR, "nRESET mapping mismatch")
    boot = hexfile.gets(0, b)
    check(sha(boot) == meta["boot_sha256"] and public in boot, "boot/public key mismatch")
    check(hexfile.gets(0x10000, len(payload)) == payload, "application mismatch")
    return meta, hexfile


def private(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())


def issue(folder, out):
    meta, hexfile = validate(folder)
    model = meta["model"]
    key = secrets.token_bytes(16)
    serial = model + "-" + secrets.token_hex(5).upper()
    data = key + b"YAAR" + bytes((1, MODELS[model], 0, 0))
    record = data + struct.pack("<I", binascii.crc32(data))
    hexfile.puts(OWNER_PAGE, record)
    dst = out / serial
    dst.mkdir(exist_ok=False, parents=True, mode=0o700)
    owner = dict(model=model, owner=key.hex(), serial=serial, schema=1)
    private(dst / "owner.json", (json.dumps(owner, indent=2) + "\n").encode())
    buf = io.BytesIO()
    segno.make_qr("YAAR1:" + model + ":" + key.hex().upper(), error="Q").save(
        buf, kind="png", scale=9
    )
    private(dst / "owner.png", buf.getvalue())
    image = io.StringIO()
    hexfile.write_hex_file(image)
    private(dst / "unit.hex", image.getvalue().encode("ascii"))
    verify = IntelHex(str(dst / "unit.hex"))
    check(verify.gets(OWNER_PAGE, len(record)) == record, "provisioning readback failed")
    check(verify.gets(PSELRESET,8) == PIN_PAIR, "provisioned nRESET mismatch")
    return dst


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="生成一块设备的私密烧录文件和归属码，不连接实体烧录器")
    ap.add_argument("bundle", type=Path, help="包含 manifest.json 的固件目录")
    ap.add_argument("--verify", action="store_true", help="只验证固件包，不生成归属码")
    args = ap.parse_args()
    try:
        if args.verify:
            meta, _ = validate(args.bundle)
            print(meta["model"], meta["version"], "验签和地址检查通过")
        else:
            path = issue(args.bundle, ROOT / ".work/units")
            print("本地私密文件已生成", path)
            print("仅可用于一块板。请把 owner.json 和 owner.png 私下交给该设备持有人。")
    except (ValueError, KeyError, OSError, InvalidSignature, struct.error) as exc:
        sys.exit("固件包验证失败 " + str(exc))
