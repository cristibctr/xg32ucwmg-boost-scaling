"""Compare four stock ASUS USB images and replay Set VCP 87h. No device I/O."""
import argparse
from dataclasses import dataclass
import hashlib
from pathlib import Path
import struct
import sys

from replay_banks import BLOCK9, DISPLAY, execute

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS / "uart-bench"))
sys.path.insert(0, str(TOOLS))
from scan_b9writes import arguments, sites
from audit_boost import codes, read, sweep


@dataclass(frozen=True)
class Build:
    name: str
    word_writer: int
    banks: int
    dispatch: int
    vcp_table: int
    settings: int
    embedded_usb: int = 0


# Full stock file hashes. This reader does not extend the patcher's model support.
IMAGES = {
    "c71b96972a361dcc41c898386e7e4d2b45cae7641a2c6b9c473b0da5c35ce55b":
        Build("XG32UCWMG 103", 0xE588C, 0x1EC5D0, 0xB2E84, 0xBA438, 0xA8035CF4, 0x1F5D78),
    "7173f87be6504ded275a1c6bcfe906a78c0da4a211351604f1eca48114a4d13f":
        Build("XG32UCWMG 105", 0xE8918, 0x1F2410, 0xB4FF0, 0xBC590, 0xA8035EA4, 0x1FBBB8),
    "3762e89d5729a28dd723b8668fa5bf1e67712ca580e4490da168ddf6e0dca5be":
        Build("PG32UCDP 106", 0xD9EA0, 0x1C5CB0, 0xA9C18, 0xAF878, 0xA8039AB0),
    "bd7f78d711500060185633ad773553fc8c46383679d2cb0233a4b51baa975a60":
        Build("XG27UCGR 102", 0xD56FC, 0x1BAEB4, 0xA9DD0, 0xB07A8, 0xA802A058, 0x1C29A0),
}


def load(raw):
    digest = hashlib.sha256(raw).hexdigest()
    if digest not in IMAGES:
        raise ValueError(f"Unknown stock container {digest}")
    chunks = {}
    pos = 32
    for _ in range(raw[10]):
        start, size, checksum = struct.unpack_from(">III", raw, pos)
        pos += 32
        payload = raw[pos:pos + size]
        if len(payload) != size or sum(payload) & 0xFFFF != checksum or start in chunks:
            raise ValueError(f"Invalid record at {start:#x}")
        chunks[start] = payload
        pos += size
    base = 0x246000 if 0x246000 in chunks else 0x108000
    return IMAGES[digest], chunks[base] + chunks.get(base + 0x1F0000, b""), chunks


