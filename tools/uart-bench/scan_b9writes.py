#!/usr/bin/env python3
# Static scan of the Leon2M runtime: find every call to the scaler register helpers whose
# (block, reg) args target block9 regs of interest, and show the code around each site.
# Helpers (from earlier trace): w8 0xE8728, w16 0xE8918, bitfield 0xE87BC (o3=1 set/0 clear), r8 0xE86CC.
# Convention: %o0 = block index (8 or 9 -> bank 0x7D00 = block9), %o1 = reg, %o2 = value / mask.
import os, sys, re
sys.path.insert(0, os.environ.get("PYLIBS", "."))
import capstone

PATH = os.environ.get("FW_RUNTIME", "MCM105-main-runtime.bin")   # Leon2M runtime extracted from the ASUS MCM105 package (not included)
data = open(PATH, "rb").read()
md = capstone.Cs(capstone.CS_ARCH_SPARC, capstone.CS_MODE_BIG_ENDIAN)
HELPERS = {0xE8728: "w8", 0xE8918: "w16", 0xE87BC: "bitfield", 0xE86CC: "r8"}
WANT = set(int(x, 0) for x in sys.argv[1:]) or {0x20, 0x25, 0x27}

def ins_at(off):
    return next(md.disasm(data[off:off + 4], off), None)

def call_target(off):
    w = int.from_bytes(data[off:off + 4], "big")
    if (w >> 30) != 1: return None
    dp = w & 0x3FFFFFFF
    if dp & 0x20000000: dp -= 0x40000000
    return (off + dp * 4) & 0xFFFFFFFF

def const_into(reg, start, end):
    """last constant moved into reg within [start,end] (mov imm / or %g0,imm)."""
    val = None
    for off in range(start, end + 4, 4):
        i = ins_at(off)
        if not i: continue
        ops = [x.strip() for x in i.op_str.split(",")]
        if i.mnemonic == "mov" and len(ops) == 2 and ops[1] == reg:
            try: val = int(ops[0], 0)
            except ValueError: val = ops[0]
        elif i.mnemonic == "or" and len(ops) == 3 and ops[2] == reg and ops[0] == "%g0":
            try: val = int(ops[1], 0)
            except ValueError: val = ops[1]
        elif ops and ops[-1] == reg and i.mnemonic not in ("cmp", "st", "stb", "sth", "call"):
            val = f"<{i.mnemonic} {i.op_str}>"
    return val

def show(start, end, mark):
    for off in range(start, end + 4, 4):
        i = ins_at(off)
        t = ""
        if i and i.mnemonic == "call":
            tg = call_target(off); t = f"  -> 0x{tg:x} {HELPERS.get(tg, '')}"
        txt = f"{i.mnemonic} {i.op_str}" if i else f".word 0x{int.from_bytes(data[off:off+4],'big'):08x}"
        print(f"  {'>>' if off == mark else '  '} {off:06x} {txt}{t}")

hits = 0
for off in range(0, len(data) - 4, 4):
    tg = call_target(off)
    if tg not in HELPERS: continue
    lo = max(0, off - 40)
    blk = const_into("%o0", lo, off + 4)      # +4 = delay slot
    reg = const_into("%o1", lo, off + 4)
    if blk not in (8, 9) or reg not in WANT: continue
    hits += 1
    val = const_into("%o2", lo, off + 4)
    print(f"\n### site 0x{off:06x}: {HELPERS[tg]}(block={blk}, reg=0x{reg:02X}, val={val if not isinstance(val,int) else hex(val)})")
    show(off - 40, off + 8, off)
print(f"\n{hits} site(s) for block9 regs {[hex(x) for x in sorted(WANT)]}")
