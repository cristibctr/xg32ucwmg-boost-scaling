"""Replay the separate MCM103 switch build on emulated hardware only."""
import argparse
from pathlib import Path
import re
import shutil
import struct
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_osd as b
from build_osd import check, words, bf, NvtscImage
import replay_display as display
import replay_leon2 as leon
import replay_update_sum as usb
import verify_boost_firmware as vm
import unicorn as u
from unicorn import sparc_const as reg

CTRL = 0xCF01F490
SHAPE = (1920, 1080, 3840, 1080)
SIZES = (0xA8036A32, 0xA8036A34, 0xA8036A6C, 0xA8036A74)
FLAGS, ROW, MENU = 0xA8035D68, 0xA8033491, 0xA8033440
UP, DOWN, ACTION, BACK = 0x2DF9C, 0x2DE0C, 0x34B74, 0x2C1F8
READY, LABELS, ICONS = 0x849C0, 0x5AD34, 0x5B014
ENTRY, END, STACK = 0x2C10C, 0x300000, 0xA803F800


def expected(shape, channel, value):
    return 0 if channel == 0 and tuple(shape) != SHAPE and value == 2 else value


def modes(old, new):
    cases = leon.test_cases()
    clears = 0
    for shape, ch, v in cases:
        args = bf.MCM103, shape, ch, v
        pre, post = (vm.execute(program, *args) for program in (old, new))
        goal = expected(shape, ch, v)
        extra = [] if ch else [("read", CTRL, 4, v)]
        if goal != v:
            extra.append(("write", CTRL, 4, goal))
            clears += 1
        check(pre.control == v and post.control == goal, f"Control {args}")
        check(pre.after_stack == post.after_stack == vm.STACK, f"Stack {args}")
        check(pre.returned == post.returned and pre.clocks == post.clocks, f"Clock {args}")
        check(pre.diagnostics == post.diagnostics, f"Diagnostic {args}")
        check(extra + pre.accesses == post.accesses, f"Unexpected I/O {args}")
    print(f"PASS Unicorn mode selection. {len(cases)} cases, {clears} clears, no auto-enable.")


def flows(old, new, service):
    count = updates = other = 0
    for row in display.scenarios():
        shape = tuple(row[k] for k in (
            "width", "height", "destination_width", "destination_height"
        ))
        pre, initial = display.trace(old, service, row)
        post, value = display.trace(new, service, row)
        goal = expected(shape, 0, initial)
        check(initial == row["initial24"] and value == goal, f"Display mode {row}")
        check(pre == [e for e in post if e[0] != CTRL], f"Display writes {row}")
        check(len(pre) == row.get("unchanged_writes", len(pre)), "Stock trace length")
        writes = [] if initial == goal else [(CTRL, 4, goal)]
        check([e for e in post if e[0] == CTRL] == writes, f"Control writes {row}")
        count += 1
        updates += len(writes)
        other += len(pre)
    check(count == 141, "Incomplete replay")
    print(f"PASS Display setup. {count} cases, {updates} clears, {other} other writes matched.")


