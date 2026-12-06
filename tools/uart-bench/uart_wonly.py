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
    time.sleep(5); patctl.show("v", 120, 136); s.write(b"\r"); drain_until("MDBG", 0.5)
    nb = metric(4); ok = bool(nb) and abs(nb / base0 - 1) < 0.05
    logp(f"   recovery {'OK' if ok else 'FAILED'}: {nb/1e6 if nb else 0:.1f}M"); return ok

if not patctl.page_alive(): print("pattern page not open"); sys.exit(1)
patctl.show("v", 120, 136)
s.write(b"\r"); drain_until("MDBG", 0.4)
base0 = metric(4)
logp(f"\n===== write-only probe base 0x{BASE:08X} {time.strftime('%H:%M:%S')} baseline {base0/1e6:.1f}M regs {sys.argv[3]} =====")
hits = []
try:
    for reg in REGS:
        addr = BASE + reg * 4
        orig = rd(addr) or 0                            # restore to what it read, not 0
        for bit in range(8):
            wr(addr, orig ^ (1 << bit)); time.sleep(0.4)
            m = metric(3)
            info = ""
            if m is not None and abs(m / base0 - 1) > 0.03:
                patctl.show("h", 120, 136); mh = metric(3)
                wr(addr, orig); time.sleep(0.4); mh0 = metric(3)
                wr(addr, orig ^ (1 << bit)); patctl.show("v", 120, 136)
                if mh and mh0: info = f"  H {mh0/1e6:.1f}->{mh/1e6:.1f}M  V/H {m/mh:.3f}"
                hits.append((reg, bit, m))
            wr(addr, orig); time.sleep(0.3)
            nb = metric(2)
            logp(f"reg 0x{reg:02X}={orig:02X} b{bit}:{m/1e6 if m else 0:7.1f}M ({(m or 0)/base0:5.2f}){info}  after 0: {nb/1e6 if nb else 0:.1f}M")
            if nb and abs(nb / base0 - 1) > 0.05:
                logp(f"   baseline not back after writing 0 to 0x{reg:02X}")
                if not recover(): logp("   -- stopping"); raise KeyboardInterrupt
                break                                   # skip rest of this reg
except KeyboardInterrupt:
    logp("STOPPED")
finally:
    s.close()
    logp("HITS: " + (", ".join(f"0x{r:02X} b{b} {m/1e6:.1f}M" for r, b, m in hits) or "none")); log.close()
