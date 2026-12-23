"""Selectively fit a FE1 dummy plunger to measured inert stop and switch travel.

No press force or switch overtravel rating is inferred by this utility.
All inputs in mm as measured at the stem, before release and pressure tests.
"""
import argparse
from decimal import Decimal
from pathlib import Path
from itertools import product
from chassis import ROOT, FrameSet, BOARDS, PROFILES, require
from plunger import part
import thickness
from front import frame
from housing import rear
from fit import LIMIT, penetrates, no_hit

GRADES = tuple(range(320, 601, 20))


def um(text):
    value = Decimal(str(text))
    if not value.is_finite() or value < 0 or value > 1 or value * 1000 != int(value * 1000):
        raise ValueError("expected 0..1 mm at <=0.001 resolution")
    return int(value * 1000)


def select(gap, actuation, stop, uncertainty):
    """The second flange is cut relative to a measured 0.46 reference.
    'uncertainty' includes the SUM of all input and reproduction error bounds.
    """
    gap, actuation, stop, err = map(um, (gap, actuation, stop, uncertainty))
    if gap - err < 120 or actuation <= err or stop <= err:
        return None
    results = []
    for size in GRADES:
        residual = stop + size - 460 - gap - actuation
        if residual - err >= 20 and residual + err <= 60:
            results.append(
                (abs(residual - 40), abs(size - 460), size, residual - err, residual + err)
            )
    return min(results)[2:] if results else None


def qualify(u, key, grade, d):
    p = part(u, key, grade / 1000.0)
    sign = 1 if key == 1 else -1
    for ref in ("Frame", "Back"):
        no_hit(p, u[ref])
        no_hit(p.translate((-sign * grade / 1000, 0, 0)), u[ref])
        require(
            penetrates(p.translate((-sign * (grade + 10) / 1000, 0, 0)), u[ref]) > LIMIT,
            ref + " limit",
        )
    tag = f"{u.model}-FE1-{u.profile}-Key{key}-{grade:03d}um"
    stl = d / (tag + ".stl")
    step = d / (tag + ".step")
    require(p.exportStl(str(stl), 0.002, 0.08, relative=False), stl)
    width, samples = thickness.inspect(stl, p)
    require(width >= 0.80 and samples > 2000, "thin key")
    require(p.exportStep(str(step)), step)
    return step, width


def study():
    import tempfile

    trial = hold = 0
    for a, b, c in product(
        (150, 180, 200, 220, 240, 260, 290), (160, 180, 200, 220, 240), (420, 440, 460, 480, 500)
    ):
        v = select(a / 1000, b / 1000, c / 1000, 0.01)
        if v:
            g, lo, hi = v
            require(
                lo == c + g - 460 - a - b - 10 and hi == lo + 20 and 20 <= lo <= hi <= 60,
                "selection",
            )
            trial += 1
        else:
            hold += 1
        require(not select(a / 1000, b / 1000, c / 1000, 0.021), "unresolvable scatter")
    require(not select(0.09, 0.20, 0.46, 0.01), "possible preload")
    require(select(0.22, 0.20, 0.46, 0.01) == (460, 30, 50), "nominal")
    require(not select(0.46, 0.24, 0.40, 0.01), "no grade")
    for bad in ("NaN", "Infinity", "-0.1", "0.0001", "2"):
        try:
            select(0.22, 0.20, 0.46, bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    print(
        f"FE1 dry coupon only, {trial} geometric candidates and {hold} holds at 0.010 total assumed error. All 175 held at 0.021."
    )
    print("PASS reference and rejected preload, unavailable grade and five malformed measurements.")
    with tempfile.TemporaryDirectory() as d:
        for name, variant in zip(BOARDS, PROFILES):
            u = FrameSet(name, variant)
            frame(u)
            rear(u)
            widths = [qualify(u, j, g, Path(d))[1] for j, g in product((1, 2), GRADES)]
            print(
                f"PASS {name} {variant} graded stops 320..600 by 20 um on each side, {len(widths)} meshes and stops. Minimum sampled wall {min(widths):.3f} mm."
            )
    print(
        "Always measure operating and release loads, hysteresis, actual early contact, and safe travel. Do not use unqualified switch margins."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", action="store_true")
    parser.add_argument("--board", choices=BOARDS)
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--key", type=int, choices=(1, 2))
    for k in ("gap", "actuation", "stop", "uncertainty"):
        parser.add_argument("--" + k)
    a = parser.parse_args()
    if a.study:
        study()
    elif None in vars(a).values():
        parser.error("supply board, profile, key and all four measurements")
    else:
        match = select(a.gap, a.actuation, a.stop, a.uncertainty)
        if not match:
            raise SystemExit("HOLD - no coupon within stated geometric allowances")
        g, lo, hi = match
        u = FrameSet(a.board, a.profile)
        frame(u)
        rear(u)
        out = ROOT / ".work/key-fit"
        out.mkdir(exist_ok=True, parents=True)
        print("Inert test only. Residual", lo, "to", hi, "um")
        print(qualify(u, a.key, g, out)[0])
