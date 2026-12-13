"""Trace the XG32UCWMG USB shortcut in software. Never opens a device.

Pass an original MCM103 or MCM105 USB-stick file. The candidate is built
in memory only. Button inputs, time, hardware and output are modeled.
The tests stop before the programming routine, even in the emulator.
"""

import argparse
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nvtsc_img import NvtscImage
from boost_firmware import CONTROL, build, identify
from verify_boost_firmware import require


def button(
    program,
    version,
    levels=(0x20, 0xC0),
    status=(0, 0),
    hold=5001,
    release=False,
    result=None,
    loop=None,
):
    from unicorn import (
        Uc,
        UC_ARCH_SPARC,
        UC_MODE_SPARC32,
        UC_MODE_BIG_ENDIAN,
        UC_HOOK_CODE,
        UC_HOOK_MEM_WRITE,
    )
    from unicorn import sparc_const as reg

    old = version == "MCM103"

    def pick(a, b):
        return a if old else b

    delta = pick(0, 0x308C)
    config, poll = pick(0x2749C, 0x27884), pick(0xBAC24, 0xBCD7C)
    decoder = 0x12910C + delta
    task, dispatch = pick(0xBAB54, 0xBCCAC), pick(0x23E14, 0x23F48)
    log = 0xE07B8 + delta
    draw = pick(0x50FB0, 0x52688)
    entry, failed = pick(0x29BB4, 0x2A310), pick(0x8A9F4, 0x8C1B4)
    check, program_start = pick(0x14A128, 0x14D254), pick(0x14A514, 0x14D640)
    exit_screen = pick(0x24128, 0x24268)
    timer, elapsed = 0xA002DBC0, 0xA002DBCC
    cpu = Uc(UC_ARCH_SPARC, UC_MODE_SPARC32 | UC_MODE_BIG_ENDIAN)
    for address, length in [
        (0, 0x300000),
        (0xA8000000, 0x100000),
        (0xA0028000, 0x10000),
        (0xCF03C000, 0x1000),
    ]:
        cpu.mem_map(address, length)
    cpu.mem_write(0, program)
    if loop is not None:
        # Enter the service loop with one channel near mode selection.
        # Use the 480 Hz totals, channel frequencies and size descriptors
        # from the first Boost case in replay_display.py.
        service, phase, classification, writes = loop
        cpu.mem_write(0xA0028000, service)
        cpu.mem_map(0xCF000000, 0x3C000)
        cpu.mem_map(0xCF03D000, 0x13000)
        cpu.mem_map(0xC0190000, 0x1000)
        ch = pick(0xA8036A20, 0xA8036BE8)
        port = pick(0xA8036D14, 0xA8036ED4)
        rx = pick(0xA8036C06, 0xA8036DCE)
        cpu.mem_write(ch, struct.pack(">I", 0x80500000))
        cpu.mem_write(ch + 6, struct.pack(">2H", 6365, 4800))
        cpu.mem_write(ch + 0x12, struct.pack(">4H", 1920, 1080, 1920, 1080))
        cpu.mem_write(
            ch + 0x4A, struct.pack(">8H", 3840, 3840, 96, 96, 1080, 1080, 10, 10)
        )
        cpu.mem_write(ch + 0x70, struct.pack(">I", 1 << 24))
        cpu.mem_write(port + 2, bytes([4]))
        cpu.mem_write(port + 9, bytes([5, 0x51]))
        cpu.mem_write(port + 0x16, struct.pack(">4H", 1920, 1080, 2080, 1326))
        cpu.mem_write(
            rx, struct.pack(">9H", phase << 12, 0, 0, 2080, 1326, 1920, 1080, 0, 0)
        )
        # Supply inputs to the original timing classifier at 120E88.
        if classification == 5:
            cpu.mem_write(0xCF000000 + 4 * (0x1A00 + 4), struct.pack(">I", 10))
            cpu.mem_write(0xCF000000 + 4 * (0x1AB0 + 17), struct.pack(">I", 0x18))

        classes = []

        def mode(uc, pc, n, d):
            if pc == 0x144718 + delta:
                if uc.reg_read(reg.UC_SPARC_REG_L0) == port:
                    classes.append(uc.reg_read(reg.UC_SPARC_REG_O0) & 255)
            else:
                gates.append(pc)

        def watch(uc, kind, address, width, value, data):
            writes.append((address, width, value))

        for address in (
            0x1445F8 + delta,
            0x144718 + delta,
            0x13F12C + delta,
            0xFFFB4 + delta,
            task,
        ):
            cpu.hook_add(UC_HOOK_CODE, mode, begin=address, end=address)
        cpu.hook_add(UC_HOOK_MEM_WRITE, watch, begin=0xC0000000, end=0xFFFFFFFF)

    cpu.reg_write(reg.UC_SPARC_REG_SP, 0xA803F800)
    cpu.reg_write(reg.UC_SPARC_REG_O7, 0xF8)
    base = cpu.context_save()
    o0 = reg.UC_SPARC_REG_O0
    now = 100
    events, screens, messages, gates, waits = [], [], [], [], []

    def hook(uc, pc, n, data):
        nonlocal now
        arg = uc.reg_read(o0)
        if pc == 0x125A54 + delta:
            waits.append(0)
            return
        if pc == dispatch:
            events.append(arg)
            if arg != 0x4F:
                uc.emu_stop()  # unrelated action
            return
        if pc == exit_screen:
            uc.emu_stop()
            return
        if pc == program_start or (pc == check and result is None):
            gates.append(pc)
            uc.emu_stop()
            return
        if pc in (entry, failed):
            gates.append(pc)
            return
        value = 0
        if pc == 0xA002D28C:
            value = 1
        elif pc == timer:
            value = now & 65535
        elif pc == elapsed:
            if uc.reg_read(reg.UC_SPARC_REG_O7) == decoder + 0x408:
                now += 50
            elif waits:
                waits[-1] += 5000
                now += 5000
            value = (now - arg) & 65535
        elif pc == log:
            messages.append(bytes(uc.mem_read(arg, 64)).split(b"\0")[0].strip())
        elif pc == draw:
            screens.append(arg)
        elif pc == check:
            gates.append(pc)
            value = result
        uc.reg_write(o0, value)

    # Keep the application key scanner and dispatch, both checks for the
    # USB device, the port selection and the file-result comparison intact.
    # Replace unrelated event sources, physical I/O, clock, logging and drawing.
    stubs = [
        0xA002D28C,
        timer,
        elapsed,
        0xA002D710,
        0xA002CCA0,
        log,
        draw,
        pick(0x50C64, 0x52318),
        pick(0x28F2C, 0x29688),
        pick(0xCC198, 0xCEBC0),
        pick(0x14B9B8, 0x14EAE4),
        pick(0x150FDC, 0x154108),
        pick(0x149928, 0x14CA54),
    ]
    stubs += list(pick((0x22D70, 0x291B4, 0xBA9E0), (0x22EA4, 0x29910, 0xBCB38)))
    stubs += [
        x + delta
        for x in (
            0xDE310,
            0x128954,
            0x128A04,
            0x12777C,
            0x127728,
            0x1154EC,
            0xF2B30,
            0xF2AC0,
            0x115460,
            0x1154A0,
            0x1352CC,
            0x1258DC,
            0x1255FC,
            0x125728,
            0x12584C,
            0xDF990,
        )
    ]
    if loop is not None:
        # Skip receiver refresh and unrelated background tasks.
        stubs += [pick(0xA0032078, 0xA0032088)]
        stubs += [a + delta for a in [0x1297E4, 0x132CE8, 0x142F7C, 0x142274, 0x138E98]]
    if result is not None:
        stubs.append(check)
    for p in stubs:
        cpu.mem_write(p, bytes.fromhex("81c3e00801000000"))
    for p in set(
        stubs
        + [dispatch, entry, failed, exit_screen, check, program_start, 0x125A54 + delta]
    ):
        cpu.hook_add(UC_HOOK_CODE, hook, begin=p, end=p)

    def inputs(pair):
        cpu.mem_write(0xCF03CF24, struct.pack(">II", *pair))

    def run(start, end=0x100):
        cpu.context_restore(base)
        cpu.emu_start(start, end, timeout=2_000_000)
        pc = cpu.reg_read(reg.UC_SPARC_REG_PC)
        require(
            pc
            in (
                end,
                end + 4,
                check,
                program_start,
                exit_screen,
                dispatch,
            ),
            f"Unexpected stop at {pc:x}",
        )
        return cpu.reg_read(o0)

    inputs(levels)
    for i, level in enumerate(status):
        cpu.mem_write(0xCF03C640 + 8 * i, struct.pack(">I", level))
    run(config, config + 0x58)
    mask = run(decoder)
    run(poll)

    def consume():
        address = pick(0xA80335A1, 0xA8033711)
        n = cpu.mem_read(address, 1)[0]
        queued = list(cpu.mem_read(address + 7, n)) if n else []
        cpu.mem_write(address, b"\0")
        require(not {0x4F, 0x50}.intersection(queued), "Unexpected update key")

    consume()
    now += hold
    if release:
        inputs((0xFF, 0xFF))
    run(task if loop is None else 0xA00295C8)
    if loop is not None:
        require(classes == [classification], "Unexpected timing classification")
    return mask, events, screens, messages, gates, waits


