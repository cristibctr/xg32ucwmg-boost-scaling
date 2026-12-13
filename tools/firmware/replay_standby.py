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
from boost_firmware import build, verify
from nvtsc_img import NvtscImage


# Jari Komppa's emu8051. Accept either CRLF or LF on checkout.
EMU = {
    "core.c": "8f11018c38f6bdd5754cb9cb420d9ed3f07c3c4c71e18c68a37965e544c432d6",
    "disasm.c": "0ea5dddc11310d8f1fcff475ff3e3f177ce8b0163b71444c2b937ad55021601e",
    "opcodes.c": "76e33619b88d60042f5275f62af6599a2b5495186d43ad18be477543b2f34263",
    "emu8051.h": "3cf6f070b8cd51791aeb2555dcfdcb75220b3931f1617c7e2a6148c0628a7a63",
}


def run(original, candidate, sources):
    verify(original, candidate)
    image = NvtscImage(candidate)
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
        for i, data in enumerate((boot, usb, standby[:65536], standby[65536:], original, candidate)):
            part = path / f"part{i}.raw"
            part.write_bytes(data)
            files.append(str(part))
        subprocess.run([str(exe), *files], cwd=path, check=True, timeout=120)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("emu8051", type=Path)
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    stock = args.original.read_bytes()
    candidate = args.candidate.read_bytes() if args.candidate else build(stock)
    run(stock, candidate, args.emu8051)


if __name__ == "__main__":
    main()
