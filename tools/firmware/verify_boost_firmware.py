"""Differential mode selection tests. Runs SPARC code in Unicorn, offline only."""
import argparse
from dataclasses import dataclass
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from boost_firmware import CONTROL, TARGET, build, spans, verify
from nvtsc_img import NvtscImage

DISPLAY = 0xCF000000
BLOCK0 = 0xCF009800
END = 0x300000
STACK = 0xA80FF000
SRC = 0xA8090006  # Halfword aligned, like the stock channel descriptor
DST = 0xA8090100
MODES = (
    TARGET, (3840, 2160, 3840, 2160), (1920, 1080, 3840, 2160),
    (3840, 1080, 3840, 1080), (2560, 1440, 3840, 2160),
    (1920, 1080, 1920, 1080), (1440, 1080, 3840, 1080),
    (1440, 1080, 2880, 1080), (1800, 1350, 3840, 1080),
    (1920, 1440, 3840, 1080), (1280, 720, 3840, 1080),
    (1920, 1080, 2880, 1080), (3840, 2160, 1920, 1080),
    (1920, 1080, 3840, 1080), (1920, 1080, 3840, 1080),
    (3840, 2160, 3840, 2160),
)


@dataclass
class Trace:
    accesses: list
    clocks: list
    diagnostics: list
    control: int
    returned: int
    after_stack: int


def require(ok, message):
    if not ok:
        raise ValueError(message)


def execute(program, release, shape, channel, initial):
    from unicorn import (Uc, UC_ARCH_SPARC, UC_MODE_SPARC32, UC_MODE_BIG_ENDIAN,
                         UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ,
                         UC_MEM_WRITE, sparc_const as reg)
    sw, sh, dw, dh = shape
    cpu = Uc(UC_ARCH_SPARC, UC_MODE_SPARC32 | UC_MODE_BIG_ENDIAN)
    cpu.mem_map(0, END)
    cpu.mem_write(0, program)
    cpu.mem_map(0xA8000000, 0x100000)
    cpu.mem_map(DISPLAY, 0x30000)
    outputs = [getattr(reg, f"UC_SPARC_REG_O{i}") for i in range(6)]
    for n, arg in enumerate((channel, 0, SRC, DST)):
        cpu.reg_write(outputs[n], arg)
    cpu.reg_write(reg.UC_SPARC_REG_SP, STACK)
    cpu.reg_write(reg.UC_SPARC_REG_O7, END - 8)

    for addr, fields in ((SRC, {0: 1485, 4: 2200, 6: 1125, 12: sw, 14: sh, 18: sh}),
                         (DST, {0: 4416, 4: dw, 12: dh})):
        for off, value in fields.items():
            cpu.mem_write(addr + off, struct.pack(">H", value))
    for index, value in [(0x18, sh), (0x1A, sw), (0x5B, 1184), (0x5E, 4416),
                         (0x64, dh), (0x68, dw), (0x71, dh), (0x75, dw)]:
        cpu.mem_write(BLOCK0 + 4 * index, struct.pack(">II", value & 255, value >> 8))
    cpu.mem_write(CONTROL, struct.pack(">I", initial))
    logs, clocks, accesses = [], [], []
    get_clock, set_clock, printf = (a + release.shift for a in (0xFAF5C, 0xFA27C, 0xE07B8))

    def observe(uc, kind, address, width, value, _):
        op = "write" if kind == UC_MEM_WRITE else "read"
        if op == "read":
            value = int.from_bytes(uc.mem_read(address, width), "big")
        accesses.append((op, address, width, value))

    def instruction(uc, pc, size, _):
        args = [uc.reg_read(r) for r in outputs]
        if pc == printf:
            logs.append(tuple(args[:6] if args[0] in (0x1ECFF0, 0x1F2E30) else args[:3]))
        elif pc == get_clock:
            clocks.append(("get", args[0]))
            uc.reg_write(reg.UC_SPARC_REG_O0, 12_000_000)
        else:
            clocks.append(("set", *args[:3]))

    for stub in (get_clock, set_clock, printf):
        cpu.mem_write(stub, bytes.fromhex("81c3e00801000000"))  # retl, nop
        cpu.hook_add(UC_HOOK_CODE, instruction, begin=stub, end=stub)
    cpu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, observe, begin=DISPLAY, end=DISPLAY+0x2FFFF)
    # A per-instruction count hook interferes with SPARC delay slots in Unicorn 2.1.4.
    cpu.emu_start(release.entry, END, timeout=1_000_000)
    require(cpu.reg_read(reg.UC_SPARC_REG_PC) in (END, END + 4), "Mode execution did not return")
    return Trace(accesses, clocks, logs, int.from_bytes(cpu.mem_read(CONTROL, 4), "big"),
                 cpu.reg_read(reg.UC_SPARC_REG_O0), cpu.reg_read(reg.UC_SPARC_REG_SP))


