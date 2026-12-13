"""Reproduce the XG32UCWMG MCM103 Gaming switch offline. No device access.
Supply the original ASUS USB container. Without flags, verify in memory.
"""
import argparse
from hashlib import sha256
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import boost_firmware as bf
from nvtsc_img import NvtscImage
from package_candidates import archive_bytes, checksum

VERSION = "v0.2.0-alpha.2"
NAME = "XG32UCWMG.bin"
ARCHIVE = f"XG32UCWMG-MCM103-integer-osd-{VERSION}-EXPERIMENTAL.zip"
LABEL = b"\x0fInteger Scaling"
EXPECTED = "8f5ad4632b9c23272c619d0e5efc69c4b17ce875d636c33cb96dc7067ee54f94"
RUNTIME = "5c3074db2ffd9b22383b726914a1011e3b44431fa9ab6d539ca0ad57792fa6b8"
SOURCE = "c71b96972a361dcc41c898386e7e4d2b45cae7641a2c6b9c473b0da5c35ce55b"


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(data):
    return sha256(data).hexdigest()


def words(*values):
    return struct.pack(f">{len(values)}I", *values)


# SPARC V8 format 3, PC-relative Bicc/CALL and sethi. All VAs are runtime VAs.
G, O0, O1, O2, O3, O4, O5 = 0, 8, 9, 10, 11, 12, 13
L0, L1, I0, I2, I3 = 16, 17, 24, 26, 27
NOP, RETL, RET, RESTORE = 0x01000000, 0x81C3E008, 0x81C7E008, 0x81E80000
BE, BNE, BA, BEA, BNEA, BAA, CALL = (
    0x02800000, 0x12800000, 0x10800000, 0x22800000, 0x32800000,
    0x30800000, 0x40000000,
)


def op(code, dest, first, operand, reg=False, memory=False):
    check(0 <= operand < 32 if reg else -4096 <= operand < 4096, "bad operand")
    right = operand if reg else 0x2000 | (operand & 0x1FFF)
    return ((3 if memory else 2) << 30 | dest << 25 | code << 19 | first << 14 | right)


def hi(dest, address):
    return (dest << 25) | (4 << 22) | (address >> 10)


def ld(dest, base, offset, kind=0, reg=False):
    return op(kind, dest, base, offset, reg, True)


def st(value, base, offset):
    return op(4, value, base, offset, memory=True)


def cmp(r, v, reg=False):
    return op(0x14, G, r, v, reg)


def mov(rd, constant):
    return op(2, rd, G, constant)


def branch(kind, here, dest):
    width = 30 if kind == CALL else 22
    n, rem = divmod(dest - here, 4)
    check(not rem and -(1 << (width - 1)) <= n < 1 << (width - 1), "bad target")
    return kind | (n & ((1 << width) - 1))


class Code:
    def __init__(self, base):
        self.base, self.items, self.labels = base, [], {}

    @property
    def pc(self):
        return self.base + 4 * len(self.items)

    def label(self, name):
        check(name not in self.labels, "duplicate label")
        self.labels[name] = self.pc

    def add(self, *items):
        self.items.extend(items)

    def jump(self, kind, target, slot=None):
        self.add((kind, target))
        if slot is not None:
            self.add(slot)

    def data(self):
        result = []
        for pc, item in enumerate(self.items):
            if isinstance(item, tuple):
                cond, dest = item
                item = branch(cond, self.base + 4 * pc, self.labels.get(dest, dest))
            result.append(item)
        return words(*result)


# Bytes in block 9 occupy separate 32-bit bus words. Check both bytes of
# every dimension and the four control bytes seen in the live Boost dump.
PAIRS = bytes.fromhex(
    "18 38 19 04 1a 80 1b 07 64 38 65 04 68 00 69 0f "
    "71 38 72 04 75 00 76 0f 20 80 25 3a 26 00 27 33"
)