def qemu_navigation(exe, image):
    """Run the actual input path on a 16-window LEON2 with a simulated timer."""
    entry = 0x210000
    code = b.Code(entry)

    def put(address, value, width=4):
        code.add(*leon.load(16, address), *leon.load(17, value))
        code.add(leon.ins(3, {4: 4, 2: 6, 1: 5}[width], 17, 16, 0))

    # The test driver runs outside the firmware. The runner passes an event
    # ID in o0 and preloads the expected initial control for each case.
    code.add(0x9DE3BF80, b.cmp(24, 0))  # save, cmp i0,0
    code.jump(b.BNE, "key", b.NOP)
    put(FLAGS, 1 << 30)
    put(0xA8036A20, 0x60000000)
    put(0xA8036A90, 1, 1)
    put(MENU, 6, 2)
    for a, v in zip(SIZES, SHAPE):
        put(a, v, 2)
    for a, v in capture("boost").items():
        put(a, v)
    code.jump(b.CALL, 0x5321C, b.mov(8, 0))
    code.jump(b.BAA, "done")
    code.label("key")
    code.jump(b.CALL, 0x2AF64, b.op(2, 8, 0, 24, True))
    code.label("done")
    code.add(*leon.load(16, MENU), b.ld(24, 16, 0, 2), b.ld(17, 16, ROW-MENU, 1))
    code.add(b.op(0x25, 24, 24, 8), b.op(2, 24, 24, 17, True), b.RET, b.RESTORE)
    check(len(image.runtime()) <= entry and code.pc < leon.DRIVER, "Test harness overlap")
    test = image.runtime().ljust(entry, b"\0") + code.data()
    # Finish the service wait as a timer interrupt would. This affects
    # only a copy in the emulator. Keep original logging and OSD handlers.
    service = bytearray(image.chunks[3].payload)
    leon.put(service, 0x5784, [b.st(0, 17, 0x168), b.branch(b.BAA, 0x5788, 0x57A4)])
    guest = SimpleNamespace(runtime=lambda: test, chunks={3: SimpleNamespace(payload=service)})
    # Event, initial control, expected (menu << 8 | row), expected control.
    events = [
        (0, 0, 0x0600, 0), (0x41, 0, 0x1900, 0), (0x46, 0, 0x1907, 0),
        (0x41, 0, 0x1907, 2), (0x47, 2, 0x1900, 2), (0x46, 2, 0x1907, 2),
        (0x48, 2, 0x0600, 2), (0x49, 2, 0x1900, 2), (0x46, 2, 0x1907, 2),
        (0x49, 2, 0x1907, 0), (0x48, 0, 0x0600, 0),
    ]
    cases = [(SHAPE, k, v) for k, v, _, _ in events]
    raw, banks = leon.run_qemu(exe, guest, SimpleNamespace(entry=entry), cases, 16)
    offset = 16 + leon.BANKS.index(0x1F400) * 1024 + 0x90
    for i, (_, _, menu_row, value) in enumerate(events):
        row = raw[i*leon.ROW:(i+1)*leon.ROW]
        check(row[:8] == words(menu_row, vm.STACK), f"LEON2 OSD route {i}: {row[:8].hex()}")
        check(row[offset:offset+4] == words(value), f"LEON2 OSD setting {i}")
    check(banks[0x1F490:0x1F494] == words(0), "Final LEON2 switch state")
    print("PASS QEMU LEON2. Gaming page and ten events, original logging, simulated timer.")


def qemu(stock, candidate):
    exe = shutil.which("qemu-system-sparc")
    check(exe, "QEMU SPARC required for --qemu")
    cases = leon.test_cases()
    offset = 16 + leon.BANKS.index(0x1F400) * 1024 + 0x90
    qemu_navigation(exe, candidate)
    for windows in (16, 8):
        (ref, a), (actual, d) = (
            leon.run_qemu(exe, image, bf.MCM103, cases, windows)
            for image in (stock, candidate)
        )
        clean = bytearray(actual)
        for i, (shape, channel, initial) in enumerate(cases):
            pos = i * leon.ROW
            goal = expected(shape, channel, initial)
            check(ref[pos+4:pos+8] == words(vm.STACK), "QEMU stack")
            addr = pos + offset
            check(ref[addr:addr+4] == words(initial), "QEMU stock control")
            check(clean[addr:addr+4] == words(goal), f"QEMU case {i}")
            clean[addr:addr+4] = words(initial)
        check(clean == ref, "QEMU bank, stack, diagnostic or return mismatch")
        d[0x1F490:0x1F494] = words(cases[-1][2])
        check(a == d, "QEMU final display mismatch")
        print(f"PASS QEMU LEON2. {windows} windows, {len(cases)} cases, 11 banks each.")


def precheck(original, candidate, stock, new):
    bad = bytearray(candidate)
    bad[stock.chunks[5].payload_off + 0x5AFA3] ^= 1
    for program, data, result in (
        (stock.runtime(), candidate, 2),
        (stock.runtime(), bytes(bad), 3),
        (new.runtime(), original[:stock.chain_end], 2),
        (new.runtime(), candidate, 2),
    ):
        total, stored, status = usb.replay(bf.MCM103, program, data)
        check(status == result and (total == stored) == (result == 2), "USB checksum")
    print("PASS Emulated checksum routine. Accepted candidate, rejected one-bit change.")


def capture(name):
    """Use actual recorded block 9 values, independent of the patch table."""
    file = b.PROJECT / "data/register-dumps" / f"dump_{name}.txt"
    captures = re.findall(r"0x([A-Fa-f0-9]+) = ([a-fA-F0-9]{8})", file.read_text())
    block = {int(k, 16): int(v, 16) for k, v in captures
             if 0xCF01F400 <= int(k, 16) < 0xCF01F800}
    check(len(block) == 208 and block[CTRL] == 0, "Invalid captured register bank")
    return block


