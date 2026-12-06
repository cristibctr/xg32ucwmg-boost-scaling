#!/usr/bin/env python3
# READ-ONLY dump #2: sanity check + full D004 block + per-mode enforcer table.
# Sends only `mdw` reads. Each range read twice & merged.
# Usage:  py uart_dump2.py COMx <label>      (label e.g. boost / 4k)
import os, sys, time, re, serial

PORT  = sys.argv[1] if len(sys.argv) > 1 else "COM4"
LABEL = sys.argv[2] if len(sys.argv) > 2 else "dump2"
SCR   = os.path.dirname(os.path.abspath(__file__))

DUMPS = [
    (0xCF01F480, 0x04),   # sanity: block9 reg0x20 should read 0x80
    (0xCF01F460, 0x08),   # block9 height/width (mode confirmation: width hi @0x46C = 0x07 Boost / 0x0F 4K)
    (0xD0040000, 0x80),   # D004 engine, full 0x000-0x1FF (ports 0x88/0xA0/0xA4/0xB0/0xB4, params 0x110-0x160)
    (0xA80328A8, 0x20),   # per-mode table the mode applier/enforcer reads (Plan B2)
]

s = serial.Serial(PORT, 115200, bytesize=8, parity="N", stopbits=1, timeout=0.1)
rawp = rf"{SCR}\dump2_{LABEL}_raw.log"
outp = rf"{SCR}\dump2_{LABEL}.txt"
raw = open(rawp, "w", encoding="utf-8", errors="replace")
row_re = re.compile(r'([0-9A-Fa-f]{8})\s*:\s*(.*)')

def drain_until(marker="mdw OK.", maxsec=4.0):
    buf = ""; t0 = time.time()
    while time.time() - t0 < maxsec:
        d = s.read(4096)
        if d: buf += d.decode("latin-1", errors="replace")
        if marker in buf and (time.time() - t0) > 0.3:
            break
    return buf

regmap = {}
def ingest(resp, base, count):
    lo, hi = base, base + count * 4
    for ln in resp.splitlines():
        m = row_re.search(ln.strip())
        if not m:
            continue
        rowaddr = int(m.group(1), 16)
        if rowaddr < (base & ~0xF) or rowaddr >= hi + 16:
            continue
        toks = re.findall(r'[0-9A-Fa-f]{8}', m.group(2))
        if rowaddr == (base & ~0xF) and base & 0xF and len(toks) < 4:
            # unaligned start: tokens fill from the requested column
            col = (base & 0xF) // 4
            for i, t in enumerate(toks):
                a = rowaddr + (col + i) * 4
                if lo <= a < hi: regmap[a] = t.upper()
            continue
        if len(toks) != 4:
            continue
        for i, t in enumerate(toks):
            a = rowaddr + i * 4
            if lo <= a < hi:
                regmap[a] = t.upper()

s.write(b"\r"); drain_until(maxsec=0.5)
for base, count in DUMPS:
    cmd = f"mdw 0x{base:08X} 0x{count:X}"
    for _ in range(2):
        s.reset_input_buffer()
        s.write(cmd.encode() + b"\r")
        resp = drain_until(maxsec=5.0)
        raw.write(f"\n>>> {cmd}\n{resp}")
        ingest(resp, base, count)
    got = sum(1 for a in regmap if base <= a < base + count * 4)
    print(f"{cmd:28s} -> {got}/{count} words")

out = open(outp, "w", encoding="utf-8", errors="replace")
out.write(f"===== dump2  label={LABEL}  {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
for a in sorted(regmap):
    out.write(f"0x{a:08X} = {regmap[a]}\n")
out.close(); raw.close(); s.close()

san = regmap.get(0xCF01F480)
wh  = regmap.get(0xCF01F46C)
print(f"\nSANITY 0xCF01F480 = {san}  ({'OK' if san == '00000080' else 'CHECK'})")
print(f"MODE   width-hi 0xCF01F46C = {wh}  (00000007=Boost, 0000000F=4K)")
print(f"Clean: {outp}\nRaw:   {rawp}\nTotal words: {len(regmap)}")
