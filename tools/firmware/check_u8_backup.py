"""Compare two independent U8 memory-array reads offline. No hardware access.

A PASS checks the files only. It cannot prove the reads were independent,
the programmer can restore a board, or the monitor will boot. Keep the
backups private. Never pass an ASUS update container as a raw chip image.
"""
import argparse
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import struct
import sys

SIZE = 16 * 1024 * 1024
BOOT = "7d3e00e4bfffd31e0c3f4db489379b16522b26ef8b89f2ce124bbf250568d681"
STANDBY = "6d70206b0cfdd6b85ee64b6ee24408e0eebc1e9c9d7040562ff404c6ebd46441"
USB = "6d12ba1b34b62d0426546e0b71ee02ca96b8b8a2eeee919a84450db83a153370"
SECONDARY = "dbe76fd18e601f7040d2c1bcb990fb3058527a95d2c2d0a80e477c65026895f1"


@dataclass(frozen=True)
class Profile:
    name: str
    service: str
    main: str


# Key = SHA-256 of the first 13 address/length pairs after subtracting
# relocation from each address. These hashes cover the two official releases.
TABLES = {
    "d5a37203fdf1e17c446e626f0099502fdd44b400cf7e214c1a1a4766664723bf": Profile(
        "MCM103",
        "df61463f09fd8f051bdfe6b43077cf7d1b2ce3660fd09b80bea8b7fbdf0fd1a5",
        "d52fd2540a41b309b28d3d845168cf32cade128f5aaa14fc0784cd7b7e933c5a"),
    "2de713236be47090d40cddb6ece46c988f1b0c8a980cf5af572abb7f0d333d76": Profile(
        "MCM105",
        "0805050b9def63242303e822ead91da498a36cd49cdca2fc7654b4996048b13a",
        "002394e60f89d5f4e7ac9753d257bc83dc8ce3880e19372d15e5b7c466edc770"),
}


def digest(raw):
    return sha256(raw).hexdigest()


def inspect(raw):
    """Match the stock boot code, selected table and five code regions."""
    if len(raw) != SIZE:
        raise ValueError(f"Expected {SIZE} bytes per U8 read.")
    raw = memoryview(raw)
    if raw[:SIZE//2] == raw[SIZE//2:]:
        raise ValueError("The two halves repeat. Check for a blank or aliased read.")
    if digest(raw[:0x6000]) != BOOT:
        raise ValueError("Unrecognized first-stage boot code.")
    markers = (raw[0x6FFF], raw[0x7FFF])
    if markers.count(0xAA) != 1:
        raise ValueError("No unique active marker. The loader and updater may disagree.")
    region = markers.index(0xAA)
    table = 0x6000 + region * 0x1000
    pairs = list(struct.iter_unpack(">II", raw[table:table+13*8]))
    delta = pairs[0][0] - 0x10000
    if delta not in ((0x780000, 0x800000) if region else (0,)):
        raise ValueError("Unrecognized table relocation.")
    normal = bytearray()
    for start, size in pairs:
        if start < delta or not size or start + size > SIZE:
            raise ValueError("Invalid selected table range.")
        normal += struct.pack(">II", start - delta, size)
    profile = TABLES.get(digest(normal))
    if profile is None:
        raise ValueError("Unknown table for the selected program.")
    if raw[pairs[3][0]:pairs[3][0]+10] != b"XG32UCWMG\0":
        raise ValueError("Selected data record does not identify this model.")
    # The first part of the main image includes a settings area and CHK.
    # Compare those bytes between the captures, not against an update file.
    for index, name, skip, expected in (
        (0, "standby", 0, STANDBY), (1, "USB", 0, USB),
        (2, "service", 0, profile.service), (4, "main", 0x20400, profile.main),
        (5, "secondary", 0, SECONDARY)
    ):
        start, size = pairs[index]
        if digest(raw[start+skip:start+size]) != expected:
            raise ValueError(f"Selected {name} code differs from {profile.name}.")
    return profile.name, region, pairs[4][0]


def check_files(paths):
    if len(paths) not in (2, 3):
        raise ValueError("Supply two reads and optionally a verification read.")
    for i, path in enumerate(paths):
        if not path.is_file() or path.stat().st_size != SIZE:
            raise ValueError(f"Read {i+1} must be a regular file of {SIZE} bytes.")
        if any(path.samefile(other) for other in paths[:i]):
            raise ValueError("Use distinct files from separate reads.")
    first = paths[0].read_bytes()
    for i, path in enumerate(paths[1:], 2):
        data = path.read_bytes()
        if first != data:
            raise ValueError(f"Read {i} differs. Keep all copies and investigate.")
    return digest(first), inspect(first)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("--readback", type=Path, help="independent read of a restored spare")
    args = parser.parse_args()
    paths = [args.first, args.second] + ([args.readback] if args.readback else [])
    try:
        fingerprint, (release, region, main_address) = check_files(paths)
    except (OSError, ValueError) as error:
        print(f"STOP. {error}", file=sys.stderr)
        return 1
    print(f"PASS. {len(paths)} identical 16 MiB files. SHA-256 {fingerprint}")
    print(f"Selected {release} region {region}, main at {main_address:#08x}.")
    print("File comparison only. Independent recovery and boot require separate checks.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
