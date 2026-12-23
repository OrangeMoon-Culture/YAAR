"""Hermetic configuration for the YAAR boards with Zephyr, GNU Arm and MCUboot.
The key is supplied by the operator or generated only under the ignored development tree.
"""
import argparse, sys, os, shutil, subprocess, hashlib, json, re, struct
from intelhex import IntelHex
from pathlib import Path

ROOT = Path(__file__).absolute().parents[1]
sys.path.insert(0, str(ROOT))
from client.models import HARDWARE, IMAGE_TAGS, key_name

FW = ROOT / "firmware"
WORK = ROOT / ".work"
OUT = WORK / "firmware"
Z = Path(os.environ.get("ZEPHYR_BASE", WORK / "z/zephyr")).absolute()
MCU = Z.parent / "bootloader/mcuboot"
ARM = Path(os.environ.get("GNUARMEMB_TOOLCHAIN_PATH", WORK / "tools/arm")).absolute()
MODULES = [
    "hal/cmsis",
    "hal/cmsis_6",
    "hal/nordic",
    "crypto/mbedtls",
    "crypto/tf-psa-crypto",
    "lib/picolibc",
    "lib/zcbor",
    "debug/segger",
]
PYTHON = Path(sys.executable)
imgtool = MCU / "scripts/imgtool.py"
env = {
    **os.environ,
    "PYTHONUTF8": "1",
    "ZEPHYR_BASE": Z.as_posix(),
    "ZEPHYR_TOOLCHAIN_VARIANT": "gnuarmemb",
    "GNUARMEMB_TOOLCHAIN_PATH": ARM.as_posix(),
    "PATH": str(PYTHON.parent) + os.pathsep + str(ARM / "bin") + os.pathsep + os.environ["PATH"],
}


def run(*cmd, cwd=ROOT):
    exe = shutil.which(str(cmd[0]), path=env["PATH"]) or str(cmd[0])
    ret = subprocess.run([exe, *map(str, cmd[1:])], env=env, cwd=cwd)
    if ret.returncode:
        raise SystemExit(f"{exe} returned {ret.returncode}")


def signing(model, args):
    if args.keys:
        key = args.keys.absolute() / key_name(model)
        if not key.is_file():
            raise SystemExit("No board signing key at " + str(key))
    elif args.dev:
        key = WORK / "signing-dev" / key_name(model)
        key.parent.mkdir(exist_ok=True, parents=True)
        if not key.exists():
            run(PYTHON, imgtool, "keygen", "-k", key, "-t", "ecdsa-p256")
    else:
        raise SystemExit(
            "Specify --keys <private directory> or --dev for disposable prototyping keys"
        )
    return key


