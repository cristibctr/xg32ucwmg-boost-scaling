"""Replay the stock XG32UCWMG scaler accessors in memory. No device I/O."""
import argparse
import hashlib
from pathlib import Path
import struct

from nvtsc_img import NvtscImage

# Only these verified Leon2M runtimes have the offsets below.
BUILDS = {
    "caaac338b0413db9b4eb2448f2a855d2983e242c1ecb16da881d6cb38471cfe6":
        ("MCM103", -0x308C, 0x1EC5D0),
    "89517add804f5497d16d416393d2221fb50eedd84e52893ceb9a1d939ff20327":
        ("MCM105", 0, 0x1F2410),
}
DISPLAY = 0xCF000000
BLOCK9 = 0xCF01F400
RETURN = 0x100


def execute(program, start, args=(), stop=RETURN, *, memory=(), local_regs=()):
    from unicorn import (Uc, UC_ARCH_SPARC, UC_HOOK_CODE, UC_HOOK_MEM_WRITE,
                         UC_MODE_BIG_ENDIAN, UC_MODE_SPARC32, sparc_const as reg)

    cpu = Uc(UC_ARCH_SPARC, UC_MODE_SPARC32 | UC_MODE_BIG_ENDIAN)
    cpu.mem_map(0, (len(program) + 4095) & ~4095)
    cpu.mem_write(0, program)
    cpu.mem_map(DISPLAY, 0x20000)
    cpu.mem_map(0xA8020000, 0x20000)
    cpu.reg_write(reg.UC_SPARC_REG_SP, 0xA803F800)
    cpu.reg_write(reg.UC_SPARC_REG_O7, RETURN - 8)
    for n, value in enumerate(args):
        cpu.reg_write(getattr(reg, f"UC_SPARC_REG_O{n}"), value)
    for addr, payload in memory:
        cpu.mem_write(addr, payload)
    for n, value in local_regs:
        cpu.reg_write(getattr(reg, f"UC_SPARC_REG_L{n}"), value)

    writes = []
    def record(uc, kind, addr, size, value, data):
        if size != 4:
            raise RuntimeError(f"Unexpected store width at {addr:#x}")
        writes.append((addr, value))

    # Unicorn SPARC can lose the delay slot of a JMPL. Capture the target
    # before the slot changes the register window, then execute the slot.
    jumps = []
    def check_jump(uc, pc, size, data):
        word = struct.unpack_from(">I", program, pc)[0]
        if word in (0x81C7E008, 0x81C3E008):  # ret, retl
            link = reg.UC_SPARC_REG_I7 if word == 0x81C7E008 else reg.UC_SPARC_REG_O7
            target = uc.reg_read(link) + 8
        elif word & 0xFFF83FFF == 0x81C00000:  # jmp %reg (switch table)
            src = (word >> 14) & 31
            name = f"UC_SPARC_REG_{'GOLI'[src // 8]}{src % 8}"
            target = uc.reg_read(getattr(reg, name))
        else:
            return
        jumps.append((pc + 4, target))
        uc.emu_stop()

    cpu.hook_add(UC_HOOK_MEM_WRITE, record, begin=DISPLAY, end=DISPLAY + 0x1FFFF)
    cpu.hook_add(UC_HOOK_CODE, check_jump)
    pc = start
    for _ in range(64):
        if pc == stop:
            return writes
        cpu.emu_start(pc, stop, count=1000)
        if not jumps:
            if cpu.reg_read(reg.UC_SPARC_REG_PC) == stop:
                return writes
            break
        slot, pc = jumps.pop()
        cpu.emu_start(slot, slot + 4, count=1)
    raise RuntimeError(f"Unexpected stop in routine at {start:#x}")


def load_build(path):
    data = path.read_bytes()
    if data.startswith(b"\x7fNVTSC_IMG"):
        data = NvtscImage(data).runtime()
    digest = hashlib.sha256(data).hexdigest()
    if digest not in BUILDS:
        raise ValueError(f"Unknown Leon2M runtime {digest}")
    return data, BUILDS[digest]


def verify(path):
    data, (name, delta, table) = load_build(path)
    banks = [DISPLAY + 4 * x for x in struct.unpack_from(">11H", data, table)]
    if banks[8:10] != [BLOCK9, BLOCK9]:
        raise RuntimeError("Unexpected bank table")
    print(f"{name}  {hashlib.sha256(data).hexdigest()}")

    def check(label, actual, expected):
        if actual != expected:
            raise RuntimeError(f"{label} mismatch: {actual!r} vs {expected!r}")
        print(f"  {label}  " + " ".join(f"{a:08X}={v:02X}" for a, v in actual))

    # Actual stock call sequence for w8(8, 24h, 0), mask(8, 20h, 80h, 1).
    init = execute(data, 0x100590 + delta, stop=0x1005B4 + delta)
    check(f"init {0x100590 + delta:#x}", init,
          [(a + 4 * r, v) for r, v in [(0x24, 0), (0x20, 0x80)] for a in banks[:8]])

    # Positive controls. These arguments are synthetic, not a trace of a mode.
    for selector, targets in [(8, banks[:8]), (9, [BLOCK9])]:
        for label, func, args, pairs in [
            ("byte", 0xE8728, (0x24, 0x5A), [(0x24, 0x5A)]),
            ("mask", 0xE87BC, (0x20, 0x80, 1), [(0x20, 0x80)]),
            ("word", 0xE8918, (0x68, 0x0F80), [(0x68, 0x80), (0x69, 0x0F)]),
        ]:
            actual = execute(data, func + delta, (selector, *args))
            check(f"{label}({selector})", actual,
                  [(a + 4 * r, v) for a in targets for r, v in pairs])
    check("D0/D1 helper(9)", execute(data, 0x102338 + delta, (9, 0x30, 0xC0)),
          [(BLOCK9 + 4 * 0xD0, 0x30), (BLOCK9 + 4 * 0xD1, 0xC0)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path, nargs="+", help="Stock container or Leon2M runtime")
    for image in parser.parse_args().images:
        verify(image)
