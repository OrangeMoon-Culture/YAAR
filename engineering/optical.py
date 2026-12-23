"""Synthetic optics over actual four-model GATT page readback; no user codes."""
import argparse
import csv
import io
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / ".work/optics"))
import zxingcpp
from station.exchange import ALPHABET, check_pair, expiry_minute

D = 320
REPORT = ROOT / "verification/visual-code.csv"
ANGLES = [0, 17, 45, 90, 177, 215, 270, 343]
SCENES = [
    ("flat", {}),
    ("two-cards", dict(pair=True)),
    ("roll", dict(roll=True)),
    ("far120", dict(span=120)),
    ("far80", dict(span=80)),
    ("far60", dict(span=60)),
    ("tilt35", dict(tilt=35)),
    ("tilt55", dict(tilt=55)),
    ("mixed", dict(span=165, roll=True, tilt=25, sigma=0.75, noise=6)),
    ("soft1.5", dict(sigma=1.5)),
    ("soft2.3", dict(sigma=2.3)),
    ("faded", dict(contrast=42, noise=5)),
    ("oblique-light", dict(light=95, roll=True)),
    ("ghost", dict(ghost=0.27, roll=True)),
    ("label-only", dict(erase="code")),
    ("patch12", dict(erase=12)),
    ("patch28", dict(erase=28)),
    ("patch44", dict(erase=44)),
    ("finder", dict(erase="finder")),
    ("streak", dict(streak=10, tilt=25)),
    ("severe", dict(span=130, tilt=48, roll=True, sigma=1.2, noise=12)),
]