def wake_packets(program, delta, selector):
    """Run the sender through creation of four command 8 packets.

    Only the first 36 bytes come from the release table. The other
    two 12-byte input areas are left at zero in the memory model.
    """
    from unicorn import Uc, UC_ARCH_SPARC, UC_MODE_SPARC32, UC_MODE_BIG_ENDIAN
    from unicorn import sparc_const as reg

    cpu = Uc(UC_ARCH_SPARC, UC_MODE_SPARC32 | UC_MODE_BIG_ENDIAN)
    cpu.mem_map(0, 0x300000)
    cpu.mem_write(0, program)
    cpu.mem_map(0xA8000000, 0x100000)
    cpu.reg_write(reg.UC_SPARC_REG_SP, 0xA803F800)
    cpu.reg_write(reg.UC_SPARC_REG_O0, selector)
    # Skip surrounding setup and logging. Stop before draining the queue.
    for p in (0x134208, 0x134690, 0xDE310):
        cpu.mem_write(p + delta, bytes.fromhex("81c3e00890102000"))
    end = 0x137FF4 + delta
    cpu.emu_start(0x137D58 + delta, end, timeout=2_000_000)
    require(
        cpu.reg_read(reg.UC_SPARC_REG_PC) in (end, end + 4),
        "Wake packet builder stalled",
    )
    address = 0xA803655C if not delta else 0xA8036724
    expected = (
        bytes.fromhex("1400140136ff35ff00000000320c5a55")
        + (b"\x08\xf7" if selector else b"\xff\xff")
        + bytes(42)
    )
    for i, n in enumerate([16, 16, 16, 12]):
        record = cpu.mem_read(address + i * 20, 20)
        require(record[:4] == bytes((i, n, 0, 8)), "Wrong command, offset or size")
        require(
            record[4 : 4 + n] == expected[16 * i : 16 * i + n],
            "Unexpected wake key packet",
        )


