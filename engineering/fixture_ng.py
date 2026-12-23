"""PF1 effects on U13, the charge interlock, and temperature monitoring.
No battery model or live instrument. Use ngspice, not an EV board, for faults.
"""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import csv, math, os, re, subprocess, tempfile
from pathlib import Path
from spice import check, compare_model, params, MODEL, ROOT, COMMAND
from capacitance import TRANSIENT

DST = ROOT / "verification/fixture"
CASES = ("no_head", "service", "hi_z", "meter_dc", "wrong_1M")


def monitor(port, node, r, case):
    if case == "no_head" or port in (6, 11, 12) and case == "service":
        return ""
    rr = 1.0e6 if case == "wrong_1M" else 1.0e9 if port in (6, 11, 12) else 1.0e7
    cm = 100 if case == "wrong_1M" else 600 if case == "meter_dc" and port in (6, 11, 12) else 20
    # Extra at the plunger includes a short trace, via, and mutual capacitance.
    return f"""
Cpin{port} {node} 0 8p
Rins{port} {node} 0 20g
Rpf{port} {node} m{port} {r}
Rm{port} m{port} 0 {rr}
Cm{port} m{port} 0 {cm}p
"""


def guard(case):
    # U2 PGOOD is an open drain with R23 to VDD, unlike a lab logic generator.
    # Preserve guard.cir's times and ramp, but release the node during unplug.
    source = (MODEL / "guard.cir").read_text("utf8")
    source = source.replace("Vpg pg 0", "Vpg ideal 0")
    add = """
Bdrive pdrive 0 V=V(vin)-V(ideal)
Spg pg 0 pdrive 0 pgdr
.model pgdr SW(Ron=83 Roff=1e12 Vt=.45 Vh=.02)
R23 vin pg 47k
Cbase pg 0 120p
.meas tran permit_gate MIN v(gate) FROM=.20 TO=.258
.meas tran unplug_v MIN v(pg) FROM=1.25 TO=1.319
"""
    for port, node, r in [
        (9, "pg", 100000),
        (10, "gate", 100000),
        (11, "sense", 1000000),
        (15, "gpio", 100000),
    ]:
        add += monitor(port, node, r, case)
    if case != "no_head":
        add += ".meas tran witness MIN v(m10) FROM=.20 TO=.258\n"
    return source.replace(".option", add + "\n.option")


def reset(case):
    source = (MODEL / "reset.cir").read_text("utf8")
    extra = monitor(5, "reset", 10000, case)
    if case != "no_head":
        extra += """
R23 reset cable 330
Cdbg cable 0 80p
Rdbg cable 0 1meg
.meas tran probe WHEN V(m5)=1.60 RISE=1
"""
    return source.replace(".option", extra + "\n.option")


def measure(job):
    m, case, conf, data = job
    text = params(data, conf)
    with tempfile.TemporaryDirectory() as name:
        path = Path(name) / "probe.cir"
        path.write_text(text, encoding="utf8")
        proc = subprocess.run(
            [COMMAND, "-b", path],
            cwd=name,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=90,
            text=True,
            errors="replace",
        )
    raw = proc.stdout
    check(
        not proc.returncode
        and not re.search(r"(?i)aborted|error:|failed!|timestep too small|warning:", raw),
        (m, case, conf, raw[-800:]),
    )
    got = {k: float(t) for k, t in re.findall(r"(?m)^([a-z0-9_]+)\s+=\s+([-+0-9.eE]+)", raw)}
    check(
        all(
            k in got and math.isfinite(got[k])
            for k in re.findall(r"(?mi)^\.meas tran (\w+) ", text)
        ),
        got,
    )
    return m, case, conf, got


