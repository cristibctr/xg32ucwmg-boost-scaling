#!/usr/bin/env python3
# Soft-detail scaler sweep, judged by D004's content counter (0xD0040040).
# Screen: vpat.html fullscreen in Boost (static 1px VERTICAL lines 120/136 = faint detail).
#   With 0x20=0x82 (now) this reads ~182M; true nearest-neighbour should read like the
#   horizontal-lines reference ~222M (horizontal filters cannot touch horizontal lines).
# Each bit of block9 reg 0x20 and of neighbours 0x21..0x2F is flipped, hold-checked,
# measured, then restored. A failed hold check can also mean a staged byte.
# OWNER-APPROVED WRITES ONLY.   Usage:  py uart_b9soft.py COMx [start_test] [end_test] [regs e.g. 00-17,30-4B] [block base hex, default CF01F400]
import os, sys, time, re, serial, statistics as st

PORT  = sys.argv[1] if len(sys.argv) > 1 else "COM4"
START = int(sys.argv[2]) if len(sys.argv) > 2 else 1
END   = int(sys.argv[3]) if len(sys.argv) > 3 else 10**9
B9, MET = 0xCF01F400, 0xD0040040
NN_TARGET = 221.7e6
HERE  = os.path.dirname(os.path.abspath(__file__))
def parse_regs(spec):
    out = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a, 16), int(b or a, 16) + 1))
    return out
REGS  = parse_regs(sys.argv[4]) if len(sys.argv) > 4 else list(range(0x20, 0x30))
BASE  = int(sys.argv[5], 16) if len(sys.argv) > 5 else B9     # block base, e.g. CF009800 = block0
TESTS = [(r, b) for r in REGS for b in range(8)]

s = serial.Serial(PORT, 115200, bytesize=8, parity="N", stopbits=1, timeout=0.03)
log = open(os.path.join(HERE, "b9soft_log.txt"), "a", encoding="utf-8")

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

def restore(addr, orig):
    for _ in range(4):
        wr(addr, orig); time.sleep(0.05)
        if rd(addr) == orig: return True
    return False

sys.path.insert(0, HERE)
try:
    import patctl
    AUTO = patctl.page_alive()
except Exception:
    AUTO = False
if AUTO and not patctl.show("v", 120, 136):
    s.close(); log.close(); sys.exit("V pattern not acknowledged")
s.write(b"\r"); drain_until("MDBG", 0.4)
start20 = rd(B9 + 0x20 * 4)
base = metric(4)
if not base or start20 is None:
    print("Cannot read registers / metric -- check wires and that vpat.html is fullscreen"); sys.exit(1)
if not (165e6 < base < 200e6):
    print(f"Baseline {base/1e6:.1f}M is not ~182M -- is vpat.html fullscreen at 100% zoom in Boost? aborting"); sys.exit(1)
if start20 != 0x82:
    print(f"WARNING: reg 0x20 = 0x{start20:02X} (expected 0x82 -- monitor was power-cycled?)")
logp(f"\n===== soft sweep {time.strftime('%Y-%m-%d %H:%M:%S')} start={START} end={END} "
     f"reg20=0x{start20:02X} baseline={base/1e6:.1f}M (NN target {NN_TARGET/1e6:.1f}M) =====")
snap = {r: rd(BASE + r * 4) for r in REGS}
time.sleep(1.0)
snap2 = {r: rd(BASE + r * 4) for r in REGS}
live = {r for r in REGS if snap[r] is None or snap[r] != snap2[r]}
logp(f"block 0x{BASE:08X} regs {REGS[0]:02X}..{REGS[-1]:02X}: " + " ".join(f"{snap[r]:02X}" if snap[r] is not None else "??" for r in REGS)
     + ("   live/unreadable (skipped): " + " ".join(f"0x{r:02X}" for r in sorted(live)) if live else ""))
flags, cur = [], None
base0 = base
import subprocess
def recover(why):
    """Self-heal: bounce the PC refresh rate so the monitor re-runs its mode setup, then re-check baseline."""
    logp(f"   recovering ({why}): refresh-rate bounce ...")
    subprocess.run(["pwsh", "-NoProfile", "-File", os.path.join(HERE, "modebounce.ps1"), "240", "4"],
                   capture_output=True, timeout=60)
    time.sleep(5)
    if AUTO and not patctl.show("v", 120, 136):
        return False
    s.write(b"\r"); drain_until("MDBG", 0.5)
    nb = metric(4)
    ok = bool(nb) and abs(nb / base0 - 1) < 0.05
    logp(f"   recovery {'OK' if ok else 'FAILED'}: baseline {nb/1e6 if nb else 0:.1f}M (start {base0/1e6:.1f}M)")
    return ok
