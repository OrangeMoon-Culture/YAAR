"""Check real BOM/placement/net exports against derated MLCC budgets (Python >=3.10).
Optionally cross-check the selected curve extrema with manufacturers' locally saved pages.
"""
import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Per-rail maximum DC bias used in the model. Not operating setpoints.
BIASES = {
    "VBAT_SENSE": 1.5,
    "VCAP": 2.0,
    "VMOT": 3.1,
    "+3V3": 3.4,
    "EPD_V": 3.5,
    "T_OK": 3.4,
    "BAT": 4.3,
    "SYS": 4.5,
    "VLED": 5.3,
    "VBUS": 5.5,
}
# uF, BOM value, package, {bias V: (min,max change % across [0,bias])}.
# Typical Samsung DC Bias plots @25 C. Extrema rounded out to the next 0.1 pp.
# Only the design points are recorded. There is no guaranteed lot minimum in those curves.
CURVES = {
    "CL31B475KBHNNNE": (
        4.7, "4u7 50V X7R", "1206", {3.4: (-0.3, 1.7), 25: (-52.6, 1.7)}
    ),
    "CL21B105KBFNNNE": (
        1, "1u 50V X7R", "0805", {3.4: (-0.4, 1.0), 25: (-39.4, 1.0)}
    ),
    "CL10B104KB8NNNC": (
        0.1,
        "100n 50V X7R",
        "0603",
        {1.5: (0, 0.9), 3.4: (0, 1.2), 4.3: (0, 1.2), 4.5: (0, 1.2), 5.3: (0, 1.2), 5.5: (-0.1, 1.2), 25: (-27.2, 1.2)},
    ),
    "CL10B105KA8NNNC": (
        1,
        "1u 25V X7R",
        "0603",
        {2.0: (-2.6, 0.2), 3.4: (-9.1, 0.2), 3.5: (-9.6, 0.2), 2.5: (-4.7, 0.2), 4.5: (-14.8, 0.2)},
    ),
    "CL21B106KOQNNNE": (10, "10u 16V X7R", "0805", {3.1: (-26.8, 0.1), 3.4: (-30.7, 0.1)}),
    "CL21B475KAFNNNE": (
        4.7,
        "4u7 25V X7R",
        "0805",
        {3.4: (-14.2, 0.9), 3.5: (-15.1, 0.9), 4.5: (-24.1, 0.9), 5.5: (-32.7, 0.9)},
    ),
    "CL31B106KBHNNNE": (10, "10u 50V X7R", "1206", {4.5: (-11.6, 2.4)}),
    "CL31B226KPHNNNE": (22, "22u 10V X7R", "1206", {4.3: (-25.2, 1.8), 5.3: (-34.0, 1.8)}),
}
D_BIASES = {k: v for k, v in BIASES.items() if k != "VMOT"}
D_BIASES.update(VREG_H=2.5, EPD_CORE=2.5, HAP_V=3.4)
D_BIASES.update(dict.fromkeys("VGH VGL EPD_SW VSH1 VSH2 VSL VCOM".split(), 25))
# Lower and upper envelopes used for transient tests, rounded outwards.
# The C23 lower bound is shared with the independent charge-delay check.
TRANSIENT = {
    2: (4, 13),
    10: (0.5, 1.3),
    12: (0.06, 0.13),
    13: (2, 6),
    14: (4, 13),
    17: (9, 29),
    18: (5, 13),
    20: (2, 6),
    21: (4, 13),
    23: (0.4, 1.3),
    26: (8, 29),
    27: (5, 13),
}
# C4/C5 button filters, C15 across motor, C24/C25 Type C signal filters, C31 feedforward.
EXCLUDED = {"C4", "C5", "C15", "C24", "C25", "C31"}


def require(condition, name):
    if not condition:
        raise ValueError(name)


def source(code):
    return "https://product.samsungsem.com/mlcc/" + code[:-1] + ".do"