def check_case(job):
    m, case, a, v = measure(job)
    if m == "guard":
        inhibited = min(
            v[k]
            for k in [
                "open_start",
                "hot_block",
                "cold_block",
                "short_block",
                "open_block",
                "unplugged",
            ]
        )
        allowed = max(v["normal"], v["recovery"])
        lower = min(v["q4_" + k] for k in ["short", "open", "absent", "cold", "hot"]) / a["rail"]
        upper = v["q4_permit"] / a["rail"]
        ok = (
            v["por_v"] < 0.2
            and allowed < 0.4
            and inhibited > 1.4
            and lower > 0.70
            and upper < 0.30
            and v["unplug_v"] > 0.7 * a["rail"]
        )
        read_error = abs(v.get("witness", v["permit_gate"]) - v["permit_gate"])
        fields = dict(
            ce_inhibit_min=inhibited,
            ce_permit_max=allowed,
            q4_low_ratio=upper,
            q4_high_ratio=lower,
            pg_high_ratio=v["unplug_v"] / a["rail"],
            gate_min=v["permit_gate"],
            gate_read_err_v=read_error,
        )
    else:
        low = max(v["boot_low"], v["held"])
        high = min(v["running"], v["restored"])
        ok = low < 0.001 and high > 0.25
        fields = dict(
            low_err_v=low,
            high_room=high,
            boot_max=v["offvol"],
            ready=v["ready"],
            late_us=(v.get("probe", v["ready"]) - v["ready"]) * 1e6,
        )
    if case != "wrong_1M":
        check(ok, (m, case, a, v))
    return dict(model=m, connection=case, **a, **fields, logic_limits="PASS" if ok else "HOLD")


def make_jobs():
    compare_model()
    for case in CASES:
        data = guard(case)
        for v, g, k, s, p in product(
            [3.0, 3.38], [-0.03, 0.03], TRANSIENT[23], ["0", "10u"], ["11k", "16k"]
        ):
            yield "guard", case, dict(rail=v, voff=g, cmin=f"{k:g}u", sink=s, pullup=p), data
        if case in ("meter_dc", "hi_z"):
            continue
        data = reset(case)
        for v, c, p, r in product([3.0, 3.38], ["20p", "100p"], ["11k", "16k", "1e12"], [150, 600]):
            yield "reset", case, dict(vin=v, cpin=c, pull=p, ron=r), data


def main():
    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = list(pool.map(check_case, make_jobs()))
    DST.mkdir(exist_ok=True, parents=True)
    lines = []
    for model in ("guard", "reset"):
        group = [r for r in rows if r["model"] == model]
        with (DST / (model + ".csv")).open("w", encoding="ascii", newline="") as f:
            out = csv.DictWriter(f, fieldnames=list(group[0]), lineterminator="\n")
            out.writeheader()
            out.writerows(group)
        for case in CASES:
            sub = [r for r in group if r["connection"] == case]
            if not sub:
                continue
            prefix = f"{model:6s} {case:9s} n={len(sub)}"
            if model == "guard":
                suffix = (
                    "min CE blocked %.4f V, max CE enabled %.4f V, min gate %.4f V, max gate read error %.3f mV"
                    % (
                        min(r["ce_inhibit_min"] for r in sub),
                        max(r["ce_permit_max"] for r in sub),
                        min(r["gate_min"] for r in sub),
                        max(r["gate_read_err_v"] for r in sub) * 1e3,
                    )
                )
            else:
                suffix = "max boot V %.3f V, min high margin %.3f V, max late %.2f us" % (
                    max(r["boot_max"] for r in sub),
                    min(r["high_room"] for r in sub),
                    max(r["late_us"] for r in sub),
                )
            lines.append(prefix + "   " + suffix)
    lines += [
        "Logic gates are inherited behavioural assumptions. wrong_1M is a misuse case, never a recommendation.",
        "20pF + 8pF fixture, 20G shunt. DC meter uses 600pF on NTC2. Reset adds 1M // 80pF debugger, no active drive.",
    ]
    (DST / "loaded.txt").write_text("\n".join(lines) + "\n", "ascii")
    print(*lines, sep="\n")


if __name__ == "__main__":
    main()