def replay_vcp(program, build):
    """Start at the dispatch table with a decoded request and fresh RAM per value."""
    case = struct.unpack_from(">I", program, build.vcp_table + 4 * 0x87)[0]
    targets = [DISPLAY + 4 * (r + 0x20) for r in struct.unpack_from(">8H", program, build.banks)]
    if BLOCK9 + 0x80 in targets or len(set(targets)) != 8:
        raise ValueError("Unexpected broadcast table")
    gains = bytes.fromhex("DF DC D9 D6 D3 80 C3 C6 C9 CC CF")
    packet = 0xA8031000
    for value in range(101):
        memory = [(packet + 5, bytes([value])), (build.settings + 0x5B, b"\xff"),
                  (targets[0], struct.pack(">I", 0x80)), (BLOCK9 + 0x80, struct.pack(">I", 0x6A))]
        # %o5 is the feature, %l2 the packet, %l4 the settings page.
        # Stop just before the branch back to the common VCP handler.
        stores = execute(program, build.dispatch, (0, 0, 0, 0, 0, 0x87), case + 0x38,
                         memory=memory, local_regs=[(2, packet), (4, build.settings & ~1023)])
        if stores != [(a, gains[value // 10]) for a in targets]:
            raise RuntimeError(f"Unexpected stores at level {value}: {stores!r}")
    print(f"  VCP 87 case {case:#x}, 101 values, 808 stores, all to 20h in banks 0..7")
    print("  Outputs by decade:", gains.hex(" ").upper())


# The short scan stops at branches and calls. These distances (bytes back
# from each remaining site in PC order) locate the manually traced MOV to
# %o1 or to %i1 for CALL/RESTORE. A taken branch can skip nearer literals.
COMMON = [(0x18, 0x6B), (0x24, 0x6D), (0x10, 0x6E), (0x18, 0x64),
          (0x44, 0x5E), (0x3C, 0x5B), (0x8C, 0x91), (0x1C, 0x6B)]
SOURCES = {
    "XG32UCWMG": COMMON + [(0x34, 0x5D), (0x48, 0x5D), (0x14, 0x88)],
    "PG32UCDP": COMMON + [(0x14, 0x88)],
    "XG27UCGR": [(0x20, 0x18), (0x44, 0x1A)] + COMMON[:2] + COMMON[3:6]
                + [(0x10, 0x54), (0x14, 0x6B), (0x20, 0x88), (0x44, 0x88)],
}


def scan(program, build):
    rows = [row for row in sites(program, build.word_writer - 0xE8918) if row[1] != "r8"]
    missing = [pc for pc, _, _, r, _ in rows if r is None]
    sources = SOURCES[build.name.split()[0]]
    if len(missing) != len(sources):
        raise ValueError("Recheck manual register sources")
    extra = {}
    for pc, (back, register) in zip(missing, sources):
        restore = struct.unpack_from(">I", program, pc + 4)[0] == 0x81E80000
        mov = 0xB2102000 if restore else 0x92102000
        if struct.unpack_from(">I", program, pc - back)[0] != mov | register:
            raise ValueError(f"Recheck register source at {pc:#x}")
        extra[pc] = register
    regs = [(h, s, extra.get(pc, r)) for pc, h, s, r, _ in rows]
    print(f"  Direct writer calls {len(rows)}, manual register sources {len(extra)},"
          f" unresolved selectors {sum(s is None for _, s, _ in regs)}")
    print("  Register starts D0..FF, any selector:", codes({r for _, _, r in regs if r >= 0xD0}) or "-")
    for kind in ("w8", "mask", "w16"):
        print(f"  Literal selector 9 {kind}:", codes({r for h, s, r in regs if h == kind and s == 9}) or "-")
    # Follow the selector one frame further for the only dynamic 20h write.
    byte, = [pc for pc, h, _, r, _ in rows if h == "w8" and r == 0x20]
    wrapper = byte - 0x5C
    if program[wrapper:wrapper+12] != bytes.fromhex("9DE3BF98 A00E20FF 92102020"):
        raise ValueError("Unexpected register 20h wrapper")
    callers = [4*i for i, (w,) in enumerate(struct.iter_unpack(">I", program))
               if w >> 30 == 1 and (4*i + 4*w) & 0xFFFFFFFF == wrapper]
    caller, = callers
    mask, = [pc for pc, h, s, r, _ in rows if h == "mask" and s == 8 and r == 0x20]
    if arguments(program, caller)[0] != 8:
        raise ValueError("Recheck sharpness selector")
    print(f"  20h selector 8: mask {mask:#x}, byte {byte:#x} via {caller:#x} -> {wrapper:#x}")
    if build.name.startswith("XG32"):
        _, _, late = sweep(read("b9soft_log.txt"))
        words = {r for h, _, r in regs if h == "w16"}
        print("  Word starts also seen as delayed bytes:", codes(words & late.keys()))
        print("  Other word starts:", codes(words - late.keys()))
        direct = {r for h, s, r in regs if h == "w16" and s == 9}
        print("  Selector 9 delayed word starts:", codes(direct & late.keys()))
    # SETHI encodes the high 22 bits. Include bank 0 as a positive control.
    for address in (0xCF009800, BLOCK9):
        pattern = 0x01000000 | (address >> 10)
        count = sum(w & 0xC1FFFFFF == pattern for w, in struct.iter_unpack(">I", program))
        print(f"  SETHI {address:#x}: {count}")


def switches(data):
    """Find LCALLs to this Keil 8051 byte switch. Return the inline case tables."""
    prologue = bytes.fromhex("D0 83 D0 82 F8 E4 93 70 12 74 01 93 70 0D A3 A3 93")
    if data.count(prologue) != 1:
        raise ValueError("Expected one switch helper")
    call = b"\x12" + struct.pack(">H", data.index(prologue))
    pos = data.find(call)
    while pos >= 0:
        start = i = pos + len(call)
        keys = []
        while True:
            dest = struct.unpack_from(">H", data, i)[0]
            if not dest:
                break
            if dest >= len(data) or data[i + 2] in keys:
                raise ValueError(f"Invalid switch at {start:#x}")
            keys.append(data[i + 2])
            i += 3
        yield start, bytes(keys)
        pos = data.find(call, pos + 1)


def branch_keys(blob, start):
    """Decode consecutive 8051 ADD/DEC and JZ or JNZ + LJMP equality tests."""
    i = start
    key = 0
    keys = []
    while blob[i] in (0x24, 0x14):
        if blob[i] == 0x24:  # ADD A, #imm
            key = (key - blob[i + 1]) & 255
            i += 2
        else:  # DEC A
            key = (key + 1) & 255
            i += 1
        if blob[i:i+3] == b"\x70\x03\x02":
            i += 5
        elif blob[i] == 0x60:
            i += 2
        else:
            raise ValueError(f"Unknown comparison at {i:#x}")
        keys.append(key)
    if blob[i] != 0x02:
        raise ValueError(f"Expected final LJMP at {i:#x}")
    return bytes(keys)


def usb_cases(program, base):
    # Compare windows up to the end of the common trailing 8051 table.
    # These are analysis bounds, not asserted linked program sizes.
    blob = program[base:base + (0x9E10 if base == 0x1C29A0 else 0x93F0)]
    print(f"  USB embedded window {hashlib.sha256(blob).hexdigest()}")
    # MOV DPTR,#057D / MOVX [@DPTR,A] / MOVX A,@DPTR / ADD A,#imm.
    for prefix in (b"\x90\x05\x7D\xF0\xE0", b"\x90\x05\x7D\xE0"):
        if blob.count(prefix + b"\x24") != 1:
            raise ValueError("Unexpected USB opcode tests")
        offset = blob.index(prefix + b"\x24")
        keys = branch_keys(blob, offset + len(prefix))
        print(f"    {offset:04X} comparisons {keys.hex(' ').upper()}")
    tables = [(pos, cases) for pos, cases in switches(blob)
              if blob[pos-7:pos-3] == b"\x90\x05\x7D\xE0"]
    if len(tables) != 1:
        raise ValueError("Expected one switch on 057Dh")
    offset, cases = tables[0]
    print(f"    {offset:04X} switch {cases.hex(' ').upper()}")


def report(path):
    build, program, chunks = load(path.read_bytes())
    print(build.name)
    scan(program, build)
    replay_vcp(program, build)
    if build.embedded_usb:
        usb_cases(program, build.embedded_usb)
    if build.name.startswith("XG32"):
        blob = chunks[0x30000]
        print(f"  USB standalone {hashlib.sha256(blob).hexdigest()}")
        for offset, cases in switches(blob):
            print(f"    {offset:04X} {cases.hex(' ').upper()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path, nargs="+", help="Unmodified stock USB-stick .bin files")
    for image in parser.parse_args().images:
        report(image)
