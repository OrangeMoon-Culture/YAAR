"""Read the exact KiCad 10 X2, metric G85 drill and IPC-D-356A subset exported by plot.py.

Unrecognised geometry is an error. Coordinates in mm are transformed back to
the F-side drawing with origin at top left. Geometry tests read manufacturing
outputs. The PCB only supplies what the factory should have received.
"""
from __future__ import annotations
import json, csv, re
from pathlib import Path
from collections import Counter, defaultdict
from dataclasses import dataclass
from shapely import box, Point, LineString, Polygon, STRtree, union_all, get_parts
from family import REV
from assembly import ReadBoard, loc, ch, children, attr, require


@dataclass
class Mark:
    mode: str
    net: str
    ref: str
    pin: str
    shape: object
    aperture: tuple
    center: tuple


def pad(kind, w, h, x, y):
    if kind == "C":
        return Point(x, y).buffer(w / 2, quad_segs=48)
    if kind == "R":
        return box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)
    require(kind == "O", "aperture " + kind)
    u = min(w, h)
    return LineString(
        [(x - (w - u) / 2, y - (h - u) / 2), (x + (w - u) / 2, y + (h - u) / 2)]
    ).buffer(u / 2, quad_segs=48)


def scaled(x, y):
    return int(x) / 1e6, -int(y) / 1e6


class Plot:
    def __init__(self, path, model, rev, func):
        self.path = path
        data = path.read_text("utf8").splitlines()
        self.items = []
        self.lines = []
        self.arcs = []
        self.clear = []
        self.function = func
        for header in (
            "%MOMM*%",
            "%FSLAX46Y46*%",
            "%TF.SameCoordinates,Original*%",
            "%TF.FileFunction," + func + "*%",
        ):
            require(header in data, (path, header))
        require(
            any(
                s.startswith("%TF.ProjectId," + model + ",") and s.endswith("," + rev + "*%")
                for s in data
            ),
            path.name + " revision",
        )
        if not func.startswith("Profile"):
            polarity = "Negative" if func.startswith("Soldermask") else "Positive"
            require("%TF.FilePolarity," + polarity + "*%" in data, "polarity " + func)
        require(data[-1] == "M02*", "truncated " + path.name)
        target = self.items
        amap = {}
        aperture = None
        region = None
        pos = None
        angle = False
        net = ref = pin = ""
        for line in data[:-1]:
            if line.startswith(("G04", "%TD.AperFunction*%", "%TF.", "%TA.", "%FS", "%MO")):
                continue
            if line == "%LPD*%":
                target = self.items
                continue
            if line == "%LPC*%":
                require(func.startswith("Legend"), "polarity switch " + func)
                target = self.clear
                continue
            if line == "%TD*%":
                net = ref = pin = ""
                continue
            if line.startswith("%TO.N,"):
                net = line[6:-2]
                continue
            if line.startswith("%TO.P,"):
                ref, pin = line[6:-2].split(",")[:2]
                continue
            if line.startswith("%TO.C,"):
                ref = line[6:-2]
                pin = ""
                continue
            if line.startswith("%ADD"):
                d, k, w, h = re.fullmatch(
                    r"%ADD(\d+)([CRO]),([\d.]+)(?:X([\d.]+))?\*%", line
                ).groups()
                require(d not in amap, "aperture redeclared")
                amap[d] = (k, float(w), float(h or w))
                continue
            if line.startswith("D"):
                aperture = amap[line[1:-1]]
                continue
            if line == "G36*":
                require(region is None, "region already open")
                region = []
                continue
            if line == "G37*":
                require(region and len(region) >= 3, "incomplete polygon")
                # KiCad may use a retraced edge joining a cutout to a contour.
                geom = Polygon(region).buffer(0)
                require(not geom.is_empty and geom.is_valid, "empty region")
                target.append(Mark("polygon", net, ref, pin, geom, (), ()))
                region = None
                continue
            if line == "G75*":
                continue
            if line in ("G01*", "G02*"):
                angle = line == "G02*"
                continue
            m = re.fullmatch(r"X(-?\d+)Y(-?\d+)(?:I(-?\d+)J(-?\d+))?D0([123])\*", line)
            require(m is not None, ("unrecognised", path, line))
            x, y, i, j, op = m.groups()
            xy = scaled(x, y)
            if region is not None:
                require(not angle and not i and op == ("1" if region else "2"), "region operation")
                region.append(xy)
            elif op == "3":
                require(not angle and not i and aperture, "flash")
                target.append(Mark("flash", net, ref, pin, pad(*aperture, *xy), aperture, xy))
            elif op == "1":
                require(aperture[0] == "C" and pos, "line aperture")
                if angle:
                    require(func.startswith("Profile") and i, "unexpected arc")
                    off = scaled(i, j)
                    self.arcs.append((pos, xy, tuple(round(u + v, 6) for u, v in zip(pos, off))))
                else:
                    require(not i, "unexpected offsets")
                    geom = LineString([pos, xy]).buffer(aperture[1] / 2, quad_segs=48)
                    target.append(Mark("stroke", net, ref, pin, geom, aperture, xy))
                    self.lines.append((pos, xy))
            pos = xy
        require(region is None, "unclosed region")

    def solid(self):
        area = union_all([p.shape for p in self.items])
        if self.clear:
            area = area.difference(union_all([p.shape for p in self.clear]))
        return area


