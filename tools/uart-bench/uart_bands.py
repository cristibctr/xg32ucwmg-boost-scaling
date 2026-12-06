#!/usr/bin/env python3
# Read-only: is the horizontal blur the same across the screen? Shows V and H 1px lines in each tenth of the
# screen (rest black) and compares V/H per tenth. A constant-phase scaler gives the same V/H everywhere;
# an "align-corners" step ((src-1)/(dst-1)) drifts phase across the line -> V/H varies left->centre->right.
# Usage: py uart_bands.py COMx [a/b=120/136] [rounds=2]
import os, sys, time, re, serial, statistics as st
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import patctl
PORT = sys.argv[1]
A, B = (int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "120/136").split("/"))
ROUNDS = int(sys.argv[3]) if len(sys.argv) > 3 else 2
s = serial.Serial(PORT, 115200, timeout=0.03)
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
def metric(n=4):
    v = [x for x in (rd(0xD0040040) for _ in range(n)) if x is not None]
    return st.mean(v) if v else None
s.write(b"\r"); drain_until("MDBG", 0.4)
res = {}
for r in range(ROUNDS):
    for band in range(10):
        for o in ("v", "h"):
            patctl.show(f"{o}{band}", A, B, settle=0.5)
            res.setdefault((o, band), []).append(metric())
patctl.show("v", 120, 136, settle=0); s.close()
print(f"lines {A}/{B} per screen tenth (left -> right):")
for band in range(10):
    v, h = st.mean(res[("v", band)]), st.mean(res[("h", band)])
    print(f"  tenth {band}: V {v/1e6:7.2f}M  H {h/1e6:7.2f}M  V/H {v/h if h else 0:.3f}")
