"""FE1 carrier comparison. Same interfaces and loads, two geometries and two moduli."""
import hashlib
from loads import *
from form import remove, join, block
from fit import collisions
from shoes import tool_paths
from fold import check_fold
from contextlib import chdir
from pathlib import Path

ALT = ROOT / ".work/fe1-options"


def version(u):
    # Supply lateral stiffness while relieving the underside over the U1 module.
    cut = block(-7.03, 7.03, 3.20, 18.93, 3.12, 3.60, 0.36)
    extra = [
        block(-8.73, -7.30, 5.0, 20.1, 1.90, 3.78, 0.41),
        block(7.13, 7.98, 4.45, 20.15, 1.90, 3.78, 0.24),
    ]
    return remove(join(u["Carrier"], *extra), cut)


def stamp():
    return hashlib.sha256(
        Path(__file__).read_bytes().replace(b"\r\n", b"\n") + source_hash("tray").encode()
    ).hexdigest()


def compare(u, shape, kind, sz):
    tag = stamp()
    job = f"{u.model}_{kind}_{round(sz*100)}"
    p, e, tr, dv = tetra(shape, sz, job)
    bc, loads = fixtures(u, "tray", p, tr, "bolt")
    np.savez_compressed(job + ".npz", nodes=p, tr=tr, el=e, dv=dv, source=tag, vol=shape.Volume())
    for modulus in (1500, 2500):
        for case, data in loads.items():
            write_case(f"{job}_{modulus}_{case}", str(modulus) + ".,0.36", bc, data, p, e)
    require(tag == stamp(), "changed during generation")


if __name__ == "__main__":
    from dataclasses import replace

    ALT.mkdir(exist_ok=True)
    with chdir(ALT):
        for m in MODELS:
            u, body = solids(m, "tray")
            better = version(u)
            u.items["Carrier"] = replace(u.items["Carrier"], shape=better)
            print(m, collisions(u), better.Volume(), body.Volume(), flush=True)
            check_fold(u)
            tool_paths(u)
            for name, shape in (("base", body), ("plus", better)):
                for sz in SIZES["tray"]:
                    compare(u, shape, name, sz)
