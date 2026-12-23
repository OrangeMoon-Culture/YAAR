"""Review the actual A4 file from the local app. All physical assertions in mm."""
from pathlib import Path
from math import dist
import argparse, hashlib, sys
import pymupdf as pdf
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "hardware" / "source"))
from assembly import ReadBoard, require
from family import REV

SCALE = 20
P = 72 / 25.4
FILE = ROOT / "output" / "pdf" / "YAAR-C2-inserts.pdf"
REPORT = ROOT / "verification" / "inserts.txt"
WORK = ROOT / ".work" / "browser"
if REV == "D2":
    FILE = ROOT / "output/pdf/YAAR-FD2-inserts.pdf"
    REPORT = ROOT / "verification/D2/inserts.txt"
elif REV == "E1":
    FILE = ROOT / "output/pdf/YAAR-E1-inserts.pdf"
    REPORT = ROOT / "verification/E1/inserts.txt"


def point(v):
    return tuple(x / P for x in v)


def check_size(page):
    require(np.allclose(point(page.rect), (0, 0, 210, 297), atol=0.001), "page size")
    pics = page.get_image_info()
    require(len(pics) == 8, "two inserts, four labels, heading, instructions")
    cuts = []
    for d in page.get_drawings():
        op, a, b = d["items"][0]
        require(op == "l" and len(d["items"]) == 1 and d["type"] == "s", "trim marks only")
        cuts.append([point(a), point(b)])
    require(len(cuts) == 48, "count cut marks")
    for i, (x, y, w, h) in enumerate(
        [
            (58, 101, 49.9, 99.9),
            (152, 101, 46.9, 119.9),
            (35, 193, 40, 38),
            (81, 193, 40, 38),
            (129, 193, 40, 38),
            (175, 193, 40, 38),
        ]
    ):
        for sx in (-1, 1):
            for sy in (-1, 1):
                a, b = x + sx * w / 2, y + sy * h / 2
                for dx, dy in ((sx, 0), (0, sy)):
                    ref = [(a + dx * 0.65, b + dy * 0.65), (a + dx * 2.6, b + dy * 2.6)]
                    require(
                        sum(max(dist(e, f) for e, f in zip(r, ref)) < 0.002 for r in cuts) == 1,
                        ("cut", i, sx, sy),
                    )
    return "PASS A4 210 x 297 and 48 vector crop marks; trims 49.9 x 99.9 and 46.9 x 119.9 and four 40 x 38 labels"


def measured(page):
    bitmap = page.get_pixmap(
        matrix=pdf.Matrix(SCALE / P, SCALE / P), colorspace=pdf.csRGB, alpha=False
    )
    return np.frombuffer(bitmap.samples, dtype=np.uint8).reshape((bitmap.height, bitmap.width, 3))


def run(row, mid, light):
    idx = round(mid * SCALE)
    _, a, b = 0, idx, idx

    def matches(i):
        return light(row[i])

    require(matches(idx), ("missing feature", mid))
    while a > 0 and matches(a - 1):
        a -= 1
    while b < len(row) and matches(b):
        b += 1
    return (a + b) / 2 / SCALE, (b - a) / SCALE


def windows(bitmap, m):
    b = ReadBoard(m + ("E" if REV == "E1" else ""))
    x0 = (58 if m == "AK50" else 152) - b.w / 2
    y0 = 101 - b.h / 2
    worst = 0
    regs = [17, 18, 19, 20] if REV == "E1" else [*range(1, 11), 17, 18, 19, 20]
    for r in regs:
        x, y, _, side = b.pos[f"D{r}"]
        require(side == "B", "lamp side")
        x = x0 + b.w - x
        y = y0 + y
        is_white = lambda rgb: np.min(rgb) > 248
        xc, w = run(bitmap[round(y * SCALE)], x, is_white)
        yc, h = run(bitmap[:, round(x * SCALE)], y, is_white)
        err = dist((x, y), (xc, yc))
        expected = 4.98 if r <= 10 else 2.62
        require(
            err < 0.075 and max(abs(w - expected), abs(h - expected)) < 0.14,
            (m, r, xc, yc, err, w, h),
        )
        worst = max(worst, err)
    if REV == "E1":
        return f"PASS {m}E 4 clear status windows vs KiCad E1 B face; largest centre error {worst:.3f} at {SCALE} px/mm"
    return f"PASS {m} 14 clear windows vs KiCad C2 B side projected coordinates; largest centre error {worst:.3f} at {SCALE} px/mm"


