"""FD2 install-only flex fixture. All coordinates in mm, board midline X=0.
Fit the hardware to the measured cable, never stretch or partly withdraw a tail.
Use the mounted 24th pad edge to set Y; pin 1 points toward USB.
"""
from dataclasses import dataclass, replace
from itertools import product
from math import pi, isfinite
from pathlib import Path
import argparse

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "verification/D2/flex.txt"
# An assembly window, not a supplier radius rating. See mechanical/fd2.md.
RADIUS = 1.55
GLASS_X = -2.70
GLASS_Y = 23.00
ACTIVE_X = GLASS_X - 2.76
SLOT_Y = 22.95
POS = 0.08  # jig placement residual referred to glass edge X
FREE = 0.35  # unreinforced straight before curvature
NECK = 0.05  # keep width transitions off the arc, residual
VIEW = 15.10  # lens half aperture
ROOM = 0.30  # clear view around AA
MIN_WALL = -21.95  # end of support at left


@dataclass(frozen=True)
class Tail:
    length: float = 14.30  # from inserted tip to glass edge, neutral line
    stiff: float = 6.0
    film: float = 0.12  # assumed, not the pixel pitch
    r: float = RADIUS  # centreline of each 90 degree bend
    tip_x: float = 10.50  # includes full insertion, never left partly out
    tip_z: float = 0.61  # .55 lower face + .06 film; extra stiffener on top
    edge_z: float = 5.26
    width: float = 37.32  # across the assembled glass
    body_y: float = 31.80
    offset: float = 9.6  # glass to edge of inserted finger strip
    fingers: float = 12.5
    tip_thickness: float = 0.30
    plated: float = 3.70
    taper0: float = 9.40
    taper1: float = 10.40

    @property
    def h(self):
        return self.edge_z - self.tip_z

    @property
    def vertical(self):
        return self.h - 2 * self.r

    @property
    def available(self):
        return self.length - self.h - (pi - 2) * self.r

    @property
    def y(self):
        return SLOT_Y - self.offset - self.fingers / 2 + self.body_y / 2

    @property
    def arc(self):
        return self.r * pi / 2

    def path(self, edge):
        bottom = (self.available + edge - self.tip_x) / 2
        top = self.available - bottom
        stem0 = bottom + self.arc
        left = edge - self.width
        return PathFit(
            edge,
            self.y,
            bottom,
            top,
            stem0,
            stem0 + self.vertical,
            left,
            left + 15.90,
            self.tip_x + bottom + self.r,
        )


@dataclass(frozen=True)
class PathFit:
    edge: float
    center_y: float
    base: float
    glass: float
    stem0: float
    stem1: float
    left: float
    active: float
    outer: float


def check(t, p):
    # Also run on BOTH extremes of residual placement.
    tests = {
        "tip": 12.43 <= t.fingers <= 12.57
        and 0.25 <= t.tip_thickness <= 0.35
        and 3.5 <= t.plated <= 4.2
        and max(5.5, t.plated) <= t.stiff <= 6.5,
        "dimensions": 14 <= t.length <= 14.6
        and 37.12 <= t.width <= 37.52
        and 31.6 <= t.body_y <= 32
        and 9.30 <= t.offset <= 9.90
        and 0 < t.film < t.tip_thickness
        and 0 < t.taper0 < t.taper1 < t.length
        and 5.12 <= t.edge_z <= 5.40
        and 0.53 <= t.tip_z <= 0.69
        and 10.25 <= t.tip_x <= 10.75,
        "inner radius": t.r - t.film / 2 >= 10 * t.film and 1.45 <= t.r <= 1.85,
        "glass exit": 1.00 <= p.glass <= 1.50,
        "stiffener": p.base - t.stiff >= FREE,
        "neck": p.stem0 + NECK <= t.taper0 < t.taper1 <= p.stem1 - NECK,
        "edge": p.left >= MIN_WALL + 0.10 and p.edge <= 16.95 and p.outer + t.film / 2 <= 19.60,
        "aperture": max(abs(p.active - ACTIVE_X), abs(p.center_y - GLASS_Y)) <= VIEW - 13.50 - ROOM,
        "vertical": abs(p.center_y - GLASS_Y) <= 0.48
        and p.center_y - t.body_y / 2 >= 6.55
        and p.center_y + t.body_y / 2 <= 39.25,
    }
    return tuple(k for k, v in tests.items() if not v)


def locate(t):
    """Feasible X interval obtained by intersecting limits on bottom straight length."""
    if not all(isfinite(v) for v in vars(t).values()):
        return None
    # b = (available + Xedge - Xtip)/2, top straight = available - b.
    # Glass edge X increasing also increases bottom straight and decreases exit.
    lo = max(
        t.available - 1.50,
        t.stiff + FREE,
        t.taper1 + NECK - t.vertical - t.arc,
        (t.available + MIN_WALL + 0.10 + t.width - t.tip_x) / 2,
        (t.available + ACTIVE_X - (VIEW - 13.5 - ROOM) + t.width - 15.90 - t.tip_x) / 2,
    )
    hi = min(
        t.available - 1.00,
        t.taper0 - NECK - t.arc,
        19.60 - t.r - t.tip_x - t.film / 2,
        (t.available + 16.95 - t.tip_x) / 2,
        (t.available + ACTIVE_X + (VIEW - 13.5 - ROOM) + t.width - 15.90 - t.tip_x) / 2,
    )
    edge = lambda x: t.tip_x + 2 * x - t.available
    if edge(hi) - edge(lo) < 2 * POS + 0.02:
        return None
    x = (edge(lo) + edge(hi)) / 2
    if any(check(t, t.path(x + delta)) for delta in (-POS, POS)):
        return None
    return x, edge(lo), edge(hi)


