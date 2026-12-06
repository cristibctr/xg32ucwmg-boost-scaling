#!/usr/bin/env python3
# Write diagnostic: write 0x90 to 0xCF01F550, show wmem's raw reply, then rapid-read 10x
# to see if the value ever changes (tests firmware-refresh vs write-mechanism failure).
import sys, time, re, serial
PORT = sys.argv[1] if len(sys.argv) > 1 else "COM4"
ADDR = 0xCF01F550
VAL  = 0x90
s = serial.Serial(PORT, 115200, bytesize=8, parity="N", stopbits=1, timeout=0.1)

def drain(sec):
    buf=""; t0=time.time()
    while time.time()-t0<sec:
        d=s.read(4096)
        if d: buf+=d.decode("latin-1","replace")
    return buf

def val(resp):
    base=f"{ADDR & ~0xF:08X}"
    for ln in resp.upper().splitlines():
        j=ln.find(base)
        if j<0: continue
        k=ln.find(":",j)
        if k<0: continue
        t=re.findall(r'[0-9A-F]{8}', ln[k+1:])
        if t: return t[0]
    return None

def rd():
    s.reset_input_buffer(); s.write(f"mdw 0x{ADDR:08X} 1".encode()+b"\r")
    return val(drain(0.5))

s.write(b"\r"); drain(0.4)
print("before:", rd())
s.reset_input_buffer()
s.write(f"wmem 0x{ADDR:08X} 0x{VAL:X}".encode()+b"\r")
wr = drain(0.8)
print("wmem raw reply:", repr(wr.strip()[:300]))
for i in range(10):
    print(f"read {i}:", rd())
s.close()
