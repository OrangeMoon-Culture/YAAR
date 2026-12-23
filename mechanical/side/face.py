"""Front frame, recessed clear door and ten independent polished edge guides."""
from layout import *


def edge_sections(u):
    a = u.a
    guides = []
    cutters = []
    adhesive = []
    for s, y in u.emitter:
        pts = [(a + x, z) for x, z in GUIDE.points]
        guides.append(mirrored(s, xz(pts, y - GUIDE.span / 2, y + GUIDE.span / 2)))
        # Lock with a small land under the injection tongue only.
        adhesive.append(
            mirrored(s, block(a + 0.80, a + 1.59, y - 1.89, y + 1.89, -2.67, -2.52, 0.08))
        )
        for x0, x1, z in [(1.64, 4.61, -11.0), (0.32, 2.0, -2.67)]:
            cutters.append(mirrored(s, block(a + x0, a + x1, y - 2.40, y + 2.40, z, 0.10)))
    return guides, adhesive, cutters


def cover(u):
    a, h = u.a, u.ca
    for i, (x, y) in enumerate(u.clips, 1):
        cam = remove(
            join(
                rod(x, y, 6.7, -11.68, -8.60),
                block(x - 2.42, x + 2.42, y - 2.42, y + 7.40, -11.68, -10.58, 2.38),
            ),
            rod(x, y, 2.4, -12.2, -8.45),
            rod(x, y, 4.50, -12.1, -10.03),
        )
        u.add(f"Cam{i}", "latch", "cap", cam, "PA12")
        u.add(f"Washer{i}", "mount", "coating", tube(x, y, 4.10, 2.2, -10.33, -10.03))
        u.add(f"Pivot{i}", "mount", "screw", screw(x, y, 2.0, -10.33, -3.33, 3.9, 1.18, True))
    u.add(
        "Spacer",
        "optics",
        "tp",
        remove(
            box(0, h / 2, u.w + 0.52, h + 0.52, -4.20, -3.80, 0.68),
            box(0, h / 2, u.w - 4.0, h - 4.0, -4.40, -3.6, 1.2),
        ),
        "PET sheet",
    )
    u.add(
        "Inlay", "insert", "tape", box(0, h / 2, u.w - 0.1, h - 0.1, -4.35, -4.20, 0.4), "template"
    )
    u.add("Pass", "insert", "card", box(0, h / 2, u.w, h, -9.35, -4.35, 0.41))
    u.add(
        "Cover",
        "window",
        "glass",
        block(-a - 1.32, a + 1.32, -1.48, h + 3.25, -10.35, -9.60, 0.95),
        "PC sheet",
        0.16,
    )


def buttons(u):
    a, y = u.a, u.key_y
    for i, s in enumerate((1, -1), 1):
        flange = block(a + 2.26, a + 3.21, y - 3.80, y + 3.80, -0.16, 2.56, 0.18)
        stem = block(a + 0.72, a + 5.80, y - 2.35, y + 2.35, -0.10, 1.62, 0.36)
        ribs = [
            block(a + 5.60, a + 6.16, y + k - 0.45, y + k + 0.45, 0.03, 1.44, 0.23)
            for k in ([0.0] if i == 1 else [-0.90, 0.90])
        ]
        u.add(f"Key{i}", "keys", "button", mirrored(s, join(flange, stem, *ribs)), "TPU")


def face(u):
    a, h, ca, b = u.a, u.h, u.ca, u.b
    guides, bond, cuts = edge_sections(u)
    # Front step protects the removable clear cover. Area just before USB is shallower.
    part = join(
        block(-u.ext, u.ext, u.top, u.bottom, -4.85, 0, 4.4),
        block(-u.ext, u.ext, u.top, ca + 5.15, -9.60, -4.7, 4.4),
        *[
            mirrored(s, block(a + 1.64, u.ext, -0.18, ca + 0.68, -10.57, -9.45, 1.35))
            for s in (-1, 1)
        ],
    )
    part = remove(
        part,
        u.tab(-11.0, 0.2),
        block(-a - 0.67, a + 0.67, -0.67, h + 0.67, u.floor, 0.2, 2.25),
        block(-a - 0.72, a + 0.72, -0.70, ca + 0.70, -11.0, u.ledge, 0.78),
        *u.keys(),
        *u.plugs(),
        *cuts,
        *u.lighten(True),
        *[rod(x, y, 7.40, -12.2, -8.6) for x, y in u.clips],
    )
    feet = [rod(x, y, 4.05, -3.02, -1.20) for x, y in u.seats]
    lip = remove(
        block(-a - 3.2, a + 3.2, ca + 1.15, ca + 4.88, -11.68, -9.44, 0.85),
        block(-a - 2.10, a + 2.10, ca + 0.10, ca + 3.76, -10.70, -9.35, 0.50),
    )
    stop = box(0, -2.59, 20.0, 1.10, -10.80, -9.40, 0.35)
    part = join(part, lip, stop, *feet)
    # Paired status lenses, removable from the front on the USB shelf.
    tools = []
    for j, s in enumerate((1, -1), 1):
        cx = (a - 11.25) * s
        cy = h - 6
        tools.append(box(cx, cy, 8.62, 4.42, -5.20, -3.90, 0.64))
        for ref in (17, 18) if j == 1 else (19, 20):
            x, y, _, _ = u.position(f"D{ref}")
            require(abs(abs(x - cx) - 1.75) < 1e-5 and y == cy, "indicator alignment")
            tools.append(rod(x, y, 2.40, -4.05, -2.72))
        u.add(
            f"Signals{j}",
            "optics",
            "glass",
            box(cx, cy, 8.3, 4.10, -4.80, -4.05, 0.54),
            "PC sheet",
            0.33,
        )
        ring = remove(
            box(cx, cy, 8.10, 3.96, -4.05, -3.90, 0.45), box(cx, cy, 6.25, 2.72, -4.13, -3.75, 0.50)
        )
        u.add(f"SignalsBond{j}", "optics", "seal", ring, "PSA sheet", 0.51)
    part = remove(part, *tools)

    def drill(board, shell):
        return remove(
            part,
            *[rod(x, y, board, -5.1, 0.12) for x, y in u.seats],
            *[rod(x, y, shell, -6.40, 0.20) for x, y in u.fix + u.side_mount],
            *[rod(x, y, shell, -10.70, -1.60) for x, y in u.clips],
        )

    u.blanks["Frame"] = drill(1.25, 1.60)
    u.add("Frame", "shell", "shell", drill(1.60, 2.00), "PA12")
    for i, (g, bonded) in enumerate(zip(guides, bond), 1):
        u.add(f"Prism{i}", "optics", "guide", g, "PMMA section", 0.74)
        u.add(f"TabBond{i}", "optics", "binder", bonded, "PSA strip")
    buttons(u)
    cover(u)
