"""D1 ngspice screens of the standalone SSD1681 external booster network.

The GDR period and voltage are hypotheses, not extracted settings. A four-pulse
packet intentionally has no feedback. Test load components and VDS stress over
the defined stimulus envelope, not controller stability or pixel quality.
"""
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import csv, hashlib, math, os
from pathlib import Path
import spice
from spice import check, measurement, ROOT
from slim import BOARDS, BASE

OUT = ROOT / "verification/D1"
if os.path.sep in spice.COMMAND:
    spice.COMMAND = str(Path(spice.COMMAND).resolve())

# Each tuple pairs a level-1 gate drive with an interconnect scenario. DCR is
# derated separately from L. Effective capacitance is reduced under bias.
drive = [
    dict(vt=0.8, ro=0.09, kf=14, rsense=2.178, drive=25, trise="7n", ls="3n", lp="9n", path="20n"),
    dict(
        vt=1.5, ro=0.135, kf=12, rsense=2.222, drive=110, trise="50n", ls="1n", lp="3n", path="8n"
    ),
]
diodes = [
    dict(di="2e-8", dn=1.13, dr=0.10, cj="105p"),
    dict(di="1.1e-10", dn=1.13, dr=0.10, cj="60p"),
]
# Independent extremes for input, flying cap and output banks, including
# tolerance/temperature/age and Samsung DC-bias data in capacitance.py.
# VGH and VGL output banks still track one another in this experiment.
caps = []
for a, b, d in product(range(2), repeat=3):
    ci = ("5.2u", "13.3u")[a]
    caps.append(
        (
            dict(ci=ci, fly=("2.35u", "6.1u")[b], poscap=(".55u", "1.43u")[d]),
            dict(
                ci=ci,
                fly=("1.2u", "6.1u")[b],
                poscap=(".35u", "1.3u")[d],
                edgecap=("45n", "130n")[d],
            ),
        )
    )
coils = [dict(induct="42.3u", dcr=0.19), dict(induct="51.7u", dcr=0.33)]
levels = [(2.90, 0.52), (3.30, 0.25), (3.43, 0.12)]


def check_bom():
    from capacitance import scan as cap_check

    for board in BOARDS:
        cap_check(board)
    evidence = []
    nets = {
        "Q5": "GDR RESE EPD_SW",
        "R47": "GDR GND",
        "R48": "RESE GND",
        "D23": "VGH EPD_SW",
        "D21": "PUMP VGL",
        "D22": "GND PUMP",
        "L2": "EPD_V EPD_SW",
        "R49": "VGL GND",
        "R50": "VGH GND",
        "C33": "EPD_SW PUMP",
        "C35": "VGL GND",
        "C37": "VGH GND",
        "C42": "VGL GND",
        "C43": "VGH GND",
        "C9": "EPD_V GND",
        "C32": "EPD_V GND",
        "C40": "EPD_V GND",
        "U7": " +3V3 GND PAPER_EN NC EPD_V EPD_V",
    }
    for m in BOARDS:
        for file in ("BOM", "pins"):
            content = (BASE / m / (file + ".csv")).read_bytes().replace(b"\r\n", b"\n")
            evidence.append(f"{m} {file}.csv (LF) {hashlib.sha256(content).hexdigest()}")
            data = list(csv.reader(content.decode("utf-8-sig").splitlines()))[1:]
            if file == "BOM":
                p = {r: (row[0], row[1].split()[0]) for row in data for r in row[4].split()}
                for key, name in [
                    ("Q5", "Si1308EDL-T1-GE3"),
                    ("L2", "SRN5040TA-470K"),
                    ("R48", "CRCW08052R20FKEAHP"),
                    ("U7", "TPS22919DCKR"),
                    *[(x, "STPS1H100AF") for x in ("D21", "D22", "D23")],
                ]:
                    check(p[key][0].endswith(" " + name), key)
                for key, value in zip(
                    "C9 C32 C40 C33 C35 C37 C42 C43 L2 R47 R48 R49 R50".split(),
                    "4u7 4u7 1u 4u7 1u 1u 100n 100n 47uH 1M 2R2 2M2 2M2".split(),
                    strict=True,
                ):
                    check(p[key][1] == value, (key, value, p[key]))
            else:
                for key, values in nets.items():
                    v = sorted((int(row[1]), row[3]) for row in data if row[0] == key)
                    check(v == list(enumerate(values.split(), 1)), (key, v))
    return evidence


def run(jobs):
    out = {}
    with ThreadPoolExecutor(max_workers=5) as pool:
        for (key, spec), (kind, config, m) in zip(
            jobs.items(), pool.map(measurement, jobs.values()), strict=True
        ):
            check(all(math.isfinite(v) for v in m.values()), key)
            out[key] = (config, m)
    return out


