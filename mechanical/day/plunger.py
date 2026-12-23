"""FE1 key stops. On this rail a plunger flange seats against X=1.65."""
from form import *

# Nominal CAD overrun 0.04 past nominal Panasonic 0.20. This is a coupon
# geometry. A real safe force/displacement limit is not inferred from travel.
STOP = 0.46


def part(u, i, stroke=STOP):
    require(i in (1, 2) and 0.32 <= stroke <= 0.60, "coupon size")
    a, y = u.a, u.key_y
    flange = block(a + 1.65 + stroke, a + 3.21, y - 3.8, y + 3.8, -0.16, 2.56, 0.18)
    stem = block(a + 0.72, a + 5.80, y - 2.35, y + 2.35, -0.10, 1.62, 0.36)
    ridges = [
        block(a + 5.60, a + 6.16, y + k - 0.45, y + k + 0.45, 0.03, 1.44, 0.23)
        for k in ((0.0,) if i == 1 else (-0.9, 0.9))
    ]
    return mirrored(1 if i == 1 else -1, join(flange, stem, *ridges))


def buttons(u):
    for i in (1, 2):
        u.add(f"Key{i}", "keys", "button", part(u, i), "TPU")


def classify(gap, stroke, touch=0.20):
    """Geometric screen only. Acceptable residual window is a project
    modelling target. Qualify switch force and safe overtravel separately."""
    if gap < 0.12:
        return "preload-risk"
    margin = stroke - gap - touch
    if margin < 0.019999:
        return "early-stop"
    if margin > 0.060001:
        return "excess"
    return "trial"


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    for k in ("gap", "stroke", "touch"):
        ap.add_argument("--" + k, type=float, required=True)
    opt = ap.parse_args()
    from math import isfinite

    require(all(0.00 < v < 1.0 and isfinite(v) for v in vars(opt).values()), "mm expected")
    print(
        classify(**vars(opt)),
        "(geometry only) - validate release force, bottoming and tolerances physically",
    )
