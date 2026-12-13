"""Synthetic I2C and SPARC checks. No device or firmware required."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "firmware"))
import trace_pd as pd


class Routing(unittest.TestCase):
    def test_address_literals(self):
        words = [0x032A00CA, 0x01000000, 0x821061E0]
        self.assertEqual(pd.literal(words, 0), 0xA80329E0)
        words[2] ^= 1 << 14
        with self.assertRaises(ValueError):
            pd.literal(words, 0)

    def test_clock_and_direction(self):
        levels = []
        for bit in (1, 0, 1, 0, 1, 1, 0, 0):
            levels.extend([(4, 4, 0), (4, 8, bit), (4, 4, 1)])
        self.assertEqual(pd.check_byte(0xAC, levels), bytes([4, 4, 4, 8]))
        with self.assertRaises(ValueError):
            pd.check_byte(0xAD, levels)
        with self.assertRaises(ValueError):
            pd.check_byte(0xAC, levels[:-1])
        levels[2] = (4, 4, 0)
        with self.assertRaises(ValueError):
            pd.check_byte(0xAC, levels)


if __name__ == "__main__":
    unittest.main()
