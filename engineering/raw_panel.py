"""Target selection for controller-less displays with switched LRA power."""
import os
import spice

REV = os.getenv("YAAR_HARDWARE_REV", "D2")
if REV == "D2":
    from slim import BOARDS, BASE, component_map
elif REV == "E1":
    from daylight import BOARDS, BASE, component_map
else:
    raise ValueError("Raw panel and LRA rail studies require D2 or E1")
OUT = spice.ROOT / "verification" / REV
spice.TEMP = spice.TEMP / REV
