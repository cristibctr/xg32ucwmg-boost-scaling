#!/usr/bin/env python3
# READ-ONLY: use D004 (image-statistics engine) as a light meter.
# Samples D004 while calib.html cycles patterns on the PC clock (idx = floor(ms/PERIOD) % N),
# then prints per-pattern means for every D004 word that responds to content.
# Usage:  py uart_d004meter.py COMx [seconds] [set]     set = calib (calib.html, default) | vh (calib_vh.html)
import os, sys, time, re, serial, statistics as st

PORT   = sys.argv[1] if len(sys.argv) > 1 else "COM4"
SECS   = float(sys.argv[2]) if len(sys.argv) > 2 else 60
SET    = sys.argv[3] if len(sys.argv) > 3 else "calib"
PERIOD = 4.0
if SET == "vh":
    NAMES = ["V 0/255", "H 0/255", "V 64/192", "H 64/192", "V 100/156", "H 100/156", "V 120/136", "H 120/136"]
elif SET == "leak":
    NAMES = ["V 0/255", "H 0/255", "V 100/156", "H 100/156", "V 120/136", "H 120/136",
             "flat 3", "flat 8", "flat 16", "flat 247", "flat 252"]
else:
    NAMES = ["black", "white", "grey128", "grey186(~50%L)", "grey146(~29%L)", "Vlines1px", "Hlines1px"]
N      = len(NAMES)
RANGES = [(0xD0040000, 0x14), (0xD00400C0, 0x08)]
HERE   = os.path.dirname(os.path.abspath(__file__))

s = serial.Serial(PORT, 115200, bytesize=8, parity="N", stopbits=1, timeout=0.05)
row_re = re.compile(r'([0-9A-Fa-f]{8})\s*:\s*(.*)')
log = open(os.path.join(HERE, "d004meter_log.txt"), "w", encoding="utf-8")

def drain_until(marker="mdw OK.", maxsec=2.0):
    buf = ""; t0 = time.time()
    while time.time() - t0 < maxsec:
        d = s.read(4096)
        if d: buf += d.decode("latin-1", errors="replace")
        if marker in buf: break
    return buf

def sample():
    got = {}
    for base, count in RANGES:
        s.reset_input_buffer()
        s.write(f"mdw 0x{base:08X} 0x{count:X}".encode() + b"\r")
        for ln in drain_until().splitlines():
            m = row_re.search(ln.strip())
            if not m: continue
            ra = int(m.group(1), 16)
            toks = re.findall(r'[0-9A-Fa-f]{8}', m.group(2))
            if len(toks) != 4: continue
            for i, t in enumerate(toks):
                a = ra + i * 4
                if base <= a < base + count * 4: got[a] = int(t, 16)
    return got

def phase():
    t = time.time()
    return int(t // PERIOD) % N, (t % PERIOD)

s.write(b"\r"); drain_until(maxsec=0.4)
data = {}          # (addr, pattern) -> [values]
t_end = time.time() + SECS
nsamp = 0
while time.time() < t_end:
    idx0, ph0 = phase()
    vals = sample()
    idx1, ph1 = phase()
    # keep only samples taken wholly inside one pattern, >0.8s after its start
    if idx0 != idx1 or ph0 < 0.8 or not vals:
        continue
    nsamp += 1
    log.write(f"{time.time():.2f} p{idx0} " + " ".join(f"{a:08X}={v:08X}" for a, v in sorted(vals.items())) + "\n")
    for a, v in vals.items():
        data.setdefault((a, idx0), []).append(v)
s.close(); log.close()

addrs = sorted({a for a, _ in data})
print(f"{nsamp} clean samples\n")
hdr = f"{'addr':10s} " + " ".join(f"{n:>15s}" for n in NAMES)
print(hdr); print("-" * len(hdr))
for a in addrs:
    means = []
    for p in range(N):
        v = data.get((a, p))
        means.append(st.mean(v) if v else None)
    present = [m for m in means if m is not None]
    if len(present) < 2 or max(present) == min(present):
        continue                       # constant word: ignore
    cells = " ".join(f"{m:15.0f}" if m is not None else f"{'-':>15s}" for m in means)
    print(f"0x{a:08X} {cells}")
print("\n(only D004 words whose per-pattern mean varies are shown; raw samples in d004meter_log.txt)")

if SET == "leak":
    print("\nD004 sensitivity to near-black / near-white (0xD0040040, whole screen at that code):")
    for k in range(6, N):
        v = data.get((0xD0040040, k))
        print(f"  {NAMES[k]:>9s}: {st.mean(v)/1e6:8.1f}M" if v else f"  {NAMES[k]:>9s}: missing")
if SET in ("vh", "leak"):
    print("\nV-vs-H verdict on 0xD0040040 (nearest-neighbour => V == H in every pair):")
    for k in range(0, 6 if SET == "leak" else N, 2):
        v = data.get((0xD0040040, k)); h = data.get((0xD0040040, k + 1))
        if not v or not h:
            print(f"  {NAMES[k][2:]:>8s}: missing samples"); continue
        mv, mh = st.mean(v), st.mean(h)
        if max(mv, mh) < 1e6:
            verdict = "MATCH (both ~0)"
        else:
            r = mv / mh if mh else float("inf")
            verdict = "MATCH" if 0.95 <= r <= 1.05 else "MISMATCH -> V path is altering pixel values"
            verdict += f"  (V/H = {r:.3f})"
        print(f"  {NAMES[k][2:]:>8s}: V={mv/1e6:8.1f}M  H={mh/1e6:8.1f}M  {verdict}")