try:
    for n, (reg, bit) in enumerate(TESTS, 1):
        if n < START: continue
        if n > END: break
        if reg in live: continue
        addr = BASE + reg * 4
        orig = rd(addr)
        for _ in range(5):
            if orig is not None: break
            time.sleep(1.0); s.write(b"\r"); drain_until("MDBG", 0.5); orig = rd(addr)
        if orig is None:
            logp(f"T{n:3d}: READ FAIL (wires?) -- stopping"); break
        new = orig ^ (1 << bit)
        cur = (addr, orig)
        wr(addr, new); time.sleep(0.15)
        got = rd(addr)
        if got != new:
            # The next register may commit a pending low byte. Reading the
            # old value does not cancel that pending write (see audit_boost.py).
            if not restore(addr, orig):
                logp(f"T{n:3d} reg 0x{reg:02X}: RESTORE FAILED after unheld write")
                break
            cur = None
            if got is None:
                logp(f"T{n:3d} reg 0x{reg:02X}: missing readback -- stopping")
                break
            logp(f"T{n:3d} reg 0x{reg:02X} b{bit} {orig:02X}->{new:02X}  not held")
            continue
        time.sleep(0.35)
        m = metric(3)
        hinfo = ""
        if AUTO and m is not None and base and abs(m / base - 1) > 0.03:
            # in-sweep verification: same bit on HORIZONTAL lines (a pure H-filter cannot change them)
            if not patctl.show("h", 120, 136):
                raise RuntimeError("H pattern not acknowledged")
            mh_set = metric(3)
            if not restore(addr, orig):
                raise RuntimeError(f"Unverified H reference at {addr:#x}")
            time.sleep(0.25); mh_base = metric(3)
            if not patctl.show("v", 120, 136):
                raise RuntimeError("V pattern not acknowledged")
            time.sleep(0.1)
            if mh_set is not None and mh_base:
                dh = mh_set / mh_base
                ratio = f"{m/mh_set:.3f}" if mh_set else "undefined"
                hinfo = f"  H:{mh_base/1e6:.1f}->{mh_set/1e6:.1f}M (x{dh:.3f})  V/H={ratio}"
                if abs(dh - 1) < 0.03: hinfo += "  <== H within 3% of reference"
        if not restore(addr, orig):
            logp(f"T{n:3d} reg 0x{reg:02X} b{bit}: RESTORE FAILED")
            break
        cur = None
        time.sleep(0.3)
        nb = metric(2)
        if nb is None:
            logp(f"T{n:3d} missing baseline after restore -- stopping")
            break
        base = 0.7 * base + 0.3 * nb
        if abs(nb / base0 - 1) > 0.05:
            logp(f"T{n:3d} reg 0x{reg:02X} b{bit}: baseline drifted {base0/1e6:.1f}->{nb/1e6:.1f}M after restore")
            if recover("baseline drift"):
                live.add(reg); base = base0; continue      # skip the rest of this (state-latching) register
            logp("   -- stopping"); break
        r = (m / base) if (m is not None and base) else None
        toward = ((m - base) / (NN_TARGET - base)) if (m is not None and NN_TARGET != base) else None
        tag = ""
        if r is None: tag = "  <-- NO METRIC"
        elif abs(m - NN_TARGET) < 0.03 * NN_TARGET: tag = "  <-- *** NN-LIKE (verify with V/H) ***"
        elif r < 0.97 or r > 1.03: tag = "  <-- changed (verify; reading is not monotonic in sharpness)"
        if tag: flags.append((n, reg, bit, r, toward))
        logp(f"T{n:3d} reg 0x{reg:02X} b{bit} {orig:02X}->{new:02X}  held  metric={m/1e6 if m else 0:7.1f}M  "
             f"ratio={r if r else 0:5.2f}  toNN={toward if toward is not None else 0:+5.2f}{tag}{hinfo}")
        if n % 16 == 0:
            now20 = rd(B9 + 0x20 * 4)
            if now20 != start20:
                logp(f"!! block9 0x20 changed 0x{start20:02X}->0x{now20}: monitor re-initialised (mode change?) -- stopping"); break
except KeyboardInterrupt:
    logp("INTERRUPTED")
finally:
    if cur:
        wr(*cur); logp(f"emergency restore 0x{cur[0]:08X} <- {cur[1]:02X}")
    end_snap = {r: rd(BASE + r * 4) for r in REGS}
    diff = [f"0x{r:02X}:{snap[r]:02X}->{end_snap[r]:02X}" for r in REGS
            if snap[r] is not None and end_snap[r] is not None and snap[r] != end_snap[r]]
    missing = [f"0x{r:02X}" for r in REGS if snap[r] is None or end_snap[r] is None]
    logp("end-state check: " + ("readable bytes match" if not diff else "DIFFERS " + " ".join(diff)))
    if missing: logp("Unverified bytes: " + " ".join(missing))
    s.close()
    logp("\nFLAGGED: " + (", ".join(f"T{n}(0x{r:02X} b{b} ratio {x if x else 0:.2f} toNN {t if t is not None else 0:+.2f})"
                                     for n, r, b, x, t in flags) or "none"))
    log.close()
