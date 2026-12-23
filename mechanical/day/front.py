"""FE1. Independent quarter-turn fasteners. Same reference points on both backs."""
from chassis import *
from plunger import buttons
from math import ceil


def pockets(u, front):
    # Open blind cavities at the split line. Never machine into a fastener's
    # remaining wall, key travel, dark well, light ports or the display feet.
    cuts = []
    a, h = u.a, u.h
    for s in (-1, 1):
        keep = [(y - 2.55, y + 2.55) for x, y in u.fix + u.side_mount if x * s > 0]
        if s < 0:
            keep.append((u.ay - 7.40, u.ay + 7.40))
        if front:
            keep.extend((y - 3.55, y + 3.55) for k, y in u.emitter if k == s)
            keep.append((u.key_y - 5.35, u.key_y + 5.35))
            lo, hi = u.dy - 0.7, h - 1.2
            x0, x1, z0, z1 = 1.85, 4.60, u.rim + 1.23, 0.16
        else:
            keep.extend([(0.0, 9.0), (u.key_y - 6.0, 47.0)])
            if s < 0:
                keep.append((h - 31.0, h - 13.55))
            lo, hi = 1.0, h - 1.2
            x0, x1, z0, z1 = 1.85, 4.95, -0.15, 7.24
        span = lo
        for start, end in sorted(keep + [(hi, hi)]):
            length = min(hi, start) - span
            if length >= 3.50:
                count = ceil(length / 13.0)
                d = (length - 1.35 * (count - 1)) / count
                for j in range(count):
                    y = span + j * (d + 1.35)
                    cuts.append(mirrored(s, block(a + x0, a + x1, y, y + d, z0, z1, 0.85)))
            span = max(span, end)
    return cuts


def collar(u):
    if u.daily:
        return []
    # Vault: the rear is open under the upper extension. Keep full-height
    # shoulders at the clutch pilots and a solid cross-rib by the PCB.
    a = u.a
    y = u.dy
    return [
        block(-14.55, 14.55, u.top - 1.95, y - 2.50, -4.50, 0.35, 1.38),
        *[
            mirrored(s, block(12.0, a + 4.5, u.top - 1.95, y - 2.55, -1.86, 0.35, 1.30))
            for s in (-1, 1)
        ],
        *[
            mirrored(s, block(x0, x1, y - 0.70, -2.05, -3.1, 0.45, 0.80))
            for s in (-1, 1)
            for x0, x1 in ((0.80, 9.80), (11.1, a - 5.10))
        ],
        *[
            mirrored(s, block(a - 3.65, a + 0.10, y + 1.60, -2.25, -3.1, 0.45, 0.80))
            for s in (-1, 1)
        ],
    ]


def fasteners(u):
    z = u.rim
    for i, (x, y) in enumerate(u.clips, 1):
        cam = remove(
            join(
                rod(x, y, 6.70, z - 2.08, z + 1.0),
                block(x - 2.42, x + 2.42, y - 2.42, y + 7.40, z - 2.08, z - 0.98, 2.38),
            ),
            rod(x, y, 2.40, z - 2.65, z + 1.20),
            rod(x, y, 4.50, z - 2.62, z - 0.43),
        )
        u.add(f"Cam{i}", "latch", "cap", cam, "PA12")
        u.add(f"Washer{i}", "mount", "coating", tube(x, y, 4.1, 2.2, z - 0.73, z - 0.43))
        u.add(
            f"Pivot{i}",
            "mount",
            "screw",
            screw(x, y, 2, z - 0.73, z - 0.73 + u.pivlen, 3.9, 1.18, True),
        )
    a, b, c = u.a, u.dy, u.ledge
    if u.daily:
        # Inlay holes are concentric with the printable status windows.
        stock = box(0, u.h / 2, u.w - 0.10, u.h - 0.10, c - 0.15, c, 0.40)
        inlay = remove(
            stock, *[rod(*u.position(f"D{v}")[:2], 2.62, c - 0.25, c + 0.25) for v in range(17, 21)]
        )
        u.add("Inlay", "insert", "canvas", inlay, "template")
    else:
        y = b + u.h / 2
        ring = remove(
            box(0, y, u.w + 0.52, u.h + 0.52, c - 0.40, c, 0.68),
            box(0, y, u.w - 4, u.h - 4, c - 0.65, c + 0.25, 1.2),
        )
        u.add("Spacer", "optics", "tp", ring, "PET sheet")
        u.add(
            "Inlay",
            "insert",
            "canvas",
            box(0, y, u.w - 0.10, u.h - 0.10, c - 0.55, c - 0.4, 0.4),
            "template",
        )
        u.add("Pass", "insert", "card", box(0, y, u.w, u.h, c - 5.55, c - 0.55, 0.41))
    u.add(
        "Cover",
        "window",
        "glass",
        block(-a - 1.32, a + 1.32, b - 1.48, b + u.h + 3.25, z - 0.75, z, 0.95),
        "PC sheet",
        0.16,
    )