def compare(before, after, shape, channel, initial):
    label = f"{shape}, channel {channel}, initial {initial}"
    require(before.control == initial, f"Stock changed the setting for {label}")
    require(before.after_stack == after.after_stack == STACK, f"Stack mismatch for {label}")
    require(before.returned == after.returned, f"Return value changed for {label}")
    require(before.clocks == after.clocks, f"Clock requests changed for {label}")
    if channel:
        require(before == after, f"Secondary channel changed for {label}")
        return
    require(before.diagnostics and before.diagnostics[0][2:] == tuple(shape),
            f"Stock dimensions mismatch for {label}")
    require(before.diagnostics[1:] == after.diagnostics,
            f"Unexpected diagnostic change for {label}")
    expected = initial
    if tuple(shape) == TARGET and initial == 0:
        expected = 2
    elif tuple(shape) != TARGET and initial == 2:
        expected = 0
    added = [("read", CONTROL, 4, initial)]
    if initial != expected:
        added.append(("write", CONTROL, 4, expected))
    require(after.control == expected, f"Wrong final register 24 for {label}")
    require(after.accesses == added + before.accesses, f"Unexpected register accesses for {label}")


def check_entries(stock, release):
    """Reject direct branches/calls from elsewhere into either replacement span."""
    changed = set()
    for pos, code in spans(release):
        changed.update(range(pos, pos + len(code), 4))
    for index, (word,) in enumerate(struct.iter_unpack(">I", stock)):
        pc = index * 4
        if pc in changed:
            continue
        if word >> 30 == 1:
            target = (pc + (word << 2)) & 0xFFFFFFFF
        elif (word & 0xC1C00000) in (0x00800000, 0x01800000, 0x01C00000):
            target = pc + (((word & 0x3FFFFF) ^ 0x200000) - 0x200000) * 4
        else:
            continue
        require(target not in changed, f"External branch {pc:#x} into {target:#x}")


def exercise(original, candidate):
    release = verify(original, candidate)
    stock = NvtscImage(original).runtime()
    modified = NvtscImage(candidate).runtime()
    check_entries(stock, release)
    count = 0
    # Carry the actual resulting interpolation value to the next mode.
    for channel in range(8):
        initial = 2 if channel % 2 else 0
        for shape in MODES:
            before = execute(stock, release, shape, channel, initial)
            after = execute(modified, release, shape, channel, initial)
            compare(before, after, shape, channel, initial)
            count += 1
            initial = after.control
    # Independently change every bit of every 16-bit dimension. A single
    # differing bit must return register 24 to the factory setting.
    for field in range(4):
        for bit in range(16):
            shape = list(TARGET)
            shape[field] ^= 1 << bit
            compare(execute(stock, release, shape, 0, 2), execute(modified, release, shape, 0, 2),
                    shape, 0, 2)
            count += 1
    # Try every byte and each high bit, including unknown words with bit 1 set.
    # Neither a repeated request nor an unexpected value may cause a write.
    values = [*range(256), *(1 << n for n in range(8, 32)), 0x102, 0xFFFFFFFF]
    for shape in (TARGET, MODES[1]):
        for value in values:
            compare(execute(stock, release, shape, 0, value),
                    execute(modified, release, shape, 0, value), shape, 0, value)
            count += 1
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    stock = args.original.read_bytes()
    candidate = args.candidate.read_bytes() if args.candidate else build(stock)
    count = exercise(stock, candidate)
    print(f"PASS. {count} stock/candidate pairs. Only the expected control and logging changed.")
    print("Synthetic descriptors. Clock and log functions are simulated. No hardware access.")


if __name__ == "__main__":
    main()
