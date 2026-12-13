"""Replay MCM103 display setup from the recorded scenarios in an emulator.

The test executes selected stock and modified functions from an ASUS image.
DisplayPort, status, timer and clock inputs are simulated. No live I/O.
"""

import argparse
import csv
from pathlib import Path
import struct
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nvtsc_img import NvtscImage
from boost_firmware import MCM103, CONTROL, TARGET, build, verify
from verify_boost_firmware import require

BASE = 0xCF01F400
CFG = 0xA8035CF4
CH = 0xA8036A20
PORT = 0xA8036D14
RX = 0xA8036C06
FRAME = 0xA803F400


def trace(program, service, row):
    from unicorn import (
        Uc,
        UC_ARCH_SPARC,
        UC_MODE_SPARC32,
        UC_MODE_BIG_ENDIAN,
        UC_HOOK_CODE,
        UC_HOOK_MEM_WRITE,
        sparc_const as reg,
    )

    cpu = Uc(UC_ARCH_SPARC, UC_MODE_SPARC32 | UC_MODE_BIG_ENDIAN)
    for a, n in [
        (0, 0x210000),
        (0xA0028000, 0xB000),
        (0xA8020000, 0x20000),
        (0xCF000000, 0x30000),
        (0xC0190000, 0x1000),
    ]:
        cpu.mem_map(a, n)
    cpu.mem_write(0, program)
    cpu.mem_write(0xA0028000, service)
    # Skip only the console diagnostic. The separate QEMU test runs it.
    cpu.mem_write(0xE07B8, bytes.fromhex("81c3e00801000000"))
    watchdog = threading.Timer(6, cpu.emu_stop)

    def put(address, fmt, *values):
        cpu.mem_write(address, struct.pack(">" + fmt, *values))

    def get(address, fmt="I"):
        return struct.unpack(">" + fmt, cpu.mem_read(address, struct.calcsize(">" + fmt)))

    def bank_word(idx, bank=BASE):
        lo, hi = get(bank + idx * 4, "II")
        return (hi << 8) + lo

    def setreg(name, value):
        cpu.reg_write(getattr(reg, "UC_SPARC_REG_" + name), value)

    def run(start, stop, **regs):
        for name, value in regs.items():
            setreg(name, value)
        cpu.emu_start(start, stop)
        pc = cpu.reg_read(reg.UC_SPARC_REG_PC)
        require(pc in (stop, stop + 4), f"Stopped at {pc:x} instead of {stop:x} from {start:x}")

    def tick(c, pc, size, d):
        address = 0xA8033968
        put(address, "I", max(0, get(address)[0] - 1))

    cpu.hook_add(UC_HOOK_CODE, tick, begin=0xA002D784, end=0xA002D784)
    changes = []

    def observe(c, k, a, n, v, d):
        changes.append((a, n, v))

    cpu.hook_add(UC_HOOK_MEM_WRITE, observe, begin=0xC0000000, end=0xFFFFFFFF)
    watchdog.start()
    try:
        setreg("SP", 0xA803F800)
        init = cpu.context_save()

        def fresh(start, end, **regs):
            cpu.context_restore(init)
            run(start, end, **regs)

        points = {"FP": FRAME, "SP": FRAME - 0x240, "L6": CH}
        width, height = row["width"], row["height"]
        ht, vt, clock = row["htotal"], row["vtotal"], row["clock_hz"]
        put(CONTROL, "I", row["initial24"])
        # Load the panel descriptor, select the aspect and set Frame Rate Boost.
        fresh(0x126854, 0x126894)
        put(CFG + 0x6E, "B", row["aspect"])
        put(CFG + 0x72, "B", row["choice"])
        put(CFG + 0x74, "I", 1 << 30 if row.get("boost", 1) else 0)
        # Feed a progressive class-5 receiver and run the stock timing classification.
        put(CH + 6, "HH", round(clock / ht / 100), round(clock * 10 / ht / vt))
        put(CH + 0x12, "II", 0xA5A5A5A5, 0xA5A5A5A5)
        for address, idx, value in [(0x1EC606, 4, 10), (0x1EC5E6, 17, 0x18)]:
            put(0xCF000000 + 4 * (get(address, "H")[0] + idx), "I", value)
        put(PORT + 10, "B", 0x51)
        put(RX, "9H", 0x5000, 0, 0, ht, vt, width, height, 0, 0)
        fresh(0x144630, 0x144718, L6=PORT, I5=RX, L0=PORT, L1=0)
        require(get(PORT + 9, "B")[0] == 5, "classification")
        fresh(0x13FD48, 0x13FD54, L3=0)
        require(get(CH + 0x12, "4H") == (width, height, width, height), "source")
        # Register and execute the actual aspect callback and capture path.
        fresh(0xD6D30, 0xD6DEC)
        fresh(0xDB640, 0x143548)
        fresh(0xB0BE4, 0xB0BF4)
        require(get(0xA8035528)[0] == 0xD59B0, "aspect callback")
        cpu.mem_write(CH + 0x48, b"\xa5" * 40)
        fresh(0x13F2B4, 0x13F2C8, **points, L7=0xA8035400)
        fresh(0x13EC90, 0x13ED84, O0=0)
        fresh(0x13F674, 0x13F6C0, **points, L1=PORT, I1=0)
        require(
            (bank_word(0x1A, 0xCF009800), bank_word(0x18, 0xCF009800)) == (width, height), "capture"
        )
        # The caller builds both size descriptors. Skip intervening task states.
        fresh(0x1403A8, 0x1006E8, **points, L5=FRAME - 0x180, I5=0xA8036C00)
        dest = (get(CH + 0x4C, "H")[0], get(CH + 0x54, "H")[0])
        if width >= dest[0] or height >= dest[1]:
            require(dest == (bank_word(0x75), bank_word(0x71)), "block 9 geometry")
        # Square pixel-by-pixel selects the 4K panel descriptor even when the
        # Boost flag is set in these synthetic cases.
        paired = row.get("boost", 1) and (row["aspect"], row["choice"]) != (3, 2)
        require(get(0xA80350D0, "HH") == (3840, 1080 if paired else 2160), "panel")
        require(
            dest == (row["destination_width"], row["destination_height"]), f"destination {dest}"
        )
        # Finish the return with both values of the post-mode state guard.
        post = cpu.context_save()
        for flag in (4, 5):
            cpu.context_restore(post)
            put(0xA8036C96, "B", flag)
            put(BASE + 4 * 0x5D, "I", 0xAB)
            run(0x1006E8, 0x1404A8)
            require(get(BASE + 4 * 0x5D)[0] == 11, "post mode")
        # Selected traces also run output lock with a clean FIFO and one retry.
        if row["fifo_check"]:
            total = bank_word(0x5E)
            run(0x1404A8, 0x13FA48)
            put(RX + 14, "H", round(clock / 100000))
            put(CH + 14, "H", ht)
            put(BASE + 4 * 0x82, "II", total & 255, total >> 8)
            run(0x13F88C, 0x13F914)
            ctx = cpu.context_save()
            bank = bytes(cpu.mem_read(BASE, 1024))

            def status(c, pc, n, value):
                put(BASE + 4 * 0x8E, "I", value)

            for error in (0, 3):
                cpu.context_restore(ctx)
                cpu.mem_write(BASE, bank)
                h = cpu.hook_add(UC_HOOK_CODE, status, error, begin=0xFF8C0, end=0xFF8C0)
                retry = cpu.hook_add(UC_HOOK_CODE, status, 0, begin=0xFF9C4, end=0xFF9C4)
                run(0x13F828, 0x13F4DC)
                cpu.hook_del(h)
                cpu.hook_del(retry)
                require(bank_word(0x5E) == total - (8 if error else 0), "lock")
        return changes, get(CONTROL)[0]
    finally:
        watchdog.cancel()