def recheck(folder):
    for code, (_, _, _, limits) in CURVES.items():
        s = (folder / (code[:-1] + ".html")).read_text("utf8")
        entry = json.JSONDecoder().raw_decode(s[s.rfind("{", 0, s.index('"DCBias"')) :])[0]
        obj = entry["selectPartsList"][0]
        conditions = (float(obj["degC"]), float(obj["dsDcFre"]), float(obj["dsDcSign"]))
        require(
            conditions == ((25, 120, 0.5) if code.startswith("CL31B226") else (25, 1000, 1)),
            conditions,
        )
        pts = sorted((float(p["x"]), float(p["y"])) for p in obj["chartList"][0]["data"])
        require(pts[0] == (0, 0), code)
        for top, expected in limits.items():
            i = next(i for i, (x, y) in enumerate(pts) if x >= top)
            x0, y0 = pts[i - 1]
            x1, y1 = pts[i]
            vals = [p[1] for p in pts[:i]] + [y0 + (top - x0) * (y1 - y0) / (x1 - x0)]
            interval = math.floor(min(vals) * 10) / 10, math.ceil(max(vals) * 10) / 10
            require(interval == expected, (code, top, interval, expected))
        print("checked", source(code), conditions)


def read(board, basename):
    folder = ROOT / "hardware"
    if board.endswith("D"):
        folder /= "D2"
    elif board.endswith("E"):
        folder /= "E1"
    with (folder / board / (basename + ".csv")).open(
        encoding="utf-8-sig", newline=""
    ) as f:
        return list(csv.DictReader(f))


