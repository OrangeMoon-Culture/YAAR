"""FA2. Lower profile retaining frame for the existing C1 and intact display."""
from model import *


class Compact(Set):
    board_screw = 3.5

    def __init__(self, model):
        super().__init__(model)
        self.ext = self.a + 3.05
        self.top = -10.65
        self.bottom = self.h + 4.9
        self.fix = [
            (s * (self.a + (4.05 if y > 51 and model == "EF47" else 2.90)), y)
            for s in (-1, 1)
            for y in (7, 51, self.h - (36.8 if model == "EF47" else 28.5), self.h - 4.5)
        ]

    def profile(self, z0, z1, long=False):
        return join(
            block(-self.ext, self.ext, self.top if long else -3.5, self.bottom, z0, z1, 3.9),
            *[rod(x, y, 6.40, z0, z1) for x, y in self.fix],
            *[box(s * (self.a + 2.4), 21.5, 5.15, 10.8, z0, z1, 1.5) for s in (-1, 1)],
        )

    def route_screen(self, lift):
        compact_loom(self, lift)


def face(u):
    a, h = u.a, u.h
    part = remove(
        u.profile(-10, 0, True),
        u.tab(-14, 0.2),
        block(-a - 0.68, a + 0.68, -0.68, h + 0.68, -2.7, 0.15, 2.25),
        block(-a - 0.78, a + 0.78, -0.75, h + 0.75, -12.5, -3.80, 0.75),
        *u.keys(),
        *u.plugs(),
        *[rod(x, y, 7.4, -12.3, -9) for x, y in u.clips],
    )
    windows = []
    for i in [*range(1, 11), 17, 18, 19, 20]:
        x, y = u.b.pos[f"D{i}"][:2]
        windows.append(rod(x - a, y, 5.2 if i <= 10 else 2.55, -4.1, -2.50))
    for j in range(3):
        pitch = (h - 10) / 3
        windows.append(block(-a + 9.35, a - 9.35, 3 + j * pitch, (j + 1) * pitch, -4.1, -2.50, 2))
    part = remove(part, *windows)
    feet = [rod(x, y, 4.05, -3.61, -1.20) for x, y in u.seats]
    lip = remove(
        block(-a - 3.20, a + 3.20, h + 1.15, h + 4.88, -12.08, -9.85, 0.85),
        block(-a - 2.10, a + 2.10, h + 0.1, h + 3.76, -11.10, -9.75, 0.5),
    )
    stop = box(0, -2.59, 20, 1.10, -11.2, -9.78, 0.35)
    rails = [
        box(s * (a + 2.5), y, 1.05, 12, -11.10, -9.8, 0.42)
        for s in (-1, 1)
        for y in (10.5, h / 2, h - 10.5)
    ]
    part = join(part, lip, stop, *rails, *feet)

    def bore(minor, major):
        return remove(
            part,
            *[rod(x, y, minor, -3.9, 0.2) for x, y in u.seats],
            *[rod(x, y, major, -5.1, 0.2) for x, y in u.fix],
            *[rod(x, y, major, -12.5, -2.7) for x, y in u.clips],
        )

    u.blanks["Frame"] = bore(1.25, 1.6)
    u.add("Frame", "shell", "nylon", bore(1.60, 2.00), "PA12")
    keycaps(u)
    for i, (x, y) in enumerate(u.clips):
        cam = remove(
            join(
                rod(x, y, 6.7, -12.08, -9),
                block(x - 2.42, x + 2.42, y - 2.42, y + 7.4, -12.08, -10.98, 2.38),
            ),
            rod(x, y, 2.4, -12.60, -8.9),
            rod(x, y, 4.50, -12.50, -10.43),
        )
        u.add(f"Cam{i+1}", "latch", "cap", cam, "PA12")
        u.add(f"Washer{i+1}", "mount", "coating", tube(x, y, 4.1, 2.2, -10.73, -10.43))
        u.add(f"Pivot{i+1}", "mount", "screw", screw(x, y, 2, -10.73, -3.73, 3.9, 1.18, True))
    u.add(
        "Diffuser",
        "optics",
        "guide",
        box(0, h / 2, u.w + 0.80, h + 0.80, -4.20, -3.8, 0.70),
        "PC sheet",
        0.76,
    )
    u.add(
        "Spacer",
        "optics",
        "tp",
        remove(
            box(0, h / 2, u.w + 0.55, h + 0.55, -4.60, -4.20, 0.70),
            box(0, h / 2, u.w - 4, h - 4, -4.80, -4, 1.35),
        ),
        "PET sheet",
    )
    u.add(
        "Inlay", "insert", "tape", box(0, h / 2, u.w - 0.1, h - 0.1, -4.75, -4.60, 0.4), "template"
    )
    u.add("Pass", "insert", "card", box(0, h / 2, u.w, h, -9.75, -4.75, 0.42), "reference")
    u.add(
        "Cover",
        "window",
        "glass",
        block(-a - 1.72, a + 1.72, -1.48, h + 3.25, -10.75, -10, 0.95),
        "PC sheet",
        0.18,
    )


