#!/usr/bin/env python3
"""Find direct scaler calls with a literal selector 9 in MCM103 or MCM105."""
import os
from pathlib import Path
import struct
import sys

if os.environ.get("PYLIBS"):
    sys.path.insert(0, os.environ["PYLIBS"])
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "firmware"))
from replay_banks import load_build


def arguments(data, site):
    """Bounded literal search. Include the delay slot and respect SPARC windows."""
    args = [None] * 3
    pending = {8: 0, 9: 1, 10: 2}  # o0..o2
    for pc in [site + 4, *range(site - 4, max(-1, site - 44), -4)]:
        w = struct.unpack_from(">I", data, pc)[0]
        op, rd, op3 = w >> 30, (w >> 25) & 31, (w >> 19) & 63
        if op == 1 or (op == 2 and op3 in (0x38, 0x3C)):
            break  # earlier call, jump or save
        if op == 0 and (w >> 22) & 7 != 4:
            break  # branch or unknown control flow
        if op == 3 and op3 & 4:
            continue  # store
        if rd in pending:
            arg = pending.pop(rd)
            if op == 2 and op3 in (2, 0x3D) and (w >> 14) & 31 == 0 and w & 0x2000:
                args[arg] = w & 0xFF  # helper truncates selector, register and byte values
                if arg == 2:
                    args[arg] = ((w & 0x1FFF) ^ 0x1000) - 0x1000
        if op == 2 and op3 == 0x3D:
            # CALL with RESTORE in its slot passes i0..i2 as o0..o2.
            if pc != site + 4:
                break
            pending = {r + 16: n for r, n in pending.items()}
        if not pending:
            break
    return args


def sites(data, delta):
    helpers = {addr + delta: name for addr, name in
               [(0xE8728, "w8"), (0xE8918, "w16"), (0xE87BC, "mask"), (0xE86CC, "r8")]}
    for pc in range(0, len(data) - 4, 4):
        word = struct.unpack_from(">I", data, pc)[0]
        if word >> 30 != 1:
            continue
        target = (pc + 4 * word) & 0xFFFFFFFF
        if target in helpers:
            selector, register, value = arguments(data, pc)
            helper = helpers[target]
            yield pc, helper, selector, register, None if helper == "r8" else value


def runtime():
    path = Path(os.environ.get("FW_RUNTIME", "MCM105-main-runtime.bin"))
    data, (name, delta, _) = load_build(path)
    print(f"{name} direct calls only. Dynamic selectors and indirect calls need separate analysis.")
    print("Selector 8 broadcasts writes to 0..7. Selector 9 addresses block 9.")
    return data, delta


def show(data, site):
    from capstone import Cs, CS_ARCH_SPARC, CS_MODE_BIG_ENDIAN
    md = Cs(CS_ARCH_SPARC, CS_MODE_BIG_ENDIAN)
    md.skipdata = True
    start = max(0, site - 40)
    for i in md.disasm(data[start:site + 12], start):
        print(f"  {'>>' if i.address == site else '  '} {i.address:06x} {i.mnemonic} {i.op_str}")


if __name__ == "__main__":
    want = {int(x, 0) for x in sys.argv[1:]} or {0x20, 0x25, 0x27}
    data, delta = runtime()
    hits = 0
    for pc, helper, selector, register, value in sites(data, delta):
        if selector == 9 and register in want:
            hits += 1
            print(f"\n{pc:#x} {helper} register {register:#04x}")
            show(data, pc)
    print(f"{hits} literal block 9 sites for {[hex(r) for r in sorted(want)]}")
