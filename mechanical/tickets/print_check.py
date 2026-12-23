"""Read the offline web application's actual single-sided print files.
The front is never cropped to a nominal card width for this test. Measure
the extent of contrast outside every text field against the housing sightline.
"""
from pathlib import Path
from hashlib import sha256
import argparse, sys
import pymupdf as pdf
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".work/browser"
CAD = ROOT / ".work/mcad/T6"
DEST = ROOT / "output/pdf"
P = 72 / 25.4
S = 16


def check(ok, message):
    if not ok:
        raise ValueError(message)


def inspect_front(front):
    b = front.astype(np.int16)
    ink = np.zeros(b.shape[:2], bool)
    for lo, hi in [(3, 10), (11, 24.5), (29, 37), (39, 49.9)]:
        f = slice(int(lo * S), int(hi * S))
        ink[f] = np.max(abs(b[f] - b[f, 1:2]), axis=2) > 48
        check(np.count_nonzero(ink[f]) > 330, "blank label")
    y, x = np.where(ink)
    left, right, top, bottom = x.min() / S, (x.max() + 1) / S, y.min() / S, (y.max() + 1) / S
    check(
        left >= 8.5 and right <= 33.5 and top >= 3 and bottom <= 49,
        ("sightline", left, right, top, bottom),
    )
    return (left, right, top, bottom)


def maxdiff(x, y):
    check(x.shape == y.shape, "image size")
    return int(np.max(abs(x.astype(np.int16) - y)))


def items(page):
    marks = []
    for d in page.get_drawings():
        line = d["items"]
        check(len(line) == 1 and line[0][0] == "l", "line segment")
        _, p, q = line[0]
        marks.append((*p, *q))
    check(len(marks) == 80, "mark count")
    return list(np.array(marks) / P)


def picture(doc, p, goal):
    check(np.allclose(np.array(p["bbox"]) / P, goal, atol=0.001), "raster placement")
    pix = pdf.Pixmap(doc, p["xref"])
    check(pix.n == 3 and not pix.alpha, "RGB")
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3)