def exercise(program, release):
    for selector in (0, 1):
        wake_packets(program, release.shift, selector)
    old = release.name == "MCM103"
    start, check, fail, flash = (
        (0x29BB4, 0x14A128, 0x8A9F4, 0x14A514)
        if old
        else (0x2A310, 0x14D254, 0x8C1B4, 0x14D640)
    )
    both = (0x20, 0xC0)
    count = 0
    for levels, hold, released, expected in [
        ((255, 255), 6000, False, 0),
        ((32, 255), 6000, False, 0x40),
        ((255, 192), 6000, False, 0x20),
        (both, 4999, False, 0x60),
        (both, 5000, False, 0x60),
        (both, 5000, True, 0x60),
    ]:
        mask, events, screens, messages, gates, waits = button(
            program, release.name, levels, hold=hold, release=released
        )
        require(mask == expected, "Unexpected button mask")
        require(
            not set(events) & {0x4F, 0x50} and not (screens or gates or waits),
            "False shortcut",
        )
        count += 1
    for hold in (5001, 6000, 10000):
        for status in [(0, 0), (0x83, 0x83), (0x84, 0), (0, 0x84), (0x84, 0x84)]:
            connected = max(status) > 0x83
            for result in (None, 0, 1, 2, 3, 255) if connected else (None,):
                mask, events, screens, messages, gates, waits = button(
                    program, release.name, status=status, hold=hold, result=result
                )
                require(mask == 0x60 and events == [0x4F], "Wrong update dispatch")
                require(
                    messages[:2] == [b"APPATN_UPDATE_FW", b"OSDEnterUSBUpdateFWOSD"],
                    "Missing update diagnostics",
                )
                require(
                    waits == ([0, 0] if connected else [25000, 25000]),
                    "Wrong wait time",
                )
                expected_gates = [start]
                if connected:
                    expected_gates.append(check)
                failed = not connected or result not in (None, 2)
                if failed:
                    expected_gates.append(fail)
                    require(messages[-1] == b"UpdateFail", "Missing failure report")
                elif result == 2:
                    expected_gates.append(flash)
                require(gates == expected_gates, "Unexpected route to programming")
                require(
                    screens == ([59, 58] if failed else [59]), "Unexpected screen order"
                )
                count += 1
    return count


