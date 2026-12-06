#!/usr/bin/env python3
# Automated READ-ONLY scaler register capture over the Leon2M mdw console.
# Sends only `mdw` reads (never a write). Parses the column-offset mdw format.
# Usage:  py uart_readregs.py COM4 <label>     e.g.  py uart_readregs.py COM4 4k240
import os, sys, time, re, serial

PORT  = sys.argv[1] if len(sys.argv) > 1 else "COM4"
LABEL = sys.argv[2] if len(sys.argv) > 2 else "capture"
BAUD  = 115200
SCR   = os.path.dirname(os.path.abspath(__file__))

TARGETS = [
    (0xCF009860, "block0 0x18  height"),
    (0xCF009868, "block0 0x1A  width"),
    (0xCF009A40, "block0 0x90"),
    (0xCF009A44, "block0 0x91  *CANDIDATE bits[2:1]*"),
    (0xCF009A48, "block0 0x92  ratio"),
    (0xCF009A50, "block0 0x94  ratio"),
    (0xCF01F480, "block9 0x20  *CANDIDATE bit7*"),
    (0xCF01F490, "block9 0x24"),
    (0xCF01F540, "block9 0x50"),
    (0xCF01F544, "block9 0x51"),
    (0xCF01F550, "block9 0x54"),
    (0xCF01F578, "block9 0x5E"),
    (0xCF01F5B8, "block9 0x6E"),
    (0xCF01F618, "block9 0x86"),
    (0xCF01F620, "block9 0x88"),
    (0xCF01F634, "block9 0x8D"),
    (0xCF01F710, "block9 0xC4"),
    (0xD00301D4, "D003 stepA"),
    (0xD00381D4, "D003 stepA'"),
    (0xD0032034, "D003 stepB"),
    (0xD003A034, "D003 stepB'"),
    (0xD0040000, "D004 ctrl"),
    (0xD0040098, "D004 mode"),
]

s = serial.Serial(PORT, BAUD, bytesize=8, parity="N", stopbits=1, timeout=0.1)
rawp = rf"{SCR}\regs_{LABEL}_raw.log"
outp = rf"{SCR}\regs_{LABEL}.txt"
raw = open(rawp, "w", encoding="utf-8", errors="replace")
out = open(outp, "w", encoding="utf-8", errors="replace")
hdr = f"===== scaler register capture   label={LABEL}   {time.strftime('%Y-%m-%d %H:%M:%S')} ====="
out.write(hdr + "\n"); print(hdr)

def drain(sec):
    buf = b""; t0 = time.time()
    while time.time() - t0 < sec:
        d = s.read(4096)
        if d: buf += d
    return buf.decode("latin-1", errors="replace")

def parse_value(resp, addr):
    # mdw prints the 16-byte row header (addr & ~0xF), then the single requested
    # word placed in its column. Extract the first 8-hex token after that header's colon.
    base = f"{addr & ~0xF:08X}"
    for ln in resp.upper().splitlines():
        j = ln.find(base)
        if j < 0:
            continue
        k = ln.find(":", j)
        if k < 0:
            continue
        toks = re.findall(r'[0-9A-F]{8}', ln[k+1:])
        if toks:
            return toks[0]
    return None

def read_word(addr):
    cmd = f"mdw 0x{addr:08X} 1"
    vals = []
    for attempt in range(3):
        s.reset_input_buffer()
        s.write(cmd.encode() + b"\r")
        resp = drain(0.7)
        raw.write(f"\n>>> {cmd}\n{resp}")
        v = parse_value(resp, addr)
        if v:
            vals.append(v)
            if len(vals) >= 2 and vals[-1] == vals[-2]:
                return vals[-1], False          # two agree -> confident
    if not vals:
        return None, False
    mism = len(set(vals)) > 1
    return vals[0], mism

s.write(b"\r"); raw.write(drain(0.4))
results = {}
for addr, name in TARGETS:
    val, mism = read_word(addr)
    results[addr] = val
    flag = "  <-- MISMATCH across reads" if mism else ""
    shown = val if val is not None else "????????  (see raw log)"
    line = f"0x{addr:08X} = {shown}   {name}{flag}"
    out.write(line + "\n"); print(line)

out.write("\n===== done =====\n")
raw.close(); out.close(); s.close()
print(f"\nClean file: {outp}\nRaw log:    {rawp}")
for addr in (0xCF01F480, 0xCF009A44, 0xD0032034):
    print(f"  key 0x{addr:08X} = {results.get(addr)}")
