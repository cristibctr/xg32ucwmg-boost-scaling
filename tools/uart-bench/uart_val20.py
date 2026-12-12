#!/usr/bin/env python3
# Exhaustive value search on one register (default block9 0x20): every value 0..255 measured on
# V and H line pairs (pattern-outer loop, page driven by patsrv). Scores closeness to true NN:
#   score = sum over pairs |V/H - 1|  +  sum over pairs |H/H_ref - 1|   (H_ref = start value's H)
# Restores the start value at the end.   Usage: py uart_val20.py COMx [reg_hex=20] [pairs e.g. 120/136,100/156,60/196]
import os, sys, time, re, serial, statistics as st
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import patctl

PORT = sys.argv[1]
REG = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x20
PAIRS = [tuple(int(x) for x in p.split("/")) for p in (sys.argv[3] if len(sys.argv) > 3 else "120/136,100/156,60/196").split(",")]
ADDR, MET = 0xCF01F400 + REG * 4, 0xD0040040
VALUES = list(range(256))
HERE = os.path.dirname(os.path.abspath(__file__))
s = serial.Serial(PORT, 115200, timeout=0.03)
log = open(os.path.join(HERE, f"val{REG:02X}_log.txt"), "a", encoding="utf-8")

def drain_until(marker, maxsec=1.5):
    buf = ""; t0 = time.time()
    while time.time() - t0 < maxsec:
        d = s.read(4096)
        if d: buf += d.decode("latin-1", errors="replace")
        if marker in buf: break
    return buf
def rd(addr):
    base = f"{addr & ~0xF:08X}"
    for _ in range(3):
        s.reset_input_buffer(); s.write(f"mdw 0x{addr:08X} 1".encode() + b"\r")
        for ln in drain_until("mdw OK.").upper().splitlines():
            j = ln.find(base)
            if j < 0: continue
            k = ln.find(":", j)
            if k < 0: continue
            t = re.findall(r'[0-9A-F]{8}', ln[k+1:])
            if t: return int(t[0], 16)
    return None
def wr(addr, val):
    s.reset_input_buffer(); s.write(f"wmem 0x{addr:08X} 0x{val:X}".encode() + b"\r"); drain_until("wmem OK.", 0.5)
def metric(n=3):
    v = [x for x in (rd(MET) for _ in range(n)) if x is not None]
    return st.mean(v) if v else None

if not patctl.page_alive(): print("pattern page not open"); sys.exit(1)
s.write(b"\r"); drain_until("MDBG", 0.4)
start = rd(ADDR)
log.write(f"\n===== val sweep reg 0x{REG:02X} {time.strftime('%Y-%m-%d %H:%M:%S')} start=0x{start:02X} pairs={PAIRS} =====\n")
data, held = {}, {}
try:
    for a, b in PAIRS:
        for o in ("v", "h"):
            if not patctl.show(o, a, b):
                raise RuntimeError(f"Pattern not acknowledged: {o} {a}/{b}")
            for v in VALUES:
                wr(ADDR, v); time.sleep(0.12)
                got = rd(ADDR)
                held[v] = held.get(v, True) and got == v
                m = metric(2)
                data[(o, a, b, v)] = m
                log.write(f"{o} {a}/{b} {v:02X} held={got == v} {m}\n")
            wr(ADDR, start); log.flush()
finally:
    wr(ADDR, start); print(f"restored 0x{ADDR:08X} = 0x{rd(ADDR):02X}")
    patctl.show("v", 120, 136, settle=0); s.close()

ref = {(a, b): data.get(("h", a, b, start)) for a, b in PAIRS}
rows = []
for v in VALUES:
    if not held.get(v): continue
    parts, score, ok = [], 0.0, True
    for a, b in PAIRS:
        V, H = data.get(("v", a, b, v)), data.get(("h", a, b, v))
        if V is None or not H or not ref[(a, b)]: ok = False; break
        score += abs(V / H - 1) + abs(H / ref[(a, b)] - 1)
        parts.append(f"{a}/{b}: V/H {V/H:.3f} H {H/ref[(a, b)]:.3f}")
    if ok: rows.append((score, v, parts))
rows.sort()
out = [f"\nTOP values for reg 0x{REG:02X} (score 0 = matching counters; start 0x{start:02X}):"]
for sc, v, parts in rows[:25]:
    out.append(f"  0x{v:02X}  score {sc:.3f}   " + "   ".join(parts))
st0 = [r for r in rows if r[1] == start]
if st0: out.append(f"  start 0x{start:02X}: score {st0[0][0]:.3f}   " + "   ".join(st0[0][2]))
out.append(f"values not held: {[hex(v) for v in VALUES if not held.get(v)]}")
print("\n".join(out)); log.write("\n".join(out) + "\n"); log.close()
