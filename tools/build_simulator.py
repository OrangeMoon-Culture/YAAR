"""Build the optional browser bench with Zig 0.14.1 and pinned MCUboot TinyCrypt."""
from pathlib import Path
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys

ROOT = Path(__file__).absolute().parents[1]
Z = Path(os.environ.get("ZEPHYR_BASE", ROOT / ".work/z/zephyr"))
TC = Z.parent / "bootloader/mcuboot/ext/tinycrypt"
pkg = importlib.util.find_spec("ziglang")
zig = [sys.executable, "-m", "ziglang"] if pkg else [shutil.which("zig") or "zig"]
web = ROOT / "web"
sim = Path("firmware/simulator")
files = [
    sim / "memory.c",
    sim / "bridge.c",
    sim / "mock_ring.c",
    sim / "lightbox.c",
    sim / "pouch.c",
]
files += [
    Path("firmware/core") / name
    for name in (
        "echo.c",
        "lights.c",
        "daylight.c",
        "ring.c",
        "lamp_policy.c",
        "nvm.c",
        "agenda.c",
        "controls.c",
        "link.c",
        "screen.c",
        "energy.c",
        "instruments.c",
    )
]
files += [TC / "lib/source" / name for name in ("sha256.c", "hmac.c", "utils.c")]
env = dict(
    os.environ,
    ZIG_GLOBAL_CACHE_DIR=str(ROOT / ".work/zig-cache"),
    ZIG_LOCAL_CACHE_DIR=str(ROOT / ".work/zig-local"),
)
web.mkdir(exist_ok=True)
version = (ROOT / "firmware/release.txt").read_text().strip().split(".")
assert len(version) == 3 and all(v.isdecimal() for v in version)
cmd = zig + [
    "cc",
    "-target",
    "wasm32-freestanding",
    "-std=c11",
    "-Oz",
    *[f"-DYAAR_{k}={v}" for k, v in zip(("MAJOR", "MINOR", "PATCH"), version)],
    "-fno-builtin",
    "-ffreestanding",
    "-nostdlib",
    "-Wl,--no-entry",
    "-Wl,--export-memory",
    "-Wl,--strip-all",
    "-Ifirmware/core",
    "-I" + str(sim),
    "-I" + str(TC / "lib/include"),
    *map(str, files),
    "-o",
    "web/bench.wasm",
]
subprocess.run(cmd, cwd=ROOT, check=True, env=env)
license_text = (TC / "LICENSE").read_text("utf8")
(web / "tinycrypt-license.txt").write_bytes(
    ("\n".join(s.rstrip() for s in license_text.strip().splitlines()) + "\n").encode()
)
data = (web / "bench.wasm").read_bytes()
print("WASM", len(data), "bytes", hashlib.sha256(data).hexdigest())
