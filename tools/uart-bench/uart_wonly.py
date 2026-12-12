#!/usr/bin/env python3
# Probe WRITE-ONLY candidates (registers whose readback never reflects writes): write a single bit,
# measure the picture (V 120/136 lines; if changed also H lines), restore the value it read, check the baseline.
# Self-heals via modebounce.ps1 if the baseline does not come back.  Usage: py uart_wonly.py COMx base_hex regs
import os, sys, time, re, serial, subprocess, statistics as st
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import patctl
PORT, BASE = sys.argv[1], int(sys.argv[2], 16)
def parse_regs(spec):
    out = []
    for part in spec.split(","):
        a, _, b = part.partition("-"); out += list(range(int(a, 16), int(b or a, 16) + 1))
    return out
REGS = parse_regs(sys.argv[3])
MET = 0xD0040040
HERE = os.path.dirname(os.path.abspath(__file__))
s = serial.Serial(PORT, 115200, timeout=0.03)
log = open(os.path.join(HERE, "wonly_log.txt"), "a", encoding="utf-8")
def logp(m): print(m, flush=True); log.write(m + "\n"); log.flush()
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
def recover():
    logp("   recovering: refresh-rate bounce ...")
    subprocess.run(["pwsh", "-NoProfile", "-File", os.path.join(HERE, "modebounce.ps1"), "240", "4"], capture_output=True, timeout=60)
    time.sleep(5)
    if not patctl.show("v", 120, 136): return False
    s.write(b"\r"); drain_until("MDBG", 0.5)
    nb = metric(4); ok = bool(nb) and abs(nb / base0 - 1) < 0.05
    logp(f"   recovery {'OK' if ok else 'FAILED'}: {nb/1e6 if nb else 0:.1f}M"); return ok

if not patctl.show("v", 120, 136):
    s.close(); log.close(); sys.exit("V pattern not acknowledged")
s.write(b"\r"); drain_until("MDBG", 0.4)
base0 = metric(4)
if not base0:
    s.close(); log.close(); sys.exit("Missing or zero baseline")
logp(f"\n===== write-only probe base 0x{BASE:08X} {time.strftime('%H:%M:%S')} baseline {base0/1e6:.1f}M regs {sys.argv[3]} =====")
hits = []
cur = None
try:
    for reg in REGS:
        addr = BASE + reg * 4
        orig = rd(addr)
        if orig is None:
            logp(f"reg 0x{reg:02X}: missing original value -- stopping")
            break
        for bit in range(8):
            cur = (addr, orig)
            wr(addr, orig ^ (1 << bit)); time.sleep(0.4)
            m = metric(3)
            info = ""
            if m is not None and abs(m / base0 - 1) > 0.03:
                if not patctl.show("h", 120, 136):
                    raise RuntimeError("H pattern not acknowledged")
                mh = metric(3)
                wr(addr, orig); time.sleep(0.4); mh0 = metric(3)
                if not patctl.show("v", 120, 136):
                    raise RuntimeError("V pattern not acknowledged")
                if mh and mh0: info = f"  H {mh0/1e6:.1f}->{mh/1e6:.1f}M  V/H {m/mh:.3f}"
                hits.append((reg, bit, m))
            wr(addr, orig); time.sleep(0.3)
            if rd(addr) != orig:
                raise RuntimeError(f"Unverified restore at {addr:#x}")
            cur = None
            nb = metric(2)
            if m is None or nb is None:
                raise RuntimeError("Missing metric")
            logp(f"reg 0x{reg:02X}={orig:02X} b{bit}:{m/1e6:7.1f}M ({m/base0:5.2f}){info}  after restore: {nb/1e6:.1f}M")
            if abs(nb / base0 - 1) > 0.05:
                logp(f"   baseline changed after restoring 0x{reg:02X}")
                if not recover(): logp("   -- stopping"); raise KeyboardInterrupt
                break                                   # skip rest of this reg
except KeyboardInterrupt:
    logp("STOPPED")
finally:
    if cur is not None:
        wr(*cur)
    s.close()
    logp("HITS: " + (", ".join(f"0x{r:02X} b{b} {m/1e6:.1f}M" for r, b, m in hits) or "none")); log.close()
