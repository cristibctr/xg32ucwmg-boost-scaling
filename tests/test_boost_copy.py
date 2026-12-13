"""Serial simulations only. These tests never open a port."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import boost_copy as bc

BOOST = bc.Display("secondary", "AUSAA07", 1920, 1080, 480)
NATIVE = bc.Display("primary", "AUSAA06", 3840, 2160, 240)


def registers(shape=bc.BOOST):
    block = bytearray(256)
    for r, value in zip([0x18, 0x1A, 0x64, 0x68, 0x71, 0x75], shape):
        block[r:r+2] = value.to_bytes(2, "little")
    block[0x20:0x28] = bytes.fromhex("80 00 00 00 00 3A 00 33")
    block[0x8E] = 12
    block[0xD0:0xD8] = bytes.fromhex("30 00 01 C0 00 30 00 C0")
    return block


class Serial:
    def __init__(self, shape=bc.BOOST):
        self.block = registers(shape)
        self.writes = []
        self.pending = b""
        self.fail_ack = False
        self.fail_write = False
        self.drift = False
        self.corrupt = None

    def reset_input_buffer(self):
        self.pending = b""

    @property
    def in_waiting(self):
        return min(31, len(self.pending))

    def read(self, size):
        assert self.pending
        data = self.pending[:size]
        self.pending = self.pending[size:]
        return data

    def write(self, data):
        if data in (b"mdw 0xCF01F400 128\r", b"mdw 0xCF01F600 128\r"):
            address = int(data.split()[1], 16)
            start = (address - bc.BASE) // 4
            rows = []
            for r in range(start, start + 128, 4):
                vals = " ".join(f"{n:08X}" for n in self.block[r:r+4])
                rows.append(f"{bc.BASE + r*4:08X} : {vals}    ".encode())
            self.pending = data + b"\r\n\r".join(rows) + b"\r\nmdw OK.\r\nMDBG >>"
            if self.corrupt:
                self.pending = self.corrupt(self.pending)
        else:
            assert data in (b"wmem 0xCF01F490 0x02\r", b"wmem 0xCF01F490 0x00\r"), data
            self.writes.append(data)
            self.block[0x24] = int(data.split()[2], 16)
            if self.drift:
                self.block[0x68] ^= 1
            if self.fail_write or (self.fail_ack and len(self.writes) == 1):
                raise OSError("lost ACK")
            self.pending = data + b"\r\nwmem OK.\r\n"
        return len(data)


class CopyTests(unittest.TestCase):
    def run_action(self, uart, action="enable", panel=BOOST):
        return bc.configure(uart, action, lambda: panel, lambda _: None)

    def test_only_one_register_and_idempotent(self):
        u = Serial()
        for op, value, changed in [("status", 0, False), ("enable", 2, True),
                                    ("enable", 2, False), ("status", 2, False),
                                    ("restore", 0, True), ("restore", 0, False)]:
            _, state, did_write = self.run_action(u, op)
            expected = registers()
            expected[0x24] = value
            self.assertEqual((state, did_write), (expected, changed))
        self.assertEqual(u.writes, [b"wmem 0xCF01F490 0x02\r", b"wmem 0xCF01F490 0x00\r"])

    def test_reject_incompatible_conditions(self):
        for r in (0x18, 0x1A, 0x64, 0x68, 0x71, 0x75, 0x20, 0x24, 0x25, 0x26,
                  0x27, 0x8E, 0xD1, 0xF0, 0xF4, 0xFB):
            with self.subTest(offset=r):
                u = Serial()
                u.block[r] ^= 1
                with self.assertRaises(bc.CheckError):
                    self.run_action(u)
                self.assertEqual(u.writes, [])
        for panel in [NATIVE, bc.Display("d", "OTHER", 1920, 1080, 480),
                      bc.Display("d", "AUSAA07", 1920, 1080, 240)]:
            u = Serial()
            with self.assertRaises(bc.CheckError):
                self.run_action(u, panel=panel)
            self.assertEqual(u.writes, [])

    def test_native_allows_undo_only(self):
        u = Serial(bc.NATIVE)
        u.block[0x24] = 2
        with self.assertRaises(bc.CheckError):
            self.run_action(u, "enable", NATIVE)
        self.assertEqual(u.writes, [])
        self.run_action(u, "restore", NATIVE)
        self.assertEqual(u.block, registers(bc.NATIVE))

    def test_reject_bad_serial_data(self):
        for bad in [b"CF01F410 :", b"CF01F420 :", b"CORRUPT :", b"CF01F400 : 00000100"]:
            u = Serial()
            u.corrupt = lambda data: data.replace(b"CF01F400 :", bad)
            with self.assertRaises(bc.CheckError):
                self.run_action(u)
            self.assertFalse(u.writes)

    def test_lost_ack_and_restore(self):
        for op in ("enable", "restore"):
            u = Serial()
            u.block[0x24] = 2 if op == "restore" else 0
            u.fail_ack = True
            with self.assertRaisesRegex(bc.CheckError, "Factory setting confirmed"):
                self.run_action(u, op)
            self.assertEqual(u.block, registers())
            self.assertEqual(len(u.writes), 2 if op == "enable" else 1)

    def test_second_check_and_mode_change(self):
        for change_at in (2, 3, 4):
            u = Serial()
            readings = iter([BOOST] * change_at + [NATIVE])
            with self.assertRaises(bc.CheckError):
                bc.configure(u, "enable", lambda: next(readings), lambda _: None)
            self.assertEqual(u.block, registers())
            self.assertEqual(len(u.writes), 0 if change_at == 2 else 2)

    def test_reposition_and_preflight_drift(self):
        for drift in (0x25, 0x2F, 0x24, 0x62, 0xF5):
            first = registers()
            second = bytearray(first)
            second[drift] ^= 2
            uart = Serial()
            with patch.object(bc, "snapshot", side_effect=[first, second]):
                with self.assertRaises(bc.CheckError):
                    self.run_action(uart)
            self.assertFalse(uart.writes)
        moved = bc.Display("secondary", "AUSAA07", 1920, 1080, 480, -1920, 0)
        uart = Serial()
        screens = iter([BOOST, moved])
        with self.assertRaises(bc.CheckError):
            bc.configure(uart, "enable", lambda: next(screens), lambda _: None)
        self.assertFalse(uart.writes)

    def test_interruption_after_write(self):
        u = Serial()
        def interrupted(_):
            raise KeyboardInterrupt
        with self.assertRaisesRegex(bc.CheckError, "Factory setting confirmed"):
            bc.configure(u, "enable", lambda: BOOST, interrupted)
        self.assertEqual(u.block, registers())

    def test_reject_incomplete_snapshot_and_other_writes(self):
        with self.assertRaises(bc.CheckError):
            bc.validate(BOOST, bytes(255), True)
        with self.assertRaises(ValueError):
            bc.write_control(Serial(), 0x82)
        with self.assertRaises(ValueError):
            bc.read_half(Serial(), 0)
        u = Serial()
        with patch.object(bc, "snapshot", side_effect=[registers(), registers(),
                                                       OSError(), OSError(), OSError(), OSError()]):
            with self.assertRaisesRegex(bc.CheckError, "Could not verify recovery"):
                self.run_action(u)
        self.assertEqual(len(u.writes), 1)


if __name__ == "__main__":
    unittest.main()
