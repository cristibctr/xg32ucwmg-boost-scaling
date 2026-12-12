#!/usr/bin/env python3
# Automated config comparison: the script itself switches the on-screen pattern (patsrv.py + screen.html)
# and measures D004 0x40 for every (pattern, config). V and H are measured under the SAME config.
# OWNER-APPROVED WRITES ONLY. Every touched register is restored to its start value at the end / on error.
# Usage:  py uart_cmp.py COMx ROUNDS cfg [cfg ...]
#   cfg = comma list of reg=val (hex). "20=82" = block9 reg 0x20 ; "0.0B=0C" = block0 reg 0x0B.
#   Registers a config does not name are put back to their start value for that config.
import os, sys, time, re, serial, statistics as st
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import patctl

PORT, ROUNDS, CFGS = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
MET = 0xD0040040
SETTLE = float(os.environ.get('CMP_SETTLE', '0.15'))
BLK = {"0": 0xCF009800, "9": 0xCF01F400}
_pairs = os.environ.get("CMP_PAIRS", "120/136,100/156,0/255")
PATS = [(o, int(p.split("/")[0]), int(p.split("/")[1])) for p in _pairs.split(",") for o in ("v", "h")]
HERE = os.path.dirname(os.path.abspath(__file__))

def addr_of(k):
    if len(k) == 8: return int(k, 16)          # absolute 32-bit address
    b, _, r = k.rpartition(".")
    return BLK[b or "9"] + int(r, 16) * 4
def parse(c):
    return (c, {addr_of(a): int(v, 16) for a, v in (kv.split("=") for kv in c.split(","))})
CONFIGS = [parse(c) for c in CFGS]

s = serial.Serial(PORT, 115200, bytesize=8, parity="N", stopbits=1, timeout=0.03)
log = open(os.path.join(HERE, "cmp_log.txt"), "a", encoding="utf-8")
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

if not patctl.page_alive():
    print("Pattern page not responding -- open http://127.0.0.1:8765/ fullscreen (F11) on the monitor"); sys.exit(1)
s.write(b"\r"); drain_until("MDBG", 0.4)
touched = sorted({a for _, cfg in CONFIGS for a in cfg})
orig = {a: rd(a) for a in touched}
if any(v is None for v in orig.values()):
    print("Cannot read registers -- check wires"); sys.exit(1)
logp(f"\n===== cmp {time.strftime('%Y-%m-%d %H:%M:%S')} rounds={ROUNDS} orig=" +
     " ".join(f"{a:08X}:{v:02X}" for a, v in orig.items()) + " =====")
data, fails = {}, {}
try:
    for rnd in range(ROUNDS):
        for p in PATS:
            if not patctl.show(*p):
                logp(f"pattern {p} not acknowledged by page -- stopping"); raise KeyboardInterrupt
            for label, cfg in CONFIGS:
                full = dict(orig); full.update(cfg)
                for a, v in full.items(): wr(a, v)
                if any(rd(a) != v for a, v in full.items()):
                    fails[label] = fails.get(label, 0) + 1; continue
                time.sleep(SETTLE)
                m = metric(3)
                if m is not None:
                    data.setdefault((p, label), []).append(m)
                    log.write(f"r{rnd} {p} {label} {m}\n")
            for a, v in orig.items(): wr(a, v)
except KeyboardInterrupt:
    logp("INTERRUPTED")
finally:
    for a, v in orig.items():
        for _ in range(4):
            wr(a, v)
            if rd(a) == v: break
    logp("restored: " + "  ".join(f"0x{a:08X}=0x{rd(a):02X}" for a in orig))
    patctl.show("v", 120, 136, settle=0)
    s.close()

def mean(p, label):
    v = data.get((p, label)); return st.mean(v) if v else None
names = [f"{o.upper()} {a}/{b}" for o, a, b in PATS]
logp(f"\nD004 0x40 (M) by config and pattern   (configs that failed to hold: {fails or 'none'})")
logp(f"{'config':24s}" + "".join(f"{n:>11s}" for n in names))
for label, _ in CONFIGS:
    logp(f"{label:24s}" + "".join(f"{mean(p, label)/1e6:11.1f}" if mean(p, label) is not None else f"{'-':>11s}" for p in PATS))
logp("\nV/H under the SAME config (1.00 = matching counters; check H against the reference):")
for label, _ in CONFIGS:
    out = []
    for i in range(0, len(PATS), 2):
        v, h = mean(PATS[i], label), mean(PATS[i + 1], label)
        out.append(f"{PATS[i][1]}/{PATS[i][2]}: {v/h:.3f}" if v is not None and h else f"{PATS[i][1]}/{PATS[i][2]}: -")
    logp(f"  {label:22s} " + "   ".join(out))
log.close()
