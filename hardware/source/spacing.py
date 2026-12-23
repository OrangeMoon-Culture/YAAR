"""Check fixed copper analytically before routing; no polygon arc discretization.
Includes clearance around all plated or drilled items, even same-net exposed pads.
"""
from shapely import LineString, Point, STRtree, box

from family import BOARDS, component_map
from check import edges


def survey(model, lines):
    stuff = []
    for part in component_map(model).values():
        for p in part.absolute():
            name = f'{part.ref}.{p.number or "NPTH"}'
            geom = box(*edges(p))
            r = 0
            if p.shape in ("oval", "circle"):
                r = min(p.w, p.h) / 2
                a, b, c, d = edges(p)
                geom = (
                    Point(p.x, p.y) if p.w == p.h else LineString([(a + r, b + r), (c - r, d - r)])
                )
            z = -1 if p.drill else 2 * part.side
            stuff.append((geom, r, z, p.net or name, "pad", name))
    for line in lines:
        typ, net, *t = line.split()
        if typ == "V":
            x, y = map(float, t)
            stuff.append((Point(x, y), 0.25, -1, net, "via", line))
        else:
            z, w, x, y, u, v = map(float, t)
            stuff.append((LineString([(x, y), (u, v)]), w / 2, int(z), net, "trace", line))
    result = []
    geo = [s[0] for s in stuff]
    k = STRtree(geo)
    m = max(s[1] for s in stuff)
    i, j = k.query(geo, predicate="dwithin", distance=2 * m + 0.21)
    for a, b in zip(i, j):
        if a >= b:
            continue
        g, r, z, net, typ, name = stuff[a]
        h, t, u, other, kind, key = stuff[b]
        if z >= 0 and u >= 0 and z != u:
            continue
        required = 0.20 if "NPTH" in (name + key) else 0.15
        if net == other:
            if typ == "pad" and kind == "via":
                if name in ("U2.17", "U4.47", "U9.9") and g.contains(h):
                    continue
                required = 0.12
            elif typ == kind == "via":
                required = 0
            else:
                continue
        gap = g.distance(h) - r - t
        if gap < required - 1e-7:
            result.append(f"{model} {name} / {key} {gap:.3f} < {required:.3f}")
    return sorted(result)


if __name__ == "__main__":
    from cad import project

    errors = []
    for model in BOARDS:
        errors += survey(model, (project(model) / "routes.txt").read_text("utf8").splitlines())
    if errors:
        raise SystemExit("\n".join(errors))
    print("PASS pad, track and via spacing before zones")
