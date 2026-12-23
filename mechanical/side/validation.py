"""Validation entry point. A pass concerns the supplied solids, not production tolerances."""
from back import make
from layout import *
from fit import collisions, no_hit, penetrates, closed_envelope, LIMIT
from review import wiring
from installation import install
from motion import service
from fold import check_fold
from shoes import tool_paths


def holes(u):
    # Directly verify the remaining material below deepened blind pilots, and
    # compare with the actual CAD screw tips including the front clutch washer.
    count = 0
    allowance = 0.40
    for coords, start, end, prefix, sign in [
        (u.fix, 0, -6.4, "BackFix", -1),
        (u.side_mount, 0, -6.4, "CoinFix", -1),
        (u.clips, -8.6, -1.60, "Pivot", 1),
    ]:
        gap = 1000.0
        for index, (x, y) in enumerate(coords, 1):
            actual = u.items[f"{prefix}{index}"].limits
            tip = actual[4 if sign < 0 else 5]
            drill = rod(x, y, 1.598, min(start, end), max(start, end))
            no_hit(drill, u.blanks["Frame"])
            q = end + 1.40 * sign
            skin = rod(x, y, 2.0, min(q, end), max(q, end))
            require(
                abs(penetrates(skin, u.blanks["Frame"]) - skin.Volume()) < 1e-4, "through pilot"
            )
            gap = min(gap, (end - tip) * sign - allowance)
            count += 1
        u.add_gap(f"{prefix} blind pilot remainder after 0.40 length/grip allowance", gap, 1.20)
    u.log.append(f"PASS {count} blind pilots, full 1.40 floor over nominal thread major diameter.")


def core(u):
    errors, count, pairs, n = collisions(u)
    require(not errors, errors)
    require(sum(k in u.refs for k in u.items) == 148 and len(u.refs) == 166, "component count")
    require(len(u.items) == count + 2 and count == 219 + len(u.fix), "assembly inventory")
    u.log.append(
        f"PASS {count} physical envelopes incl. 148 SMT, {pairs} pairs, {n} narrow checks, zero positive intersections."
    )
    dims = closed_envelope(u)
    require(dims == (u.w + 12.32, u.h + 13.25, 20.86), ("unexpected extents", dims))
    u.log.append("SIZE %.2f x %.2f x %.2f mm over screw heads and buttons." % dims)
    total = 0
    for process, density in [("PA12", 0.99), ("PC sheet", 1.20), ("PMMA section", 1.19)]:
        cc = (
            sum(
                u.blanks.get(i.name, i.shape).Volume()
                for i in u.items.values()
                if i.process == process
            )
            / 1000.0
        )
        total += cc * density
        u.log.append(
            f"  {process} {cc:.3f} cm^3 at assumed {density:.2f} g/cm^3 = {cc*density:.2f} g."
        )
    u.log.append(
        f"SUBTOTAL {total:.2f} g (3 materials only, includes barrier as equivalent PC, excludes pass, electronics, pack, keys, tape and hardware)."
    )
    # Allow stripped and bonded prism placement; a blocked side port must fail.
    for i, (s, y) in enumerate(u.emitter, 1):
        d = u[f"D{i}"]
        guide = u[f"Prism{i}"]
        require(abs(d.distance(guide) - 0.95) < 1e-4, "emitter gap")
        out = mirrored(s, block(u.a + 1.80, u.a + 4.45, y - 2.20, y + 2.20, -11.2, -10.25))
        enter = mirrored(s, block(u.a - 0.50, u.a + 0.45, y - 1.25, y + 1.25, -1.90, -1.20))
        no_hit(out, u["Frame"], u["Cover"])
        no_hit(enter, u["Frame"], u["PCB"], u["Key1"], u["Key2"])
        require(guide.distance(u["Frame"]) >= 0.1299, "no air at guide")
        require(penetrates(guide.translate((s * 0.26, 0, 0)), u["Frame"]) > LIMIT, "shifted guide")
    for i in range(17, 21):
        x, y, _, _ = u.position(f"D{i}")
        no_hit(rod(x, y, 2.10, -5.22, -2.75), u["Frame"], u["SignalsBond1"], u["SignalsBond2"])
    u.log.append(
        "PASS 10 unobstructed side apertures (emitter gap 0.95), 4 status ports, shifted guide controls."
    )
    # Mechanical gauge around antenna region. RF performance needs VNA and on-body work.
    rf = block(-13, 13, -10.0, 6.50, -14.0, 15.0)
    no_hit(
        rf,
        *[
            p.shape
            for p in u.items.values()
            if p.section in ("display", "loom", "mount", "haptic", "cell") and p.name != "Carrier"
        ],
    )
    no_hit(block(-13, 13, -10.0, 3.60, -14.0, 15.0), u["Carrier"])
    u.log.append(
        "PASS extended metal exclusion 26 x 6.50 at board end, non-metallic inserts and hanger assumed."
    )
    # Service limits. Keep both cell and conductive motor insulated from the cover.
    x, y, w, h, t = u.pack
    x -= u.a
    dummy = box(x, y, w + 0.60, h + 0.60, 0.45, t + 0.45 + 0.80, 0.66)
    no_hit(dummy, u["Back"], u["Carrier"], u["HapticBracket"], u["Coin"])
    require(penetrates(dummy.translate((0, 0, 0.3)), u["Back"]) > LIMIT, "over-height gauge")
    u.add_gap("Cell to back including inset bezel", u["Battery"].distance(u["Back"]), 0.56)
    u.add_gap("Cell to display tray", u["Battery"].distance(u["Carrier"]), 0.45)
    u.add_gap("Bracket to cover including side edges", u["HapticBracket"].distance(u["Back"]), 0.47)
    u.add_gap("Glass to bezel", u["Glass"].distance(u["Back"]), 0.84)
    u.add_gap("Film to shell", u["Ribbon"].distance(u["Back"]), 2.15)
    u.add_gap("Panel to window", u["EPD"].distance(u["ScreenLens"]), 2.02)
    u.add_gap(
        "JST conductors to lid", min(u[f"Pack{i}"].distance(u["Back"]) for i in range(1, 5)), 1.09
    )
    no_hit(box(u.apx, u.spy, 29.0, 29.0, 5.80, 10.0), u["Back"], u["LensBond"])
    # A 0.70 Z gauge over the bridge and 0.80 over the pack must pass.
    no_hit(u["HapticBracket"].translate((0, 0, 0.70)), u["Back"])
    require(
        penetrates(u["HapticBracket"].translate((0, 0, 0.85)), u["Back"]) > LIMIT, "roof control"
    )
    u.log.append(
        "PASS 29 square visual field, cell expanded 0.30 radial and 0.80 vertical, raised bracket 0.70. Tall controls rejected."
    )


def validate(u):
    for f in (core, holes, service, check_fold, tool_paths, wiring, install):
        f(u)
    return u.log


if __name__ == "__main__":
    for m in BOARDS:
        u = make(m)
        core(u)
        holes(u)
        print(m, *u.log, sep="\n", flush=True)