class Screen:
    """Emulate the actual event router, menu, text renderer and switch painters."""
    def __init__(self, program, service):
        self.events, self.writes = [], []
        self.cpu = cpu = u.Uc(u.UC_ARCH_SPARC, u.UC_MODE_SPARC32 | u.UC_MODE_BIG_ENDIAN)
        for a, n in [(0, 0x310000), (0xA0028000, 0xB000), (0xA8000000, 0x100000),
                     (0xCF000000, 0x40000), (0xC0190000, 0x1000)]:
            cpu.mem_map(a, n)
        cpu.mem_write(0, program)
        cpu.mem_write(0xA0028000, service)
        cpu.mem_write(0xE07B8, words(b.RETL, b.NOP))  # silence console, in emulator only
        cpu.hook_add(u.UC_HOOK_CODE, self.tick, begin=0xA002D784, end=0xA002D784)
        cpu.hook_add(u.UC_HOOK_MEM_WRITE, self.observe)
        for address, count in (
            (0xAF7A8, 6), (0x148530, 5), (0x1483E8, 2), (0x762B4, 4), (0x734D4, 3),
            (0x76424, 3), (0x76784, 3), (0x76AE4, 3), (0x1483BC, 5),
            (ENTRY, 0), (UP, 0), (DOWN, 0), (ACTION, 0), (BACK, 0),
        ):
            cpu.hook_add(u.UC_HOOK_CODE, self.see, count, begin=address, end=address)
        cpu.reg_write(reg.UC_SPARC_REG_SP, STACK)
        cpu.reg_write(reg.UC_SPARC_REG_O7, END - 8)
        self.init = cpu.context_save()
        self.put(0xA8036A20, 0x60000000)  # synthetic active input status
        self.put(0xA8036A90, 1, 1)
        self.put(MENU, 6, 2)
        self.put(ROW, 0, 1)
        self.geometry(True)

    def geometry(self, boost):
        self.put(FLAGS, (1 << 30) if boost else 0)
        for a, v in zip(SIZES, SHAPE if boost else (3840, 2160, 3840, 2160)):
            self.put(a, v, 2)
        for a, v in capture("boost" if boost else "4k240").items():
            self.put(a, v)

    def tick(self, cpu, pc, n, data):
        self.put(0xA8033968, max(0, self.get(0xA8033968) - 1))

    def observe(self, cpu, kind, a, n, v, data):
        if not (STACK - 0x4000 <= a < STACK):
            self.writes.append((a, n, v))

    def see(self, cpu, pc, n, count):
        args = tuple(cpu.reg_read(getattr(reg, f"UC_SPARC_REG_O{i}")) for i in range(count))
        self.events.append((pc, args))

    def calls(self, pc):
        return [args for k, args in self.events if k == pc]

    def control(self):
        return [(a, n, v) for a, n, v in self.writes if 0xCF01F400 <= a < 0xCF01F800]

    def put(self, a, v, n=4):
        self.cpu.mem_write(a, v.to_bytes(n, "big"))

    def get(self, a, n=4):
        return int.from_bytes(self.cpu.mem_read(a, n), "big")

    def run(self, addr, *args):
        cpu = self.cpu
        cpu.context_restore(self.init)
        self.events.clear()
        self.writes.clear()
        for i, v in enumerate(args):
            cpu.reg_write(getattr(reg, f"UC_SPARC_REG_O{i}"), v)
        cpu.emu_start(addr, END, timeout=3_000_000)
        pc = cpu.reg_read(reg.UC_SPARC_REG_PC)
        check(pc in (END, END + 4), f"{addr:#x} halted at {pc:#x}")
        check(cpu.reg_read(reg.UC_SPARC_REG_SP) == STACK, "OSD stack changed")
        return cpu.reg_read(reg.UC_SPARC_REG_O0)

    def key(self, code, function, menu, row, value):
        old = self.get(CTRL)
        self.run(0x2AF64, code)
        check(self.calls(function) == [()], f"Unexpected routing of event {code:#x}")
        check((self.get(MENU, 2), self.get(ROW, 1), self.get(CTRL)) == (menu, row, value),
              f"Wrong menu, row or value after event {code:#x}")
        check(self.control() == ([] if old == value else [(CTRL, 4, value)]), "Key side effect")
        if function == ACTION:
            check(not any(0xA8035CF4 <= a < 0xA8036000 for a, _, _ in self.writes),
                  "OSD action wrote settings")
            check(self.calls(0x762B4) == [(0, 1, 7, value >> 1)], "Wrong switch highlight")
            pixels = [v for a, _, v in self.writes if a == 0xCF01178C]
            check(pixels == ([17, 18] if value == 2 else [15, 16]), "Wrong switch glyphs")