def configure(model, args, boot, key):
    board = "yaar_" + model.lower()
    dest = OUT / model / ("boot" if boot else "app")
    src = MCU / "boot/zephyr" if boot else FW / "app"
    dest.mkdir(parents=True, exist_ok=True)
    extra = ["-DBUILD_VERSION=yaar-zephyr-4.4.3"]
    modules = [MCU] + [Z.parent / "modules" / mod for mod in MODULES]
    conf = dest.parent / ("key.conf" if boot else "sign.conf")
    if boot:
        text = f'CONFIG_BOOT_SIGNATURE_KEY_FILE="{key.as_posix()}"\n'
        extra += ["-DCONF_FILE=" + (FW / "boot.conf").as_posix() + ";" + conf.as_posix()]
    else:
        text = (
            f'CONFIG_MCUBOOT_SIGNATURE_KEY_FILE="{key.as_posix()}"\n'
            f'CONFIG_MCUBOOT_IMGTOOL_SIGN_VERSION="{args.version}"\n'
            f'CONFIG_MCUBOOT_EXTRA_IMGTOOL_ARGS="--custom-tlv 0xa0 {IMAGE_TAGS[model]}"\n'
        )
        extra += [
            "-DEXTRA_CONF_FILE=" + conf.as_posix(),
            "-DYAAR_VERSION=" + args.version,
            "-DIMGTOOL=" + imgtool.as_posix(),
        ]
    changed = not conf.exists() or conf.read_text("utf8") != text
    if changed:
        conf.write_text(text, encoding="utf8")
    if os.environ.get("YAAR_TRACE"):
        extra += ["--trace-expand", "--trace-redirect=" + (WORK / "trace-cmake.txt").as_posix()]
    if changed or not args.incremental or not (dest / "build.ninja").exists():
        run(
            "cmake",
            "-S",
            src,
            "-B",
            dest,
            "-G",
            "Ninja",
            "-DBOARD=" + board,
            "-DBOARD_ROOT=" + FW.as_posix(),
            "-DPython3_EXECUTABLE=" + PYTHON.as_posix(),
            "-DZEPHYR_MODULES=" + ";".join(m.as_posix() for m in modules),
            "-DUSER_CACHE_DIR=" + (WORK / "zephyr-cache").as_posix(),
            *extra,
        )
    run("cmake", "--build", dest, "--parallel", args.jobs)
    return dest / "zephyr"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def pack(model, args, key):
    boot = OUT / model / "boot/zephyr"
    app = OUT / model / "app/zephyr"
    blob = (app / "zephyr.signed.bin").read_bytes()
    require(512 < len(blob) <= 0x61000, "signed image will not fit")
    run(PYTHON, imgtool, "verify", "-k", key, app / "zephyr.signed.bin")
    require(struct.unpack_from("<I", blob)[0] == 0x96F3B83D, "unexpected MCUboot magic")
    require(struct.unpack_from("<HH", blob, 8) == (512, 16), "invalid signed metadata")
    require(
        tuple(map(int, args.version.split("."))) == struct.unpack_from("<BBH", blob, 20),
        "wrong version",
    )
    tail = 512 + struct.unpack_from("<I", blob, 12)[0]
    require(
        blob[tail : tail + 16] == struct.pack("<HHHH", 0x6908, 16, 0xA0, 8) + IMAGE_TAGS[model].encode(),
        "model not covered by signature",
    )
    pub = bytes(
        int(x, 16)
        for x in re.findall(r"0x([a-fA-F0-9]{2})", (boot / "autogen-pubkey.c").read_text())
    )
    raw = (boot / "zephyr.bin").read_bytes()
    require(
        len(pub) == 91 and pub in raw and hashlib.sha256(pub).digest() in blob[tail + 16 :],
        "application key differs from MCUboot",
    )
    require(len(raw) <= 0x10000, "boot partition overflow")
    merged = IntelHex(str(boot / "zephyr.hex"))
    require(merged.minaddr() == 0 and merged.maxaddr() < 0x10000, "unexpected boot address")
    merged.puts(0x10000, blob)
    require(merged.maxaddr() < 0x71000, "factory image overlaps trailer")
    # P0.18 is reached by module pad 26. Preconfigure nRESET in both
    # UICR words so protection does not depend on the first software boot.
    merged.puts(0x10001200, struct.pack("<II", 18, 18))
    sub = WORK / "images" / args.version / model
    sub.mkdir(parents=True, exist_ok=True)
    merged.write_hex_file(str(sub / "factory.hex"))
    (sub / "update.bin").write_bytes(blob)
    (sub / "public.der").write_bytes(pub)
    meta = dict(
        schema=1,
        model=model,
        hardware=HARDWARE[model],
        version=args.version,
        provisioned=False,
        development_key=bool(args.dev),
        boot_bytes=len(raw),
        application_bytes=len(blob),
        update_sha256=digest(blob),
        nreset="P0.18",
        factory_sha256=digest((sub / "factory.hex").read_bytes()),
        boot_sha256=digest(raw),
        public_sha256=digest(pub),
        zephyr="4.4.3",
    )
    (sub / "manifest.json").write_bytes(
        (json.dumps(meta, indent=2, sort_keys=True) + "\n").encode()
    )
    print("PASS", model, args.version, "signed and verified, blank owner page,", len(blob), "bytes")


def build(model, args):
    key = signing(model, args)
    if args.only != "app":
        configure(model, args, True, key)
    if args.only != "boot":
        configure(model, args, False, key)
    if args.only is None:
        pack(model, args, key)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", action="store_true")
    ap.add_argument(
        "--incremental",
        action="store_true",
        help="Reuse the configured build folder (same toolchain and key)",
    )
    ap.add_argument("--keys", type=Path)
    ap.add_argument("--only", choices=["app", "boot"])
    ap.add_argument("--jobs", default="8")
    ap.add_argument("--version", default=(FW / "release.txt").read_text("ascii").strip())
    ap.add_argument("boards", nargs="*")
    args = ap.parse_args()
    if bool(args.keys) == args.dev:
        ap.error("Choose one of --keys or --dev")
    if (
        not re.fullmatch(
            r"(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})", args.version
        )
        or max(map(int, args.version.split("."))) > 255
    ):
        ap.error("Firmware version needs three decimal numbers between 0 and 255")
    for name in args.boards or HARDWARE:
        if name not in HARDWARE:
            ap.error("unknown board")
        build(name, args)