def scan():
    ramps = {}
    corners = list(product(range(3), range(2), range(len(caps)), range(2)))
    for i, (v, d, c, l) in enumerate(corners):
        vin, rp = levels[v]
        base = dict(vin=vin, rp=rp, **diodes[d], **caps[c][0], **coils[l])
        for r, ramp in enumerate(("500u", "1250u", "2000u")):
            ramps[i, r] = (3 * i + r, "paper_ramp", dict(base, ramp=ramp))
    ramps["fast", 0] = (900, "paper_ramp", dict(ramp="100n"))
    a = run(ramps)
    print("Ramp cases", len(a), flush=True)
    packets = {}
    for i, (v, d, c, l) in enumerate(corners):
        vin, rp = levels[v]
        for j in range(2):
            base = dict(vin=vin, ghigh=vin, rp=rp, **diodes[d], **drive[j], **coils[l])
            pre = a[i, j * 2][1]
            low = caps[c][0].copy()
            low["poscap"] = ("0.5u", "1.3u")[c % 2]
            low["edgecap"] = ("50n", "130n")[c % 2]
            spec = [
                (
                    "first",
                    dict(**low, peak=pre["ph"], prior=pre["cf"], neg=0, ton="1.40u", period="14u"),
                ),
                (
                    "ready",
                    dict(**caps[c][1], peak=19.8, prior=19.8, neg=18.8, ton="2.4u", period="13u"),
                ),
                (
                    "stress",
                    dict(**caps[c][1], peak=20.5, prior=20.5, neg=19.5, ton="3.8u", period="13u"),
                ),
            ]
            for k, (state, params) in enumerate(spec):
                packets[i, j, state] = (6 * i + 3 * j + k, "paper", dict(base, **params))
    packets[999, 0, "overdrive"] = (
        999,
        "paper",
        dict(period="10u", ton="8u", peak=3, prior=3, neg=0),
    )
    return a, run(packets)


def accept_ramp(m):
    return (
        m["imax"] < 0.200
        and m["ipk"] < 0.200
        and m["vmax"] < 3.7
        and m["vci"] >= 2.8
        and abs(m["nl"]) < 0.01
    )


def accept_packet(c, m):
    # Engineering stress guards. 1.2 A local transfer and 260 mA source paths
    # also tested in conduction.py and pdn.py. No claim on RESE transfer function.
    return (
        m["dsmin"] > -0.5
        and m["dsmax"] < 24
        and m["gsmin"] > -5
        and m["gsmax"] < 5
        and m["imax"] < 0.260
        and m["ipk"] < 0.50
        and m["ilrms"] < 0.30
        and m["vci"] >= 2.75
        and m["ppulse"] < 5
        and m["pres"] < 0.25
        and m["isense"] / c.get("rsense", 2.2) < 1.2
        and m["imin"] > -0.30
        and m["isense"] < m["vci"]
        and max(m["rev1"], m["rev2"], m["rev3"]) < 50
        and max(abs(m["vmin"]), m["vmax"], m["fmax"]) < 25
    )


def paired(a, b):
    """Change only diode saturation current. Use the same precharge recipe per first packet."""
    # 27 C, n=1.13 and RS=.1 ohm. Approx. 0.43 V at 0.5 A instead of .77 at 1 A.
    # Junction capacitance held fixed. This is a Vf comparison, not a substitution.
    cases = {k: c for k, (c, m) in b.items() if c["di"] == diodes[1]["di"]}
    ramp = run(
        {
            (i, r): (1000 + 3 * i + r, "paper_ramp", dict(c, di="1.1e-6"))
            for (i, r), (c, m) in a.items()
            if c["di"] == diodes[1]["di"]
        }
    )
    jobs = {}
    for k, c in cases.items():
        i, j, state = k
        cfg = dict(c, di="1.1e-6")
        if state == "first":
            pre = ramp[i, j * 2][1]
            cfg.update(peak=pre["ph"], prior=pre["cf"])
        jobs[k] = (1000 + len(jobs), "paper", cfg)
    other = run(jobs)
    check(len(ramp) == 144 and len(other) == 288, "Vf sensitivity incomplete")
    out = [
        f"Vf sensitivity: {len(ramp)} paired ramps + {len(other)} packets, high Vf minus low Vf."
    ]
    for phase in ("first", "ready", "stress"):
        difference = [
            b[k][1]["negend"] - m["negend"] for k, (c, m) in other.items() if k[-1] == phase
        ]
        out.append(
            f"  {phase:6} negative output change {min(difference)*1e3:+.1f}..{max(difference)*1e3:+.1f} mV at packet end."
        )
    return out, ramp, other