def samples(n):
    # Deterministic synthetic fixtures, not a source of real invitation codes.
    rng = np.random.default_rng(192027)
    result = []
    for i in range(n):
        t = 1800000000 + i * 75230
        stamp = "".join(ALPHABET[(t // 60 >> shift) & 31] for shift in range(25, -1, -5))
        prefix = "YR1AC26" + stamp + "".join(ALPHABET[k] for k in rng.integers(0, 32, size=20))
        code = prefix + check_pair(prefix)
        assert len(code) == 35 and expiry_minute(code) == t // 60 * 60
        result.append(code)
    return result


def readback(codes):
    raw = subprocess.check_output(
        ["node", "engineering/passcode.mjs", "cards"], cwd=ROOT, input=json.dumps(codes).encode()
    )
    assert len(raw) == len(codes) * 5000
    pages = np.unpackbits(np.frombuffer(raw, dtype=np.uint8)).reshape((-1, 200, 200)) * 255
    for a, code in zip(pages, codes):
        assert (a[:20, :] == 255).all() and (a[165:185, :] == 255).all()
        assert (a[:185, :27] == 255).all() and (a[:185, 172:] == 255).all()
        blocks = a[20:165, 27:172].reshape(29, 5, 29, 5)
        assert (blocks.max(axis=(1, 3)) == blocks.min(axis=(1, 3))).all()
        assert zxingcpp.read_barcode(a, formats=zxingcpp.BarcodeFormat.QRCode).text == code
    return pages


def render(
    page,
    idx,
    other,
    *,
    span=200,
    roll=False,
    tilt=0,
    sigma=0.4,
    noise=1,
    contrast=168,
    light=0,
    ghost=0,
    erase=0,
    streak=0,
    pair=False
):
    # Inverse map destination pixel coordinates into a projected plane.
    # The synthetic camera focal length is 550 px. Turn about the vertical
    # axis before applying roll. Downsampling is explicit to suppress aliasing.
    if pair:
        im = Image.new("L", (D, D), 127)
        for x, p in [(5, page), (165, other)]:
            im.paste(Image.fromarray(p).resize((150, 150), Image.Resampling.BOX), (x, 85))
        return np.asarray(im)
    if erase:
        page = page.copy()
        if erase == "code":
            page[:185] = 255
        elif erase == "finder":
            page[18:60, 23:67] = 255
        else:
            page[93 - erase // 2 : 93 + erase // 2, 100 - erase // 2 : 100 + erase // 2] = 255
    if ghost:
        page = np.rint((1 - ghost) * page + ghost * other).astype(np.uint8)
    if streak:
        page = page.copy()
        page[80 : 80 + streak, 10:190] = 245
    rng = np.random.default_rng(973 + idx)
    fill = 128
    u, v = rng.uniform(-0.45, 0.45, 2)
    t = np.radians(tilt)
    r = np.radians(ANGLES[idx % 8] if roll else 0)
    origin = np.array([[1 / 2, 0, -D / 2 + u], [0, 1 / 2, -D / 2 + v], [0, 0, 1]])
    spin = np.array([[np.cos(r), np.sin(r), 0], [-np.sin(r), np.cos(r), 0], [0, 0, 1]])
    inv = np.array([[200 / span / np.cos(t), 0, 0], [0, 200 / span, 0], [-np.tan(t) / 550, 0, 1]])
    h = np.array([[1, 0, 100], [0, 1, 100], [0, 0, 1]]) @ inv @ spin @ origin
    im = Image.fromarray(page).transform(
        (2 * D, 2 * D),
        Image.Transform.PERSPECTIVE,
        tuple((h / h[2, 2]).ravel()[:8]),
        Image.Resampling.NEAREST,
        fillcolor=fill,
    )
    im = im.resize((D, D), Image.Resampling.BOX)
    if sigma:
        im = im.filter(ImageFilter.GaussianBlur(sigma))
    gray = 128 + (np.asarray(im, dtype=np.float32) - 128) * contrast / 255
    gray += np.linspace(-light, light, D)
    if noise:
        gray += rng.normal(0, noise, (D, D))
    return np.rint(gray).clip(0, 255).astype(np.uint8)


def replay(codes, pages, scenes):
    table = []
    for name, settings in scenes:
        images = [render(pg, i, pages[i - 1], **settings) for i, pg in enumerate(pages)]
        hits = []
        for img in images:
            found = zxingcpp.read_barcodes(img, formats=zxingcpp.BarcodeFormat.QRCode)
            hits.append("multiple" if len(found) > 1 else found[0].text if found else "empty")
        reader = (
            subprocess.check_output(
                ["node", "engineering/passcode.mjs", "read", str(D)],
                cwd=ROOT,
                input=np.stack(images).tobytes(),
            )
            .decode("ascii")
            .splitlines()
        )
        assert len(reader) == len(codes)
        baseline, deployed = zip(*(s.split(",") for s in reader))
        columns = [baseline, deployed, hits]
        if name == "two-cards":
            allowed = [{c, codes[i - 1], "empty", "multiple"} for i, c in enumerate(codes)]
            assert all(v == "multiple" for col in [deployed, hits] for v in col)
        else:
            allowed = [{c, "empty"} for c in codes]
        missed = [sum(v not in a for v, a in zip(col, allowed)) for col in columns]
        success = [
            sum(v in a and v not in ("multiple", "empty") for v, a in zip(col, allowed))
            for col in columns
        ]
        row = [
            name,
            len(codes),
            *success,
            *missed,
            deployed.count("multiple"),
            hits.count("multiple"),
        ]
        print(*row, flush=True)
        assert not any(missed)
        if name in ("flat", "roll", "tilt35", "patch12", "faded"):
            assert success[1:] == [len(codes)] * 2
        if name == "flat":
            assert success[0] == len(codes)
        if name == "label-only":
            assert not any(success)
        table.append(row)
    return table


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    codes = samples(8 if args.quick else 48)
    rows = replay(codes, readback(codes), SCENES)
    buf = io.StringIO()
    out = csv.writer(buf, lineterminator="\n")
    out.writerow(
        "scene,frames,js_read,web_read,native_read,js_incorrect,web_incorrect,native_incorrect,web_multiple,native_multiple".split(
            ","
        )
    )
    out.writerows(rows)
    if not args.quick:
        data = buf.getvalue().encode()
        if args.check:
            assert data == REPORT.read_bytes(), "optical results changed"
        else:
            REPORT.write_bytes(data)