def pieces(file, jpeg=False):
    with pdf.open(file) as doc:
        check(len(doc) == 1 and not doc.needs_pass, "page count or permissions")
        page = doc[0]
        check(np.allclose(np.array(page.rect) / P, [0, 0, 210, 297], atol=0.001), "A4 mm")
        pictures = page.get_image_info(xrefs=True)
        check(len(pictures) == 10, "eight tickets, ruler, legend")
        marks = items(page)
        header = picture(doc, pictures[0], (12, 10, 198, 26))
        ruler = np.max(header[10 * S, 130 * S :], axis=1) < 120
        check(abs(ruler.sum() / S - 50) < 0.15, "50 mm scale")
        picture(doc, pictures[-1], (12, 269, 198, 287))
        printed = []
        for i, b in enumerate(pictures[1:-1]):
            x, y = 12 + 48 * (i % 4), 31 + 121 * (i // 4)
            pic = picture(doc, b, (x, y, x + 42, y + 112))
            check(pic.shape == (112 * S, 42 * S, 3), "print sampling")

            def expect(v):
                diff = abs(np.asarray(marks) - np.array(v)).max(axis=1)
                check(diff.min() < 0.001, ("missing mark", v))
                del marks[int(np.argmin(diff))]

            for dx in [-1, 1]:
                a = x + (42 if dx > 0 else 0)
                for dy in [-1, 1]:
                    h = y + (112 if dy > 0 else 0)
                    expect((a + dx * 0.65, h, a + dx * 2.60, h))
                    expect((a, h + dy * 0.65, a, h + dy * 2.60))
                expect((a + dx * 0.45, y + 56, a + dx * 2.45, y + 56))
            front = pic[: 56 * S]
            back = pic[56 * S :][::-1, ::-1]
            if i >= 6:
                check(
                    maxdiff(front, back) <= (16 if jpeg else 0),
                    "pause/closed face must work either way",
                )
            if i and i < 6:
                check(
                    maxdiff(front, printed[0][0]) <= (16 if jpeg else 0),
                    "all invitation faces must match",
                )
            printed.append((front, back, inspect_front(front)))
        check(not marks, "extra lines")
        check(maxdiff(printed[6][0], printed[7][0]) > 128, "indistinct shutter")
        return printed


def aligned(a, b):
    # Independent Canvas draws may dither a boundary by one code point.
    # Keep dimensions exact and also cap the global mean error.
    if a.shape != b.shape:
        return False
    diff = abs(a.astype(np.int16) - b)
    return diff.max() <= 1 and diff.mean() <= 0.005


def run(publish, report=False):
    CAD.mkdir(exist_ok=True, parents=True)
    log = ["T6 / local A4 Chromium output at 16 px/mm; measurements of files, not paper."]
    scenes = {}
    ready = []
    for mode in ["swap", "give", "local", "jpeg"]:
        file = WORK / f"tickets-{mode}.pdf"
        data = pieces(file, mode == "jpeg")
        fronts, backs, edges = zip(*data)
        # Compare full bi-directional 0.5 mm strips. Theme, skyline, water,
        # horizon, path and footer must agree in any of the 36 pairings.
        joins = [maxdiff(a[:, -8:], b[:, :8]) for a in backs[:6] for b in backs[:6]]
        check(max(joins) <= (12 if mode == "jpeg" else 1), ("seams", max(joins)))
        extent = np.asarray(edges)
        log.append(
            f"PASS {mode}: 210x297 mm, 50 mm gauge, 8 x 42x112, 64 trim + 16 fold ticks; 36 joins peak delta {max(joins)}/255"
        )
        log.append(
            f"  Foreground extent X {extent[:,0].min():.3f}..{extent[:,1].max():.3f}, Y {extent[:,2].min():.3f}..{extent[:,3].max():.3f} mm"
        )
        scenes[mode] = (fronts, backs)
        if mode in ("give", "swap"):
            dst = DEST / f"YAAR-T6-{mode}.pdf"
            ready.append((file, dst))
    swap, give, local, jpeg = [scenes[key] for key in ["swap", "give", "local", "jpeg"]]
    check(
        maxdiff(swap[0][0], give[0][0]) > 115 and maxdiff(give[0][0], local[0][0]) > 115,
        "different policy and title",
    )
    for i, n in enumerate([2, 1, 0, 3, 4, 5]):
        for axis in (0, 1):
            bad = np.roll(swap[1][i], 1, axis=axis)
            check(not aligned(bad, swap[1][i]), "missed single pixel shift")
        check(aligned(swap[1][i], give[1][i]), "scenes changed with policy")
        check(aligned(local[1][i][: 47 * S], swap[1][n][: 47 * S]), "printed order")
        check(maxdiff(local[1][i][49 * S :], swap[1][n][49 * S :]) > 120, "missing custom note")
        for j in range(2):
            err = abs(local[j][i].astype(np.int16) - jpeg[j][i])
            check(err.mean() < 3, "JPEG degradation")
    log.append(
        "PASS distinct policy, counter-independent artwork, reordered station pair, custom text and DCT fallback."
    )
    log.append("PASS rejects all 12 one-pixel shifts (six scenes, each along X and Y).")
    # Deliberately move ink to an occluded rail and check the failure.
    bad = swap[0][0].copy()
    bad[11 * S : 20 * S, 2 * S : 6 * S] = 255
    try:
        inspect_front(bad)
    except ValueError as e:
        check("sightline" in str(e), "negative control")
    else:
        raise ValueError("missed hidden text")
    log.append(
        "PASS rejects lettering hidden behind rail. OPEN ink, cut, fold, paper thickness, optical contrast and viewing angle."
    )
    for src, dst in ready:
        if publish:
            dst.write_bytes(src.read_bytes())
        # Other platforms may rasterize their fonts differently.
        delivered = pieces(dst)
        joins = [maxdiff(a[1][:, -8:], b[1][:, :8]) for a in delivered[:6] for b in delivered[:6]]
        check(max(joins) <= 1, "published seams")
        for j, label in [(0, "swap" if "swap" in dst.name else "give"), (6, "out"), (7, "rest")]:
            rgb_png(delivered[j][0], CAD / f"{label}-print.png")
        for j in range(6):
            rgb_png(delivered[j][1], CAD / f"scene{j}-print.png")
        log.append(sha256(dst.read_bytes()).hexdigest() + "  " + dst.name)
    log = "\n".join(log) + "\n"
    print(log, end="")
    if publish or report:
        (ROOT / "verification/ticket-prints.txt").write_bytes(log.encode("utf8"))


def rgb_png(a, path):
    # Lossless extraction of PDF pieces for the mm-scale 3D preview.
    pix = pdf.Pixmap(pdf.csRGB, a.shape[1], a.shape[0], a.tobytes(), False)
    pix.save(str(path))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    run(args.publish, args.report)
