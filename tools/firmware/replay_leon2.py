"""Run the original and modified mode routines on QEMU's LEON2 CPU.

The test machine has synthetic RAM-backed registers. It uses no physical
ports, disks or networking. This is a CPU comparison, not a monitor boot.
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boost_firmware as bf
import verify_boost_firmware as vm
from nvtsc_img import NvtscImage


NOP, RETL, SPIN = 0x01000000, 0x81C3E008, 0x10800000
RESULTS, DRIVER, SNAPSHOT = 0x40200000, 0x220000, 0x2F0000
BANKS = (0x9000, 0x9800, 0x9C00, 0xA000, 0xA400, 0xA800,
         0x12800, 0x14400, 0x17400, 0x1F400, 0x1FC00)
ROW = 16 + len(BANKS) * 1024
DONE = 0x55AA1234


def ins(op, op3, dest, source, operand, immediate=1):
    """SPARC format 3 for the test driver. All arguments are constants or test data."""
    return ((op << 30) | (dest << 25) | (op3 << 19) | (source << 14) |
            (immediate << 13) | operand)


def load(reg, value):
    if 0 <= value <= 4095:
        return [ins(2, 2, reg, 0, value)]
    return [(reg << 25) | 0x01000000 | (value >> 10), ins(2, 2, reg, reg, value & 1023)]


def put(rom, address, words):
    struct.pack_into(f">{len(words)}I", rom, address, *words)


def make_rom(program, release, cases):
    """Only the unused reset area and space after the program contain test code."""
    rom = bytearray(0x301000)
    vm.require(len(program) < DRIVER and program[:128] == b"\xff" * 128, "Unexpected reset area")
    rom[:len(program)] = program
    # SRMMU tables. Point the virtual display, data, service and serial pages
    # to four slices of guest RAM. The monitor I/O addresses stay unchanged.
    put(rom, 0x300000, [(0x300400 >> 4) | 1])
    for va, pa in ((0, 0), (0x40000000, 0x40000000), (0xCF000000, 0x40000000),
                   (0xA8000000, 0x41000000), (0xA0000000, 0x42000000),
                   (0xC0000000, 0x43000000)):
        put(rom, 0x300400 + 4 * (va >> 24), [(pa >> 4) | 0x6E])
    # Clear the reset window mask. Set context table and enable mapping at VA 0.
    startup = [ins(2, 0x32, 0, 0, 0), *load(1, 0x30000), *load(2, 0x100),
               ins(3, 0x14, 1, 2, 4 << 5, 0), *load(1, 1),
               ins(3, 0x14, 1, 0, 4 << 5, 0), NOP, NOP, NOP]
    put(rom, 0, startup + [SPIN | ((DRIVER >> 2) - len(startup)), NOP])

    # Mark the simulated transmitter ready. Run both clock helpers and the
    # original logger. No instruction in a tested routine is replaced.
    code = [*load(1, 0xC00B0014), *load(2, 0x60), ins(3, 4, 2, 1, 0),
            *load(14, vm.STACK), *load(17, RESULTS), *load(18, bf.CONTROL),
            *load(19, vm.SRC), *load(20, vm.DST), *load(21, vm.BLOCK0)]
    # Save return, stack, final diagnostic byte and eleven 1 KiB register banks.
    # Clear the simulated transmit latch between cases.
    save = [ins(3, 4, 8, 17, 0), ins(3, 4, 14, 17, 4), *load(1, 0xC00B0000),
            ins(3, 0, 3, 1, 0), ins(3, 4, 3, 17, 8), ins(3, 4, 0, 1, 0), ins(2, 0, 17, 17, 16)]
    for bank in BANKS:
        save += load(1, vm.DISPLAY + bank) + load(2, 1024)
        # subcc, ldd, bne with std in the delay slot, then advance the result pointer.
        save += [ins(2, 0x14, 2, 2, 8), ins(3, 3, 4, 1, 2, 0), 0x12BFFFFE,
                 ins(3, 7, 4, 17, 2, 0), ins(2, 0, 17, 17, 1024)]
    put(rom, SNAPSHOT, save + [RETL, NOP])

    def call(target):
        return 0x40000000 | (((target - DRIVER) // 4 - len(code)) & 0x3FFFFFFF)

    for (sw, sh, dw, dh), channel, initial in cases:
        for reg, fields in ((19, [(0, 1485), (4, 2200), (6, 1125), (12, sw), (14, sh), (18, sh)]),
                            (20, [(0, 4416), (4, dw), (12, dh)])):
            for offset, value in fields:
                code += [*load(22, value), ins(3, 6, 22, reg, offset)]
        for index, value in [(0x18, sh), (0x1A, sw), (0x5B, 1184), (0x5E, 4416),
                             (0x64, dh), (0x68, dw), (0x71, dh), (0x75, dw)]:
            for part, byte in [(0, value & 255), (4, value >> 8)]:
                code += [*load(22, byte), ins(3, 4, 22, 21, index * 4 + part)]
        code += [*load(22, initial), ins(3, 4, 22, 18, 0), *load(8, channel),
                 *load(9, 0), ins(2, 2, 10, 19, 0)]
        code += [call(release.entry), ins(2, 2, 11, 20, 0)]
        code += [call(SNAPSHOT), NOP]
    code += [*load(22, DONE), ins(3, 4, 22, 17, 0)]
    end = DRIVER + len(code) * 4
    vm.require(end + 8 <= SNAPSHOT and len(cases) * ROW < 0xD00000, "Too many test cases")
    put(rom, DRIVER, code + [SPIN, NOP])
    return rom, end


def qmp(proc, operation, **args):
    """Use only the private stdio pipes to the test process."""
    request = {"execute": operation}
    if args:
        request["arguments"] = args
    proc.stdin.write(json.dumps(request) + "\n")
    proc.stdin.flush()
    while line := proc.stdout.readline():
        reply = json.loads(line)
        if "return" in reply:
            return reply["return"]
        if "error" in reply:
            raise RuntimeError(reply["error"])
    raise RuntimeError("QEMU stopped without a reply. " + proc.stderr.read()[:500])


def run_qemu(exe, image, release, cases, windows):
    rom, end = make_rom(image.runtime(), release, cases)
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        (path / "cpu-test.rom").write_bytes(rom)
        (path / "service.raw").write_bytes(image.chunks[3].payload)
        args = [exe, "-M", "leon3_generic", "-cpu", f"LEON2,nwindows={windows}", "-m", "64M",
                "-nodefaults", "-display", "none", "-nic", "none", "-serial", "none",
                "-qmp", "stdio", "-bios", "cpu-test.rom", "-S", "-device",
                "loader,file=service.raw,addr=0x42028000,force-raw=on"]
        with subprocess.Popen(args, cwd=path, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) as proc:
            limit = threading.Timer(45, proc.kill)
            limit.start()
            try:
                vm.require("QMP" in proc.stdout.readline(), "Missing QEMU greeting")
                qmp(proc, "qmp_capabilities")
                qmp(proc, "cont")
                stop = time.monotonic() + 30
                while time.monotonic() < stop:
                    state = qmp(proc, "human-monitor-command", **{"command-line": "info registers"})
                    pc = int(re.search(r"pc:\s+([0-9a-fA-F]+)", state)[1], 16)
                    if pc in (end, end + 4):
                        break
                    time.sleep(0.01)
                else:
                    raise RuntimeError("Test driver did not reach its stop instruction")
                qmp(proc, "stop")
                qmp(proc, "pmemsave", val=RESULTS, size=len(cases)*ROW + 4, filename="results.raw")
                qmp(proc, "pmemsave", val=0x40000000, size=0x30000, filename="display.raw")
                qmp(proc, "pmemsave", val=0x430B0000, size=24, filename="serial.raw")
                qmp(proc, "quit")
                vm.require(proc.wait(timeout=5) == 0, "QEMU failed")
            finally:
                limit.cancel()
                if proc.poll() is None:
                    proc.kill()
        data = (path / "results.raw").read_bytes()
        display = (path / "display.raw").read_bytes()
        serial = (path / "serial.raw").read_bytes()
        vm.require(len(data) == len(cases)*ROW + 4 and data[-4:] == struct.pack(">I", DONE),
                   "Missing or incomplete snapshots")
        vm.require(len(display) == 0x30000 and serial[20:] == struct.pack(">I", 0x60),
                   "Display capture or simulated diagnostic output failed")
        return data[:-4], bytearray(display)


def test_cases():
    cases = [(shape, ch, v) for shape in vm.MODES for ch in range(8) for v in (0, 2)]
    values = [*range(256), *(1 << i for i in range(8, 32)), 0x102, 0xFFFFFFFF]
    cases += [(s, 0, n) for s in (bf.TARGET, vm.MODES[1]) for n in values]
    for dimension in range(4):
        for bit in range(16):
            shape = list(bf.TARGET)
            shape[dimension] ^= 1 << bit
            cases.append((tuple(shape), 0, 2))
    return cases


def compare(original, patched, cases):
    a, base = original
    data, display = patched
    b = bytearray(data)
    delta = 16 + BANKS.index(0x1F400)*1024 + 0x90
    total = 0

    def read(raw, offset):
        return struct.unpack_from(">I", raw, offset)[0]

    for i, (shape, channel, initial) in enumerate(cases):
        pos = i * ROW
        expected = initial
        if channel == 0 and initial in (0, 2):
            expected = 2 if shape == bf.TARGET else 0
        vm.require(read(a, pos+delta) == initial, f"Original control mismatch in case {i}")
        vm.require(read(b, pos+delta) == expected, f"Patched control mismatch in case {i}")
        vm.require(read(a, pos+4) == vm.STACK, f"Stack mismatch in case {i}")
        # On the short path the geometry message ends with the ANSI reset 'm'.
        # The long path ends with the clock message on both builds.
        short = shape[0] < shape[2] and shape[1] < shape[3]
        logs = (0, 0) if channel else ((ord("m"), 0) if short else (13, 13))
        vm.require((read(a, pos+8), read(b, pos+8)) == logs, f"Diagnostic mismatch in case {i}")
        struct.pack_into(">I", b, pos+8, logs[0])
        total += expected != initial
        struct.pack_into(">I", b, pos+delta, initial)
        vm.require(a[pos:pos+ROW] == b[pos:pos+ROW], f"Unexpected state change in case {i}")
    struct.pack_into(">I", display, bf.CONTROL - vm.DISPLAY, cases[-1][2])
    vm.require(base == display, "Final display register space differs")
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    exe = shutil.which("qemu-system-sparc")
    if not exe:
        parser.error("qemu-system-sparc is required")
    stock = args.original.read_bytes()
    candidate = args.candidate.read_bytes() if args.candidate else bf.build(stock)
    release = bf.verify(stock, candidate)
    cases = test_cases()
    # The ASUS startup code requests window 15. Also test the QEMU default of eight.
    for windows in (16, 8):
        before = run_qemu(exe, NvtscImage(stock), release, cases, windows)
        after = run_qemu(exe, NvtscImage(candidate), release, cases, windows)
        count = compare(before, after, cases)
        print(f"PASS. {release.name} LEON2 with {windows} windows. "
              f"{len(cases)} comparisons, {count} control changes.")
    print("All other sampled display words matched. Synthetic hardware. No flash or boot test.")


if __name__ == "__main__":
    main()
