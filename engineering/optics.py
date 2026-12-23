"""D2 starting colour matrix. Does not assume a measured LED spectrum or viewer response.

Use --reference path/to/CIE_xyz_1931_2deg.csv to recompute the emitter XYZ values.
Numerical references and test conditions are listed in hardware/D2/README.md.
"""
from pathlib import Path
from itertools import product
import argparse, csv, hashlib, re, sys
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "verification/D2"
sys.path.insert(0, str(ROOT / "hardware/source"))
from slim import component_map, BOARDS

# Approximate Gaussian emitter spectra using the specified peak and FWHM.
POWER = np.array([10.0, 100.0, 10.0])
PEAK = np.array([630.0, 515.0, 460.0])
BAND = np.array([20.0, 35.0, 25.0])
# XYZ columns for the three emitters, normalized to their photometric ratings.
XYZ = np.array(
    [[23.6310515, 13.10603, 40.9426872], [10.0, 100.0, 10.0], [0.002984724, 26.851972, 235.452819]]
)
# D65 linear sRGB -> XYZ. These are relative powers, not gamma-encoded pixels.
SRGB = np.array(
    [[0.41239, 0.35758, 0.18048], [0.21264, 0.71517, 0.07219], [0.01933, 0.11919, 0.95053]]
)
REF_SHA = "fa663e3535a7e0763a745993a1f0a192eb0275ac46ad2d1befd7626841e713c1"


def emissions(cmf):
    assert hashlib.sha256(cmf.read_bytes()).hexdigest() == REF_SHA
    data = np.loadtxt(cmf, delimiter=",")
    shape = np.exp(-4 * np.log(2) * ((data[:, 0, None] - PEAK) / BAND) ** 2)
    raw = data[:, 1:].T @ shape
    return raw / raw[1] * POWER


def xy(x):
    return x[:2] / np.sum(x)


def uv(x):
    a, b, c = x
    return np.array([4 * a, 9 * b]) / (a + 15 * b + 3 * c)


def coefficients(matrix):
    w = np.linalg.solve(matrix, SRGB)
    w /= np.sum(np.maximum(w, 0), axis=1).max()
    return np.rint(w * 4096).astype(int)


def drive(code, k):
    return np.clip((k @ code + 2048) // 4096, 0, 255)


def solve(reference):
    if reference:
        recomputed = emissions(reference)
        np.testing.assert_allclose(recomputed, XYZ, rtol=5e-7)
        np.testing.assert_array_equal(coefficients(recomputed), coefficients(XYZ))
    for model, (width, height, *_) in BOARDS.items():
        parts = component_map(model)
        for index in range(10):
            physical = 4 - index if index < 5 else 14 - index
            led = parts[f"D{physical+1}"]
            assert led.value == "EDGE RGB CA" and led.side == 1
            assert abs(led.x - (1 if index < 5 else width - 1)) < 0.01
            assert abs(led.y - (12 + (height - 33) * min(index, 9 - index) / 4)) < 0.01
            assert [pad.net for pad in led.pads] == [
                f"L{physical}B",
                "VLED",
                f"L{physical}R",
                f"L{physical}G",
            ]
    k = coefficients(XYZ)
    code = (ROOT / "firmware/core/optics.h").read_text("ascii")
    table = np.array(
        list(map(int, re.findall(r"-?\d+", code.split("mix[3][3]=")[1].split(";")[0])))
    )
    np.testing.assert_array_equal(k, table.reshape(3, 3))
    assert np.all(np.maximum(k, 0).sum(axis=1) <= 4096)
    assert np.all(np.maximum(k, 0).sum(axis=0) <= 4096)
    current = (ROOT / "firmware/core/lights.c").read_text("utf8")
    palette = np.array(
        list(map(int, re.findall(r"\d+", current.split("colors[][3]=")[1].split(";")[0])))
    ).reshape(-1, 3)
    assert len(palette) == 8
    tests = [*enumerate(palette), ("neutral", np.full(3, 255))]
    records = []
    for number, pixel in tests:
        desired = SRGB @ pixel
        command = drive(pixel, k)
        measured = XYZ @ command

        def err(x):
            return np.linalg.norm(uv(x) - uv(desired))

        stress = max(err(XYZ @ (command * scale)) for scale in product([0.85, 1.15], repeat=3))
        assert err(measured) < 0.008, (number, err(measured))
        records.append(
            [
                number,
                *pixel,
                *command,
                *np.round(xy(desired), 5),
                *np.round(xy(measured), 5),
                *np.round([err(XYZ @ pixel), err(measured), stress], 6),
            ]
        )
    with (OUT / "colours.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            "palette,R,G,B,red_PWM,green_PWM,blue_PWM,target_x,target_y,model_x,model_y,raw_duv,mixed_duv,gain_15pct_duv".split(
                ","
            )
        )
        w.writerows(records)
    text = [
        "D2 APFA coloured emitter model. 2 mA datasheet typicals. No diffuser or measured spectrum.",
        "Gaussian peak and width, CIE 1931 2 degree colour matching, linear sRGB target D65.",
        "PASS both KiCad component maps, side, channel nets and physical order vs observer.",
        f"Signed Q12 matrix {k.tolist()} matches the firmware. Clip negative blue to zero.",
        "Uncapped neutral PWM: " + str(list(map(int, records[-1][4:7]))),
        "Neutral u'v' distance before / after: " + str(list(map(float, records[-1][-3:-1]))),
        f"Maximum modeled distance across eight colours + neutral: {max(row[-2] for row in records):.6f}.",
        f"Worst +/-15% independent gain trial: {max(row[-1] for row in records):.6f}.",
        "Pre-brightness values. Verify actual LED bins, guide, shell, colour, off-axis and low code quantization.",
    ]
    print(*text, sep="\n")
    (OUT / "optics.txt").write_text("\n".join(text) + "\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", type=Path)
    solve(ap.parse_args().reference)