def scan(board):
    daylight = board.endswith("E")
    raw = board.endswith(("D", "E"))
    excluded = (EXCLUDED - {"C15"}) | {"C47"} if raw else EXCLUDED
    biases = D_BIASES if raw else BIASES
    nets = defaultdict(dict)
    for pin in read(board, "pins"):
        if pin["Ref"].startswith("C"):
            nets[pin["Ref"]][pin["Land"]] = pin["Net"]
    placed = {row["Ref"]: row for row in read(board, "placement") if row["Ref"].startswith("C")}
    values, lines, csvrows = {}, [], []
    require(placed.keys() == nets.keys(), board + " cap placement vs pins")
    for row in read(board, "BOM"):
        refs = row["Refs"].split()
        if not refs[0].startswith("C"):
            continue
        require(int(row["Qty"]) == len(refs), row)
        for ref in refs:
            name = row["Manufacturer and order code"]
            require(name == placed[ref]["MPN"], ref)
            if ref in excluded:
                continue
            code = name.removeprefix("Samsung ")
            nominal, value, land, points = CURVES[code]
            require(
                row["Value"] == value
                and row["Land pattern"] == placed[ref]["Land pattern"] == "C_" + land,
                ref,
            )
            rail = nets[ref]["1"]
            floating = raw and ref == "C33"
            low_side = "PUMP" if floating else "GND"
            require(nets[ref]["2"] == low_side and ref not in values, ref)
            require(not floating or rail == "EPD_SW", "flying capacitor terminals")
            voltage = biases[rail]
            lo, hi = points[voltage]
            # Initial 10%, X7R temperature 15%, additional aging and model allowances 10% each.
            low = nominal * 0.9 * 0.85 * 0.9 * 0.9 * (1 + lo / 100)
            high = nominal * 1.1 * 1.15 * (1 + hi / 100)
            num = int(ref[1:])
            if num in TRANSIENT and not (raw and num in (13, 14)):
                a, b = TRANSIENT[num]
                require(a <= low <= high <= b, (board, ref, low, high))
            values[ref] = rail, nominal, low, high
            csvrows.append(
                [
                    board,
                    ref,
                    "EPD_SW-to-PUMP" if floating else rail,
                    code,
                    voltage,
                    lo,
                    hi,
                    nominal,
                    f"{low:.5f}",
                    f"{high:.5f}",
                    source(code),
                ]
            )
    require(set(values) == set(nets) - excluded and len(values) == (42 if daylight else 41 if raw else 27), board)
    lines.append(f"{board}   uF                nominal     screen low    screen high")
    for rail in sorted(biases):
        group = [v[1:] for v in values.values() if v[0] == rail]
        total, lower, upper = map(sum, zip(*group))
        label = "SW-to-PUMP" if rail == "EPD_SW" else rail
        lines.append(f"  {label:<12} {len(group):2} pcs   {total:10.3f} {lower:13.3f} {upper:14.3f}")
        if rail in ("VBUS", "SYS", "BAT", "+3V3"):
            maximum = {"VBUS": 10, "SYS": 47, "BAT": 47, "+3V3": 200}[rail]
            require(upper <= maximum, (rail, upper))
    checks = [
        (16, "VBUS", 1),
        (17, "BAT", 4.7),
        (18, "SYS", 4.7),
        (20, "SYS", 2.0),
        (21, "+3V3", 1.5),
        (44, "+3V3", 0.06),
        (45, "+3V3", 0.06),
        (26, "VLED", 8),
        (27, "SYS", 4.7),
        (23, "T_OK", 0.4),
    ]
    if daylight:
        checks.append((48, "+3V3", .06))
    if raw:
        checks += [
            (13, "VREG_H", .55), (14, "HAP_V", .55), (15, "HAP_V", 2.0), (46, "+3V3", 4),
            (33, "EPD_SW", 1.2), (35, "VGL", .35), (37, "VGH", .35),
            (42, "VGL", .045), (43, "VGH", .045)
        ]
        for refs, lo, hi in [
            ([14,15], 3, 7.5), ([9,32,40], 5.2, 13.3), ([33], 1.2, 6.1), ([35], .35, 1.3),
            ([37], .35, 1.3), ([42], .045, .13), ([43], .045, .13)
        ]:
            low = sum(values["C" + str(n)][2] for n in refs)
            high = sum(values["C" + str(n)][3] for n in refs)
            require(lo <= low <= high <= hi, (board, refs, low, high))
            script = "hap_supply.py" if 14 in refs else "paper.py"
            lines.append(f"  {script} C{refs}   {low:.4f}..{high:.4f} in [{lo:g}, {hi:g}] uF")
    else:
        checks += [(13, "SYS", 2.0), (14, "VMOT", 1.5)]
    for num, rail, target in checks:
        r, _, low, high = values["C" + str(num)]
        require(r == rail and low >= target, (num, rail, low, target))
        lines.append(f"  C{num} {rail:8}  {low:6.3f} .. {high:6.3f}   >= {target:g} uF")
    return values, lines, csvrows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--recheck", type=Path, help="Samsung product pages saved as <part without packing>.html"
    )
    args = parser.parse_args()
    if args.recheck:
        recheck(args.recheck)
    for group, subdir in [(("AK50","EF47"),""),(("AK50D","EF47D"),"D2"),(("AK50E","EF47E"),"E1")]:
        publish(group, subdir)


def publish(group, subdir):
    log = [
        "Typical DC-bias data, initial and temperature tolerance stack, two extra 10% downside margins.",
        "Direct rail sums exclude switched loads, IC internals and parasitics. No guaranteed minima.",
    ]
    records = [
        [
            "board",
            "ref",
            "net",
            "mpn",
            "bias_limit_V",
            "delta_min_pct",
            "delta_max_pct",
            "nominal_uF",
            "screen_low_uF",
            "screen_high_uF",
            "typical_curve",
        ]
    ]
    saved = None
    for board in group:
        values, lines, rows = scan(board)
        require(saved is None or saved == values, "different board budgets")
        saved = values
        log.extend(lines)
        records.extend(rows)
    log.append(f"PASS {len(records)-1} placements, local and rail checks, matched budgets.")
    folder = ROOT / "verification" / subdir
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "capacitance.txt").write_text("\n".join(log) + "\n", encoding="utf8", newline="\n")
    with (folder / "capacitance.csv").open("w", encoding="utf8", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(records)
    print(*log, sep="\n")


if __name__ == "__main__":
    main()
