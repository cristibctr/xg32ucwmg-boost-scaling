"""Replay the scaler's USB file checksum check offline. Needs Unicorn 2.1.4.

This only runs the stock comparison routine in an emulator. It never
accesses the monitor, writes a file or starts a programming sequence.
"""
import argparse
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from boost_firmware import build, verify, MCM103, MCM105, CHECK
from nvtsc_img import NvtscImage


def require(condition, text):
    if not condition:
        raise ValueError(text)


def replay(release, program, file):
    """Supply the exact file length and model one staged 32-byte read at a time."""
    from unicorn import (Uc, UC_ARCH_SPARC, UC_MODE_SPARC32, UC_MODE_BIG_ENDIAN,
                         UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE,
                         sparc_const as reg)
    start, name = {MCM103: (0x149EC4, 0xA80362D8),
                   MCM105: (0x14CFF0, 0xA80364A0)}[release]
    command = 0xCF03C660
    end, stack = 0x300000, 0xA80FF000
    cpu = Uc(UC_ARCH_SPARC, UC_MODE_SPARC32 | UC_MODE_BIG_ENDIAN)
    cpu.mem_map(0, end)
    cpu.mem_write(0, program)
    cpu.mem_map(0xA8000000, 0x100000)
    cpu.mem_map(0xCF03C000, 0x1000)
    cpu.mem_write(name, b"XG32UCWMG.bin\0")
    cpu.reg_write(reg.UC_SPARC_REG_SP, stack)
    cpu.reg_write(reg.UC_SPARC_REG_O7, end - 8)

    # The scaler sees reversed bytes in each word from the transfer buffer.
    # Run both the 32-byte sum loop and the separate CHK lookup in firmware.
    require(len(file) % 32 == 0, "Unaligned file length")
    staged = bytearray(len(file))
    for i in range(4):
        staged[i::4] = file[3-i::4]
    staged = bytes(staged)
    log, events, lookups = [], [], []
    sequential = 0

    def read_block(uc, pc, size, _):
        nonlocal sequential
        dst = uc.reg_read(reg.UC_SPARC_REG_O0)
        block = uc.reg_read(reg.UC_SPARC_REG_O1)
        require(uc.reg_read(reg.UC_SPARC_REG_O2) == 1 and
                uc.reg_read(reg.UC_SPARC_REG_O3) == 0, "Unexpected read parameters")
        offset = 32 * block
        require(offset <= len(staged) - 32, "Read beyond the simulated file")
        if sequential < len(staged):
            require(offset == sequential, "Skipped or repeated data block")
            sequential += 32
        else:
            lookups.append(offset)
        uc.mem_write(dst, staged[offset:offset+32])

    def show(uc, pc, size, _):
        text = bytes(uc.mem_read(uc.reg_read(reg.UC_SPARC_REG_O0), 40)).split(b"\0")[0]
        log.append((text.decode("ascii").strip(), uc.reg_read(reg.UC_SPARC_REG_O1)))

    def signal(uc, kind, address, size, value, _):
        events.append(value)

    def reply(uc, kind, address, size, value, _):
        request = uc.mem_read(command + 3, 1)[0]
        if request == 0:
            return
        require(request in (0x5A, 0x5B), "Unexpected USB request")
        # Host returns the file size and the base of the staged data.
        result = len(file) if request == 0x5A else 0
        for i in range(4):
            uc.mem_write(command + 12 + i*4, struct.pack(">I", result >> (8*i) & 255))
        uc.mem_write(command, b"\0" * 4)

    cpu.hook_add(UC_HOOK_MEM_WRITE, signal, begin=command, end=command + 3)
    cpu.hook_add(UC_HOOK_MEM_READ, reply, begin=command, end=command + 3)
    # Replace only the emulator's transfer, logging, bus setup and wait helpers.
    # Input bytes and both comparison routines stay intact.
    for address, callback in [(0x111D24, read_block), (0xE07B8, show),
                              (0x1124F4, None), (0xDF990, None)]:
        address += release.shift
        cpu.mem_write(address, bytes.fromhex("81c3e00801000000"))  # retl, nop
        if callback:
            cpu.hook_add(UC_HOOK_CODE, callback, begin=address, end=address)
    cpu.emu_start(start, end, timeout=30_000_000)
    require(cpu.reg_read(reg.UC_SPARC_REG_SP) == stack, "Checksum function did not return")
    require(events == [0x5A, 0x5B] and sequential == len(file), "Incomplete checksum run")
    image = NvtscImage(file)
    expected = [c.hdr_off for c in image.chunks[:5]]
    expected.append(image.chunks[5].payload_off + (CHECK & ~31))
    require(lookups == expected, "Unexpected path to CHK")
    require(len(log) == 4 and [m for m, n in log[1:3]] ==
            ["checksum = %x", "checkcountbyIMG = %x"], "Unexpected diagnostics")
    actual, saved = log[1][1], log[2][1]
    require(actual == sum(file) & 65535, "Firmware sum disagrees with host")
    require(saved == int.from_bytes(image.read_va(CHECK, 2), "little"), "Wrong CHK value")
    return actual, saved, cpu.reg_read(reg.UC_SPARC_REG_O0)


def exercise(original, candidate):
    release = verify(original, candidate)
    stock = NvtscImage(original)
    program = stock.runtime()
    cases = [("stock records", original[:stock.chain_end], 2), ("candidate", candidate, 2)]
    if stock.trailer:
        cases += [("stock padded", original, 3),
                  ("candidate padded", candidate + stock.trailer, 3)]
    damaged = bytearray(candidate)
    damaged[stock.chunks[5].payload_off + release.entry + 0x14] ^= 1
    cases.append(("single-bit error", bytes(damaged), 3))
    for label, blob, expected in cases:
        actual, saved, status = replay(release, program, blob)
        print(f"{release.name} {label:18} {len(blob):7} bytes  "
              f"sum {actual:04X}  CHK {saved:04X}  return {status}")
        require(status == expected and (actual == saved) == (expected == 2),
                f"Unexpected checksum result for {label}")
    return len(cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    stock = args.original.read_bytes()
    candidate = args.candidate.read_bytes() if args.candidate else build(stock)
    count = exercise(stock, candidate)
    print(f"PASS. {count} checksum comparisons. Programming and boot were not tested.")


if __name__ == "__main__":
    main()
