"""Build the XG32UCWMG Boost candidate offline. No device or updater access.

Supply an unmodified USBFlashDriveUpdate/XG32UCWMG.bin from the exact ASUS
release. By default verify in memory only. --output creates a new local file.
The output is an update container, never a full flash backup.
"""
import argparse
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nvtsc_img import NvtscImage


@dataclass(frozen=True)
class Release:
    name: str
    entry: int
    original: str
    candidate: str
    runtime_sha: str

    @property
    def shift(self):
        return self.entry - 0x0FFFB4


MCM103 = Release(
    "MCM103", 0x0FFFB4,
    "c71b96972a361dcc41c898386e7e4d2b45cae7641a2c6b9c473b0da5c35ce55b",
    "6928011f175d6a52ef2bb89405850a0226f67a451ab93da9e3e095f684d370b1",
    "6c3a494f4fe12474e13e1733d9f49d9219cb62ef206a437fd679c35c1db5083e",
)
MCM105 = Release(
    "MCM105", 0x103040,
    "7173f87be6504ded275a1c6bcfe906a78c0da4a211351604f1eca48114a4d13f",
    "305876af1b9815c04b386127b68936969aa54a590ff248612c3e5cd40a3c5057",
    "e2783a643677799889827a0d5441a7dc05e74a780421073cd6f84a655c1276e1",
)
RELEASES = (MCM103, MCM105)
CONTROL = 0xCF01F490
TARGET = (1920, 1080, 3840, 1080)
TAG = 0x20000
TAG_MAGIC = bytes.fromhex("aa557788") + b"CHK"
CHECK = TAG + 23

# Two spans in drv_Scaler_ModeSel. The original clock call keeps its address
# and argument. The geometry diagnostic and duplicate loads provide space.
# As in the original code, assume pointers to complete size descriptors.
# Offsets are relative to the function, and branch displacements are in words.
PREFIX = (
    0x2933C07D,  # sethi %hi(0xcf01f490), %l4
    0x7FFFEBE8,  # call get_clock (original instruction in both releases)
    0x900E20FF,  #  and %i0, 0xff, %o0
    0xA08E20FF,  # andcc %i0, 0xff, %l0
    0xDA16A00C,  # lduh [%i2+12], %o5    source width
    0xC216E004,  # lduh [%i3+4], %g1     destination width
    0xD616A00E,  # lduh [%i2+14], %o3    source height
    0xD416E00C,  # lduh [%i3+12], %o2    destination height
    0xA21B6780,  # xor %o5, 1920, %l1
    0xA4186F00,  # xor %g1, 3840, %l2
    0x02800011,  # be main_channel (+0x70)
    0x80A34001,  #  cmp %o5, %g1
    0x1A800004,  # bcc other_setup (+0x44) if source >= destination
    0xB0100001,  #  mov %g1, %i0          original return for secondary channels
    0x80A2C00A,  # cmp %o3, %o2
    0x0A800195,  # bcs secondary_short (+0x694)
    0x92102090,  #  other_setup: mov 0x90, %o1
    0x90100010,  # mov %l0, %o0
)
# The secondary-channel calls and return between these spans stay in place.
# Branches with ",a" execute their delay slot only if the condition holds.
# Toggle bit 1 only for exactly 0 -> 2 on entry, or 2 -> 0 on exit.
MAIN = (
    0xEE052090,  # ld [%l4+0x90], %l7    block 9 register 24
    0xA61AE438,  # xor %o3, 1080, %l3
    0xAA1AA438,  # xor %o2, 1080, %l5
    0xA2144012,  # or %l1, %l2, %l1
    0xA614C015,  # or %l3, %l5, %l3
    0x80944013,  # orcc %l1, %l3, %g0
    0x32800003,  # bne,a toggle (+0x94)   any dimension differs
    0x80A5E002,  #  cmp %l7, 2            non-target, clear only 2
    0x80A5E000,  # cmp %l7, 0             target, set only 0
    0xAC1DE002,  # toggle: xor %l7, 2, %l6
    0x22800002,  # be,a resume (+0xa0)
    0xEC252090,  #  st %l6, [%l4+0x90]
    0x80A34001,  # resume: cmp %o5, %g1
    0x1A800005,  # bcc primary_long (+0xb8)
    0x9210001A,  #  mov %i2, %o1
)
# The original height comparison, annulled branch and delay slot follow.


def spans(release):
    for offset, words in ((0x04, PREFIX), (0x70, MAIN)):
        yield release.entry + offset, struct.pack(f">{len(words)}I", *words)


def identify(data):
    digest = sha256(data).hexdigest()
    for release in RELEASES:
        if digest == release.original:
            return release
    raise ValueError(f"Unknown or modified ASUS container. SHA-256 {digest}")


