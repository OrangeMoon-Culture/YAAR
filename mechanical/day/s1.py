"""S1 optical sample kit. All values in mm. Local Y increases towards USB.
Local Z increases towards the display, relative to the centre of the detector.
V is outward from the left board edge, away from the sensor.
"""
from dataclasses import replace

# Side window strip on the outside face. Bottom left, then counterclockwise.
STRIP = (
    (-4.65, -3.40),
    (-4.40, -3.65),
    (4.40, -3.65),
    (4.65, -3.40),
    (4.65, -1.60),
    (4.45, -1.40),
    (-4.45, -1.40),
    (-4.65, -1.60),
)
# Between the two pre-existing C-section clips. Only bond the ends.
BRIDGE = ((-3.97, -1.61), (3.97, -1.61), (3.97, 1.03), (3.69, 1.31), (-3.97, 1.31))
APERTURE = (
    (-1.32, -0.82),
    (-1.16, -0.98),
    (1.16, -0.98),
    (1.32, -0.82),
    (1.32, 0.82),
    (1.16, 0.98),
    (-1.16, 0.98),
    (-1.32, 0.82),
)
BOND = ((-0.29, 0.50), (0.05, 0.50), (0.05, 2.50), (-0.29, 2.50))
FILM_V = (5.87, 5.92)
MASK_V = (-0.32, 0.08)


def prism(guide, profile):
    if profile == "Vault":
        return replace(guide, tip=-10.95)
    if profile == "Daily":
        return replace(guide, angle=54.0, aim=3.0, tip=-5.25)
    raise ValueError(profile)
