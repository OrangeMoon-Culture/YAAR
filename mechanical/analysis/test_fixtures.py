"""Negative controls independent of the archive generation pass."""
import unittest
from unittest.mock import patch
import numpy as np
from review import ROOT, pc
import strands as W


class LoomFaults(unittest.TestCase):
    def test_mirrored_connector(self):
        q = W.load("AK50")
        q[0, :, -2:, :] = q[0, ::-1, -2:, :].copy()
        with patch.object(W, "load", return_value=q), self.assertRaisesRegex(ValueError, "P1"):
            W.qualify("AK50")

    def test_interpenetrating(self):
        q = W.load("EF47")[0]
        points, d, _ = W.trace(q)
        points[1] = points[0]
        self.assertLess(W.strand_gap(points, d), -2 * W.RADIUS)

    def test_pack_shelf(self):
        points, d, _ = W.trace(W.load("AK50")[0])
        points[1, 1200, 1] = 68
        with self.assertRaises(ValueError):
            W.check_zones("AK50", 0, points, d)

    def test_bad_connector_pitch_or_frame(self):
        for q in (W.load("EF47")[1:], W.load("EF47") * 25.4):
            with patch.object(W, "load", return_value=q), self.assertRaises(ValueError):
                W.qualify("EF47")

    def test_kink(self):
        q = W.load("AK50")[0]
        q[1, 4, 0] += 4.1
        self.assertLess(W.trace(q)[2], 3.75)

    def test_plate(self):
        self.assertAlmostEqual(pc(1.0) * 8, pc(0.5))
        self.assertLess(pc(1.20), 0.42)
        self.assertGreater(pc(0.5), 1.25)
        self.assertAlmostEqual(pc(1.20, a=35.20, b=33.95), pc(1.20))


if __name__ == "__main__":
    unittest.main()
