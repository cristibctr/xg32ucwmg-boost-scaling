#!/usr/bin/env python3
# Read-only dump of every scaler register bank in the bank table (0x100 regs each), low byte per reg.
# Bank table @0x1F2410: idx0..10 = 2600 2700 2800 2900 2A00 5D00 2400 7F00 7D00 7D00 7E00.
# MMIO = 0xCF000000 | ((bank + reg) << 2).   Usage: py uart_bankdump.py COMx label
import os, sys, time, re, serial
PORT, LABEL = sys.argv[1], sys.argv[2]
BANKS = [0x2600, 0x2700, 0x2800, 0x2900, 0x2A00, 0x5D00, 0x2400, 0x7F00, 0x7D00, 0x7E00]
HERE = os.path.dirname(os.path.abspath(__file__))
s = serial.Serial(PORT, 115200, timeout=0.05)

def dump(addr, words):
    s.reset_input_buffer(); s.write(f"mdw 0x{addr:08X} {words}\r".encode())
    buf, t0 = "", time.time()
    while time.time() - t0 < 6:
        d = s.read(8192)
        if d: buf += d.decode("latin-1", errors="replace")
        if "mdw OK." in buf: break
    out = {}
    for ln in buf.upper().splitlines():
        m = re.match(r"\s*([0-9A-F]{8})\s*:(.*)", ln)
        if not m: continue
        row = int(m.group(1), 16)
        for i, w in enumerate(re.findall(r"[0-9A-F]{8}", m.group(2))):
            out[row + 4 * i] = int(w, 16)
    return out

s.write(b"\r"); time.sleep(0.3); s.read(4096)
res = {}
for b in BANKS:
    base = 0xCF000000 | (b << 2)
    for half in (0, 0x200):                       # 2 x 128 words
        d = dump(base + half, 0x80)
        if len(d) < 0x80: d.update(dump(base + half, 0x80))
        res.update(d)
with open(os.path.join(HERE, f"banks_{LABEL}.txt"), "w") as f:
    for b in BANKS:
        base = 0xCF000000 | (b << 2)
        f.write(f"== bank 0x{b:04X} base 0x{base:08X}\n")
        for r in range(0x100):
            v = res.get(base + r * 4)
            f.write(f"{r:02X}:{'--' if v is None else format(v & 0xFF, '02X')}{' ' if (r + 1) % 16 else chr(10)}")
print("wrote", f"banks_{LABEL}.txt", "words read:", len(res))