def navigation(s):
    # Begin on Gaming in the main menu. Use the actual raw input path.
    s.put(MENU, 6, 2)
    s.put(ROW, 0, 1)
    s.geometry(True)
    s.run(0x5321C, 0)
    s.key(0x41, ENTRY, 25, 0, 0)
    s.key(0x46, UP, 25, 7, 0)
    s.key(0x41, ACTION, 25, 7, 2)
    s.key(0x47, DOWN, 25, 0, 2)
    s.key(0x46, UP, 25, 7, 2)
    s.key(0x48, BACK, 6, 0, 2)
    s.key(0x49, ENTRY, 25, 0, 2)
    s.key(0x46, UP, 25, 7, 2)
    s.key(0x49, ACTION, 25, 7, 0)
    s.key(0x48, BACK, 6, 0, 0)
    s.geometry(False)
    s.key(0x41, ENTRY, 25, 0, 0)
    s.key(0x46, UP, 25, 6, 0)
    s.key(0x47, DOWN, 25, 0, 0)
    s.key(0x48, BACK, 6, 0, 0)
    print("PASS 14 key events. Entry, wrap, press, re-entry, right, back and 4K skip.")


def render(stock, patched):
    for ui, items in ((stock, (11, 8, 9, 4, 5, 6, 10)), (patched, (11, 8, 9, 4, 5, 6, 10, 0))):
        check(ui.run(0x6EE20, 2) == len(items), "Wrong menu length")
        for idx, item in enumerate(items):
            check(ui.run(0x6F024, 2, idx) == item, "Row lookup")
            check(ui.run(0x705C4, 2, item) == idx, "Inverse lookup")
            check(ui.run(0x72048, 2, item) == 1, "Item presence")
        for idx in (len(items), 9, 255):
            check(ui.run(0x6F024, 2, idx) == 12, "Invalid row accepted")
    for menu in range(94):
        if menu != 2:
            check(stock.run(0x6EE20, menu) == patched.run(0x6EE20, menu), "Other menu length")
    for lang in range(23):
        for ui in (stock, patched):
            ui.put(0xA8035D03, lang, 1)
            ui.run(LABELS, 0, 2)
        check(stock.events == patched.events[:len(stock.events)], "Changed stock text or color")
        check(patched.calls(0xAF7A8)[-1] == (1, 11, 21, 16, 0x5AFA0, 0), "Label argument")
        check(patched.calls(0x148530)[-1] == (1, 11, 21, 16, 0), "Text coordinates")
        check(len(patched.calls(0x148530)) == 8, "Text overflow")
        check(patched.cpu.mem_read(0xA8035950, 16) == b"\x0fInteger Scaling", "Text buffer")
        check(not patched.control(), "Drawing text wrote a scaler word")
    for ui in (stock, patched):
        ui.put(0xA8035D03, 0, 1)
    for boost, value in ((True, 0), (True, 2), (False, 0)):
        for ui in (stock, patched):
            ui.geometry(boost)
            ui.put(CTRL, value)
            ui.run(ICONS, 0, 2)
        check(stock.events == patched.events[:len(stock.events)], "Original icons changed")
        check(patched.calls(0x762B4)[-1] == (2 if boost else 1, 1, 7, value >> 1), "Icon")
        patched.run(LABELS, 0, 2)
        check(patched.calls(0x1483E8)[-1][0] == (0x222 if boost else 0x522), "Label color")
        for style, func in enumerate((0x76424, 0x76AE4, 0x76784)):
            patched.run(0x79E2C, style, 7, 2)
            check(patched.calls(func) == [(1, 7, value >> 1)], "Focus redraw")
            check(not patched.control(), "Selection changed the setting")
    print("PASS All 23 language indices, seven original rows, new label, icon and focus states.")


