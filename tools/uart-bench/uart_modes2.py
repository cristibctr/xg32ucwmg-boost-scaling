#!/usr/bin/env python3
# Multi-register scaler-config comparison (block9 0x20 mode + 0x25 suspected edge threshold).
# Cycles CONFIGS while calib_modes.html shows soft-grey V/H patterns on a 20 s clock; measures D004 0x40.
# OWNER-APPROVED WRITES ONLY. Every touched register is restored to its starting value at the end / Ctrl+C.
# Usage:  py uart_modes2.py COMx [seconds] [cfg cfg ...]   cfg = 20=82,24=02
import os, sys, time, re, serial, statistics as st

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM4"
SECS = float(sys.argv[2]) if len(sys.argv) > 2 else 200
B9, MET = 0xCF01F400, 0xD0040040
R = lambda reg: B9 + reg * 4
# configs from argv[3:], e.g.  20=82  20=02  20=82,24=02   (block9 reg=value, hex)
BLK = {"0": 0xCF009800, "9": 0xCF01F400}
def addr_of(k):                      # "20" -> block9 reg 0x20 ;  "0.0B" -> block0 reg 0x0B
    b, _, r = k.rpartition(".")
    return BLK[b or "9"] + int(r, 16) * 4
def parse(c):
    return (c, [(addr_of(a), int(v, 16)) for a, v in (kv.split("=") for kv in c.split(","))])
CONFIGS = [parse(c) for c in sys.argv[3:]] or [parse(c) for c in ("20=80", "20=82")]
PERIOD, N = 20.0, 4
NAMES = ["V 120/136", "H 120/136", "V 100/156", "H 100/156"]
HERE = os.path.dirname(os.path.abspath(__file__))

s = serial.Serial(PORT, 115200, bytesize=8, parity="N", stopbits=1, timeout=0.03)
log = open(os.path.join(HERE, "modes2_log.txt"), "a", encoding="utf-8")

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
        s.reset_input_buffer()
        s.write(f"mdw 0x{addr:08X} 1".encode() + b"\r")
        for ln in drain_until("mdw OK.").upper().splitlines():
            j = ln.find(base)
            if j < 0: continue
            k = ln.find(":", j)
            if k < 0: continue
            t = re.findall(r'[0-9A-F]{8}', ln[k+1:])
            if t: return int(t[0], 16)
    return None

def wr(addr, val):
    s.reset_input_buffer()
    s.write(f"wmem 0x{addr:08X} 0x{val:X}".encode() + b"\r")
    drain_until("wmem OK.", 0.5)

def phase():
    t = time.time()
    return int(t // PERIOD) % N, t % PERIOD

s.write(b"\r"); drain_until("MDBG", 0.4)
touched = sorted({a for _, cfg in CONFIGS for a, _ in cfg})
orig = {a: rd(a) for a in touched}
if any(v is None for v in orig.values()):
    print("Cannot read registers -- check wires"); sys.exit(1)
log.write(f"\n===== modes2 {time.strftime('%Y-%m-%d %H:%M:%S')} orig=" +
          " ".join(f"{a:08X}:{v:02X}" for a, v in orig.items()) + " =====\n")
data, fails = {}, {}
t_end = time.time() + SECS
try:
    while time.time() < t_end:
        for label, cfg in CONFIGS:
            ok = True
            full = dict(orig); full.update(dict(cfg))   # regs a config doesn't name go back to their start value
            for a, v in full.items():
                wr(a, v)
            for a, v in full.items():
                if rd(a) != v: ok = False
            if not ok:
                fails[label] = fails.get(label, 0) + 1; log.write(f"{label}: write did not hold\n"); continue
            time.sleep(0.5)
            for _ in range(3):
                i0, p0 = phase(); m = rd(MET); i1, _ = phase()
                if m is None or i0 != i1 or p0 < 1.0: continue
                data.setdefault((i0, label), []).append(m)
                log.write(f"{time.time():.2f} p{i0} {label} {m}\n")
except KeyboardInterrupt:
    print("INTERRUPTED")
finally:
    for a, v in orig.items(): wr(a, v)
    print("restored: " + "  ".join(f"0x{a:08X}=0x{rd(a):02X}" for a in orig))
    s.close(); log.close()

def mean(p, label):
    v = data.get((p, label)); return st.mean(v) if v else None
print(f"\nD004 0x40 (M) by config and pattern   (configs that failed to hold: {fails or 'none'})")
print(f"{'config':20s}" + "".join(f"{n:>12s}" for n in NAMES))
for label, _ in CONFIGS:
    print(f"{label:20s}" + "".join(f"{mean(p, label)/1e6:12.1f}" if mean(p, label) else f"{'-':>12s}" for p in range(N)))
print("\nV/H per config (V and H under the SAME config; 1.00 = true nearest-neighbour):")
for label, _ in CONFIGS:
    out = []
    for pv, ph in ((0, 1), (2, 3)):
        v = mean(pv, label); h = mean(ph, label)
        out.append(f"{NAMES[pv][2:]}: {v/h:.3f}" if v and h else f"{NAMES[pv][2:]}: -")
    print(f"  {label}: " + "   ".join(out))