def check_image_sum(image):
    """Validate the little-endian CHK in the serialized record chain."""
    if image.read_va(TAG, len(TAG_MAGIC)) != TAG_MAGIC:
        raise ValueError("Missing monitor CHK tag.")
    saved = int.from_bytes(image.read_va(CHECK, 2), "little")
    if saved != sum(memoryview(image.raw)[:image.chain_end]) & 0xFFFF:
        raise ValueError("Embedded image checksum differs from the record chain.")
    return saved


def solve_image_sum(image):
    """CHK covers itself and record 5's checksum. Resolve both together."""
    if image.write_va(CHECK, b"\0\0") != {5}:
        raise ValueError("Unexpected CHK record.")
    chunk = image.chunks[5]
    zero_sum = chunk.computed_csum
    data = image.serialize()
    def byte_total(value):
        return (value >> 8) + (value & 255)
    base = sum(memoryview(data)[:image.chain_end]) - byte_total(zero_sum)
    matches = []
    # Two bytes can add 0 through 510. No padding or unrelated code changes.
    for total in range(511):
        record_sum = (zero_sum + total) & 0xFFFF
        image_sum = (base + total + byte_total(record_sum)) & 0xFFFF
        if byte_total(image_sum) == total:
            matches.append(image_sum)
    if len(matches) != 1:
        raise ValueError("No unique pair of image and record checksums.")
    image.write_va(CHECK, matches[0].to_bytes(2, "little"))


def verify(original, result):
    release = identify(original)
    stock = NvtscImage(original)
    if len(result) != stock.chain_end or stock.trailer.strip(b"\xff"):
        raise ValueError("Unexpected record or padding length.")
    changed = NvtscImage(result)
    if stock.chunk_errors() or changed.chunk_errors() or not changed.chain_is_exact():
        raise ValueError("Checksum or record boundary mismatch.")
    check_image_sum(stock)
    image_sum = check_image_sum(changed)
    # Independently reconstruct the permitted byte changes in container coordinates.
    chunk = stock.chunks[5]
    if chunk.flash_addr != 0x246000:
        raise ValueError("Unexpected Leon2M chunk.")
    permitted = bytearray(original[:stock.chain_end])
    for position, blob in spans(release):
        if position + len(blob) > chunk.size:
            raise ValueError("Patch exceeds the first Leon2M record.")
        at = chunk.payload_off + position
        permitted[at:at+len(blob)] = blob
    struct.pack_into("<H", permitted, chunk.payload_off + CHECK, image_sum)
    checksum = sum(permitted[chunk.payload_off:chunk.payload_off+chunk.size]) & 0xFFFF
    struct.pack_into(">I", permitted, chunk.hdr_off + 8, checksum)
    if permitted != result:
        raise ValueError("Unexpected change outside the two code spans and two checksums.")
    if sha256(result).hexdigest() != release.candidate:
        raise ValueError("Candidate hash differs from the tested build.")
    if sha256(changed.runtime()).hexdigest() != release.runtime_sha:
        raise ValueError("Candidate runtime mismatch.")
    return release


def build(original):
    release = identify(original)
    image = NvtscImage(original)
    if image.chunk_errors() or image.serialize() != original:
        raise ValueError("Stock image failed round-trip validation.")
    check_image_sum(image)
    for position, blob in spans(release):
        if image.write_va(position, blob) != {5}:
            raise ValueError("Unexpected record changed.")
    solve_image_sum(image)
    # The USB host reports the directory size. The stock checksum routine
    # includes every 32-byte block at that size. The CHK of MCM103 excludes
    # the 0x4480 all-FF bytes after its last record. MCM105 has no trailer.
    result = image.serialize()[:image.chain_end]
    verify(original, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    op = parser.add_mutually_exclusive_group()
    op.add_argument("--output", type=Path, help="create a new offline .candidate file")
    op.add_argument("--verify", type=Path, help="compare a candidate with the stock file")
    args = parser.parse_args()
    if args.output and args.output.suffix != ".candidate":
        parser.error("Use .candidate to keep the offline build separate from update media.")
    original = args.original.read_bytes()
    result = args.verify.read_bytes() if args.verify else build(original)
    release = verify(original, result)
    if args.output:
        with args.output.open("xb") as file:
            file.write(result)
        verify(original, args.output.read_bytes())
        print(f"Saved {args.output}")
    image = NvtscImage(result)
    print(f"{release.name}   {len(result)} bytes   {len(image.chunks)} valid records")
    print(f"Changed record bytes: {sum(a != b for a, b in zip(original, result))}"
          f"   Omitted trailing FF bytes: {len(original)-len(result)}")
    print(f"Record 5: {image.chunks[5].csum:04X}   CHK: {check_image_sum(image):04X}"
          f"   File: {image.whole_file_sum16():04X}")
    print(f"Candidate SHA-256: {release.candidate}")
    print("Offline verification only. No device was opened. Boot and recovery are unverified.")


if __name__ == "__main__":
    main()