def guards(ui, program, service):
    ui.geometry(True)
    ui.put(ROW, 7, 1)
    count = 0

    def blocked():
        nonlocal count
        initial = ui.get(CTRL)
        check(ui.run(READY, 2, 0) == 0, "Invalid state accepted")
        ui.run(ACTION)  # simulate a stale cursor even when navigation skips it
        check(not ui.writes and ui.get(CTRL) == initial, "Blocked press had side effects")
        count += 1

    ui.put(FLAGS, 0)
    blocked()
    ui.put(FLAGS, 1 << 30)
    for address in SIZES:
        v = ui.get(address, 2)
        for bit in range(16):
            ui.put(address, v ^ (1 << bit), 2)
            blocked()
        ui.put(address, v, 2)
    for index in (24, 25, 26, 27, 100, 101, 104, 105, 113, 114, 117, 118, 32, 37, 38, 39):
        address = 0xCF01F400 + index * 4
        v = ui.get(address)
        for bit in range(32):
            ui.put(address, v ^ (1 << bit))
            blocked()
        ui.put(address, v)
    for v in [*range(256), *(1 << i for i in range(8, 32)), 0x102, 0xFFFFFFFF]:
        if v not in (0, 2):
            ui.put(CTRL, v)
            blocked()
    ui.put(CTRL, 0)
    check(ui.run(READY, 2, 0) == 1, "Cannot recover a valid state")
    for v in [2, 0] * 16:
        ui.run(ACTION)
        check(ui.get(CTRL) == v and ui.control() == [(CTRL, 4, v)], "Repeated press")
    # Simulate externally changing geometry or control after the store and before readback.
    for address, size, value in ((SIZES[0], 2, 3840), (CTRL, 4, 0x102)):
        # Install before first translation of the handler in each fresh CPU.
        ui = Screen(program, service)
        ui.put(ROW, 7, 1)
        seen = []

        def interrupt(cpu, pc, n, data):
            seen.append(ui.get(CTRL))
            ui.put(address, value, size)

        ui.cpu.hook_add(u.UC_HOOK_CODE, interrupt, begin=0x34E44, end=0x34E44)
        ui.run(ACTION)
        check(seen == [2], "Readback test trigger did not run at the intended point")
        target = 0 if address != CTRL else value
        check(ui.get(CTRL) == target, "Unexpected readback handling")
        check(ui.control() == [(CTRL, 4, 2)] + ([(CTRL, 4, 0)] if target == 0 else []),
              "Wrong rollback")
        check(ui.calls(0x762B4) == [(0, 1, 7, 0)], "Invalid readback drawn as On")
    print(f"PASS {count} invalid states, 32 repeated presses and 2 readback changes.")


def audit(program):
    # Direct SPARC calls/branches and aligned pointer entries into reused arms.
    # Includes the redundant ID 0 tail at 0x34e8c. Its only predecessor was
    # removed, so the old branch at 0x34e90 has no live incoming edge.
    spans = [(0x4AB98, 0x4AD04), (0x34E2C, 0x34E84), (0x34E8C, 0x34E98),
             (0x4F5C8, 0x4F5D8), (0x5AF90, 0x5AFB0), (0x100044, 0x10004C)]
    edges = {}
    for i, (word,) in enumerate(struct.iter_unpack(">I", program)):
        pc = i * 4
        dst = word
        if word >> 30 == 1:
            dst = (pc + (word << 2)) & 0xFFFFFFFF
        elif (word & 0xC1C00000) in (0x00800000, 0x01800000, 0x01C00000):
            dst = pc + (((word & 0x3FFFFF) ^ 0x200000) - 0x200000) * 4
        if 0x34E2C <= dst < 0x10004C:
            if any(lo <= dst < hi and not lo <= pc < hi for lo, hi in spans):
                edges[pc] = dst
    return edges


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("--candidate", type=Path, help="compare with the extracted OSD file")
    parser.add_argument("--qemu", action="store_true")
    args = parser.parse_args()
    original = args.stock.read_bytes()
    candidate = b.make(original)
    if args.candidate:
        check(args.candidate.read_bytes() == candidate, "Rebuild differs")
    stock = NvtscImage(original)
    new = b.verify(original, candidate)
    old_code, new_code, service = stock.runtime(), new.runtime(), stock.chunks[3].payload
    check(b.sha(bf.build(original)) == bf.MCM103.candidate, "Automatic build differs")
    common = {0x34E90: 0x34E48, 0x34EA8: 0x34E2C, 0x4F608: 0x4F5C8, 0x5AFE4: 0x5AF90}
    check(audit(old_code) == common | {0x34E38: 0x34E8C, 0x4F5C8: 0x4AB98}, "Stock references")
    check(audit(new_code) == common | {
        0x34E2C: 0x4AB98, 0x34E44: 0x4AB98, 0x5B258: 0x4AC44, 0x79FD0: 0x4AC58,
        0x842C0: 0x4AC3C, 0x100044: 0x4AC94,
    }, "Modified references")
    print(f"PASS Exact build, record boundaries, direct references and SHA256 {b.sha(candidate)}")
    a, z = Screen(old_code, service), Screen(new_code, service)
    render(a, z)
    navigation(z)
    guards(z, new_code, service)
    modes(old_code, new_code)
    flows(old_code, new_code, service)
    if args.qemu:
        qemu(stock, new)
    precheck(original, candidate, stock, new)
    print("Software emulation only. No panel, boot, programming or recovery test.")


if __name__ == "__main__":
    main()
