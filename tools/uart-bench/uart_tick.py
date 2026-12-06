#!/usr/bin/env python3
# READ-ONLY "is it ticking?" check: reads ranges N times ~1s apart, reports words that change.
# Usage:  py uart_tick.py COMx [passes]
import sys, time, re, serial

PORT   = sys.argv[1] if len(sys.argv) > 1 else "COM4"
PASSES = int(sys.argv[2]) if len(sys.argv) > 2 else 5
RANGES = [(0xD0040000, 0x40), (0xD00400C0, 0x08), (0xD0040130, 0x04), (0xD0040160, 0x04)]

s = serial.Serial(PORT, 115200, bytesize=8, parity="N", stopbits=1, timeout=0.1)
row_re = re.compile(r'([0-9A-Fa-f]{8})\s*:\s*(.*)')

def drain_until(marker="mdw OK.", maxsec=4.0):
    buf = ""; t0 = time.time()
    while time.time() - t0 < maxsec:
        d = s.read(4096)
        if d: buf += d.decode("latin-1", errors="replace")
        if marker in buf and (time.time() - t0) > 0.3:
            break
    return buf

def read_range(base, count):
    got = {}
    for _ in range(2):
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
        if len(got) == count: break
    return got

s.write(b"\r"); drain_until(maxsec=0.5)
history = {}
for p in range(PASSES):
    t = time.time()
    for base, count in RANGES:
        for a, v in read_range(base, count).items():
            history.setdefault(a, []).append(v)
    print(f"pass {p+1}/{PASSES} done")
    time.sleep(max(0, 1.0 - (time.time() - t)))
s.close()

print("\nWords that CHANGED across passes (live counters/status):")
n = 0
for a in sorted(history):
    vals = history[a]
    if len(set(vals)) > 1:
        n += 1
        print(f"  0x{a:08X}: " + " ".join(f"{v:08X}" for v in vals))
print(f"{n} changing word(s); {len(history)} words read.")
