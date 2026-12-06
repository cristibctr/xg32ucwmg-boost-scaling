#!/usr/bin/env python3
# READ-ONLY full-range scaler dump. Dumps whole register blocks so a 4K-vs-Boost
# diff catches ANY changing register. Sends only `mdw` reads. Each dump read twice & merged.
# Usage:  py uart_dumpranges.py COM4 <label>
import os, sys, time, re, serial

PORT  = sys.argv[1] if len(sys.argv) > 1 else "COM4"
LABEL = sys.argv[2] if len(sys.argv) > 2 else "dump"
BAUD  = 115200
SCR   = os.path.dirname(os.path.abspath(__file__))

DUMPS = [
    (0xCF009800, 0xB0),   # block0  reg 0x00-0xAF
    (0xCF01F400, 0xD0),   # block9  reg 0x00-0xCF
    (0xD0030000, 0x20),   # D003 ctrl window
    (0xD00301D0, 0x10),   # D003 stepA window
    (0xD00381D0, 0x10),   # D003 stepA' window
    (0xD0032030, 0x10),   # D003 stepB window
    (0xD003A030, 0x10),   # D003 stepB' window
    (0xD0040000, 0x30),   # D004 engine
]

s = serial.Serial(PORT, BAUD, bytesize=8, parity="N", stopbits=1, timeout=0.1)
rawp = rf"{SCR}\dump_{LABEL}_raw.log"
outp = rf"{SCR}\dump_{LABEL}.txt"
raw = open(rawp, "w", encoding="utf-8", errors="replace")

row_re = re.compile(r'([0-9A-Fa-f]{8})\s*:\s*(.*)')

def drain_until(marker="mdw OK.", maxsec=4.0):
    buf = ""; t0 = time.time()
    while time.time() - t0 < maxsec:
        d = s.read(4096)
        if d: buf += d.decode("latin-1", errors="replace")
        if marker in buf and (time.time()-t0) > 0.3:
            break
    return buf

regmap = {}
def ingest(resp, base, count):
    lo, hi = base, base + count*4
    for ln in resp.splitlines():
        m = row_re.search(ln.strip())
        if not m:
            continue
        rowaddr = int(m.group(1), 16)
        if rowaddr < (base & ~0xF) or rowaddr >= hi + 16:
            continue
        toks = re.findall(r'[0-9A-Fa-f]{8}', m.group(2))
        if len(toks) != 4:
            continue   # interleaved/partial row -> skip, second pass may fill
        for i, t in enumerate(toks):
            a = rowaddr + i*4
            if lo <= a < hi:
                regmap[a] = t.upper()

s.write(b"\r"); drain_until(maxsec=0.5)
for base, count in DUMPS:
    cmd = f"mdw 0x{base:08X} 0x{count:X}"
    for _ in range(2):
        s.reset_input_buffer()
        s.write(cmd.encode() + b"\r")
        resp = drain_until(maxsec=4.0)
        raw.write(f"\n>>> {cmd}\n{resp}")
        ingest(resp, base, count)
    print(f"{cmd}  -> map now {len(regmap)} regs")

out = open(outp, "w", encoding="utf-8", errors="replace")
out.write(f"===== full dump  label={LABEL}  {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
for a in sorted(regmap):
    out.write(f"0x{a:08X} = {regmap[a]}\n")
out.close(); raw.close(); s.close()
print(f"\nClean: {outp}\nRaw:   {rawp}\nTotal regs captured: {len(regmap)}")