def outline(g, w, h):
    a = 3
    points = [(a, 0), (w - a, 0), (w, a), (w, h - a), (w - a, h), (a, h), (0, h - a), (0, a)]
    require(
        Counter(g.lines) == Counter((points[i], points[i + 1]) for i in range(0, 8, 2)),
        "profile lines",
    )
    centers = [(w - a, a), (w - a, h - a), (a, h - a), (a, a)]
    require(
        Counter(g.arcs)
        == Counter((points[i], points[(i + 1) % 8], c) for i, c in zip(range(1, 8, 2), centers)),
        "corner arcs",
    )
    return box(a, a, w - a, h - a).buffer(a, quad_segs=180)


def holes(path, plated):
    lines = path.read_text("utf8").splitlines()
    need = f'Plated,1,{len(COPPER)},PTH' if plated else f'NonPlated,1,{len(COPPER)},NPTH'
    for text in ("M48", "G90", "METRIC", "; #@! TF.FileFunction," + need):
        require(text in lines, (path, text))
    require(lines[-1] == "M30", "drill truncated")
    tools = {}
    tool = None
    results = []
    for row in lines[1:-1]:
        if row.startswith(";") or row in ("FMAT,2", "METRIC", "%", "G90", "G05"):
            continue
        if row.startswith("T"):
            if "C" in row:
                key, d = row.split("C")
                tools[key] = float(d)
            else:
                tool = tools[row]
            continue
        coords = r"X(-?[\d.]+)Y(-?[\d.]+)"
        m = re.fullmatch(coords + "(?:G85" + coords + ")?", row)
        require(tool and m, (path, row))
        x, y, s, t = m.groups()
        x, y, u, v = map(float, (x, y, s or x, t or y))
        require(x == u or y == v, "slot direction")
        results.append(
            tuple(
                round(k, 6)
                for k in ((x + u) / 2, -(y + v) / 2, tool + abs(x - u), tool + abs(y - v))
            )
        )
    return results


def model_drill(b):
    via = {}
    for v in children(b.tree, "via"):
        xy = tuple(round(k, 6) for k in loc(v))
        d = float(attr(v, "drill"))
        require(d == 0.25 and float(attr(v, "size")) == 0.50 and xy not in via, "unexpected via")
        via[xy] = attr(v, "net")
    pth = [(*xy, 0.25, 0.25) for xy in via] + [(*p.rect()[:2], *p.dr) for p in b.holes if p.pin]
    npth = [(*p.rect()[:2], *p.dr) for p in b.holes if not p.pin]
    return via, pth, npth


