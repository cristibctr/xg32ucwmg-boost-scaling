"""Check XG32UCWMG I2C routing in stock files only. No device I/O."""
import argparse
from collections import Counter
import configparser
from pathlib import Path
import struct

from compare_scalers import load
from trace_offsets import flow, resolve

# First transfer wrapper, lane function, auxiliary call in the write path.
LAYOUT = {
    "XG32UCWMG 103": (0x149768, 0xC87F4, 0xDF990),
    "XG32UCWMG 105": (0x14C894, 0xCAC88, 0xE2A1C),
}
SERVICE = 0xA0028000
DATA = 0xA8024000
SEND = 0xA002A9F8
GPIO = 0xA002CCA0


def literal(words, pc, gap=8):
    """Decode a SETHI followed by OR into the same register."""
    high, low = words[pc//4], words[(pc+gap)//4]
    reg = (high >> 25) & 31
    expected = 0x80102000 | (reg << 25) | (reg << 14)
    if high & 0xC1C00000 != 0x01000000 or low & ~0x3FF != expected:
        raise ValueError(f"Unexpected address setup at {pc:#x}")
    return ((high & 0x3FFFFF) << 10) | (low & 0x3FF)


def replay(program, chunks, start, helper):
    """Run a lane-count fragment through the first outgoing byte, before ACK."""
    from unicorn import (Uc, UC_ARCH_SPARC, UC_HOOK_CODE, UC_MODE_BIG_ENDIAN,
                         UC_MODE_SPARC32, sparc_const as reg)

    cpu = Uc(UC_ARCH_SPARC, UC_MODE_SPARC32 | UC_MODE_BIG_ENDIAN)
    cpu.mem_map(0, (len(program) + 4095) & ~4095)
    cpu.mem_write(0, program)
    cpu.mem_map(SERVICE, 0xB000)
    cpu.mem_write(SERVICE, chunks[0x206000])
    cpu.mem_map(0xA8020000, 0x20000)
    cpu.mem_write(DATA, chunks[0x222000])
    cpu.reg_write(reg.UC_SPARC_REG_SP, 0xA803F800)
    cpu.reg_write(reg.UC_SPARC_REG_FP, 0xA803FA00)
    cpu.reg_write(reg.UC_SPARC_REG_O0, 1)  # take the ready path

    # Stub an auxiliary call, GPIO, and delays. Supply high for line sampling.
    stubs = {helper, GPIO, 0xA002CFF4, 0xA002D28C, 0xA002D7AC}
    levels = []
    address = []

    def boundary(uc, pc, size, data):
        if pc == SEND:
            address.append(uc.reg_read(reg.UC_SPARC_REG_O0))
        if pc in stubs:
            uc.emu_stop()

    cpu.hook_add(UC_HOOK_CODE, boundary)
    pc = start
    for _ in range(160):
        cpu.emu_start(pc, 0xA002AAF4, count=500)
        pc = cpu.reg_read(reg.UC_SPARC_REG_PC)
        if pc == 0xA002AAF4:
            return address, levels
        if pc not in stubs:
            raise RuntimeError(f"Unexpected stop at {pc:#x}")
        if pc == GPIO and address:
            levels.append(tuple(cpu.reg_read(r) for r in (
                reg.UC_SPARC_REG_O0, reg.UC_SPARC_REG_O1, reg.UC_SPARC_REG_O2)))
        if pc == 0xA002D28C:
            cpu.reg_write(reg.UC_SPARC_REG_O0, 1)
        pc = cpu.reg_read(reg.UC_SPARC_REG_O7) + 8
    raise RuntimeError("Too many service calls")


def check_byte(address, levels):
    """Check all eight clock pulses. Return the clock and data port/mask pairs."""
    if len(levels) != 24:
        raise ValueError("Incomplete byte")
    clock, data = levels[0][:2], levels[1][:2]
    if clock == data or not 0 <= address <= 255:
        raise ValueError("Invalid pin pair or byte")
    for bit in range(8):
        value = (address >> (7 - bit)) & 1
        if levels[bit*3:bit*3+3] != [(*clock, 0), (*data, value), (*clock, 1)]:
            raise ValueError(f"Unexpected GPIO sequence at bit {bit}")
    return bytes(clock + data)


def updater(folder):
    """Check text settings only. Do not start the updater or load any DLL."""
    hub, pd = (configparser.ConfigParser() for _ in range(2))
    for section, sub in ((hub, "Hub"), (pd, "PD")):
        section.read_string((folder / sub / "config.ini").read_text(encoding="utf-8-sig"))
    hub, pd = hub["Dump Tool Config"], pd["Dump Tool Config"]
    if any((cfg["HidVID"], cfg["HidPID"]) != ("0BDA", "1100") for cfg in (hub, pd)):
        raise ValueError("Unexpected updater HID interface")
    if not (hub["HubFWName"].startswith("RTS5411S_") and pd["PDFWName"].startswith("RTS5450M_")):
        raise ValueError("Unexpected hub or PD firmware name")
    return int(pd["I2CAddress"], 16)


def verify(path, folder=None):
    build, program, chunks = load(path.read_bytes())
    if build.name not in LAYOUT:
        raise ValueError("Expected XG32UCWMG MCM103 or MCM105")
    base, lane, auxiliary = LAYOUT[build.name]
    print(build.name)
    if folder is not None:
        if updater(folder) != 0xAC:
            raise ValueError("Unexpected PD address in updater")
        print("  Updater: RTS5411S and RTS5450M on 0BDA:1100, PD field AC")

    helpers = {base + off: kind for off, kind in (
        (0, "other1"), (0x48, "other2"), (0x88, "write"), (0xD0, "read"), (0x18D4, "ddc"))}
    words, edges, sites = flow(program, helpers)
    if not program.startswith(b"RTS5450_Set_LaneCnt", literal(words, lane+8, 12)):
        raise ValueError("Unexpected lane function")
    counts, menu = Counter(), set()
    transfers = 0
    for pc, kind in sites.items():
        first = resolve(words, edges, pc, 0)
        if kind == "ddc":
            menu.update((port, addr) for port in first for addr in resolve(words, edges, pc, 1))
            continue
        transfers += 1
        slot = resolve(words, edges, pc, 4)
        if None in first or None in slot or len(first) != 1 or len(slot) != 1:
            raise ValueError(f"Unresolved transfer at {pc * 4:#x}")
        if 3 in slot or 0xAC in first:
            if slot != {3} or first != {0xAC}:
                raise ValueError("Slot 3 is not exclusive to AC")
            counts[kind] += 1
    if counts != {"write": 27, "read": 36}:
        raise ValueError(f"Unexpected call counts {counts}")
    print(f"  {transfers} transfer calls, slot 3 / AC: 27 writes, 36 reads")
    if menu != {(port, addr) for port in (5, 6) for addr in (0x6E, 0x7C)}:
        raise ValueError(f"Unexpected input address calls {menu}")
    # Follow the DDC setter to its byte array. The four pin getters precede it.
    pc = base + 0x18D4 + 0x7C
    call = words[pc//4]
    if call >> 30 != 1:
        raise ValueError("Missing address setter")
    setter = (pc + 4*call) & 0xFFFFFFFF
    ddc = literal(words, setter)
    pins = literal(words, setter-0x68)
    if any(literal(words, setter-off) != pins for off in (0x50, 0x34, 0x18)):
        raise ValueError("Inconsistent DDC pin table")
    table = chunks[0x222000][ddc-DATA:ddc-DATA+48]
    if table[:8] != b"\x6e"*7 + b"\0":
        raise ValueError("Unexpected DDC defaults")
    ddc_pins = [program[i:i+4] for i in range(pins, pins+28, 4)]
    if table[8:12] != ddc_pins[2]:
        raise ValueError("Missing shared slot 0 and DDC 2 pin pair")
    print("  DDC pairs:", " ".join(p.hex() for p in ddc_pins))
    # No command payload is needed to check the first byte on each path.
    for offset, expected in ((0x480, 0xAC), (0xC8, 0xAD)):
        addresses, levels = replay(program, chunks, lane+offset, auxiliary)
        pair = check_byte(expected, levels)
        if addresses != [expected] or pair != table[38:42] or pair in ddc_pins:
            raise ValueError("Unexpected transfer or pin mapping")
        print(f"  Lane routine +{offset:03X}: {expected:02X}, pins {pair.hex()}, 8 clock pulses")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="Stock XG32UCWMG USB container")
    parser.add_argument("--updater", type=Path, help="Optional unpacked OneKey directory")
    args = parser.parse_args()
    verify(args.image, args.updater)
