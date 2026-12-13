"""Verify the position model and the reported measurements without a monitor."""
from pathlib import Path
from statistics import median
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from boost_position import Mapping, WIDTH, count, predictions, trials


class PositionTests(unittest.TestCase):
    def test_constant_and_curved_sections(self):
        self.assertEqual(Mapping(0x8000).source(WIDTH), 960)
        self.assertEqual(Mapping(0x4000).source(WIDTH), 480)
        self.assertEqual(Mapping(0, 0x80).source(WIDTH), 28.125)
        self.assertEqual(Mapping(0x80, 0x80).source(WIDTH), 31.875)
        for split, curve, expected in [(64, 0, 608), (128, 0, 736),
                                       (128, 128, 742.125), (128, 1024, 785)]:
            model = Mapping(0x8000, 0, 0x4000, curve, split)
            self.assertEqual(model.source(8 * split), 4 * split)
            self.assertEqual(model.source(WIDTH), expected)
        with self.assertRaises(ValueError):
            model.source(WIDTH + 1)

    def test_plateau(self):
        model = Mapping(0x8000, fa=128)
        self.assertAlmostEqual(model.fraction(512), 1024 / WIDTH)
        self.assertAlmostEqual(model.fraction(513), 1)
        self.assertAlmostEqual(Mapping(0, 128, fa=128).fraction(8), 1024 / WIDTH)

    def test_recorded_edges(self):
        groups = trials()
        self.assertEqual(sum(map(len, groups.values())), 442)
        for group in groups.values():
            controls = {tuple(r[k] for k in ("reg20", "F0", "F1", "F2", "F4", "F6", "F8", "FA"))
                        for r in group}
            self.assertEqual(len(controls), 1)
        errors = [abs(measured - expected) * 100
                  for _, _, _, expected, measured in predictions(groups)]
        self.assertEqual(len(errors), 137)
        self.assertEqual(round(median(errors), 2), 0.47)
        self.assertEqual(round(max(errors), 2), 4.66)

    def test_black_white_comparison(self):
        groups = trials()
        for key, vertical, isolated in [(("150020", 1), 105.720, 21.063),
                                        (("151311", 1), 106.250, 21.089),
                                        (("151903", 1), 105.418, 21.063)]:
            values = {r["pattern"]: round(count(r) / 1e6, 3) for r in groups[key]
                      if r["a"] == "0" and r["b"] == "255"}
            self.assertEqual([values[k] for k in ("v", "i8", "h", "j8")],
                             [vertical, isolated, 0, 0])


if __name__ == "__main__":
    unittest.main()
