"""Independent connectivity preflight for manual routes and router output.
Trace centre lines must meet on the common 0.10 mm grid or in a declared pad.
Every plane island must already have a plated return. KiCad checks actual copper.
"""
from collections import defaultdict
from parts import BOARDS, component_map, ROOT

PLANES = {"GND", "SYS", "+3V3"}


def grid(token):
    x = 10 * float(token)
    if abs(x - round(x)) > 0.00001:
        raise ValueError(f"off-grid centreline at {token}")
    return round(x)


def check(model, lines, selected=None):
    nets = defaultdict(dict)
    anchors = defaultdict(set)
    ranks = {}

    def root(net, a):
        parent = nets[net]
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def link(net, a, b):
        a, b = root(net, a), root(net, b)
        if a == b:
            return
        if ranks.get(a, 0) < ranks.get(b, 0):
            a, b = b, a
        nets[net][b] = a
        ranks[a] = ranks.get(a, 0) + 1

    for line in lines:
        tokens = line.split()
        if not tokens or tokens[0].startswith("#"):
            continue
        kind, net, *coords = tokens
        if kind == "V":
            x, y = map(grid, coords)
            link(net, (x, y, 0), (x, y, 1))
            link(net, (x, y, 0), (x, y, 2))
            anchors[net].add((x, y, 0))
        elif kind == "T":
            z = int(coords[0])
            x, y, u, v = map(grid, coords[2:])
            n = max(abs(x - u), abs(y - v))
            if n == 0 or abs(x - u) not in (0, n) or abs(y - v) not in (0, n):
                raise ValueError(line)
            for i in range(1, n + 1):
                link(net, (x, y, z), (x + (u - x) * i // n, y + (v - y) * i // n, z))
        else:
            raise ValueError(line)
    centers = {n: list(v) for n, v in nets.items()}
    pads = 0
    errors = []
    for part in component_map(model).values():
        for p in part.absolute():
            ref = f"{part.ref}.{p.number}"
            if not p.net or (selected is not None and ref not in selected):
                continue
            net = p.net
            # Intersections count only strictly inside copper, away from pad rounding.
            for x, y, z in centers.get(net, ()):
                if not p.drill and z != 2 * part.side:
                    continue
                if abs(x / 10 - p.x) < p.w / 2 - 0.015 and abs(y / 10 - p.y) < p.h / 2 - 0.015:
                    link(net, ref, (x, y, z))
            if p.drill:
                anchors[net].add(ref)
                root(net, ref)
            if ref not in nets[net]:
                errors.append(f"{ref} no centreline reaches pad")
            pads += 1
    for net, points in nets.items():
        groups = defaultdict(list)
        for point in points:
            groups[root(net, point)].append(point)
        if net in PLANES:
            feeders = {root(net, v) for v in anchors[net]}
            for key, island in groups.items():
                if key not in feeders:
                    errors.append(f"{net} unanchored island near {island[0]}")
        elif len(groups) != 1:
            errors.append(f"{net} split at {[g[0] for g in groups.values()]}")
        for key, island in groups.items():
            if not any(isinstance(v, str) for v in island):
                errors.append(f"{net} path without a terminal near {island[0]}")
    if errors:
        raise ValueError(model + " / " + "; ".join(errors))
    return len(nets), pads


def reject(model, lines, expected):
    try:
        check(model, lines)
    except ValueError as error:
        if expected in str(error):
            return
        raise
    raise AssertionError(f"{model} did not catch {expected}")


def main():
    log = []
    for model in BOARDS:
        lines = (ROOT / "hardware" / model / "routes.txt").read_text("utf8").splitlines()
        nets, pads = check(model, lines)
        parts = component_map(model)
        # Recreate the two real routing defects and one quantisation defect.
        p = parts["U11"]
        via = f"V +3V3 {p.x+2.1:g} {p.y-.7:g}"
        if via not in lines:
            raise ValueError(via)
        reject(model, [v for v in lines if v != via], "+3V3 unanchored island")
        reject(model, [v for v in lines if not v.startswith("T BAT 0 0.5 ")], "BAT split")
        reject(model, [*lines, "V +3V3 0.05 0.1"], "off-grid centreline")
        log.append(f"PASS {model} {nets} nets {pads} live pads, 3 negative controls caught")
    (ROOT / "verification" / "topology.txt").write_text(
        "\n".join(log) + "\n", encoding="utf8", newline="\n"
    )
    print(*log, sep="\n")


if __name__ == "__main__":
    main()
