#!/usr/bin/env python3
# BLIND block9 single-bit sweep, judged by D004's mid-tone counter (0xD0040040).
# OWNER-APPROVED WRITES ONLY. Each bit is flipped, hold-checked, measured, then RESTORED.
# Screen must show sweep.html fullscreen in Boost (90% 1px V-lines + 10% grey128 band).
#   baseline (bilinear blur) ~176M ; nearest-neighbour ~19M (grey band only) ; blank ~0
# Usage:  py uart_b9blind.py COMx [start_test] [end_test]
import os, sys, time, re, serial, statistics as st

PORT  = sys.argv[1] if len(sys.argv) > 1 else "COM4"
START = int(sys.argv[2]) if len(sys.argv) > 2 else 1
END   = int(sys.argv[3]) if len(sys.argv) > 3 else 10**9
B9, MET = 0xCF01F400, 0xD0040040
HERE  = os.path.dirname(os.path.abspath(__file__))
REGS  = [0x20, 0x50, 0x51, 0x55, 0x5F, 0x62, 0x6E, 0x6F, 0x7A, 0x83, 0x88, 0x8F, 0x99, 0xBE, 0xC4, 0xCF]
TESTS = [(r, b) for r in REGS for b in range(8)]

s = serial.Serial(PORT, 115200, bytesize=8, parity="N", stopbits=1, timeout=0.03)
log = open(os.path.join(HERE, "b9blind_log.txt"), "a", encoding="utf-8")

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

def metric(n=3):
    v = [x for x in (rd(MET) for _ in range(n)) if x is not None]
    return st.mean(v) if v else None

def logp(m):
    print(m); log.write(m + "\n"); log.flush()

s.write(b"\r"); drain_until("MDBG", 0.4)
base = metric(4)
if not base:
    print("Cannot read D004 metric -- check wires / screen"); sys.exit(1)
logp(f"\n===== blind sweep {time.strftime('%Y-%m-%d %H:%M:%S')} start={START} end={END} baseline={base/1e6:.1f}M =====")
flags, cur = [], None
try:
    for n, (reg, bit) in enumerate(TESTS, 1):
        if n < START: continue
        if n > END: break
        addr = B9 + reg * 4
        orig = rd(addr)
        if orig is None:
            logp(f"T{n:3d}: READ FAIL (wires?) -- stopping"); break
        new = orig ^ (1 << bit)
        cur = (addr, orig)
        wr(addr, new); time.sleep(0.15)
        got = rd(addr)
        if got != new:
            wr(addr, orig); cur = None
            logp(f"T{n:3d} reg 0x{reg:02X} b{bit} {orig:02X}->{new:02X}  NOT HELD (enforced)")
            continue
        time.sleep(0.35)                       # let a few frames through
        m = metric(3)
        wr(addr, orig); back = rd(addr); cur = None
        time.sleep(0.3)
        nb = metric(2)                         # refresh baseline after restore
        if nb: base = 0.7 * base + 0.3 * nb
        r = (m / base) if (m is not None and base) else None
        tag = ""
        if r is None: tag = "  <-- NO METRIC"
        elif r < 0.35: tag = "  <-- *** BIG DROP (crisp or blank?) ***"
        elif r < 0.8 or r > 1.25: tag = "  <-- changed"
        if back != orig: tag += f"  !! RESTORE MISMATCH (read {back})"
        if tag: flags.append((n, reg, bit, r))
        logp(f"T{n:3d} reg 0x{reg:02X} b{bit} {orig:02X}->{new:02X}  held  metric={m/1e6 if m else 0:7.1f}M  ratio={r if r else 0:5.2f}{tag}")
except KeyboardInterrupt:
    logp("INTERRUPTED")
finally:
    if cur:
        wr(*cur); logp(f"emergency restore 0x{cur[0]:08X} <- {cur[1]:02X}")
    s.close()
    logp("\nFLAGGED: " + (", ".join(f"T{n}(0x{r:02X} b{b} ratio {x if x else 0:.2f})" for n, r, b, x in flags) or "none"))
    log.close()
