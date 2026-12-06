#!/usr/bin/env python3
# Characterise the D004 statistics engine: flat full-screen grey g (0..255) -> D004 words.
# Optional config writes (e.g. global stat regs) applied before the sweep and restored after.
# Usage: py uart_histo.py COMx step [addr=val ...]   (addr/val hex, e.g. CF009804=B0)
import os, sys, time, re, serial
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import patctl
PORT, STEP = sys.argv[1], int(sys.argv[2])
CFG = [(int(a, 16), int(v, 16)) for a, v in (x.split("=") for x in sys.argv[3:])]
WORDS = [0xD0040040, 0xD0040044, 0xD00400D0, 0xD00400CC, 0xD00400A8, 0xD00400B8, 0xD004003C, 0xD0040010]
HERE = os.path.dirname(os.path.abspath(__file__))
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
def wr(addr, val):
    s.reset_input_buffer(); s.write(f"wmem 0x{addr:08X} 0x{val:X}".encode() + b"\r"); drain_until("wmem OK.", 0.5)

s.write(b"\r"); drain_until("MDBG", 0.4)
orig = {a: rd(a) for a, _ in CFG}
tag = "default" if not CFG else ",".join(f"{a:X}={v:X}" for a, v in CFG)
out = open(os.path.join(HERE, "histo_log.txt"), "a", encoding="utf-8")
out.write(f"\n===== histo {time.strftime('%H:%M:%S')} cfg={tag} step={STEP}\n" +
          "g    " + " ".join(f"{w & 0xFFF:>10X}" for w in WORDS) + "\n")
try:
    for a, v in CFG: wr(a, v)
    for g in list(range(0, 256, STEP)) + ([255] if 255 % STEP else []):
        patctl.show("flat", g, g, settle=0.3)
        vals = [rd(w) for w in WORDS]
        line = f"{g:3d}  " + " ".join(f"{(v if v is not None else -1):>10d}" for v in vals)
        print(line, flush=True); out.write(line + "\n")
finally:
    for a, v in orig.items(): wr(a, v)
    patctl.show("v", 120, 136, settle=0); s.close(); out.close()