def inspect_mask(b, side, mask, silk, paste):
    expected = [p for p in b.mask if p.side == side]
    openings = [p.shape for p in mask.items]
    ids = set()
    tree = STRtree(openings)
    min_expansion = 1.0
    for p in expected:
        i = tree.nearest(Point(p.x, p.y))
        require(i not in ids, "merged mask " + p.name())
        ids.add(i)
        geom = openings[i]
        cu = p.sized(-0.025).outline()
        err = cu.buffer(0.025).hausdorff_distance(geom)
        margin = cu.distance(geom.boundary)
        # KiCad approximates curved features by chords. Limit the discrepancy
        # and also require positive clearance on the finished output.
        require(
            geom.covers(cu) and margin > 0.019 and err < 0.005,
            (side, p.name(), "mask", margin, err),
        )
        min_expansion = min(margin, min_expansion)
    require(len(ids) == len(openings), "unexpected soldermask opening")
    need = Counter((p.ref, p.x, p.y, p.w, p.h) for p in b.paste if p.side == side)
    actual = Counter()
    for k in paste.items:
        require(k.mode == "flash" and k.aperture[0] == "R", "non-rectangular paste")
        actual[(k.ref, *k.center, *k.aperture[1:])] += 1
        require(
            openings[tree.nearest(Point(k.center))].covers(k.shape), "paste outside mask " + k.ref
        )
    require(need == actual, ("paste", side, need - actual, actual - need))
    legend = silk.solid()
    require(
        legend.area > 1.0 and legend.intersection(union_all(openings)).area < 1e-6,
        "silk printed on copper",
    )
    return min_expansion


def flash_check(b, g, index, via):
    """Verify every flash/terminal against physical side, geometry and X2 name."""
    need = Counter()
    for xy, net in via.items():
        need[(*xy, "C", 0.50, 0.50, net, "", "")] += 1
    for p in b.lands.values():
        if not p.dr and (
            (index == 0 and p.side != "F") or (index == BOTTOM and p.side != "B") or index not in (0, BOTTOM)
        ):
            continue
        ref, pin = (p.ref, p.pin) if index in (0, BOTTOM) else ("J1", "")
        need[(p.x, p.y, p.shape[0].upper(), p.w, p.h, p.net, ref, pin)] += 1
    got = Counter()
    for a in g.items:
        require(bool(a.net), "missing X2 net attribute")
        if a.mode == "flash":
            net = "NC" if a.net.startswith("unconnected-") else a.net
            got[(*a.center, *a.aperture, net, a.ref, a.pin)] += 1
    require(
        need == got,
        ("land mismatch", index, (need - got).most_common(1), (got - need).most_common(1)),
    )


def connectivity(b, plots, drilled, unplated, outline_shape):
    """Build an electrical graph solely from copper geometry and plated holes.
    The electrical names are used only after all conductive islands have been found.
    """
    via, _, _ = model_drill(b)
    barrels = {}
    for x, y, w, h in drilled:
        require(w < h or w == h, "unexpected horizontal slot")
        barrels[(x, y)] = (x + w / 2 + 0.07, y)
    drills = union_all([pad("C" if w == h else "O", w, h, x, y) for x, y, w, h in drilled])
    npth = union_all([pad("C", w, h, x, y) for x, y, w, h in unplated])
    tag = {}
    edges = {}

    def root(key):
        edges.setdefault(key, key)
        if edges[key] != key:
            edges[key] = root(edges[key])
        return edges[key]

    terminals = {}
    raw_count = 0
    min_web = 1.0
    closest = ()
    for idx, g in enumerate(plots):
        flash_check(b, g, idx, via)
        geom = union_all([m.shape for m in g.items], grid_size=0.000001)
        require(
            outline_shape.covers(geom) and geom.distance(outline_shape.boundary) > 0.2999,
            "copper at board edge",
        )
        require(npth.distance(geom) > 0.1999, ("NPTH copper", idx, npth.distance(geom)))
        # Remove bores before testing continuity. X2 flashes themselves are solid.
        parts = [v for v in get_parts(geom.difference(drills)) if v.area > 1e-9]
        tree = STRtree(parts)

        def island(xy):
            selected = tree.query(Point(xy), predicate="within")
            require(len(selected) == 1, ("no copper contact", idx, xy))
            return idx, int(selected[0])

        raw_count += len(parts)
        for xy, edge in barrels.items():
            k = island(edge)
            if xy not in tag:
                tag[xy] = k
            else:
                edges[root(k)] = root(tag[xy])
        for p in b.lands.values():
            if not p.dr and idx == (0 if p.side == "F" else BOTTOM):
                terminals[p.name()] = island((p.x, p.y))
            elif p.dr and idx == 0:
                terminals[p.name()] = tag[(p.x, p.y)]
        # Mask-approximation errors cannot explain contact between separate copper nets.
        for i, z in enumerate(parts):
            for j in tree.query(z, predicate="dwithin", distance=0.30):
                if j > i:
                    gap = z.distance(parts[j])
                    if gap < min_web:
                        min_web = gap
                        from shapely.ops import nearest_points
                        closest = (COPPER[idx], *[tuple(pt.coords[0]) for pt in nearest_points(z,parts[j])])
    require(len(terminals) == len(b.lands), "missing copper terminals")
    logical = defaultdict(set)
    electrical = defaultdict(set)
    for k, q in terminals.items():
        net = b.lands[k].net
        if net == "NC":
            net = k
        logical[net].add(root(q))
        electrical[root(q)].add(net)
    for xy, net in via.items():
        electrical[root(tag[xy])].add(net)
    faults = {n: s for n, s in logical.items() if len(s) > 1}
    shorts = [s for s in electrical.values() if len(s) > 1]
    require(not faults and not shorts, ("copper islands", list(faults)[:8], shorts[:3]))
    live = {p.net for p in b.lands.values() if p.net != "NC"}
    nc = sum(p.net == "NC" for p in b.lands.values())
    require((len(live), nc) == (LIVE, NC), ("pin net census", len(live), nc))
    require(len(logical) == len(electrical) == LIVE+NC, ("unanchored copper net", len(electrical)))
    require(len(edges) == raw_count, ("floating copper island", raw_count - len(edges)))
    require(min_web >= 0.14999, ("etch gap between disjoint copper areas", min_web, closest))
    return len(logical), raw_count, min_web


