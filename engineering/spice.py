"""Run on Linux/WSL or with a native ngspice executable. Only the Python standard library is used."""
from pathlib import Path
from itertools import product
from concurrent.futures import ThreadPoolExecutor
import csv, os, sys, re, subprocess

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "hardware/source"))
from parts import component_map
from capacitance import scan, TRANSIENT

MODEL = ROOT / "hardware/spice"
TEMP = ROOT / ".work/ngspice"
COMMAND = os.environ.get("SPICE", "ngspice")
if Path(COMMAND).is_file():
    COMMAND = str(Path(COMMAND).resolve())
rows = []


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def params(data, extra):
    """Substitute explicit .param declarations only, leaving SPICE comments intact."""
    lines = data.splitlines(keepends=True)
    for k, v in extra.items():
        n = 0
        pattern = re.compile(r"(?<=\s)" + re.escape(k) + r"=\S+", re.I)
        for i, line in enumerate(lines):
            if re.match(r"^[ \t]*\.param\s", line, re.I):
                fields, sep, comment = line.partition("$")
                fields, hits = pattern.subn(lambda _: k + "=" + str(v), fields)
                lines[i] = fields + sep + comment
                n += hits
        check(n == 1, f"{k} should have one .param definition, got {n}")
    return "".join(lines)


def measurement(spec, *, interconnect=None):
    idx, model, config = spec
    folder = TEMP / f"{idx:03}_{model}"
    folder.mkdir(parents=True, exist_ok=True)
    data = params((MODEL / (model + ".cir")).read_text("utf8"), config)
    if interconnect is not None:
        check(data.count("* @BOARD@") == 1, "interconnect placeholder")
        data = data.replace("* @BOARD@", interconnect.strip())
    (folder / "run.cir").write_text(data, encoding="utf8")
    result = subprocess.run(
        [COMMAND, "-b", "run.cir"],
        cwd=folder,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=60,
        text=True,
        errors="replace",
    )
    trace = result.stdout
    (folder / "run.log").write_text(trace, encoding="utf8")
    check(
        result.returncode == 0
        and not re.search(r"(?i)aborted|error:|failed!|timestep too small|warning:", trace),
        str(folder),
    )
    v = {k: float(t) for k, t in re.findall(r"(?m)^([a-z0-9_]+)\s+=\s+([-+0-9.eE]+)", trace)}
    for k in re.findall(r"(?mi)^\.meas tran (\w+) ", data):
        check(k in v, (folder, k))
    return model, config, v


def resistor_value(code):
    return re.sub(r"(\d+)k(\d+)$", r"\1.\2k", code).replace("M", "meg")


def compare_model():
    parts = component_map("AK50")
    for model, values in {
        "guard": {
            21: "47k",
            25: "23k2",
            26: "69k8",
            27: "49k9",
            28: "49k9",
            51: "1k8",
            29: "100k",
            30: "1M",
            41: "47k",
            43: "1k",
        },
        "cc": {31: "5k1", 32: "5k1", 33: "47k", 34: "47k"},
        "switching": {39: "243k", 40: "750k"},
    }.items():
        data = (MODEL / (model + ".cir")).read_text("utf8")
        for number, nom in values.items():
            name = "R" + str(number)
            check(parts[name].value.split()[0] == nom, name + " BOM")
            wire = re.search(r"(?m)^" + name + r" (.+)$", data)[1].split()[-1]
            if wire == "{rd}":
                wire = re.search(r" rd=(\S+)", data)[1]
            check(wire == resistor_value(nom), name + " SPICE")
    for name, v in [
        ("C15", "10n"),
        ("R16", "4k7"),
        ("C23", "1u"),
        ("C44", "100n"),
        ("C45", "100n"),
        ("R1", "47k"),
        ("U13", "TLV803EA26"),
        ("U12", "TLV803EA30"),
        ("U3", "SGM2210-3.3"),
        ("U8", "SGM2210-3.0"),
        ("L1", "1uH"),
        ("C31", "100p"),
        ("R44", "20k"),
        ("U9", "TPS61252"),
        ("C24", "1n"),
        ("C25", "1n"),
    ]:
        check(parts[name].value.split()[0] == v, name + " BOM")

    power = (MODEL / "switching.cir").read_text("utf8")
    start = (MODEL / "precharge.cir").read_text("utf8")
    check("C31 out fb 100p " in power and "Rbleed out 0 993k" in start, "feed-forward")


