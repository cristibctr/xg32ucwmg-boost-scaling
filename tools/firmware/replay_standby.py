"""Replay stock 8051 boot, standby, FAT reads and USB staging in emu8051.

Inputs are a known ASUS XG32UCWMG USB stick image and a local emu8051
source directory. GCC must be on PATH. The emulator only opens local files.
"""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boost_firmware as bf
import build_osd as osd
from nvtsc_img import NvtscImage


# Jari Komppa's emu8051. Accept either CRLF or LF on checkout.
EMU = {
    "core.c": "8f11018c38f6bdd5754cb9cb420d9ed3f07c3c4c71e18c68a37965e544c432d6",
    "disasm.c": "0ea5dddc11310d8f1fcff475ff3e3f177ce8b0163b71444c2b937ad55021601e",
    "opcodes.c": "76e33619b88d60042f5275f62af6599a2b5495186d43ad18be477543b2f34263",
    "emu8051.h": "3cf6f070b8cd51791aeb2555dcfdcb75220b3931f1617c7e2a6148c0628a7a63",
}


def run(original, candidate, sources, *, menu=False):
    if menu:
        osd.verify(original, candidate)
        release = bf.MCM103
    else:
        release = bf.verify(original, candidate)
    image = NvtscImage(candidate)
    # The sender copies 36 bytes, then two 12-byte runtime buffers.
    # Use zero for the latter. replay_recovery.py checks the SPARC sender.
    start = 0x1F2C60 if release.name == "MCM103" else 0x1F8AA0
    wake = b"".join(image.read_va(p, 36) + bytes(24) for p in (start, start - 40))
    # The disk program is inside the main image. It has a different role
    # from the standalone USB host in the third record.
    disk = image.read_va(0x1F5D78 if release.name == "MCM103" else 0x1FBBB8, 0x93F0)
    boot, standby, usb = (c.payload for c in image.chunks[:3])
    table = image.chunks[-1]
    if (table.flash_addr, table.size, len(boot), len(standby), len(usb)) != (
            0x6000, 192, 32768, 131072, 61888):
        raise ValueError("Unexpected boot or USB layout")
    # Overlay the separate primary table onto the first-stage record.
    boot = boot[:0x6000] + table.payload + boot[0x60C0:]
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        for name, expected in EMU.items():
            data = (sources / name).read_bytes().replace(b"\r\n", b"\n")
            if sha256(data).hexdigest() != expected:
                raise ValueError(f"Different emu8051 source for {name}")
            (path / name).write_bytes(data)
        exe = path / "replay.exe"
        harness = Path(__file__).resolve().with_suffix(".c")
        subprocess.run(["gcc", "-O1", "-I", str(path), str(harness),
                        "core.c", "opcodes.c", "disasm.c", "-o", str(exe)],
                       cwd=path, check=True, timeout=60)
        files = []
        parts = (boot, usb, standby[:65536], standby[65536:], original, candidate, wake, disk)
        for i, data in enumerate(parts):
            part = path / f"part{i}.raw"
            part.write_bytes(data)
            files.append(str(part))
        subprocess.run([str(exe), *files], cwd=path, check=True, timeout=120)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("emu8051", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--osd", action="store_true", help="use the MCM103 switch instead of automatic scaling")
    args = parser.parse_args()
    stock = args.original.read_bytes()
    build = osd.make if args.osd else bf.build
    candidate = args.candidate.read_bytes() if args.candidate else build(stock)
    run(stock, candidate, args.emu8051, menu=args.osd)


if __name__ == "__main__":
    main()
