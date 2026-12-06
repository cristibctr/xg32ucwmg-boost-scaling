import sys,time,re,serial
s=serial.Serial('COM4',115200,timeout=0.03)
def drain(m,mx=1.5):
    b='';t=time.time()
    while time.time()-t<mx:
        d=s.read(4096)
        if d: b+=d.decode('latin-1')
        if m in b: break
    return b
def rd(addr):
    base=f'{addr & ~0xF:08X}'
    for _ in range(3):
        s.reset_input_buffer(); s.write(f'mdw 0x{addr:08X} 1\r'.encode())
        for ln in drain('mdw OK.').upper().splitlines():
            j=ln.find(base)
            if j<0: continue
            k=ln.find(':',j)
            if k<0: continue
            t=re.findall(r'[0-9A-F]{8}',ln[k+1:])
            if t: return int(t[0],16)
regs=[int(x,16) for x in sys.argv[1].split(',')] if len(sys.argv)>1 else []
print({f'{r:02X}':(f'{rd(0xCF01F400+r*4):02X}') for r in regs})
for i in range(3): print('metric', (rd(0xD0040040) or 0)/1e6); time.sleep(0.4)