def stiffeners(u):
    a, h = u.a, u.h
    return [
        block(-a + 0.8, a - 0.8, h - 1.25, h + 0.27, 6.5, 13.15, 0.52),
        block(-14.55, 12.55, h - 34.7, h - 32.9, 8.80, 13.15, 0.72),
        block(-a + 0.4, a - 0.4, 4.65, 7.66, 11.28, 13.15, 0.92),
        block(-a + 0.92, a - 0.92, 10.90 + u.dy, 18.62 + u.dy, 11.70, 13.15, 0.9),
        *[mirrored(s, block(17.05, 19.35, 6.4, 43 + u.dy, 9.75, 13.15, 0.68)) for s in (-1, 1)],
        *[mirrored(s, block(17.05, 18.20, 6, 55.0 + u.dy, 10.84, 13.15, 0.48)) for s in (-1, 1)],
        *[mirrored(s, block(18.0, a - 0.92, 46.30, 52.80, 11.92, 13.15, 0.9)) for s in (-1, 1)],
    ]


def rear(u):
    a, h = u.a, u.h
    part = remove(
        u.profile(0, 12.80),
        block(-a - 0.68, a + 0.68, -0.68, h + 0.68, -0.2, 13, 2.25),
        *u.keys(),
        *u.plugs(),
    )
    part = deck_parts(u, part)
    part = remove(
        part,
        *u.plugs(),
        *[rod(x, y, 2.48, -0.15, 13.1) for x, y in u.fix],
        *[rod(x, y, 6.82, 11.3, 13.1) for x, y in u.fix],
    )
    if u.model == "EF47":
        # The socket at Y=83.2 is tangent to the inner rail to within .04.
        # Mill straight through to the inside, leave no wedge of unsupported powder.
        part = remove(
            part,
            *[
                mirrored(s, block(a - 0.55, a + 4.05, h - 40.21, h - 33.39, 11.30, 13.10))
                for s in (-1, 1)
            ],
        )
    u.blanks["Carrier"] = remove(part, *[rod(x, y, 1.60, -0.15, 8.2) for x, y in u.panel])
    u.add(
        "Carrier",
        "support",
        "lid",
        remove(part, *[rod(x, y, 2, -0.15, 8.2) for x, y in u.panel]),
        "PA12",
    )
    lid = join(
        *stiffeners(u),
        u.profile(12.80, 14.10),
        box(0, 36.8 + u.dy, 37.40, 38.40, 11.70, 13.15, 1.75),
        *[rod(x, y, 6.24, 11.50, 14.10) for x, y in u.fix],
    )
    lid = remove(
        lid,
        box(0, 36.8 + u.dy, 30.4, 31.6, 11.2, 14.7, 1.0),
        box(0, 36.8 + u.dy, 34.50, 35.75, 12.60, 14.7, 1.10),
        *[rod(x, y, 2.48, 11.3, 14.2) for x, y in u.fix],
        *[rod(x, y, 4.42, 12.50, 14.2) for x, y in u.fix],
    )
    u.add("Back", "rear", "lid", lid, "PA12")
    u.add(
        "ScreenLens",
        "rear",
        "glass",
        box(0, 36.8 + u.dy, 33.95, 35.2, 12.75, 14.00, 1.05),
        "PC sheet",
        0.12,
    )
    for j, (x, y) in enumerate(u.fix):
        u.add(f"CaseFix{j+1}", "fastener", "screw", screw(x, y, 2, -3.5, 12.5, 3.90, 1.45))


def make_compact(model, wires=True):
    u = Compact(model)
    pcb(u)
    face(u)
    rear(u)
    display(u)
    pack(u)
    if wires:
        harnesses(u)
    return u


def compact_loom(u, lift):
    from strands import install

    install(u, lift)