def scenarios():
    path = Path(__file__).resolve().parents[2] / "data/logs/mcm103_modes_20261213.csv"
    with path.open(newline="", encoding="ascii") as f:
        for row in csv.DictReader(f):
            yield {k: int(v) for k, v in row.items()}
    # Additional non-Boost comparisons with synthetic totals. Test entry from
    # copying, the normal factory state and an unrecognized value.
    for sw, sh, ht, vt, clk in (
        (3840, 2160, 4000, 2250, 2160000000),
        (1920, 1080, 2200, 1125, 148500000),
        (2560, 1440, 2720, 1481, 241699200),
        (1280, 720, 1650, 750, 74250000),
    ):
        for aspect, choice in ((0, 0), (3, 0), (3, 2)):
            for value in (0, 2, 6):
                yield dict(
                    boost=0,
                    width=sw,
                    height=sh,
                    htotal=ht,
                    vtotal=vt,
                    clock_hz=clk,
                    aspect=aspect,
                    choice=choice,
                    destination_width=sw if choice == 2 else 3840,
                    destination_height=sh if choice == 2 else 2160,
                    initial24=value,
                    reg24=0 if value == 2 else value,
                    fifo_check=0,
                )


def exercise(stock, candidate):
    require(verify(stock, candidate) == MCM103, "The display task addresses require MCM103")
    original = NvtscImage(stock)
    a, b = original.runtime(), NvtscImage(candidate).runtime()
    service = original.chunks[3].payload
    count = total = updates = 0
    for row in scenarios():
        pre, initial = trace(a, service, row)
        post, value = trace(b, service, row)
        shape = tuple(
            row[k] for k in ("width", "height", "destination_width", "destination_height")
        )
        expected = (2 if shape == TARGET else 0) if initial in (0, 2) else initial
        require(
            initial == row["initial24"] and value == expected == row["reg24"],
            f"Register mismatch {row}",
        )
        require(len(pre) == row.get("unchanged_writes", len(pre)), f"Unexpected write count {row}")
        require([e for e in post if e[0] != CONTROL] == pre, f"Other writes changed {row}")
        writes = [(CONTROL, 4, value)] if initial != value else []
        require([e for e in post if e[0] == CONTROL] == writes, f"Unexpected control writes {row}")
        count += 1
        updates += len(writes)
        total += len(pre)
    require(count == 141 and updates == 47, "Incomplete test set")
    return count, updates, total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    stock = args.original.read_bytes()
    result = args.candidate.read_bytes() if args.candidate else build(stock)
    count, updates, other = exercise(stock, result)
    print(
        f"PASS. {count} MCM103 display comparisons, {updates} control changes, {other} unchanged writes."
    )
    print("Simulated display stages. This does not test boot, programming or the panel.")


if __name__ == "__main__":
    main()
