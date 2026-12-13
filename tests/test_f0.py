"""Tests use the public captures and short, synthetic SPARC fragments."""
from pathlib import Path
import struct
import sys
import unittest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TOOLS / "firmware"))

import audit_boost as audit
import f0_limits as f0
import trace_offsets as offsets


class CaptureTests(unittest.TestCase):
    def test_sweep_order(self):
        raw = audit.read("b9soft_log.txt").split(f0.SWEEP)[1].split("===== soft sweep")[0]
        commits, before, after = f0.staged(raw)
        self.assertEqual([commits[r] for r in f0.PAIRS], [281, 297, 313, 329, 345])
        self.assertEqual({r for r in before if before[r] != after[r]}, set(f0.PAIRS))
        self.assertEqual({(before[r], after[r]) for r in f0.PAIRS}, {(0, 0x80)})
        self.assertEqual(commits[0xDA], 89)
        with self.assertRaisesRegex(ValueError, "Incomplete sweep"):
            f0.staged(raw.replace("T281 reg", "missing"))

    def test_closest_setting(self):
        table = audit.values(audit.read("val20_log.txt"))
        log = audit.read("cmp_log.txt")
        mean = audit.comparison(log, f0.DATE)
        scores = [f0.closest(mean, table, cfg) for cfg in f0.SETTINGS]
        self.assertEqual([(round(d, 3), code) for d, code in scores],
                         [(0.437, 0xD0), (1.218, 0xC2), (11.425, 0xC4), (10.187, 0xC4)])
        for sample in f0.comparison_rounds(log):
            for cfg in f0.SETTINGS[2:]:
                self.assertGreater(f0.closest(sample, table, cfg)[0], 10.0)
            for off, on in zip(f0.SETTINGS[:2], f0.SETTINGS[2:]):
                self.assertGreater(sample[off, "40/216", "h"] - sample[on, "40/216", "h"], 13e6)


class DirectCalls(unittest.TestCase):
    NOP = 0x01000000

    def trace(self, instructions, delay=NOP, argument=1):
        pc = len(instructions)
        words = [*instructions, 0x40000000 | (0x100 - pc), delay]
        program = struct.pack(f">{len(words)}I", *words)
        code, incoming, calls = offsets.flow(program, {0x400: "w8"})
        self.assertEqual(calls, {pc: "w8"})
        return offsets.resolve(code, incoming, pc, argument)

    def test_bus_arguments(self):
        body = [self.NOP, self.NOP, 0x98102003]
        self.assertEqual(self.trace(body, 0x901020AC, 0), {0xAC})
        self.assertEqual(self.trace(body, 0x901020AC, 4), {3})
        self.assertEqual(self.trace(body + [0xB8102002], 0x81E80000, 4), {2})
        with self.assertRaises(ValueError):
            self.trace(body, argument=6)

    def test_both_paths_and_slot(self):
        # be,a to CALL executes its slot only if taken. The other path
        # assigns 6F. A literal in the CALL slot overrides both.
        body = [self.NOP, self.NOP, 0x22800003, 0x92102062, 0x9210206F]
        self.assertEqual(self.trace(body), {0x62, 0x6F})
        self.assertEqual(self.trace(body, 0x921020F0), {0xF0})

    def test_annulled_slot_has_own_entry(self):
        # A separate branch targets the word after ba,a. That word runs
        # normally on the alternate path (XG32 MCM105 104DB0).
        body = [self.NOP, self.NOP, 0x02800003, self.NOP, 0x30800005, 0x92102068]
        self.assertEqual(self.trace(body), {0x68})

    def test_restore_and_unknown(self):
        body = [self.NOP, self.NOP, 0xB21020FA, 0x92102020]
        self.assertEqual(self.trace(body, 0x81E80000), {0xFA})
        self.assertEqual(self.trace(body, 0x93E820F2), {0xF2})
        self.assertEqual(self.trace([self.NOP, self.NOP, 0x9DE3BF98]), {None})


if __name__ == "__main__":
    unittest.main()
