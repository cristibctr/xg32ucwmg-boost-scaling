"""Replay the captured statistics and exercise the read-only CLI with no hardware."""
import csv
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import check_copy as cc


class ReadOnlyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with cc.LOG.open(encoding="ascii", newline="") as file:
            cls.rows = list(csv.DictReader(file))

    def test_expected_counts(self):
        for name, count in zip(cc.BINARY, (959, 479, 159, 491, 239, 59, 2, 1, 0), strict=True):
            with self.subTest(name=name):
                self.assertEqual(len(cc.pixels(name)), 1920)
                self.assertEqual(cc.expected(name), count)
                self.assertTrue(cc.matches(name, (0, 0, count * 1080)))
                self.assertFalse(cc.matches(name, (0, 0, count * 1080 + 1)))
                self.assertFalse(cc.matches(name, (1, 0, count * 1080)))

    def test_references(self):
        self.assertFalse(cc.matches("gray", (0, 0, 0)))
        self.assertFalse(cc.matches("black", (0, 0, 22)))
        self.assertFalse(cc.matches("gray", (200_000_000, 0, 0)))
        self.assertTrue(cc.matches("gray", (206_839_314, 5_483_147, 1_618_515)))

    def test_replay(self):
        self.assertEqual(len(self.rows), 522)
        for run, register, good, total in [
            ("155136", "00", 0, 7), ("155548", "02", 7, 7),
            ("160429", "02", 8, 8), ("160503", "02", 8, 8),
            ("160639", "02", 0, 8), ("160705", "02", 8, 8),
            ("160821", "00", 0, 4), ("160835", "02", 4, 4),
        ]:
            with self.subTest(run=run):
                batch = [r for r in self.rows if r["run"] == run]
                self.assertEqual({r["reg24"] for r in batch}, {register})
                self.assertEqual({r["rows"] for r in batch}, {"1080"})
                results = [cc.matches(r["pattern"], cc.samples(r)) for r in batch
                           if r["pattern"] in cc.BINARY and (r["a"], r["b"]) == ("0", "255")]
                self.assertEqual((sum(results), len(results)), (good, total))

    def test_column_scan(self):
        with cc.LOG.with_name("columns_20261213.csv").open(encoding="ascii", newline="") as file:
            rows = list(csv.DictReader(file))
        count, low, high = cc.column_scan(rows)
        self.assertEqual(count, 960)
        self.assertTrue(0 < low < high < 1080)
        for incomplete in (rows[1:], rows[:-3], rows + [rows[1]],
                           [r for r in rows if r["attempt"] != "retry"]):
            with self.assertRaises(ValueError):
                cc.column_scan(incomplete)
        for x, level, v in [("", "0", "1"), ("0", "255", "2160"), ("230", "128", "2160"),
                            ("959", "128", "0"), ("960", "128", "1")]:
            modified = [dict(r, sumD0_1=v) if (r["x"], r["level"]) == (x, level) else r for r in rows]
            with self.assertRaises(ValueError):
                cc.column_scan(modified)

    def test_six_edges(self):
        rows = [r for r in self.rows if r["test"] == "fine" and r["reg24"] == "02"]
        pairs = {(r["a"], r["b"]) for r in rows}
        self.assertEqual(len(pairs), 6)
        for pair in pairs:
            curve = {int(r["delta"]): cc.samples(r) for r in rows if (r["a"], r["b"]) == pair}
            self.assertEqual(set(curve), set(range(39, 51)))
            if pair == ("0", "255"):
                for d in curve:
                    self.assertEqual(curve[d], (0, 0, 1080 if d <= 47 else 0))
            else:
                jumps = {d: abs(curve[d][0] - curve[d-1][0]) for d in range(40, 51)}
                self.assertEqual(max(jumps, key=jumps.get), 48)

    def test_counter_commands_and_truncation(self):
        calls = []
        def read(_, command, marker):
            calls.append((command, marker))
            return {"mdw 0xD0040040 2": b"D0040040 : 00000009 0000001a\r\n",
                    "mdw 0xD00400D0 1": b"D00400C0 : \r\nD00400D0 : 0000ABCD\r\n"}[command]
        with patch.object(cc.bc, "exchange", read):
            self.assertEqual(cc.counters(None), (9, 26, 0xABCD))
        self.assertEqual(calls, [("mdw 0xD0040040 2", b"mdw OK."),
                                 ("mdw 0xD00400D0 1", b"mdw OK.")])
        for bad in (b"D0040040 : 00000001", b"D0040044 : 00000001 00000002",
                    b"D0040040 : 00000008 0000000G", b"D0040040 : 00000008 00000001A",
                    b"D0040040 : 00000008 00000001\r\nD0040040 : 00000008 00000001"):
            with patch.object(cc.bc, "exchange", return_value=bad):
                with self.assertRaises(cc.bc.CheckError):
                    cc.counters(None)


if __name__ == "__main__":
    unittest.main()
