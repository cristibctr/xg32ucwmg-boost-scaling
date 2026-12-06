#!/usr/bin/env python3
# Inventory of every scaler-helper call targeting block 8/9 (bank 0x7D00): constant reg/val sites
# grouped per reg, plus all sites where reg or value is NOT a constant (table/loop loaders).
import os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.argv = sys.argv[:1] + ["0x00"]
import importlib.util
spec = importlib.util.spec_from_file_location("sb", os.path.join(os.path.dirname(os.path.abspath(__file__)), "scan_b9writes.py"))
# reuse helpers without running its main loop: exec only the definitions
src = open(spec.origin, encoding="utf-8").read().split("hits = 0")[0]
g = {}; exec(src, g)
data, HELPERS, call_target, const_into, show = g["data"], g["HELPERS"], g["call_target"], g["const_into"], g["show"]

BLOCKS = set(int(x, 0) for x in sys.argv[2:]) if len(sys.argv) > 2 else {8, 9}
per_reg = collections.defaultdict(list); varsites = []
blkcount = collections.Counter()
for off in range(0, len(data) - 4, 4):
    tg = call_target(off)
    if tg not in HELPERS: continue
    lo = max(0, off - 40)
    blk = const_into("%o0", lo, off + 4)
    blkcount[blk if isinstance(blk, int) else "var"] += 1
    if blk not in BLOCKS: continue
    reg = const_into("%o1", lo, off + 4); val = const_into("%o2", lo, off + 4)
    if isinstance(reg, int):
        per_reg[reg].append((off, HELPERS[tg], val))
    else:
        varsites.append((off, HELPERS[tg], reg, val))
print("helper calls by block const:", dict(sorted(blkcount.items(), key=lambda kv: str(kv[0]))))
print(f"\n== block {sorted(BLOCKS)} constant-reg writes ==")
for reg in sorted(per_reg):
    print(f"reg 0x{reg:02X}: " + ", ".join(f"{h}@{o:x}={v if not isinstance(v,int) else hex(v)}" for o, h, v in per_reg[reg]))
print(f"\n== block {sorted(BLOCKS)} VARIABLE-reg sites ({len(varsites)}) ==")
for off, h, reg, val in varsites:
    print(f"\n### 0x{off:06x} {h} reg={reg} val={val}")
    show(off - 40, off + 8, off)
