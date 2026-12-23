"""Select a matched hardware family for one generator process. The default is C2.

No output directories, project identifiers or firmware hardware IDs are shared
between the families. Mechanical FA1/2 still import parts directly.
"""
import os

from parts import ROOT

REV = os.environ.get("YAAR_HARDWARE_REV", "C2")
if REV == "C2":
    from parts import BASE, BOARDS, component_map, mounts
elif REV == "D2":
    from slim import BASE, BOARDS, component_map, mounts
elif REV == "E1":
    from daylight import BASE, BOARDS, component_map, mounts
else:
    raise ValueError(f"Unsupported YAAR_HARDWARE_REV {REV!r}")


def report(name):
    return ROOT / "verification" / name if REV == "C2" else ROOT / "verification" / REV / name
