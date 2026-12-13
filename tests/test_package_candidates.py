"""Exercise the prerelease packaging with synthetic bytes and no devices."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "firmware"))
import package_candidates as pkg


USB = "USBFlashDriveUpdate/XG32UCWMG.bin"


class PackageTests(unittest.TestCase):
    def test_select_only_the_expected_kit(self):
        for prefix in ("", "ASUS_XG32UCWMG_MCM103/"):
            blob = pkg.archive_bytes(
                {prefix + USB: b"scaler", "OneKeyUpdate/app.exe": b"ignore"}
            )
            with patch.dict(pkg.INPUTS, {pkg.MCM103: sha256(blob).hexdigest()}):
                self.assertEqual(pkg.stock_file(blob, pkg.MCM103), b"scaler")
                for bad, version in [(blob, pkg.MCM105), (blob + b"x", pkg.MCM103)]:
                    with self.assertRaisesRegex(ValueError, "exact ASUS"):
                        pkg.stock_file(bad, version)

    def test_reject_ambiguous_or_missing_image(self):
        for names in (["other.bin"], [USB, "another/" + USB]):
            blob = pkg.archive_bytes({name: b"dummy" for name in names})
            with patch.dict(pkg.INPUTS, {pkg.MCM103: sha256(blob).hexdigest()}):
                with self.assertRaisesRegex(ValueError, "one XG32UCWMG"):
                    pkg.stock_file(blob, pkg.MCM103)

    def test_only_three_members_in_each_archive(self):
        with (
            patch.object(pkg, "build", return_value=b"test"),
            patch.object(pkg, "verify") as verify,
        ):
            for release in pkg.INPUTS:
                verify.return_value = release
                name, data = pkg.package(release, b"source")
                self.assertEqual((name, data), pkg.package(release, b"source"))
                self.assertIn("EXPERIMENTAL", name)
                filename = f"XG32UCWMG-{release.name}-copy.candidate"
                with ZipFile(BytesIO(data)) as z:
                    self.assertEqual(
                        z.namelist(), ["READ-ME-FIRST.txt", filename, "SHA256SUMS.txt"]
                    )
                    self.assertIn(b"DO NOT FLASH", z.read("READ-ME-FIRST.txt"))
                    self.assertEqual(z.read(filename), b"test")
                    self.assertEqual(
                        z.read("SHA256SUMS.txt"),
                        f"{sha256(b'test').hexdigest()}  {filename}\n".encode(),
                    )

    def test_reject_without_creating_output(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "wrong.zip"
            path.write_bytes(b"wrong")
            out = Path(temp) / "new"
            with self.assertRaisesRegex(ValueError, "exact ASUS"):
                pkg.write_release(path, path, out)
            self.assertFalse(out.exists())

    def test_existing_directory_unchanged(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(pkg, "stock_file"),
            patch.object(
                pkg, "package", side_effect=[("a.zip", b"a"), ("b.zip", b"b")] * 2
            ),
        ):
            out = Path(temp) / "new"
            src = Path(temp) / "test.zip"
            src.write_bytes(b"test")
            sums = pkg.write_release(src, src, out)
            self.assertEqual((out / "SHA256SUMS.txt").read_bytes(), sums.encode())
            self.assertEqual(
                sums,
                f"{sha256(b'a').hexdigest()}  a.zip\n{sha256(b'b').hexdigest()}  b.zip\n",
            )
            (out / "a.zip").write_bytes(b"old")
            with self.assertRaises(FileExistsError):
                pkg.write_release(src, src, out)
            self.assertEqual((out / "a.zip").read_bytes(), b"old")