def ipc(b, path):
    data = path.read_text("utf8").splitlines()
    require(
        data[-1].strip() == "999" and "P  UNITS CUST 0" in map(str.strip, data),
        "IPC units or terminator",
    )
    table = {}
    seen = set()
    vias = []
    npth = []
    for row in data:
        if row.startswith("P  NNAM"):
            k, v = row[8:].split()
            table[k] = v
        if row.startswith("P  ") or row.startswith("999"):
            continue
        code = row[:3]
        require(code in ("327", "317", "367") and len(row) == 80, "IPC record")
        short = row[3:20].strip()
        net = table.get(short, short)
        ref = row[20:26].strip()
        pin = row[27:31].strip()
        side = row[38:41]
        x = int(row[42:49]) * 0.00254
        y = -int(row[50:57]) * 0.00254
        w, h = int(row[58:62]) * 0.00254, int(row[63:67]) * 0.00254
        if not h:
            h = w
        if int(row[68:71]) % 180:
            w, h = h, w
        if code == "367":
            require(net == "N/C" and side == "A00" and row[37] == "U", "IPC tooling")
            npth.append((x, y, w, h))
            continue
        if ref == "VIA":
            require(
                code == "317"
                and side == "A00"
                and abs(w - 0.50) < 0.0013
                and row[32:38] == "D0098P",
                "IPC via",
            )
            vias.append((x, y, net))
            continue
        name = ref + "." + pin
        require(name not in seen and name in b.lands, "duplicate or unknown " + name)
        seen.add(name)
        p = b.lands[name]
        if net.startswith("unconnected-"):
            require(net == f"unconnected-({ref}-{p.function}-Pad{pin})", ("IPC NC", name, net))
            net = "NC"
        expect = "A00" if p.dr else "A01" if p.side == "F" else f"A{len(COPPER):02d}"
        require(
            net == p.net and side == expect and code == ("317" if p.dr else "327"),
            (name, net, side),
        )
        require(
            max(abs(u - v) for u, v in zip((x, y, w, h), p.rect())) < 0.00128,
            ("IPC land", name, (x, y, w, h), p.rect()),
        )
    require(seen == set(b.lands), "IPC missing connections")
    v, _, n = model_drill(b)
    require(len(vias) == len(v) and len(npth) == len(n), "IPC drilling totals")
    for x, y, net in vias:
        xy = (round(x, 1), round(y, 1))
        require(
            max(abs(x - xy[0]), abs(y - xy[1])) < 0.00128 and v.pop(xy, None) == net,
            "IPC via coordinates or net",
        )
    for x, y, w, h in npth:
        targets = [p for p in n if max(abs(u - z) for u, z in zip(p, (x, y, w, h))) < 0.00128]
        require(len(targets) == 1, "IPC NPTH")
        n.remove(targets[0])
    return len(seen) + len(vias) + len(npth)


COPPER = ("F", "In1", "In2", "In3", "In4", "B") if REV=="C2" else (
    "F","In1","In2","In3","In4","In5","In6","B")
