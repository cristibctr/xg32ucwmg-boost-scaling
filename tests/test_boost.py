"""Offline regression tests. No pyserial, display, firmware or network required."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import runpy
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "firmware"))
import audit_boost as audit
import compare_scalers
from nvtsc_img import MAGIC, MAGIC_103, NvtscImage


class Evidence(unittest.TestCase):
    def test_published_sweep(self):
        tested, held, late = audit.sweep(audit.read("b9soft_log.txt"))
        self.assertEqual((len(tested), len(held), len(late)), (1953, 769, 34))
        self.assertEqual(sum(m == 255 for m in late.values()), 32)
        self.assertEqual({b for r, b in held if r == 0x25}, {0, 1, 2, 3, 5})
        self.assertEqual(late[0x68], 255)
        self.assertEqual(late[0xFA], 15)

    def test_do_not_mix_banks_or_runs(self):
        row = "T  8 reg 0xD0 b7 30->B0  not held\n"
        diff = "end-state check: DIFFERS 0xD0:30->B0\n"
        header = "===== soft sweep time =====\n"
        sample = header + "block 0xCF009800 regs 00..4F:\n" + row + diff
        self.assertEqual(audit.sweep(sample), (set(), set(), {}))
        self.assertEqual(audit.sweep(header + row + header + diff)[2], {})

    def test_comparison(self):
        rows = audit.comparison(audit.read("cmp_log.txt"), "2026-12-06 23:36:54")
        errors = [audit.errors(rows, "20=" + code, audit.EXTRA)[0]
                  for code in ("69", "80", "82", "99", "9E")]
        self.assertEqual([round(x * 100, 2) for x in errors], [5.95, 20.8, 43.90, 11.82, 53.25])
        table = audit.values(audit.read("val20_log.txt"))
        self.assertEqual(sum(x == 0 for x in table.values()), 16)

    def test_reject_incomplete_containers(self):
        for magic in (MAGIC, MAGIC_103):
            with self.assertRaisesRegex(ValueError, "chunks"):
                NvtscImage(magic + bytes(16))
        with self.assertRaisesRegex(ValueError, "Unknown stock container"):
            compare_scalers.load(MAGIC + bytes(16))

    def test_paired_trials(self):
        soft = audit.read("b9soft_log.txt")
        tail = soft.split("===== soft sweep 2026-12-07 00:52:56 ")[1].split("===== soft sweep")[0]
        masks, high = audit.paired_trials(tail)
        self.assertEqual(bytes(masks[r] for r in range(0xF0, 0xFC)),
                         bytes.fromhex("01 FF 00 FF 00 FF 00 FF 00 FF 00 0F"))
        self.assertEqual((len(high), min(high), max(high)), (36, 183.9, 185.1))
        results = audit.comparison(audit.read("cmp_log.txt"), "2026-12-07 00:58:50")
        off, on = zip(*audit.f0_effect(results).values())
        self.assertEqual([round(sum(v) / len(v), 3) for v in (off, on)], [68.296, 0.692])
        self.assertEqual([round(v, 3) for v in audit.f0_effect(results)["40/216"]], [107.992, 0.456])

    def test_sharpness_captures(self):
        for name, gain in (("sharp0", 0xDF), ("boost", 0x80), ("sharp100", 0xCF)):
            banks = audit.sharpness_snapshot(name)
            for bank in (0x2600, 0x2700, 0x2800, 0x2900, 0x2A00, 0x5D00, 0x2400, 0x7F00):
                self.assertEqual(banks[bank][0x20], gain)
            self.assertEqual(banks[0x7D00][0x20], 0x82)
            self.assertTrue(all(banks[0x7D00][r] == 0 for r in range(0xF0, 0xFC)))

    def test_8051_branches(self):
        # Synthetic ADD/JZ, ADD/JNZ + LJMP, DEC/JZ and final LJMP.
        data = bytes.fromhex("24 60 60 02 24 FD 70 03 02 01 00 14 60 02 02 02 00")
        self.assertEqual(compare_scalers.branch_keys(data, 0), bytes.fromhex("A0 A3 A4"))
        with self.assertRaisesRegex(ValueError, "Unknown comparison"):
            compare_scalers.branch_keys(b"\x24\x10\x00", 0)

    def test_phase_aware_inverse(self):
        # Exhaustive 8-bit inputs. Keep the four-times-scaled output exact.
        for left in range(256):
            for right in range(256):
                p, q = 3 * left + right, left + 3 * right
                self.assertEqual(3 * p - q, 8 * left)
                self.assertEqual(3 * q - p, 8 * right)


class FakeConsole:
    """A low write is invisible until the high byte is written."""
    low = 0xCF01F400 + 4 * 0xD0
    high = low + 4

    def __init__(self):
        self.live = {self.low: 0x30, self.high: 0, 0xCF01F480: 0x82, 0xD0040040: 184000000}
        self.pending = self.live[self.low]
        self.commits = []
        self.reply = b""
        self.closed = False

    def reset_input_buffer(self):
        self.reply = b""

    def write(self, data):
        if data == b"\r":
            self.reply = b"MDBG"
            return
        cmd, addr, value = data.split()
        addr, value = int(addr, 0), int(value, 0)
        if cmd == b"mdw":
            self.reply = f"{addr & ~15:08X}: {self.live[addr]:08X}\nmdw OK.".encode()
        elif cmd == b"wmem" and addr in (self.low, self.high):
            if addr == self.low:
                self.pending = value
            else:
                self.commits.append(self.pending)
                self.live[self.low], self.live[self.high] = self.pending, value
            self.reply = b"wmem OK."
        else:
            raise AssertionError(data)

    def read(self, n):
        if not self.reply:
            raise AssertionError("Unexpected console read")
        reply, self.reply = self.reply, b""
        return reply

    def close(self):
        self.closed = True


class Sweep(unittest.TestCase):
    def test_pending_low_byte(self):
        port = FakeConsole()
        script = ROOT / "tools" / "uart-bench" / "uart_b9soft.py"
        fake = {"serial": SimpleNamespace(Serial=lambda *a, **k: port),
                "patctl": SimpleNamespace(page_alive=lambda: False)}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp, script.name)
            path.write_bytes(script.read_bytes())
            with patch.dict(sys.modules, fake), patch("time.sleep"), redirect_stdout(io.StringIO()), \
                    patch.object(sys, "path", sys.path.copy()), \
                    patch.object(sys, "argv", [str(path), "FAKE", "1", "16", "D0-D1"]):
                runpy.run_path(str(path), run_name="__main__")
        self.assertTrue(port.closed)
        self.assertEqual(port.commits, [0x30] * 16)
        self.assertEqual(port.live[port.high], 0)


if __name__ == "__main__":
    unittest.main()
