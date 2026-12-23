"""Additional E1 checks from saved pads, independent of the footprint generator."""
from math import isclose
from dataclasses import replace
from shapely import box
from verify import require


def resistors(b):
    # Read the actual CAD nets and MPNs, not the schematic-generator objects.
    for k in range(2, 4):
        require(b.mpn[f"R{k}"] == "Yageo RC0603FR-071K69L", "main bias")
        b.require_nets(f"R{k}", ("SDA" if k == 2 else "SCL") + " +3V3")
    for k, (pins, value) in enumerate(
        (
            ("DATA_M SDA", 33),
            ("CLK_M SCL", 47),
            ("HDATA_M HAP_SDA", 68),
            ("HCLK_M HAP_SCL", 68),
            ("DATA_ALS SDA", 33),
            ("DATA_RTC SDA", 33),
            ("DATA_ACC SDA", 33),
            ("DATA_RGB SDA", 33),
            ("DATA_BAT SDA", 33),
            ("HDATA_D HAP_SDA", 68),
        ),
        54,
    ):
        ref = f"R{k}"
        b.require_nets(ref, pins)
        require(b.mpn[ref] == f"Yageo RC0402FR-07{value}RL", f"{ref} damping value")
        src = b.lands[ref + ".1"]
        end = b.lands[ref + ".2"]
        dx, dy = sorted([abs(src.x - end.x), abs(src.y - end.y)])
        require(dx < 0.001 and abs(dy - 0.98) < 0.001, (ref, "0402 pitch"))
        for pad in (src, end):
            require(sorted([pad.w, pad.h]) == [0.56, 0.62], (ref, "0402 size"))
        require(sum(p.net == src.net for p in b.lands.values()) == 2, (ref, "stub ports"))


def telemetry(b):
    resistors(b)
    b.place("U10", 270)
    for i in range(4):
        dx = (1.5 - i) * 0.5
        b.geometry("U10", i + 1, dx, -0.9875, 0.25, 0.775)
        b.geometry("U10", i + 5, -dx, 0.9875, 0.25, 0.775)
    b.geometry("U10", 9, 0, 0, 1.2, 0.8)
    # Vishay 84286 rev 1.8. Detector looks to the west in the F view.
    b.place("U15", 0)
    require(b.mpn["U15"] == "Vishay VEML7700-TR", "side view only")
    b.require_nets("U15", "SCL +3V3 GND DATA_ALS")
    b.require_nets("C48", "+3V3 GND")
    require(b.mpn["C48"] == "Samsung CL10B104KB8NNNC", "100 nF bypass")
    x, y, _, _ = b.pos["U15"]
    require(isclose(x, 1.8, abs_tol=0.001) and isclose(y, 20.55, abs_tol=0.001), "window axis")
    for k in range(4):
        b.geometry("U15", k + 1, 0.5 - 2.35 / 2, (k - 1.5) * 1.27, 1.4, 0.7)
    for k in (1, 2):
        a = b.lands[f"U15.{k+1}"]
        c = b.lands[f"C48.{k}"]
        require((a.x - c.x) ** 2 + (a.y - c.y) ** 2 < 3.0**2, "bypass distance")
    for p in b.lands.values():
        if p.ref != "U15" and p.side == "F":
            require(
                not box(0, y - 3.6, x + 1.25, y + 3.6).intersects(p.outline()),
                "sensor window obstructed",
            )


def entry(b):
    b.place("J2", 90)
    b.require_nets("J2", "PACK+ TS NTC2 GND GND GND")
    x, y, *_ = b.pos["J2"]
    for i in range(4):
        b.geometry("J2", i + 1, -2, 1.5 - i, 1.55, 0.60)
    for i in range(2):
        b.geometry("J2", 5 + i, 1.875, 2.8 - 5.6 * i, 1.80, 1.20)
    entry = box(x + 2.575, y - 4, x + 10.575, y + 4)
    pouch = box(b.w / 2 - 22.5, b.h - 58.5, b.w / 2 + 22.5, b.h - 31.5)
    require(not entry.intersects(pouch), "JST insertion at full pack limit")
    for p in b.lands.values():
        if p.side != "F":
            continue
        if p.ref != "J2":
            require(not entry.intersects(p.outline()), ("extraction corridor", p.name()))
        require(pouch.distance(p.outline()) >= 0.55, ("battery clearance", p.name()))


def faults(b, reject):
    for k in [2, 3, *range(54, 64)]:
        reject(resistors, b.mpn, f"R{k}", b.mpn["R1"])
    for i in range(54, 64):
        key = f"R{i}.1"
        reject(resistors, b.lands, key, replace(b.lands[key], net=b.lands[f"R{i}.2"].net))
    reject(telemetry, b.mpn, "U15", "Vishay VEML7700-TT")
    reject(telemetry, b.mpn, "C48", b.mpn["C47"])
    for key, changes in [
        ("U15.1", {"net": "SDA"}),
        ("U15.2", {"w": 1.6}),
        ("U15.4", {"y": 19.0}),
        ("U10.1", {"h": 0.25}),
        ("C48.1", {"net": "GND"}),
    ]:
        reject(telemetry, b.lands, key, replace(b.lands[key], **changes))
    for key, changes in [
        ("J2.1", {"net": "GND"}),
        ("J2.4", {"y": b.lands["J2.1"].y}),
        ("Q2.1", {"x": b.w / 2, "y": b.h - 27.4}),
        ("R8.1", {"x": b.w / 2, "y": b.h - 45.0}),
    ]:
        reject(entry, b.lands, key, replace(b.lands[key], **changes))
