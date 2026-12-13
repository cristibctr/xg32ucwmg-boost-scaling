"""OSD layout and release checks that need no firmware files or peripherals."""
from io import BytesIO
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "firmware"))
import build_osd as osd
import boost_firmware as auto
import check_usb_layout as usb


class OsdTests(unittest.TestCase):
    def test_build_identity(self):
        self.assertEqual(osd.SOURCE, auto.MCM103.original)
        # Pin the physical test independently of the packaging version.
        self.assertEqual(osd.EXPECTED, "8f5ad4632b9c23272c619d0e5efc69c4b17ce875d636c33cb96dc7067ee54f94")
        self.assertNotEqual(osd.EXPECTED, auto.MCM103.candidate)
        self.assertNotEqual(osd.EXPECTED, auto.MCM105.candidate)
        with self.assertRaisesRegex(ValueError, "original XG32UCWMG MCM103"):
            osd.make(b"unknown")

    def test_patch_bounds(self):
        patches = sorted(osd.patches())
        self.assertEqual(len(patches), 11)
        end = 0
        for start, data in patches:
            self.assertGreaterEqual(start, end)
            end = start + len(data)
            self.assertLessEqual(end, 0x1FF720)
        code, table = osd.routines()
        self.assertEqual(code.base, 0x4AB98)
        self.assertLessEqual(code.pc, table)
        self.assertEqual(table + len(osd.PAIRS), 0x4AD04)
        self.assertLessEqual(0x34E2C + len(dict(patches)[0x34E2C]), 0x34E84)
        self.assertEqual(dict(patches)[0x5AF90][16:], b"\x0fInteger Scaling")
        self.assertEqual(dict(patches)[0x1ABCA7], b"\0")

    def test_media_identity(self):
        self.assertEqual(usb.identify(osd.EXPECTED), "MCM103 OSD")
        for release in auto.RELEASES:
            self.assertEqual(usb.identify(release.candidate), f"{release.name} Automatic")
            with self.assertRaises(ValueError):
                usb.identify(release.original)
        with self.assertRaises(ValueError):
            usb.identify("0" * 64)

    def test_archive_is_separate_and_reproducible(self):
        sample = b"synthetic OSD test"
        with patch.object(osd, "make", return_value=sample):
            result = osd.package(b"")
            self.assertEqual(result, osd.package(b""))
        self.assertEqual(set(result), {osd.ARCHIVE, "SHA256SUMS.txt"})
        self.assertEqual(result["SHA256SUMS.txt"], osd.checksum(osd.ARCHIVE, result[osd.ARCHIVE]))
        with ZipFile(BytesIO(result[osd.ARCHIVE])) as archive:
            self.assertEqual(archive.namelist(), ["READ-ME-FIRST.txt", osd.NAME, "SHA256SUMS.txt"])
            self.assertEqual(osd.NAME, "XG32UCWMG.bin")
            self.assertIsNone(archive.testzip())
            warning = archive.read("READ-ME-FIRST.txt").decode("ascii")
            self.assertIn("DO NOT FLASH on the XG32UCWG", warning)
            self.assertIn("One monitor tested", warning)
            self.assertIn(osd.EXPECTED, warning)
            self.assertIn(f"/{osd.VERSION}/docs/install.md", warning)
            self.assertNotIn(auto.MCM103.candidate, warning)
            self.assertEqual(archive.read(osd.NAME), sample)
            self.assertEqual(archive.read("SHA256SUMS.txt"), osd.checksum(osd.NAME, sample))


if __name__ == "__main__":
    unittest.main()
