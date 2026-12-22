"""Invalidate the offline cache as a unit when any of its inputs change."""
from pathlib import Path
import re, hashlib, argparse

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
SW = WEB / "sw.js"


def manifest():
    worker = SW.read_text("utf8")
    template = re.sub(r"yaar-shell-(?:[0-9a-f]{20}|PLACEHOLDER)", "yaar-shell-PLACEHOLDER", worker)
    files = set(re.findall(r"""['"]/([A-Za-z0-9_][A-Za-z0-9_.-]*\.[a-z]+)['"]""", template))
    available = {p.name for p in WEB.iterdir() if p.is_file()} - {"sw.js", "package.json"}
    if files != available:
        raise SystemExit("Check offline file list " + str(files ^ available))
    h = hashlib.sha256(template.encode())
    for name in sorted(files):
        h.update(name.encode() + b"\0" + hashlib.sha256((WEB / name).read_bytes()).digest())
    stamp = h.hexdigest()[:20]
    tagged = template.replace("yaar-shell-PLACEHOLDER", "yaar-shell-" + stamp)
    if tagged == template:
        raise SystemExit("No cache name found")
    return tagged, stamp, len(files)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    target, tag, n = manifest()
    if args.check and target != SW.read_text("utf8"):
        raise SystemExit("Stale cache name. Run python tools/cache_web.py")
    if not args.check:
        SW.write_bytes(target.encode())
    print(f"Offline shell {tag} / {n} files")