def exercise_loop(program, candidate, service, release):
    """Check that the stock and changed display tasks return to the keys.

    Exercise all receiver status nibbles with two timing classifications.
    The actual state with a cable disconnected is unknown.
    """
    shift = release.shift
    task, entry, failed = (
        (0xBAB54, 0x29BB4, 0x8A9F4) if not shift else (0xBCCAC, 0x2A310, 0x8C1B4)
    )
    cases = 0
    for classification in (1, 5):
        for phase in range(16):
            expected = [0x1445F8 + shift, 0x13F12C + shift]
            scaling = phase == classification == 5
            if scaling:
                expected.append(0xFFFB4 + shift)
            expected.extend([task, entry, failed])
            baseline = []
            changed = []
            for code, writes in ((program, baseline), (candidate, changed)):
                mask, events, screens, _, gates, waits = button(
                    code, release.name, loop=(service, phase, classification, writes)
                )
                require(mask == 0x60 and gates == expected, "Unexpected task order")
                require(
                    events == [0x4F]
                    and screens == [59, 58]
                    and waits == [25000, 25000],
                    "Unexpected no-drive result in the main loop",
                )
            if scaling:
                require(len(baseline) == 76, "Unexpected number of register writes")
            require(
                [w for w in changed if w[0] != CONTROL] == baseline,
                "Other display writes changed",
            )
            require(
                [w for w in changed if w[0] == CONTROL]
                == ([(CONTROL, 4, 2)] if scaling else []),
                "Unexpected pixel copy write",
            )
            cases += 1
    return cases


def exercise_disk(program, release):
    """Feed the USB device status to the main program's alternate branch.

    The USB device code runs separately in replay_usb.h. Here, simulate its
    acknowledgement in RAM. Stop on entry to the programming routine.
    """
    from unicorn import (
        Uc,
        UC_ARCH_SPARC,
        UC_MODE_SPARC32,
        UC_MODE_BIG_ENDIAN,
        UC_HOOK_CODE,
    )
    from unicorn import sparc_const as reg

    start, done, write, port = (
        (0x26638, 0x26190, 0x14A514, 0xA8036305)
        if release.name == "MCM103"
        else (0x269F0, 0x2653C, 0x14D640, 0xA80364CD)
    )
    cpu = Uc(UC_ARCH_SPARC, UC_MODE_SPARC32 | UC_MODE_BIG_ENDIAN)
    cpu.mem_map(0, 0x300000)
    cpu.mem_map(0xA8000000, 0x100000)
    cpu.mem_map(0xCF03C000, 0x1000)
    cpu.mem_write(0, program)
    log = 0xE07B8 + release.shift
    cpu.mem_write(log, bytes.fromhex("81c3e00801000000"))
    cpu.reg_write(reg.UC_SPARC_REG_SP, 0xA803F800)
    base = cpu.context_save()
    ack = 0x1266A4 + release.shift
    observed = []

    def trace(uc, pc, n, data):
        observed.append(pc)
        if pc == write:
            uc.emu_stop()
        elif pc == log:
            msg = bytes(uc.mem_read(uc.reg_read(reg.UC_SPARC_REG_O0), 32))
            require(b"Update Fw through USB" in msg, "Unexpected log")
        elif pc == ack:
            address = 0xCF03C644 + 8 * uc.mem_read(port, 1)[0]
            require(
                uc.mem_read(address, 4) == bytes.fromhex("00000050"),
                "Unexpected acknowledgement",
            )
            uc.mem_write(address, bytes(4))

    for pc in (log, ack, write):
        cpu.hook_add(UC_HOOK_CODE, trace, begin=pc, end=pc)
    cases = 0
    for selected in (0, 1):
        for status in range(256):
            cpu.context_restore(base)
            cpu.mem_write(port, bytes([selected]))
            cpu.mem_write(0xCF03C640, bytes(16))
            cpu.mem_write(0xCF03C640 + 8 * selected, struct.pack(">I", status))
            observed.clear()
            cpu.emu_start(start, done, timeout=2_000_000)
            active = status == 0xD0
            expected = (write,) if active else (done, done + 4)
            require(
                cpu.reg_read(reg.UC_SPARC_REG_PC) in expected,
                "Unexpected USB disk branch",
            )
            require(
                observed == ([log, ack, write] if active else []),
                "Unexpected USB disk action",
            )
            cases += 1
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    args = parser.parse_args()
    stock = args.original.read_bytes()
    release = identify(stock)
    image = NvtscImage(stock)
    program = image.runtime()
    count = exercise(program, release)
    candidate = NvtscImage(build(stock)).runtime()
    loops = exercise_loop(program, candidate, image.chunks[3].payload, release)
    disks = exercise_disk(program, release)
    print(
        f"{release.name} PASS. Two key tables, {count} shortcut cases, "
        f"{loops} main loop comparisons and {disks} USB disk status cases."
    )
    print("Empty ports led to two waits of 25,000 ticks each and the failure screen.")
    print(
        "No physical I/O. The shortcut requires a running main program in this model."
    )


if __name__ == "__main__":
    main()
