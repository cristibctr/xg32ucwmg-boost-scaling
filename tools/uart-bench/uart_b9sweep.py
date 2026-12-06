#!/usr/bin/env python3
# block9 single-bit sweep with HOLD check, spoken test numbers, and AUTO-RESTORE.
# OWNER-APPROVED WRITES ONLY. Every write is restored to its original value after the
# view window; Ctrl+C restores the register under test before exiting.
# Usage:  py uart_b9sweep.py COMx [view_seconds] [start_test] [end_test]
import os, sys, time, re, subprocess, serial

PORT  = sys.argv[1] if len(sys.argv) > 1 else "COM4"
VIEW  = float(sys.argv[2]) if len(sys.argv) > 2 else 4.0
START = int(sys.argv[3]) if len(sys.argv) > 3 else 1
END   = int(sys.argv[4]) if len(sys.argv) > 4 else 10**9
B9    = 0xCF01F400
SCR   = os.path.dirname(os.path.abspath(__file__))

# Batch 1: control-looking block9 regs, identical in 4K & Boost (filter-type candidates).
REGS = [0x20, 0x50, 0x51, 0x55, 0x5F, 0x62, 0x6E, 0x6F, 0x7A, 0x83, 0x88, 0x8F, 0x99, 0xBE, 0xC4, 0xCF]
TESTS = [(r, b) for r in REGS for b in range(8)]

s = serial.Serial(PORT, 115200, bytesize=8, parity="N", stopbits=1, timeout=0.1)
log = open(rf"{SCR}\b9sweep_log.txt", "a", encoding="utf-8")

def say(text):
    subprocess.Popen(["powershell", "-NoProfile", "-Command",
        f"Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{text}')"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def drain(sec):
    buf = ""; t0 = time.time()
    while time.time() - t0 < sec:
        d = s.read(4096)
        if d: buf += d.decode("latin-1", errors="replace")
    return buf

def rd(addr):
    base = f"{addr & ~0xF:08X}"
    for _ in range(3):
        s.reset_input_buffer()
        s.write(f"mdw 0x{addr:08X} 1".encode() + b"\r")
        for ln in drain(0.5).upper().splitlines():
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
    drain(0.15)

def logp(msg):
    print(msg); log.write(msg + "\n"); log.flush()

s.write(b"\r"); drain(0.4)
logp(f"\n===== sweep {time.strftime('%Y-%m-%d %H:%M:%S')}  view={VIEW}s start={START} =====")
cur = None
try:
    for n, (reg, bit) in enumerate(TESTS, 1):
        if n < START: continue
        if n > END: break
        addr = B9 + reg * 4
        orig = rd(addr)
        if orig is None:
            logp(f"T{n:3d} reg 0x{reg:02X} bit{bit}: READ FAIL (wires?) -- stopping"); break
        new = orig ^ (1 << bit)
        cur = (addr, orig)
        wr(addr, new)
        time.sleep(0.2)
        got = rd(addr)
        if got != new:
            wr(addr, orig); cur = None
            logp(f"T{n:3d} reg 0x{reg:02X} bit{bit}: {orig:02X}->{new:02X} NOT HELD (read {got}) -- enforced, skipped")
            continue
        say(f"Test {n}")
        logp(f"T{n:3d} reg 0x{reg:02X} bit{bit}: {orig:02X}->{new:02X} HELD -- LOOK NOW")
        time.sleep(VIEW)
        wr(addr, orig)
        back = rd(addr)
        cur = None
        logp(f"       restored -> {back:02X}" if back is not None else "       restore readback FAILED")
        time.sleep(0.8)
except KeyboardInterrupt:
    logp("INTERRUPTED")
finally:
    if cur:
        wr(cur[0], cur[1]); logp(f"emergency restore 0x{cur[0]:08X} <- {cur[1]:02X}")
    say("Sweep finished")
    log.close(); s.close()