def validate():
    t = Tail()
    assert abs(t.y - GLASS_Y) < 1e-8 and t.y - t.body_y / 2 < SLOT_Y - 5.75
    x = GLASS_X + t.width / 2
    p = t.path(x)
    assert not check(t, p)
    assert abs(p.base + p.glass + t.vertical + pi * t.r - t.length) < 1e-9
    lines = [
        "D2 single installation with two 90 degree arcs. mm. NOT a bend rating or a yield estimate.",
        "The 0.14 mm marking is pixel pitch. Assumed t_film=0.12, verify the actual stack and approved radius.",
        "Old centered glass at X=-2.00: %.6f straight at glass; violates 1.0 minimum."
        % t.path(x + 0.70).glass,
        "FD2 nominal glass X=%.3f Y=%.3f, AA X=%.3f, tip X=%.3f fully seated."
        % (GLASS_X, t.y, p.active, t.tip_x),
        "Tail %.3f: base %.6f, two arcs %.6f each, stem %.6f, exit %.6f."
        % (t.length, p.base, t.arc, t.vertical, p.glass),
        "Stem interval %.6f..%.6f, taper %.3f..%.3f. After stiffener %.6f. Outer neutral X=%.6f."
        % (p.stem0, p.stem1, t.taper0, t.taper1, p.base - t.stiff, p.outer),
    ]
    assert "glass exit" in check(t, t.path(x + 0.70))
    for name, axes in [
        (
            "wide",
            [
                (14, 14.6),
                (5.5, 6.5),
                (0.1, 0.14),
                (1.52, 1.58),
                (10.25, 10.75),
                (0.56, 0.66),
                (5.12, 5.4),
                (37.12, 37.52),
                (31.6, 32.0),
                (9.3, 9.9),
                (12.43, 12.57),
            ],
        ),
        (
            "selected",
            [
                (14.22, 14.38),
                (5.5, 6.10),
                (0.10, 0.14),
                (1.52, 1.58),
                (10.40, 10.60),
                (0.59, 0.63),
                (5.23, 5.29),
                (37.12, 37.52),
                (31.7, 31.9),
                (9.40, 9.80),
                (12.43, 12.57),
            ],
        ),
    ]:
        fixed = unsorted = accepted = 0
        fits = []
        causes = {}
        for args in product(*axes):
            m = Tail(*args)
            unsorted += 1
            if all(not check(m, m.path(GLASS_X + m.width / 2 + d)) for d in (-POS, POS)):
                fixed += 1
            solution = locate(m)
            if solution is None:
                for issue in set(check(m, m.path(GLASS_X + m.width / 2))):
                    causes[issue] = causes.get(issue, 0) + 1
                continue
            accepted += 1
            x0, low, high = solution
            for d in (-POS, 0, POS):
                f = m.path(x0 + d)
                assert not check(m, f) and low <= f.edge <= high
                fits.append(
                    (
                        f.glass,
                        f.base - m.stiff,
                        f.active,
                        f.left,
                        f.outer + 0.5 * m.film,
                        f.center_y,
                    )
                )
        lines.append(
            f"{name}: {unsorted} corners, fixed centre {fixed}, fitted {accepted}, hold {unsorted-accepted}."
        )
        for label, col in zip(
            ("glass straight", "after stiffener", "AA X", "left edge", "outer X", "glass Y"),
            zip(*fits),
        ):
            lines.append(f"  {label:20} {min(col):.4f}..{max(col):.4f}")
        if causes:
            lines.append(
                f"  Fixed-position issues on rejected candidates (can overlap): {sorted(causes.items())}"
            )
        assert name != "wide" or accepted < unsorted
        if name == "selected":
            assert accepted == unsorted, (accepted, causes)
    faults = (
        dict(film=0.18),
        dict(plated=3.2),
        dict(stiff=6.51),
        dict(fingers=12.58),
        dict(taper1=11.1),
        dict(offset=9.2),
        dict(tip_z=0.2),
        dict(r=2.0),
        dict(r=1.0),
        dict(tip_x=11.8),
        dict(length=13.4),
        dict(film=float("nan")),
    )
    assert all(locate(replace(t, **f)) is None for f in faults)
    lines.append(f"PASS {len(faults)} input faults rejected, placement ±{POS} at fitted edge.")
    lines.append(
        "Measure finished assembly. Reject if outside the fixture limits. Supplier approval needed."
    )
    print(*lines, sep="\n")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_argument_group("fitted screen, mm, all measured inputs required together")
    for key in vars(Tail()):
        group.add_argument("--" + key.replace("_", "-"), type=float)
    data = vars(parser.parse_args())
    if all(v is None for v in data.values()):
        validate()
    elif any(v is None for v in data.values()):
        parser.error("Supply all measurements, or none to run the study")
    else:
        t = Tail(**data)
        sol = locate(t)
        if sol is None:
            raise SystemExit("HOLD — outside fixture limits. Do not force fit.")
        x, lo, hi = sol
        print(
            "Geometric screen only. X centre %.3f Y %.3f, glass right edge X %.3f ±%.2f."
            % (x - t.width / 2, t.y, x, POS)
        )
        print("Verify the measured profile and material stack against supplier bend guidance.")