def main():
    global COMMAND
    if Path(COMMAND).exists():
        COMMAND = str(Path(COMMAND).resolve())
    compare_model()
    for board in ("AK50", "EF47"):
        scan(board)

    def cap(n, edge):
        return f"{TRANSIENT[n][edge]:g}u"

    jobs = []

    def add(m, **cfg):
        jobs.append((len(jobs), m, cfg))

    for r, g, k, s, pu in product(
        [3.0, 3.24, 3.30, 3.38], [-0.030, 0.03], [0, 1], ["0", "10u"], ["11k", "16k"]
    ):
        add("guard", rail=r, voff=g, cmin=cap(23, k), sink=s, pullup=pu)
    for rp, rd in product(["56k", "22k", "10k"], [5049, 5100, 5151]):
        add("cc", rp=rp, rd=rd)
    for rg, cb in product([330, 1000, 3300, 4700, 6800, 10000], ["100n", "10n"]):
        add("load", rg=rg, cb=cb)
    for vb, rr, l, cg, k in product(
        [3.52, 3.70, 4.23], [0.12, 0.45], ["0.1m", "0.8m", "2m"], ["0.5n", "1.5n"], [0, 1]
    ):
        add(
            "load",
            vb=vb,
            rpack=rr,
            rwire=0.15,
            rfuse=0.45,
            lm=l,
            cg=cg,
            batc=cap(17, k),
            sysc=cap(18, k),
            localc=cap(13, k),
            bypass=cap(10, k),
            hf=cap(12, k),
            logicc=cap(21, k),
            extra="1u" if k == 0 else "3u",
            motc=cap(14, k),
        )
    # A warm ring may remain on as the divider reading approaches 3.52 V.
    # Approximate 3.5% overread, rounded down, at the qualified source limit.
    for lm, cg, k in product(["0.1m", "0.8m", "2m"], ["0.5n", "1.5n"], [0, 1]):
        add(
            "load",
            vb=3.40,
            rpack=0.19,
            rwire=0.22,
            rfuse=0.18,
            lm=lm,
            cg=cg,
            batc=cap(17, k),
            sysc=cap(18, k),
            localc=cap(13, k),
            bypass=cap(10, k),
            hf=cap(12, k),
            logicc=cap(21, k),
            extra="1u" if k == 0 else "3u",
            motc=cap(14, k),
        )
    for l, c, v, k, ratio, initial in product(
        ["0.7u", "1u", "1.2u"],
        [cap(26, 0), "14u", cap(26, 1)],
        [3.05, 3.65, 4.40],
        [0, 1],
        [0.8, 1, 1.2],
        [4.68, 4.904, 5.15],
    ):
        add(
            "switching",
            l=l,
            c=c,
            ci=cap(27, k),
            vin=v,
            ton=f"{(128 if v<3.2 else 100 if v<4 else 48)/ratio:.4f}n",
            per=f"{307.6923/ratio:.4f}n",
            initial=initial,
        )
    for a, b, s, h, k, uv, current, erm in product(
        ["60m", "90m", "100m"], [3.9, 4.3], ["0.10m", "0.35m", "1.15m"],
        [0, "145m"], [0, 1], [1.30, 2.50], [.30,.90], [0,1]
    ):
        add(
            "startup",
            budget=a,
            target=b,
            slew=s,
            fault=h,
            uvlo=uv,
            reservoir=(("14u","40u") if erm else ("13u","34u"))[k],
            logic=(("9u","29u") if erm else ("14u","42u"))[k],
            motor=cap(14, k) if erm else "1n",
            lim=current,
            moten=erm,
        )
    brownouts = 0
    totals = {}
    stats = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for m, c, v in pool.map(measurement, jobs):
            tag = m
            if m == "guard":
                check(v["por_v"] < 0.2 and v["normal"] < 0.4 and v["recovery"] < 0.4, (m, c, v))
                check(
                    min(
                        v[k]
                        for k in [
                            "open_start",
                            "hot_block",
                            "cold_block",
                            "open_block",
                            "short_block",
                            "unplugged",
                        ]
                    )
                    > 1.4,
                    (m, c, v),
                )
                check(v["q4_permit"] < 0.30 * c["rail"], (m, c, v))
                check(
                    min(v["q4_" + x] for x in ("hot", "cold", "short", "open", "absent"))
                    > 0.70 * c["rail"],
                    (m, c, v),
                )
            if m == "cc":
                hi, lo = (
                    (0.61, 0.25)
                    if c["rp"] == "56k"
                    else (1.16, 0.7)
                    if c["rp"] == "22k"
                    else (2.04, 1.31)
                )
                check(
                    lo < v["sampled"] < hi and v["idle"] < 0.15 and v["released"] < 0.01, (m, c, v)
                )
            if m == "load":
                if c.get("vb") == 3.40:
                    tag = "warm_low_supply"
                if "rg" in c:
                    tag = "motor_comparison"
                    if c["rg"] == 4700 and c["cb"] == "10n":
                        check(v["peak_fet"] < 0.25, v)
                else:
                    check(
                        v["peak_fet"] < 0.50 and v["peak_pack"] < 0.6 and v["min_mcu"] > 2.85,
                        (m, c, v),
                    )
                check(
                    v["motor_v"] > 2.3 and v["peak_vds"] < 5.5 and v["peak_coil"] <= 0.15, (m, c, v)
                )
            if m == "switching":
                check(2.7 < v["syslow"] and v["syshigh"] < 5.5, (m, c, v))
                check(4.53 < v["low"] and v["high"] < 5.3 and v["ilmax"] < 1.9, (m, c, v))
            if m == "startup":
                tag += "_C2" if c["moten"] else "_D2"
                check(v["por_entries"] >= 1 and v["boot_175"] < .060, ("supply POR",m,c,v))
                # Count raw power excursions. U13 keeps the real pin low across them.
                if not c["fault"] and v["por_entries"] > 1:
                    brownouts += 1
                check(v["held_reset"] <= .300, ("U13 must hold CPU in reset",m,c,v))
                check(v["enable_counts"] >= 1, ("enable edge",m,c,v))
                check(0 < v["boot_1"] < 0.001 and v["boot_1"] < v["boot_3"] < 0.0065, (m, c, v))
                check(
                    v["restored"] > 3.2 and -v["draw"] <= float(c["budget"][:-1]) / 1000 + 1e-5,
                    (m, c, v),
                )
                if c["fault"]:
                    tag += "_overload_control"
                    check(v["sys_floor"] < 1.6 and v["rail_floor"] < 3.0, (m, c, v))
                else:
                    check(v["sys_floor"] > 3.6 and v["rail_floor"] > 3.2, (m, c, v))
            totals[tag] = totals.get(tag, 0) + 1
            for k, x in v.items():
                stats.setdefault(tag + " " + k, []).append(x)
                rows.append([tag, " ".join(f"{k}={x}" for k, x in c.items()), k, f"{x:.8g}"])
    check(brownouts > 0, "expected weak-source raw supply recrossing not exercised")
    with (ROOT / "verification/spice.csv").open("w", encoding="utf8", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(
            [["case", "parameters", "metric_SI", "value_SI"], *rows]
        )
    log = ["ngspice -b | circuit-level sensitivity screens, not vendor transistor models"]
    log.append(f"Repeated raw 1.75/1.70 V crossings before 7 ms: {brownouts} of {totals['startup_C2']+totals['startup_D2']} no-fault cases.")
    log.append("POR entries are comparator transitions, not MCU resets. U13 hold model covers first 23 ms.")
    for tag, n in totals.items():
        log.append(f"PASS {tag} x {n}")
    for k, d in stats.items():
        log.append(f"{k:32} {min(d):.6g} .. {max(d):.6g}")
    (ROOT / "verification/spice.txt").write_text("\n".join(log) + "\n", encoding="utf8")
    print(*log, sep="\n")


if __name__ == "__main__":
    main()
