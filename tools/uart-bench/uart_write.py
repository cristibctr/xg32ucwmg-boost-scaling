#!/usr/bin/env python3
# ONE-SHOT single-register WRITE with before/after readback over the Leon2M console.
# USE ONLY WITH EXPLICIT OWNER APPROVAL. Writes one word via `wmem`, reversible on power-cycle.
# Usage:  py uart_write.py COM4 0xCF01F550 0x90
import sys, time, re, serial

PORT = sys.argv[1]
ADDR = int(sys.argv[2], 16)
VAL  = int(sys.argv[3], 16)
BAUD = 115200

s = serial.Serial(PORT, BAUD, bytesize=8, parity="N", stopbits=1, timeout=0.1)

def drain(sec):
    buf = ""; t0 = time.time()
    while time.time() - t0 < sec:
        d = s.read(4096)
        if d: buf += d.decode("latin-1", errors="replace")
    return buf

def parse_value(resp, addr):
    base = f"{addr & ~0xF:08X}"
    for ln in resp.upper().splitlines():
        j = ln.find(base)
        if j < 0: continue
        k = ln.find(":", j)
        if k < 0: continue
        toks = re.findall(r'[0-9A-F]{8}', ln[k+1:])
        if toks: return toks[0]
    return None

def read_word(addr):
    for _ in range(3):
        s.reset_input_buffer()
        s.write(f"mdw 0x{addr:08X} 1".encode() + b"\r")
        v = parse_value(drain(0.7), addr)
        if v: return v
    return None

s.write(b"\r"); drain(0.4)
before = read_word(ADDR)
print(f"BEFORE: 0x{ADDR:08X} = {before}")

cmd = f"wmem 0x{ADDR:08X} 0x{VAL:X}"
print(f"WRITE : {cmd}")
s.reset_input_buffer()
s.write(cmd.encode() + b"\r")
wresp = drain(0.8)

after = read_word(ADDR)
print(f"AFTER : 0x{ADDR:08X} = {after}")
print("RESULT: " + ("value changed as intended" if after and int(after,16)==VAL
                     else f"NOT the expected 0x{VAL:08X} -- check raw"))
s.close()
