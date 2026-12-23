"""PF1 fixture mechanical coordinates. (X, -Y, Z) mm in STEP, seat at Z=0."""
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "hardware" / "fixture" / "source"))
from layout import *
import assembly
import cadquery as cq
from verify import ch, attr, loc, children


class Tool(Head):
    def __init__(self, model):
        super().__init__(model)
        with patch.object(assembly, "project", lambda m: self.folder), patch.object(
            assembly, "BOARDS", {self.name: (self.w + WIDTH * 2, self.h + EAR)}
        ):
            self.lid = ReadBoard(self.name)
        holes = [(p.x, p.y, p.dr[0]) for p in self.lid.holes if p.dr[0] == p.dr[1]]
        require(len(holes) == len(self.lid.holes), "unmodelled milling")
        holes.extend((*loc(v), float(attr(v, "drill"))) for v in children(self.lid.tree, "via"))
        self.drills = sorted(holes)
        require(all((p.x, p.y, 0.56) in holes for p in self.contacts.values()), "wrong head")


def rod(x, y, d, z0, z1):
    return cq.Solid.makeCylinder(d / 2, z1 - z0, (x, -y, z0))


def prism(path, z0, z1):
    return (
        cq.Workplane("XY", origin=(0, 0, z0))
        .polyline([(x, -y) for x, y in path])
        .close()
        .extrude(z1 - z0)
        .val()
    )


def lid(t, z0=STOPS, height=THICKNESS):
    z1 = z0 + height
    tools = [rod(x, y, d, z0 - 1, z1 + 1) for x, y, d in t.drills]
    s = prism(t.perim, z0, z1).cut(*tools)
    require(s.isValid() and len(s.Solids()) == 1, "lid")
    return s