BOTTOM=len(COPPER)-1
LIVE,NC=(96,31) if REV=="C2" else (121 if REV=="E1" else 111,34)
FUNCTIONS = {
    **{
        f"{p}_Cu": f"Copper,L{i}," + ("Top" if i == 1 else "Bot" if i == len(COPPER) else "Inr")
        for i, p in enumerate(COPPER, 1)
    },
    **{
        f"{s}_{k}": name + "," + side
        for s, side in [("F", "Top"), ("B", "Bot")]
        for k, name in [("Mask", "SolderMask"), ("Silkscreen", "Legend"), ("Paste", "SolderPaste")]
    },
    "Edge_Cuts": "Profile",
}
LAYERS = ",".join(k.replace("_", ".") for k in FUNCTIONS)


def load_plots(b, d):
    job = json.loads((d / (b.model + "-job.gbrjob")).read_text("utf8"))
    spec = job["GeneralSpecs"]
    # Size in .gbrjob encloses the 50 um profile stroke. The profile centreline
    # defines finished size, independently tested with outline().
    require(
        spec["ProjectId"]["Name"] == b.model and spec["ProjectId"]["Revision"] == b.rev == REV,
        "job revision",
    )
    require(
        spec["LayerNumber"] == len(COPPER) and spec["BoardThickness"] == 1.20 and spec["Finish"] == "ENIG",
        "board specification",
    )
    require(spec["Size"] == {"X": b.w + 0.05, "Y": b.h + 0.05}, "job size")
    stack = job["MaterialStackup"]
    require(
        [(p["Name"], p["Thickness"]) for p in stack if p["Type"] == "Copper"]
        == list(zip([s + ".Cu" for s in COPPER], [0.035]+[0.018]*(len(COPPER)-2)+[0.035])),
        "stackup",
    )
    require(
        [(p["Material"], p["Thickness"]) for p in stack if p["Type"] == "Dielectric"]
        == [("FR4", h) for h in ([0.1, 0.22, 0.398, 0.22, 0.1] if REV=="C2" else [.077,.20,.077,.294,.077,.20,.077])],
        "dielectrics",
    )
    files = job["FilesAttributes"]
    paths = {f["Path"]: f for f in files}
    require(len(files) == len(paths) == len(FUNCTIONS), "missing, duplicate or unknown layer")
    plots = {}
    for role, func in FUNCTIONS.items():
        name = f"{b.model}-{role}.gbr"
        require(name in paths and paths[name]["FileFunction"] == func, ("job layer", name))
        pol = "Negative" if role.endswith("Mask") else "Positive"
        require(paths[name]["FilePolarity"] == pol, ("job polarity", name))
        tag = (
            func.replace("SolderPaste", "Paste")
            .replace("SolderMask", "Soldermask")
            .replace("Profile", "Profile,NP")
        )
        plots[role] = Plot(d / name, b.model, b.rev, tag)
    return plots


def drill_check(b, pth, npth):
    v, p, n = model_drill(b)
    require(Counter(pth) == Counter(p), "PTH coordinates, diameters or slots")
    require(Counter(npth) == Counter(n), "NPTH coordinates or diameters")
    require(len(pth) == len(v) + 4 and len(npth) == 6, "drill totals")


def filled(b, path, pth):
    locations = {}
    for via in children(b.tree, "via"):
        f = attr(via, "filling")
        require(f in ("yes", "no") and f == attr(via, "capping"), "fill / cap combination")
        if f == "yes":
            xy = tuple(round(k, 6) for k in loc(via))
            locations[xy] = attr(via, "net")
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f)
        require(
            next(rows)
            == [
                "EP",
                "Board X right mm",
                "Board Y down mm",
                "Plot X right mm",
                "Plot Y up mm",
                "Drill mm",
                "Required process",
            ],
            "VIPPO header",
        )
        eps = Counter()
        for ep, x, y, u, v, d, process in rows:
            x, y, u, v, d = map(float, (x, y, u, v, d))
            require(
                (x, y) == (u, -v) and d == 0.25 and (u, -v, d, d) in pth, ("VIPPO coordinates", ep)
            )
            require(process == "resin filled planarized plated over", "VIPPO instructions")
            require(
                locations.pop((x, y), None) == b.lands[ep].net == "GND", "VIPPO net or location"
            )
            require(
                b.lands[ep].outline().covers(Point(x, y).buffer(d / 2)), "VIPPO outside exposed pad"
            )
            eps[ep] += 1
    require(not locations and eps == {"U2.17": 2, "U4.47": 4, "U9.9": 2}, "VIPPO totals")


