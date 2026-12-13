"""Offline tests. Never access a display, serial adapter, SPI chip or updater."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "firmware"))
import boost_firmware as bf
import check_u8_backup as u8
import check_usb_layout as usb
import verify_boost_firmware as mode
from nvtsc_img import MAGIC_103, NvtscImage


def fixture():
    """A fake container with real field widths, no executable code."""
    data = bytearray(MAGIC_103 + b"\xff" * 16)
    for i in range(15):
        addr, payload = 0x1000 * i, bytes([i]) * 32
        if i == 5:
            addr, payload = 0x246000, bytearray(0x1FF720)
            payload[bf.TAG:bf.TAG+7] = bf.TAG_MAGIC
        data += struct.pack(">IIII16x", addr, len(payload), sum(payload) & 65535, 0x04000000)
        data += payload
    image = NvtscImage(data + b"\xff" * 64)
    bf.solve_image_sum(image)
    return image.serialize()


class ImageChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = fixture()
        cls.fake = bf.Release(
            "TEST", 0x0FFFB4,
            "ed2533a9bfa7fc9a2f4cf09b5d2b689b0f0615f7fa142618c7b037b98d33c4f3",
            "6ecf524b75bc775dee53a95df752b094b722edd6e264a8021f34f1e515bf9045",
            "a08aa22b7d7139a85fdce047e42666dc2510b4ecca9ee2b06e6451a68107b9bb")
        with patch.object(bf, "RELEASES", (cls.fake,)):
            cls.result = bf.build(cls.original)

    def test_release_guard(self):
        for unknown in (b"", self.original, self.result, b"wrong model"):
            with self.assertRaisesRegex(ValueError, "Unknown or modified"):
                bf.build(unknown)

    def test_checksums_and_record_boundaries(self):
        source, result = NvtscImage(self.original), NvtscImage(self.result)
        self.assertEqual(source.trailer, b"\xff" * 64)
        self.assertEqual(result.trailer, b"")
        self.assertEqual(bf.check_image_sum(source), 0x36AA)
        self.assertEqual(bf.check_image_sum(result), 0x66E2)
        self.assertEqual(sum(self.result) & 65535, 0x66E2)
        self.assertEqual(result.chunks[5].csum, 0x33B8)
        self.assertEqual(result.chunk_errors(), [])
        for i, record in enumerate(result.chunks):
            if i != 5:
                self.assertEqual(record.payload, source.chunks[i].payload)

    def test_reject_stale_checksum_even_when_chunk_sum_is_correct(self):
        image = NvtscImage(self.result)
        image.write_va(bf.CHECK, b"\xaa\x36")
        wrong = image.serialize()
        self.assertFalse(NvtscImage(wrong).chunk_errors())
        with patch.object(bf, "RELEASES", (self.fake,)):
            with self.assertRaisesRegex(ValueError, "Embedded image checksum"):
                bf.verify(self.original, wrong)

    def test_equal_sum_edit_and_length_errors(self):
        changed = bytearray(self.result)
        at = NvtscImage(self.result).chunks[5].payload_off + self.fake.entry + 0x14
        changed[at:at+2] = changed[at:at+2][::-1]
        self.assertEqual(sum(changed), sum(self.result))
        with patch.object(bf, "RELEASES", (self.fake,)):
            with self.assertRaisesRegex(ValueError, "Unexpected change"):
                bf.verify(self.original, changed)
            for blob in (self.result[:-1], self.result + b"\xff" * 64):
                with self.assertRaisesRegex(ValueError, "length"):
                    bf.verify(self.original, blob)

    def test_output_is_exclusive(self):
        with tempfile.TemporaryDirectory() as temp:
            stock, out = Path(temp, "stock.bin"), Path(temp, "offline.candidate")
            stock.write_bytes(self.original)
            args = ["build", str(stock), "--output", str(out)]
            with patch.object(bf, "RELEASES", (self.fake,)), patch.object(sys, "argv", args), \
                    redirect_stdout(StringIO()):
                bf.main()
                self.assertEqual(out.read_bytes(), self.result)
                with self.assertRaises(FileExistsError):
                    bf.main()
                self.assertEqual(stock.read_bytes(), self.original)

    def test_branch_from_outside(self):
        code = bytearray(bf.MCM103.entry + 0x100)
        mode.check_entries(code, bf.MCM103)
        struct.pack_into(">I", code, 0, 0x40000000 | ((bf.MCM103.entry + 0x14) >> 2))
        with self.assertRaisesRegex(ValueError, "External branch"):
            mode.check_entries(code, bf.MCM103)

    def test_display_comparison_checks_every_write(self):
        before = mode.Trace([], [], [(0, 0, *bf.TARGET)], 0, 0, mode.STACK)
        after = mode.Trace([("read", bf.CONTROL, 4, 0), ("write", bf.CONTROL, 4, 2)],
                           [], [], 2, 0, mode.STACK)
        mode.compare(before, after, bf.TARGET, 0, 0)
        after.accesses += [("write", bf.CONTROL, 4, 2)]
        with self.assertRaisesRegex(ValueError, "Unexpected register accesses"):
            mode.compare(before, after, bf.TARGET, 0, 0)
        with self.assertRaisesRegex(ValueError, "Secondary channel changed"):
            mode.compare(before, after, bf.TARGET, 1, 0)


    def test_skip_redundant_and_unrecognized_registers(self):
        for shape, current in [(bf.TARGET, 2), ((3840, 2160, 3840, 2160), 0),
                               (bf.TARGET, 255), (bf.TARGET, 0x10000),
                               ((1920, 1080, 2880, 1080), 0x102)]:
            control = [("read", bf.CONTROL, 4, current)]
            before = mode.Trace([], [], [(0, 0, *shape)], current, 0, mode.STACK)
            after = mode.Trace(control, [], [], current, 0, mode.STACK)
            mode.compare(before, after, shape, 0, current)
            control.append(("write", bf.CONTROL, 4, current))
            with self.assertRaisesRegex(ValueError, "Unexpected register accesses"):
                mode.compare(before, after, shape, 0, current)


class BackupChecks(unittest.TestCase):
    def test_size_alias_and_bad_boot(self):
        for blob, reason in [(b"", "Expected"), (b"\xff" * u8.SIZE, "repeat"),
                             (b"\1" + bytes(u8.SIZE-1), "boot code")]:
            with self.assertRaisesRegex(ValueError, reason):
                u8.inspect(blob)

    def test_marker_and_table_guards(self):
        data = bytearray(u8.SIZE)
        data[0] = 1
        with patch.object(u8, "BOOT", u8.digest(data[:0x6000])):
            for active in (0, 0xAA):
                data[0x6FFF] = data[0x7FFF] = active
                with self.assertRaisesRegex(ValueError, "marker"):
                    u8.inspect(data)
            data[0x7FFF] = 0
            with self.assertRaisesRegex(ValueError, "relocation"):
                u8.inspect(data)
            struct.pack_into(">II", data, 0x6000, 0x10000, 0x20000)
            with self.assertRaisesRegex(ValueError, "range"):
                u8.inspect(data)

    def test_duplicate_path_and_different_files(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(u8, "SIZE", 16):
            p, q, r = (Path(temp, n) for n in ("one", "two", "three"))
            p.write_bytes(b"1" * 16)
            q.write_bytes(p.read_bytes())
            r.write_bytes(b"1" * 15 + b"2")
            with self.assertRaisesRegex(ValueError, "distinct"):
                u8.check_files([p, p])
            with self.assertRaisesRegex(ValueError, "Read 2 differs"):
                u8.check_files([p, r])
            with self.assertRaisesRegex(ValueError, "Read 3 differs"):
                u8.check_files([p, q, r])
            with patch.object(u8, "inspect", return_value=("TEST", 0, 0)):
                self.assertEqual(u8.check_files([p, q]), (u8.digest(p.read_bytes()), ("TEST", 0, 0)))


class USBLayoutChecks(unittest.TestCase):
    def test_readback_uses_seek_on_fat32(self):
        # Python 3.12 returned WinError 87 from os.fstat on the FAT32 stick.
        # This stream supports the same seek and read operations without a descriptor.
        from io import BytesIO
        from hashlib import sha256
        from unittest.mock import Mock

        content = bytes(3324800)
        file = Mock(drive="F:", anchor="F:/")
        file.parent = Path("F:/")
        file.resolve.return_value = file
        release = Mock(candidate=sha256(content).hexdigest())
        release.name = "MCM103"
        for label, digest in [("Automatic", usb.OSD_SHA256), ("OSD", release.candidate)]:
            file.open.reset_mock()
            file.open.return_value = BytesIO(content)
            with self.subTest(label=label), \
                    patch.object(usb.sys, "platform", "win32"), \
                    patch.object(usb, "RELEASES", [] if label == "OSD" else [release]), \
                    patch.object(usb, "OSD_SHA256", digest), \
                    patch.object(usb, "volume", return_value=("FAT32", 512, 64)), \
                    patch.object(usb, "allocation", return_value=[102]) as query:
                self.assertEqual(usb.inspect(file), (f"MCM103 {label}", "FAT32", 512, 64, [102], True))
                file.open.assert_called_once_with("rb")
                query.assert_called_once_with(file.open.return_value, len(content), 32768)

    @staticmethod
    def allocation(*extents):
        return struct.pack("<I4xq", len(extents), 0) + b"".join(
            struct.pack("<qq", *pair) for pair in extents)

    def test_contiguous_extents_with_partial_final_cluster(self):
        single = self.allocation((812, 1200))
        split = self.allocation((10, 1200), (812, 1210))
        for data in (single, split):
            self.assertEqual(usb.runs(data, 0x32BB80, 4096), [812])
        for spc in (1, 2, 4, 8, 16, 32, 64):
            self.assertFalse(usb.problems("FAT32", 512, spc, [812], True))

    def test_last_cluster_is_separate(self):
        fragmented = self.allocation((811, 100), (812, 5555))
        lengths = usb.runs(fragmented, 0x32BB80, 4096)
        self.assertEqual(lengths, [811, 1])
        self.assertEqual(usb.problems("FAT32", 512, 8, lengths, True),
                         ["The file is fragmented"])
        self.assertEqual(len(usb.problems("NTFS", 4096, 8, [812], False)), 3)
        self.assertTrue(usb.problems("FAT32", 512, 128, [812], True))

    def test_incomplete_or_invalid_mapping(self):
        for data in (b"", self.allocation(), self.allocation((812, 2))[:-1],
                     self.allocation((812, -1)), self.allocation((811, 17)),
                     self.allocation((30, 200), (30, 250)),
                     struct.pack("<I4xqqq", 1, 1, 812, 200)):
            with self.assertRaises(ValueError):
                usb.runs(data, 0x32BB80, 4096)


if __name__ == "__main__":
    unittest.main()
