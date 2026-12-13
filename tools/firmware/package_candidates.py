"""Reproduce the two offline XG32UCWMG prerelease archives from ASUS files.

Only local files are read or created. No updater, monitor, removable media
preparation or network operation is involved. Requires Python 3.12.
"""

import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
from zipfile import ZIP_STORED, ZipFile, ZipInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from boost_firmware import MCM103, MCM105, build, verify


VERSION = "v0.1.0-alpha.1"
SOURCE = "https://github.com/cristibctr/xg32ucwmg-boost-scaling"
INPUTS = {
    MCM103: "fa88fd685579af8df3a3d27ff137cdd21b03fcb97f3399f62756a61f9c74d60e",
    MCM105: "5e413af3c4b1238f7317db6924b830a923e2ad3264c3cc9f645db24f61af31b0",
}


def stock_file(archive, release):
    """Use only the original scaler image from the matching ASUS ZIP."""
    if sha256(archive).hexdigest() != INPUTS[release]:
        raise ValueError(f"Expected the exact ASUS {release.name} ZIP")
    with ZipFile(BytesIO(archive)) as source:
        target = "USBFlashDriveUpdate/XG32UCWMG.bin"
        entries = [
            name
            for name in source.namelist()
            if name == target or name.endswith("/" + target)
        ]
        if len(entries) != 1:
            raise ValueError("Expected one XG32UCWMG USB image")
        return source.read(entries[0])


def checksum(name, data):
    return f"{sha256(data).hexdigest()}  {name}\n".encode("ascii")


def archive_bytes(files):
    """Use stable ordering, metadata and uncompressed bytes on every OS."""
    output = BytesIO()
    with ZipFile(output, "w", compression=ZIP_STORED) as target:
        for name, data in files.items():
            entry = ZipInfo(name, (2026, 12, 13, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            target.writestr(entry, data)
    return output.getvalue()


def package(release, stock):
    candidate = build(stock)
    if verify(stock, candidate) != release:
        raise ValueError("Unexpected release")
    filename = f"XG32UCWMG-{release.name}-copy.candidate"
    warning = f"""EXPERIMENTAL - OFFLINE RESEARCH ONLY - DO NOT FLASH

ASUS ROG Strix OLED XG32UCWMG only. Base version {release.name}.
Unofficial integer scaling candidate {VERSION}. No ASUS endorsement.
This build has not been tested on hardware. A failed installation could
leave the monitor unusable. Recovery without opening it is unverified.
The XG32UCWG is a different model. Keep the file off update media.
Do not rename it for an updater.

{filename} is a complete modified scaler update container.
It contains no unit-specific backup or Windows installer. It cannot
replace a full SPI backup. The .candidate extension is intentional.

In emulation, the main channel selects horizontal pixel copying for
1920 x 1080 to 3840 x 1080 and clears it at other sizes. The live test
used a temporary UART setting on one unit running stock MCM103.
An empty-port test reached the update screen without a video signal.
This does not establish recovery if the main program fails to start.

Original ASUS ZIP SHA-256
{INPUTS[release]}
Original USB image SHA-256
{release.original}
Modified container SHA-256 ({len(candidate)} bytes)
{release.candidate}

Verify against the original USBFlashDriveUpdate/XG32UCWMG.bin with
tools/firmware/boost_firmware.py --verify as described in the report.
{SOURCE}/blob/{VERSION}/docs/18-boost-firmware.md
{SOURCE}/blob/{VERSION}/docs/19-usb-recovery.md
"""
    data = archive_bytes(
        {
            "READ-ME-FIRST.txt": warning.encode("ascii"),
            filename: candidate,
            "SHA256SUMS.txt": checksum(filename, candidate),
        }
    )
    with ZipFile(BytesIO(data)) as saved:
        if saved.testzip() is not None or saved.read(filename) != candidate:
            raise ValueError("Archive verification failed")
    return f"XG32UCWMG-{release.name}-EXPERIMENTAL-{VERSION}.zip", data


def write_release(archive103, archive105, destination):
    # Validate both inputs and outputs before creating any files.
    artifacts = {}
    for release, path in ((MCM103, archive103), (MCM105, archive105)):
        stock = stock_file(path.read_bytes(), release)
        name, data = package(release, stock)
        artifacts[name] = data
    artifacts["SHA256SUMS.txt"] = b"".join(checksum(k, v) for k, v in artifacts.items())
    destination.mkdir()
    for name, payload in artifacts.items():
        path = destination / name
        with path.open("xb") as out:
            out.write(payload)
        if path.read_bytes() != payload:
            raise ValueError(f"Readback failed for {name}")
    return artifacts["SHA256SUMS.txt"].decode("ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mcm103", type=Path, help="original ASUS MCM103 ZIP")
    parser.add_argument("mcm105", type=Path, help="original ASUS MCM105 ZIP")
    parser.add_argument("directory", type=Path, help="new local output directory")
    args = parser.parse_args()
    try:
        hashes = write_release(args.mcm103, args.mcm105, args.directory)
    except (OSError, ValueError) as err:
        parser.error(str(err))
    print(hashes, end="")
    print("Offline verification only. Do not flash these builds.")


if __name__ == "__main__":
    main()
