"""Build an inert set. The full assembly is never powered during fit trials."""
from copy import copy
from layout import *
from loom import swept, HALF, pack_segments, JST_SWEEP
from sequence import travel, no_hit, penetrates, LIMIT


def install(u, progress=False):
    base = {"Frame": u["Frame"]}
    steps = 0

    def take(*names):
        return {name: u[name] for name in names}

    def select(*sections):
        return {p.name: p.shape for p in u.items.values() if p.section in sections}

    def pref(*prefix):
        return {k: u[k] for k in u.items if k.startswith(prefix)}

    def stage(name, parts, dz, update=True):
        nonlocal steps
        require(not (base.keys() & parts.keys()), "double counted")
        steps += travel(parts, base, (0, 0, dz))
        if update:
            base.update(parts)
        if progress:
            print(name, steps, flush=True)

    def driver(points, d, z):
        for x, y in points:
            no_hit(rod(x, y, d, z, 24), *base.values())

    # Two status windows bond from the front. Ten guides seat before the circuit.
    stage("signals", pref("Signals"), -2.0)
    stage("prisms", pref("Prism", "TabBond"), 11.0)
    # Guide the soldered LRA, screen bridge and both keys in the same nest.
    core = select("board", "display", "keys", "haptic") | take(
        "Ribbon", "Stiffener", "HapticBracket", "LRA1", "LRA2"
    )
    stage("core", core, 9.0)
    stage("board screws", pref("BoardFix"), 7.0)
    driver(u.seats, 3.0, 1.20)
    stage("motor screws", pref("CoinFix"), 11.0)
    driver(u.side_mount, 3.0, 6.71)
    # Lower the cold substitute with the connector at full withdrawal. The straight
    # run of the crimp then travels 4 mm. Axial feed checked in review.wiring().
    free = copy(u)
    free.items = {}
    free.bends = {}
    free.paths = {}
    for j in range(1, 5):
        swept(free, f"Pack{j}", "negative", HALF, pack_segments(u, j, JST_SWEEP))
    free_parts = {name: i.shape for name, i in free.items.items()}
    plug = u["J2Mate"].translate((0, JST_SWEEP, 0))
    stage("disconnected pack", select("cell") | free_parts | {"J2Mate": plug}, 11.0, False)
    base.update(select("cell") | pref("Pack") | take("J2Mate"))
    stage("lid", take("Back", "ScreenLens", "LensBond"), 10.0)
    stage("lid screws", pref("BackFix"), 13.0)
    driver(u.fix, 3.0, 9.06)
    # A straight driver must clear the installed bridge, including head access.
    n = len(u.fix) + len(u.side_mount) + len(u.seats)
    for x, y in u.seats:
        if y > 10:
            continue
        require(penetrates(rod(x, y, 4.50, 1.19, 7.0), u["Carrier"]) > LIMIT, "missed driver jam")
    u.log.append(
        f"PASS staged assembly incl. rear-fed prisms, board nest, unplugged pack, rear lid. {steps} narrow checks <=0.25 pitch."
    )
    u.log.append(
        f"PASS {n} drivers from display side, diameter 3.00. Oversize 4.50 rejected at upper board screws."
    )


if __name__ == "__main__":
    from back import make

    for m in BOARDS:
        u = make(m)
        print(m, flush=True)
        install(u, True)
        print(*u.log, sep="\n", flush=True)