def routines():
    # The old Overclocking preview had only one caller (0x4f5c8).
    # Detach that caller and reuse the routine without extending the image.
    base, end = 0x4AB98, 0x4AD04
    table = end - len(PAIRS)
    b = Code(base)
    add, j = b.add, b.jump
    # Leaf. Return availability in o0, displayed state in o3, raw control
    # in o4 and register base in o5. The failure path always shows Off.
    b.label("ready")
    add(hi(O1, 0xA8035D68), ld(O2, O1, 0x168), hi(O0, 1 << 30))
    add(op(0x11, G, O0, O2, True))                    # andcc Boost flag
    j(BE, "fail", hi(O1, 0xA8036A20))
    for offset, value in ((0x232, 1920), (0x234, 1080), (0x26C, 3840), (0x274, 1080)):
        add(ld(O2, O1, offset, 2), cmp(O2, value))    # primary channel halfwords
        j(BNE, "fail")                               # next load is the delay slot
    add(hi(O5, 0xCF01F400))
    add(hi(O1, table), op(2, O1, O1, table & 1023), mov(O2, len(PAIRS) // 2))
    b.label("loop")
    add(ld(O3, O1, 0, 1), ld(O4, O1, 1, 1))           # register index and value
    add(op(0x25, O3, O3, 2), ld(O3, O5, O3, reg=True))
    add(cmp(O3, O4, True))
    j(BNE, "fail", op(0, O1, O1, 2))
    add(op(0x14, O2, O2, 1))                         # subcc count,1
    j(BNE, "loop", NOP)
    add(ld(O4, O5, 0x90), op(0x15, G, O4, 2))        # andncc: accept only 0 or 2
    j(BNE, "fail", op(0x26, O3, O4, 1))
    add(RETL, mov(O0, 1))
    b.label("fail")
    add(mov(O3, 0), RETL, mov(O0, 0))

    # Tail call from the saved-window Gaming availability routine.
    b.label("available")
    j(CALL, "ready", RESTORE)

    # Draw a normal or grey switch with the standard ASUS painter.
    b.label("paint")
    j(CALL, "ready", NOP)
    add(op(0, O0, O0, 1))
    j(BA, 0x5B090, op(2, O2, G, L0, True))

    # Match the three Frame Rate Boost highlight paths. The current row
    # and focus style are in i1 and i0. Other menus keep their old arrow.
    b.label("highlight")
    add(op(1, O0, I2, 255), cmp(O0, 2))
    j(BNE, 0x79F14, NOP)
    j(CALL, "ready", NOP)
    add(op(2, I2, G, O3, True))                       # use the same validated state
    add(cmp(I0, 0))
    j(BE, 0x79F98, cmp(I0, 1))
    j(BE, 0x79F44, cmp(I0, 2))
    j(BE, 0x79F0C, NOP)
    j(BAA, 0x79FC8)

    # At 0x100044 the primary path has issued the original log call.
    # Preserve both original width loads and every original comparison.
    # Keep Off or On for identical geometry. Clear only exactly 2 on exit.
    b.label("mode")
    add(ld(1, I3, 4, 2), hi(O0, 0xCF01F400), ld(O4, O0, 0x90))
    add(cmp(O4, 2))
    j(BNE, 0x10004C, op(3, O1, O5, 1920))
    add(op(3, O2, 1, 3840), op(2, O1, O1, O2, True))
    add(ld(O3, I2, 14, 2), ld(O4, I3, 12, 2))
    add(op(3, O3, O3, 1080), op(3, O4, O4, 1080))
    add(op(2, O3, O3, O4, True), op(0x12, G, O1, O3, True))
    j(BNEA, 0x10004C, st(G, O0, 0x90))
    j(BAA, 0x10004C)
    check(b.pc <= table, f"preview space exceeded by {b.pc-table} bytes")
    return b, table


def patches():
    b, table = routines()
    # Both normal navigation and inverse lookup use this same bounded map.
    # The out-of-range value 0x0c is a separate immediate in the lookup code.
    yield 0x6EEB4, words(0x6EE78)                      # Gaming count 7 -> 8
    yield 0x1ABCA7, b"\x00"                           # last slot, dormant ID 0
    yield 0x4F5C8, words(RET, RESTORE)                 # no sub-panel, like Boost
    yield b.base, b.data()
    yield table, PAIRS
    yield 0x842C0, words(branch(BE, 0x842C0, b.labels["available"]))
    yield 0x5B258, words(b.labels["paint"])
    yield 0x79FD0, words(b.labels["highlight"])
    # The native text routine reads a byte count and then 15 characters.
    # This arm gets row index l1 in [0,7]. Common code adds 7 to 2*row.
    text = 0x5AFA0
    yield 0x5AF90, words(
        hi(O4, text), op(2, O4, O4, text & 1023),
        branch(BA, 0x5AF98, 0x5ADC0), op(0, O2, L1, L1, True),
    ) + LABEL

    # Only the dormant ID 0 arm of the Gaming press/right handler changes.
    # Do not call any stock setting writer, mode switch or submenu handler.
    a = Code(0x34E2C)
    a.jump(CALL, b.labels["ready"], NOP)
    a.add(cmp(O0, 1))
    a.jump(BNE, 0x34EA0, op(3, O1, O4, 2))
    a.add(st(O1, O5, 0x90))                           # the sole toggle write
    a.jump(CALL, b.labels["ready"], NOP)              # read back and recheck
    a.add(cmp(O0, 1))
    a.jump(BE, "redraw", hi(O5, 0xCF01F400))
    # If geometry changed, undo only an exact 2. Leave any unknown value.
    a.add(ld(O4, O5, 0x90), cmp(O4, 2))
    a.jump(BEA, "redraw", st(G, O5, 0x90))
    a.label("redraw")
    a.add(ld(O2, I3, 0x91, 1), mov(O0, 0))
    a.jump(CALL, 0x762B4, mov(O1, 1))
    a.add(RET, RESTORE)
    check(a.pc <= 0x34E84, "press code exceeds the old arm")
    yield a.base, a.data()
    yield 0x100044, words(
        branch(BA, 0x100044, b.labels["mode"]), ld(O5, I2, 12, 2)
    )


def validate_source(source):
    check(sha(source) == SOURCE, "Supply the original XG32UCWMG MCM103 USB container")
    image = NvtscImage(source)
    check(not image.chunk_errors() and image.serialize() == source, "Invalid source")
    check(image.chunks[5].flash_addr == 0x246000 and len(image.chunks) == 15, "Layout")
    check(image.trailer == b"\xff" * 17536, "Unexpected file padding")
    bf.check_image_sum(image)
    return image


def verify(source, result):
    original = validate_source(source)
    check(len(result) == original.chain_end == 3324800, "Output length")
    modified = NvtscImage(result)
    check(modified.chain_is_exact() and not modified.chunk_errors(), "Bad record checksums")
    check(modified.serialize() == result, "Invalid record chain")
    checksum = bf.check_image_sum(modified)
    check(checksum == modified.whole_file_sum16(), "Whole file checksum")
    # Independent byte reconstruction in file coordinates, including both checksums.
    block = original.chunks[5]
    permitted = bytearray(source[:original.chain_end])
    end = 0
    for at, code in sorted([*patches(), (bf.CHECK, struct.pack("<H", checksum))]):
        check(end <= at and at + len(code) <= block.size, "Bad patch bounds")
        end = at + len(code)
        start = block.payload_off + at
        permitted[start:start + len(code)] = code
    record = permitted[block.payload_off:block.payload_off + block.size]
    struct.pack_into(">I", permitted, block.hdr_off + 8, sum(record) & 65535)
    check(permitted == result, "Unexpected bytes outside specified changes")
    check(sha(result) == EXPECTED and sha(modified.runtime()) == RUNTIME, "Unknown build")
    return modified


def make(source):
    image = validate_source(source)
    for at, blob in patches():
        check(image.write_va(at, blob) == {5}, "Unexpected record")
    bf.solve_image_sum(image)
    result = image.serialize()[:image.chain_end]
    verify(source, result)
    return result


def package(source):
    """Rebuild the OSD prerelease. Do not mix it with the automatic builds."""
    data = make(source)
    docs = f"https://github.com/cristibctr/xg32ucwmg-boost-scaling/blob/{VERSION}/docs"
    warning = f"""EXPERIMENTAL - ASUS XG32UCWMG ONLY - MCM103

Unofficial Integer Scaling switch {VERSION}. One monitor tested.
An update can leave the monitor unusable. There is no verified emergency
restore or rollback. This file is a scaler update, not a backup.
DO NOT FLASH on the XG32UCWG, MCM105 or any other model or version.
ASUS and Novatek have not endorsed this project.

The firmware bytes match the OSD v0.2.0-alpha.1 image used in the test.
If the switch already works, no update is needed.

Read the complete guide before you connect a USB drive to the monitor.
{docs}/install.md

Check System Setup > Information. Check the SHA-256 below. Only
{NAME} goes in the root of a FAT32 drive. Keep all other files,
including this ZIP, off the drive. Never interrupt an update or remove
power or the drive while an update is in progress.

With Frame Rate Boost on, use 1920 x 1080 at 480 Hz over DisplayPort.
Open Gaming > Integer Scaling. On copies each source column twice.
Off restores the factory scaling method. The patch saves no preference.

Original USB image SHA-256
{SOURCE}
{NAME} SHA-256 ({len(data)} bytes)
{EXPECTED}

Hardware report and build instructions
{docs}/22-osd-hardware.md
{docs}/20-osd-toggle.md
"""
    archive = archive_bytes({
        "READ-ME-FIRST.txt": warning.encode("ascii"),
        NAME: data,
        "SHA256SUMS.txt": checksum(NAME, data),
    })
    return {ARCHIVE: archive, "SHA256SUMS.txt": checksum(ARCHIVE, archive)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--output", type=Path, help="create a new local .candidate file")
    group.add_argument("--verify", type=Path, help="verify an extracted OSD candidate")
    group.add_argument("--package", type=Path, help="create a new directory with release assets")
    args = parser.parse_args()
    if args.output and args.output.suffix != ".candidate":
        parser.error("Use a .candidate file for offline analysis.")
    stock = args.stock.read_bytes()
    artifact = args.verify.read_bytes() if args.verify else make(stock)
    if args.output:
        with args.output.open("xb") as file:
            file.write(artifact)
        artifact = args.output.read_bytes()
    checked = verify(stock, artifact)
    if args.package:
        assets = package(stock)
        args.package.mkdir()
        for name, blob in assets.items():
            path = args.package / name
            with path.open("xb") as file:
                file.write(blob)
            check(path.read_bytes() == blob, "Archive readback mismatch")
        print(assets["SHA256SUMS.txt"].decode("ascii").strip())
    file = args.verify or args.output
    print(f"{file.name if file else NAME}  {len(artifact)} bytes  SHA256 {sha(artifact)}")
    print(f"Record 5 {checked.chunks[5].csum:04X}  CHK {bf.check_image_sum(checked):04X}")
    print("Experimental OSD image. One monitor tested. Recovery remains unverified.")


if __name__ == "__main__":
    main()