def ticks(bitmap, m):
    b = ReadBoard(m + REV[0])
    x0 = (58 if m == "AK50" else 152) - b.w / 2
    y0 = 101 - (b.h - (14 if REV == "D2" else 0)) / 2
    worst = 0
    amber = lambda rgb: rgb[0] > 229 and 80 < rgb[1] < 134 and rgb[2] < 78
    for index, r in enumerate([5, 4, 3, 2, 1, 10, 9, 8, 7, 6]):
        x, y, _, side = b.pos[f"D{r}"]
        require(side == "B" and (x < b.w / 2) == (index < 5), "tick direction")
        x = x0 + (b.w - 1.35 if index < 5 else 1.35)
        y = y0 + y
        xc, w = run(bitmap[round(y * SCALE)], x, amber)
        yc, h = run(bitmap[:, round(x * SCALE)], y, amber)
        err = dist((x, y), (xc, yc))
        require(err < 0.075 and abs(w - 1.68) < 0.11 and abs(h - 0.52) < 0.10, (m, r, xc, yc, w, h))
        worst = max(worst, err)
    return f"PASS {m}{REV[0]} 10 side marks vs KiCad {REV} LED heights; worst centre error {worst:.3f} at {SCALE} px/mm"


def rulers(bitmap):
    dark = lambda rgb: np.max(rgb) < 158
    x, h = run(bitmap[round(265.1 * SCALE)], 66, dark)
    y, v = run(bitmap[:, round(191.2 * SCALE)], 249, dark)
    require(
        abs(h - 100) < 0.16 and abs(v - 50) < 0.16 and abs(x - 66) < 0.1 and abs(y - 249) < 0.1,
        ("rulers", x, y, h, v),
    )
    return f"PASS calibration lines {h:.2f} x {v:.2f} including end tick width"


def audit(data, suffix=""):
    def align(bitmap, m):
        if REV == "E1":
            return ticks(bitmap, m) + "\n" + windows(bitmap, m)
        return (ticks if REV == "D2" else windows)(bitmap, m)

    result = [
        "YAAR A4 physical insert and key legend check, units mm",
        "PDF SHA256 " + hashlib.sha256(data).hexdigest(),
    ]
    with pdf.open(stream=data, filetype="pdf") as doc:
        require(
            len(doc) == 1 and not doc.is_repaired and not doc.is_encrypted, "invalid single sheet"
        )
        page = doc[0]
        result.append(check_size(page))
        pixels = measured(page)
        for m in ("AK50", "EF47"):
            result.append(align(pixels, m))
        result.append(rulers(pixels))
        for m in ("AK50", "EF47"):
            for cropped in (pixels[:, 6:], pixels[6:]):
                try:
                    align(cropped, m)
                except ValueError:
                    pass
                else:
                    raise ValueError("missed 0.3 mm simulated print shift")
        result.append(
            "PASS detected separate 0.30 X and Y shifts on both inserts. Check print scaling and material transmission physically."
        )
        WORK.mkdir(exist_ok=True, parents=True)
        page.get_pixmap(matrix=pdf.Matrix(1.4, 1.4)).save(
            str(WORK / ("cut-" + REV + suffix + ".png"))
        )
    return "\n".join(result) + "\n"


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "--publish", action="store_true", help="verify and copy the sheet from tests.browser"
    )
    p.add_argument(
        "--agenda",
        action="store_true",
        help="check the blank A4 itinerary and, during publication, privacy and public samples",
    )
    args = p.parse_args()
    which = {"C2": "default-inserts.pdf", "D2": "fd2-inserts.pdf", "E1": "e1-inserts.pdf"}[REV]
    if args.agenda:
        which = f"agenda-{REV}-blank.pdf"
        FILE = FILE.with_name(f"YAAR-{REV}-agenda-blank.pdf")
        REPORT = REPORT.with_name("agenda-inserts.txt")
    data = ((WORK / which) if args.publish else FILE).read_bytes()
    report = audit(data, "-agenda" if args.agenda else "")
    if args.agenda and args.publish:
        for label in ("", "-public"):
            rendered = audit(
                (WORK / f"agenda-{REV}{label}.pdf").read_bytes(), "-agenda" + (label or "-private")
            )
            # Live rehearsal dates depend on local time. Only commit blank artwork.
            report += "PASS time-dependent " + ("public" if label else "private") + " sample\n"
            report += (
                "\n".join(line for line in rendered.splitlines() if line.startswith("PASS")) + "\n"
            )
    if args.publish:
        FILE.parent.mkdir(exist_ok=True, parents=True)
        FILE.write_bytes(data)
        REPORT.write_text(report, "utf8", newline="\n")
    print(report, end="")
