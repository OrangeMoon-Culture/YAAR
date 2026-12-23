"""Make trace-derived, distributed E1 SCL/SDA models from the actual KiCad PCB.

Use the conduction.py connectivity and conductor bounds. Remove lossless pad
interiors. Split each interconnect into short pi sections, retaining branches
and via stubs. Pins have the independent lumped allowances in electrical.py.
"""
import os

os.environ.setdefault("YAAR_HARDWARE_REV", "E1")
import argparse
import hashlib
from collections import defaultdict
import math
import sexpdata
from conduction import Network, BOARDS, REV, BARREL, project, require, result_path, component_map

# Logical port, IC pin, pin allocation (pF), optional series resistor
# and its short device-side net. Keep this independent from placement code.
PINS = {
    "SDA": (
        2,
        1690,
        (
            ("host", "U1.12", 12, 54, "DATA_M"),
            ("als", "U15.4", 20, 58, "DATA_ALS"),
            ("accel", "U6.4", 12, 60, "DATA_ACC"),
            ("gauge", "U10.8", 60, 62, "DATA_BAT"),
            ("rtc", "U11.2", 12, 59, "DATA_RTC"),
            ("driver", "U4.41", 12, 61, "DATA_RGB"),
        ),
    ),
    "SCL": (
        3,
        1690,
        (
            ("host", "U1.14", 12, 55, "CLK_M"),
            ("als", "U15.1", 20, None, None),
            ("accel", "U6.1", 12, None, None),
            ("gauge", "U10.7", 60, None, None),
            ("rtc", "U11.8", 12, None, None),
            ("driver", "U4.42", 12, None, None),
        ),
    ),
    "HAP_SDA": (
        53,
        2200,
        (
            ("host", "U1.17", 12, 56, "HDATA_M"),
            ("als", "U8.3", 12, 63, "HDATA_D"),
        ),
    ),
    "HAP_SCL": (
        52,
        2200,
        (
            ("host", "U1.22", 12, 57, "HCLK_M"),
            ("als", "U8.2", 12, None, None),
        ),
    ),
}
LIMIT = 6.0


def sections(n, ids):
    graph = defaultdict(dict)
    lands = defaultdict(float)
    for pair, r in n.edges.items():
        p, q = pair
        a, b = n.root(p), n.root(q)
        length = math.dist(p[:2], q[:2]) * 0.1
        via = r / BARREL if p[2] != q[2] else 0
        require((length > 0) != (via > 0), "unexpected conductor")
        if a == b:
            lands[a] += 0.2 * length + via
            continue
        require(b not in graph[a], "parallel trace section")
        graph[a][b] = graph[b][a] = (r, length, via)

    important = {k for k, v in graph.items() if len(v) != 2} | set(ids)
    seen = set()
    spans = []
    for start in sorted(important, key=str):
        for nxt in sorted(graph[start], key=str):
            if frozenset((start, nxt)) in seen:
                continue
            prev = src = start
            ohms = length = vias = 0.0
            while True:
                key = frozenset((prev, nxt))
                require(key not in seen, "trace loop")
                seen.add(key)
                r, mm, v = graph[prev][nxt]
                ohms += r
                length += mm
                vias += v
                if nxt in important or length >= LIMIT:
                    spans.append((src, nxt, ohms, length, vias))
                    src = nxt
                    ohms = length = vias = 0.0
                if nxt in important:
                    break
                prev, nxt = nxt, next(k for k in graph[nxt] if k != prev)
    require(len(seen) == sum(map(len, graph.values())) // 2, "unvisited trace")
    return spans, lands


def extract(m, pcb, net, digest):
    parts = component_map(m)
    index, ohms, ports = PINS[net]
    pull = parts[f"R{index}"]
    require(pull.value == ("1k69 1%" if ohms == 1690 else "2k2 1%"), "pull-up")
    require(pull.pads[1].net == ("+3V3" if ohms == 1690 else "HAP_V"), "bias rail")
    out = [
        f"* {m} {net} / PCB LF SHA256 {digest}",
        "* Names " + " ".join(f"{port}={pin}" for port, pin, *_ in ports),
        f"* R{index} pull-up {ohms} ohm",
        "* 60 C conductor screen. 0.2 pF/mm plus 1 pF/via. Inductance is a sensitivity input.",
    ]
    trunk = {f"R{index}.1": "bias"}
    wires = {net: trunk}
    taps = {}
    for port, pin, cap, r, stub in ports:
        taps[port] = cap
        if r is None:
            trunk[pin] = port
        else:
            resistance = int(parts[f"R{r}"].value.split()[0])
            require(resistance == (68 if index > 3 else 47 if index == 3 else 33), "damping BOM")
            trunk[f"R{r}.2"] = "line" + port
            wires[stub] = {pin: port, f"R{r}.1": "tap" + port}
            out.append(f"Rr{r} tap{port} line{port} {{damp*{resistance}}}")
    count = 0
    total = 0.0
    for j, (name, pins) in enumerate(wires.items()):
        n = Network(m, pcb, name)
        require(set(k for k in n.parent if isinstance(k, str)) == set(pins), (m, name, "endpoint"))
        require(not j or n.length <= 6.0, (m, name, "long source branch", n.length))
        ids = {n.root(pin): port for pin, port in pins.items()}
        require(len(ids) == len(pins), "shorted ports")
        spans, caps = sections(n, ids)
        out.append(f"* {name} {n.length:.4f} mm / {n.vias} vias / {len(spans)} sections")
        for i, (a, b, r, length, vias) in enumerate(spans):
            for point in (a, b):
                ids.setdefault(point, f"n{j}x{len(ids)}")
                caps[point] += (0.2 * length + vias) / 2
            out.append(f"Rt{count} {ids[a]} mid{count} {r:.10g}")
            out.append(f"Lt{count} mid{count} {ids[b]} {{lscale*{0.65*length+vias:.8g}n}}")
            count += 1
        load = sum(caps.values())
        require(abs(load - n.length * 0.20 - n.vias) < 1e-6, "wire or via count")
        for k in caps:
            caps[k] += taps.get(ids[k], 0)
        for i, k in enumerate(sorted(caps, key=lambda k: ids[k])):
            out.append(f"Ct{j}x{i} {ids[k]} 0 {{cscale*{caps[k]:.9g}p}}")
        total += sum(caps.values())
    # Put the entire 20 pF handling reserve at the far port (U15 or U8).
    out.append("Cprobe als 0 {extra}")
    total += 20
    require(total < 200, "load")
    print(m, net, count, "sections", round(total, 2), "pF")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    require(REV == "E1", "E1 only")
    for m in BOARDS:
        raw = (project(m) / (m + ".kicad_pcb")).read_bytes().replace(b"\r\n", b"\n")
        pcb = sexpdata.loads(raw.decode("utf8"))
        for net in PINS:
            data = extract(m, pcb, net, hashlib.sha256(raw).hexdigest())
            dest = result_path(f"{m}-{net}.inc")
            if args.check:
                require(dest.read_text("utf8") == data, "stale " + dest.name)
            else:
                dest.write_text(data, "utf8", newline="\n")


if __name__ == "__main__":
    main()