def audit(b, d, fill_path, faults=False):
    g = load_plots(b, d)
    edge = outline(g["Edge_Cuts"], b.w, b.h)
    p = holes(d / (b.model + "-PTH.drl"), True)
    n = holes(d / (b.model + "-NPTH.drl"), False)
    drill_check(b, p, n)
    filled(b, fill_path, p)
    ip = d / (b.model + ".d356")
    count = ipc(b, ip)
    messages = [
        f"PASS {len(FUNCTIONS)} X2 files, {len(COPPER)}L FR4 1.20 ENIG, {b.w:g} x {b.h:g} R3 profile centreline",
        f"PASS {len(p)-4} via drills (8 filled/capped) + 4 PTH slots + {len(n)} NPTH, all centres and sizes",
        f"PASS {count} IPC-D-356 records: side, net names, centres and pad sizes at 0.00254 mm resolution",
    ]
    for side in "FB":
        mask, silk, paste = [g[side + "_" + k] for k in ("Mask", "Silkscreen", "Paste")]
        margin = inspect_mask(b, side, mask, silk, paste)
        messages.append(
            f"PASS {side}: {len(mask.items)} openings, minimum drawn expansion {margin:.6f} mm, {len(paste.items)} paste apertures, no silk on openings"
        )
    plots = [g[k + "_Cu"] for k in COPPER]
    nets, islands, web = connectivity(b, plots, p, n, edge)
    messages.append(
        f"PASS {len(b.lands)} pads: {islands} pieces after drilling -> {nets} electrical groups ({LIVE} nets + {NC} independent NC); no short, open or detached island"
    )
    messages.append(
        f"PASS disjoint copper gap {web:.6f} mm minimum; outline gap >=0.30 mm, NPTH gap >=0.20 mm"
    )
    if faults:
        messages.extend(reject_faults(b, g, edge, p, n, ip, fill_path))
    return messages


def reject_faults(b, g, edge, p, n, ip, fill_path):
    """Mutate scratch copies, including geometry errors which preserve all X2 names."""
    from copy import copy
    from tempfile import TemporaryDirectory

    def reject(reason, op):
        try:
            op()
        except ValueError as exc:
            if reason in str(exc):
                return
            raise
        raise RuntimeError("undetected fault: " + reason)

    with TemporaryDirectory() as work:
        out = Path(work) / "test"
        data = fill_path.read_text("utf-8-sig")
        out.write_text(data.replace(",-", ",", 1), encoding="utf8")
        reject("VIPPO coordinates", lambda: filled(b, out, p))
        data = ip.read_text("utf8")
        wrong = re.sub(r"(?m)^327GND ", "327VBUS", data, count=1)
        require(data != wrong, "missing IPC example")
        out.write_text(wrong, encoding="utf8")
        reject("VBUS", lambda: ipc(b, out))
        data = (ip.parent / (b.model + "-PTH.drl")).read_text("utf8")
        out.write_text(re.sub(r"(?m)^X[^\n]+G85[^\n]+\n", "", data, count=1), encoding="utf8")
        reject("PTH coordinates", lambda: drill_check(b, holes(out, True), n))

    paste = copy(g["B_Paste"])
    paste.items = paste.items[1:]
    reject("paste", lambda: inspect_mask(b, "B", g["B_Mask"], g["B_Silkscreen"], paste))
    plots = [g[k + "_Cu"] for k in COPPER]
    back = copy(plots[-1])

    def recheck():
        connectivity(b, plots[:-1] + [back], p, n, edge)

    original = plots[-1].items
    back.items = [m for m in original if not (m.mode == "stroke" and m.net == "L0R")]
    require(len(back.items) < len(original), "missing D1 example")
    reject("copper islands", recheck)
    points = [b.lands[k].rect()[:2] for k in ("D1.1", "D1.2")]
    bridge = Mark(
        "stroke", "L0R", "", "", LineString(points).buffer(0.10), ("C", 0.20, 0.20), points[1]
    )
    back.items = original + [bridge]
    reject("copper islands", recheck)
    return [
        "PASS rejected: flipped VIPPO Y, wrong IPC net, missing G85 slot, missing stencil flash, open D1 cathode, D1 short to VLED"
    ]