def status(u):
    tools = []
    # Daily sealed by the outer PC sheet. Vault has a separate pair of windows.
    for j, s in enumerate((1, -1), 1):
        cx, cy = (u.a - 11.25) * s, u.h - 6
        for ref in (17, 18) if s == 1 else (19, 20):
            x, y, _, _ = u.position(f"D{ref}")
            require(abs(abs(x - cx) - 1.75) < 1e-6 and y == cy, "status port")
            tools.append(rod(x, y, 2.40, -5.7, -2.9))
        if u.daily:
            continue
        tools.append(box(cx, cy, 8.62, 4.42, -13.2, -4.55, 0.64))
        u.add(
            f"Signals{j}",
            "optics",
            "glass",
            box(cx, cy, 8.30, 4.10, -5.45, -4.70, 0.54),
            "PC sheet",
            0.33,
        )
        ring = remove(
            box(cx, cy, 8.10, 3.96, -4.70, -4.55, 0.45), box(cx, cy, 6.25, 2.72, -4.79, -4.45, 0.50)
        )
        u.add(f"SignalsBond{j}", "optics", "seal", ring, "PSA sheet", 0.51)
    return tools


def prisms(u):
    cuts = []
    a = u.a
    pts = [(a + x, z) for x, z in u.guide.points]
    for j, (s, y) in enumerate(u.emitter, 1):
        guide = mirrored(s, layout.xz(pts, y - u.guide.span / 2, y + u.guide.span / 2))
        tab = mirrored(s, block(a + 0.80, a + 1.59, y - 1.89, y + 1.89, -2.67, -2.52, 0.08))
        u.add(f"Prism{j}", "optics", "guide", guide, "PMMA section", 0.74)
        u.add(f"TabBond{j}", "optics", "binder", tab, "PSA strip")
        for x0, x1, z in [(1.64, 4.61, -14.0), (0.32, 2.0, -2.67)]:
            cuts.append(mirrored(s, block(a + x0, a + x1, y - 2.40, y + 2.40, z, 0.1)))
    return cuts


def frame(u, reinforced=True):
    a, h, z = u.a, u.h, u.rim
    start, end = u.dy, u.dy + h
    fasteners(u)
    buttons(u)
    stub = [rod(x, y, 5.28, -0.20, 2.42) for x, y in u.clips] if u.daily else []
    endcap = z if u.daily else -5.55
    body = join(
        block(-u.ext, u.ext, u.top, u.bottom, endcap, 0, 4.40),
        block(-u.ext, u.ext, u.top, end + 5.15, z, -0.72, 4.40),
        *[
            mirrored(
                s,
                block(
                    a + 1.64,
                    u.ext,
                    start - 0.18,
                    h + (0.68 if u.daily else -9.0),
                    z - 0.97,
                    z + 0.42,
                    1.35,
                ),
            )
            for s in (-1, 1)
        ],
        *stub,
    )
    # Leave room for the rear's ambient tongue, including clearance for lowering it.
    well = block(-a - 7.0, -a - 0.44, u.ay - 6.20, u.ay + 6.20, -3.35, 0.2)
    slide = 0.26 if u.daily else 0.72
    gap = 0.26 if u.daily else 0.70
    body = remove(
        body,
        u.tab(-14, 3.4),
        block(-a - 0.67, a + 0.67, -0.67, h + 0.67, u.floor, 0.2, 2.25),
        block(
            -a - slide, a + slide, start - gap, end + gap, -14, u.ledge, 0.58 if u.daily else 0.78
        ),
        *u.keys(),
        *u.plugs(),
        *prisms(u),
        well,
        *pockets(u, True),
        *collar(u),
        *[mirrored(s, block(a + 0.22, a + 4.61, 31.75, 33.04, -0.40, 0.12)) for s in (-1, 1)],
        *[rod(x, y, 7.40, z - 2.62, z + 1.0) for x, y in u.clips],
    )
    feet = [rod(x, y, 4.05, u.floor - 0.15, -1.20) for x, y in u.seats]
    lip = remove(
        block(-a - 3.2, a + 3.2, end + 1.15, end + 4.88, z - 2.08, z + 0.16, 0.85),
        block(-a - 2.10, a + 2.10, end + 0.1, end + 3.76, z - 1.10, z + 0.25, 0.50),
    )
    if not u.daily:
        lip = remove(
            lip,
            *[
                mirrored(s, block(a + 1.64, a + 5, end + 0.7, end + 2.58, z - 2.55, z + 0.55))
                for s in (-1, 1)
            ],
            *[
                mirrored(s, block(6.9, a - 5.4, end + 0.9, end + 5.0, z - 2.35, z + 0.33, 0.32))
                for s in (-1, 1)
            ],
        )
    stop = box(0, start - 2.59, 20.0, 1.1, z - 1.2, z + 0.2, 0.35)
    body = remove(join(body, lip, stop, *feet), *status(u))

    if reinforced:
        from webs import bed

        body = bed(u, body)

    def pilot(board, case):
        return remove(
            body,
            *[rod(x, y, board, u.board_bore, 0.2) for x, y in u.seats],
            *[rod(x, y, case, u.frame_bore, 0.2) for x, y in u.fix + u.side_mount],
            *[rod(x, y, case, z - 0.4, u.bore_end) for x, y in u.clips],
        )

    u.blanks["Frame"] = pilot(1.25, 1.60)
    u.add("Frame", "shell", "shell", pilot(1.60, 2.0), "PA12")


if __name__ == "__main__":
    from fit import collisions
    import thickness
    import sys

    u = FrameSet(*sys.argv[1:])
    frame(u)
    print(u.model, u.profile, "first", collisions(u), flush=True)
    thickness.write_stls(u, ROOT / ".work/walls" / u.profile / u.model, True)
