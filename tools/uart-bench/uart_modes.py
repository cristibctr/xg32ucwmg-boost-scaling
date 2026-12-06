#!/usr/bin/env python3
# Scaler-mode comparison: cycles block9 reg 0x20 (0xCF01F480) through owner-approved values while
# calib_modes.html shows soft-grey V/H patterns on a 20 s clock; measures D004 0x40 per (pattern, mode).
# OWNER-APPROVED WRITES ONLY. Restores the starting value at the end / on Ctrl+C.
# Usage:  py uart_modes.py COMx [seconds] [val val ...]
import os, sys, time, re, serial, statistics as st

PORT   = sys.argv[1] if len(sys.argv) > 1 else "COM4"
SECS   = float(sys.argv[2]) if len(sys.argv) > 2 else 160
REG, MET = 0xCF01F480, 0xD0040040
VALUES = [int(x, 0) for x in sys.argv[3:]] or [0x80, 0x82, 0x88, 0xA0]
PERIOD, N = 20.0, 4
NAMES  = ["V 120/136", "H 120/136", "V 100/156", "H 100/156"]
HERE   = os.path.dirname(os.path.abspath(__file__))

s = serial.Serial(PORT, 115200, bytesize=8, parity="N", stopbits=1, timeout=0.03)
log = open(os.path.join(HERE, "modes_log.txt"), "a", encoding="utf-8")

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
start = rd(REG)
if start is None:
    print("Cannot read register -- check wires"); sys.exit(1)
log.write(f"\n===== modes {time.strftime('%Y-%m-%d %H:%M:%S')} start=0x{start:02X} =====\n")
data, bad = {}, 0
t_end = time.time() + SECS
try:
    while time.time() < t_end:
        for val in VALUES:
            wr(REG, val)
            if rd(REG) != val:
                bad += 1; log.write(f"write 0x{val:02X} did not hold\n"); continue
            time.sleep(0.5)
            for _ in range(3):
                i0, p0 = phase(); m = rd(MET); i1, _ = phase()
                if m is None or i0 != i1 or p0 < 1.0: continue
                data.setdefault((i0, val), []).append(m)
                log.write(f"{time.time():.2f} p{i0} v{val:02X} {m}\n")
except KeyboardInterrupt:
    print("INTERRUPTED")
finally:
    wr(REG, start); back = rd(REG)
    print(f"restored 0xCF01F480 -> 0x{back:02X}" if back is not None else "RESTORE READBACK FAILED")
    s.close(); log.close()

print(f"\nD004 0x40 (M) by scaler mode and pattern   (write failures: {bad})")
print(f"{'mode':6s}" + "".join(f"{n:>12s}" for n in NAMES))
for val in VALUES:
    row = f"0x{val:02X}  "
    for p in range(N):
        v = data.get((p, val))
        row += f"{st.mean(v)/1e6:12.1f}" if v else f"{'-':>12s}"
    print(row)

def mean(p, val):
    v = data.get((p, val)); return st.mean(v) if v else None
href = {p: [x for val in VALUES for x in data.get((p, val), [])] for p in (1, 3)}
print("\nH references (should be mode-independent):")
for p in (1, 3):
    per = [mean(p, v) for v in VALUES]
    print(f"  {NAMES[p]}: " + "  ".join(f"0x{v:02X}={m/1e6:.1f}M" if m else f"0x{v:02X}=-" for v, m in zip(VALUES, per)))
print("\nV/H per mode (V and H measured under the SAME mode; 1.00 = true nearest-neighbour):")
for val in VALUES:
    out = []
    for pv, ph in ((0, 1), (2, 3)):
        v = mean(pv, val); h = mean(ph, val)          # same-mode H reference
        out.append(f"{NAMES[pv][2:]}: {v/h:.3f}" if v and h else f"{NAMES[pv][2:]}: -")
    print(f"  0x{val:02X}: " + "   ".join(out))
