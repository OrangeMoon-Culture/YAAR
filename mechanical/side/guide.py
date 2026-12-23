"""Cross section from the PCB edge outward in X and along thickness in Z.
Each guide is an extrusion in Y. The bevel and side facets retain an air gap.
"""
from dataclasses import dataclass
from math import tan, radians


@dataclass(frozen=True)
class Guide:
    angle: float = 43.0  # bevel measured down from +X
    aim: float = 2.70  # where nominal LED axis at z=-1.55 meets bevel
    port: float = 0.45  # x of PMMA entrance
    top: float = -0.50  # below the moving key flange
    under: float = -2.52
    left: float = 1.80
    right: float = 4.45
    tip: float = -10.25
    span: float = 4.4

    @property
    def bevel(self):
        k = tan(radians(self.angle))
        return self.aim - (1.55 + self.top) / k, -1.55 - (self.right - self.aim) * k

    @property
    def points(self):
        x, z = self.bevel
        if not (self.port + 0.45 < x < self.right - 0.35 and self.tip + 1 < z < self.top - 0.30):
            raise ValueError("bevel cannot be cut")
        return (
            (self.port, self.top),
            (x, self.top),
            (self.right, z),
            (self.right, self.tip),
            (self.left, self.tip),
            (self.left, self.under),
            (self.port, self.under),
        )


GUIDE = Guide()