def audit(a, b):
    evidence = check_bom()
    check(len(a) == 289 and len(b) == 577, "incomplete sweep")
    check(not accept_ramp(a.pop(("fast", 0))[1]), "fast ramp negative control")
    check(not accept_packet(*b.pop((999, 0, "overdrive"))), "overdrive negative control")
    for key, (cfg, m) in a.items():
        check(accept_ramp(m), (key, cfg, m))
    for key, (cfg, m) in b.items():
        check(accept_packet(cfg, m), (key, cfg, m))
        if key[-1] == "first":
            check(m["negend"] < -1.0, (key, m))
        if key[-1] == "ready":
            check(19.5 <= m["posend"] <= 20.5 and m["negend"] < -18.8, (key, m))
    targets = ["dsmax", "ipk", "imax", "ppulse", "pres", "isense", "vmax"]
    jobs = {}
    for phase in ("first", "ready", "stress"):
        for name in targets:
            key = max((k for k in b if k[-1] == phase), key=lambda k: b[k][1][name])
            if key not in jobs:
                jobs[key] = (700 + len(jobs), "paper", dict(b[key][0], tstep=".25n"))
    fine = run(jobs)
    drift = 0
    for key, (cfg, m) in fine.items():
        check(accept_packet(cfg, m), ("fine", key, cfg, m))
        for k in targets:
            d = abs(m[k] - b[key][1][k]) / m[k]
            check(d < 0.03, (key, k, "step sensitivity", d))
            drift = max(d, drift)
    ramps = [m for c, m in a.values()]
    packets = [m for c, m in b.values()]
    qmax = lambda field: max(m[field] for m in packets)
    qmin = lambda field: min(m[field] for m in packets)
    rmax = lambda field: max(m[field] for m in ramps)

    def range_text(rows, field):
        mm = [r[field] for r in rows]
        return f"{min(mm):.4f}..{max(mm):.4f}"

    out = [
        "YAAR D1 / EPD external network / ngspice 36 / 27 C equivalent parameters",
        "Stimulus-driven stress screen only. No proprietary GDR current control, OTP or panel model.",
        *evidence,
        f"PASS {len(a)} prescribed soft ramps, {len(b)} four-pulse packets, {len(jobs)} reduced-timestep repeats.",
        "Input 5.2..13.3 uF, fly 2.35..6.1 uF cold / 1.2..6.1 uF hot, HV bank 0.395..1.43 uF at full bias.",
        "PASS abrupt supply step and excess GDR duty controls tripped the predicates.",
        f"PASS worst peak-metric change {100*drift:.3f}% reducing the maximum timestep 1 to 0.25 ns.",
        f"Ramp: source peak {1000*rmax('imax'):.2f} mA, L2 peak {1000*rmax('ipk'):.2f} mA.",
        f"Pre-bias after 0.5 ms settling: +rail {range_text(ramps,'ph')} V, fly {range_text(ramps,'cf')} V.",
        f"Packets: max source peak {1000*qmax('imax'):.2f} mA before other 3V3 loads. Min VCI {qmin('vci'):.3f} V.",
        f"L2 peak {qmax('ipk'):.4f} A, RMS {qmax('ilrms'):.4f} A. Schottky reverse <= {max(qmax('rev'+str(i)) for i in (1,2,3)):.3f} V.",
        f"Q5 VDS {qmin('dsmin'):.3f}..{qmax('dsmax'):.3f} V, VGS {qmin('gsmin'):.3f}..{qmax('gsmax'):.3f} V.",
        f"R48 peak {max(m['isense']/c['rsense'] for c,m in b.values()):.4f} A, {qmax('ppulse'):.4f} W, max packet mean {1000*qmax('pres'):.2f} mW.",
        f"RESE {qmin('imin'):.3f}..{qmax('isense'):.3f} V. VGL minimum {qmin('vmin'):.3f} V. C33 max {qmax('fmax'):.3f} V.",
    ]
    for phase in ("first", "ready", "stress"):
        q = [m for k, (c, m) in b.items() if k[-1] == phase]
        out.append(
            f"  {phase:6} {len(q)} packets end +rail {range_text(q,'posend')} V, -rail {range_text(q,'negend')} V."
        )
    extra, paired_ramp, paired_packet = paired(a, b)
    out += extra
    out += [
        "HOLD: 20.5 V initial +rail with forced extra pulses can exceed the 20.5 V operating band.",
        "Do not program forced GDR pulses. Verify actual closed-loop cutoff, gate waveform and every HV pin.",
        "Peak time response of SGM2210, transient ringing, capacitance under bias and production spreads require measurement.",
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    for tag, rows in [
        ("ramp", a),
        ("packet", b),
        ("fine", fine),
        ("vf-ramp", paired_ramp),
        ("vf-packet", paired_packet),
    ]:
        params = sorted({k for c, m in rows.values() for k in c})
        keys = sorted({k for c, m in rows.values() for k in m})
        with (OUT / ("paper-" + tag + ".csv")).open("w", newline="", encoding="utf8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["case", *params, *keys])
            for key, (c, m) in rows.items():
                w.writerow(
                    ["-".join(map(str, key)), *[c[k] for k in params], *[m[k] for k in keys]]
                )
    (OUT / "paper.txt").write_text("\n".join(out) + "\n", encoding="utf8", newline="\n")
    print(*out, sep="\n")


if __name__ == "__main__":
    audit(*scan())
