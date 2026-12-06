from pathlib import Path
import sys,struct,json,hashlib
from capstone import Cs,CS_ARCH_SPARC,CS_MODE_BIG_ENDIAN
# Usage: py export_disasm.py MCM105-main-runtime.bin out_dir   (runtime from: nvtsc_img.py extract-runtime)
b=Path(sys.argv[1]).read_bytes()
out=Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
md=Cs(CS_ARCH_SPARC,CS_MODE_BIG_ENDIAN);md.skipdata=True
def original(pc):return pc+(0x50f60 if pc<0x1f0000 else 0x50f80)
regions={
 'DFR_ready':(0x110228,0x110278),
 'DFR_display':(0x110278,0x1102cc),
 'DFR_transition':(0x12f240,0x12f4a0),
 'LGD_TCON_update':(0x111a84,0x112100),
 'drv_Scaler_ModeSel':(0x153fa0,0x1546dc),
 'drv_Disp_ConfigPostScaler':(0x15249c,0x152b50),
 'register_write8':(0x139688,0x13971c),
 'register_mask':(0x13971c,0x139878),
 'register_write16':(0x139878,0x139a20),
 'panel_config_getters':(0x17a984,0x17ae70),
 'display_mode_caller':(0x194390,0x1945c0),
 'panel_template_init':(0x17a840,0x17a984),
 'User_SelPanel':(0x12f590,0x12f900),
 'SYSAPI_ChangePanelParamsByIdx':(0x19eb54,0x19eb80),
 'panel_timing_table_getter':(0x17ae34,0x17ae54),
 'panel_timing_to_scaler':(0x197534,0x1976d0),
 'scaler_geometry_registers':(0x151b3c,0x151cc0),
 'resample_step_setter_A':(0x15aebc,0x15b16c),
 'resample_step_setter_B':(0x15ce8c,0x15d12c),
}
index={}
for name,(s,e) in regions.items():
 start,end=s-0x50f60,e-0x50f60
 lines=['; MCM105 static disassembly. SPARC v8 big endian.',
        '; Columns: runtime PC | original container file offset | bytes | instruction.',
        '; Function roles are analysis labels unless stated as firmware debug names.',
        '; This listing does not prove this function executes in 1080p 480 Hz mode.']
 for i in md.disasm(b[start:end],start):
  mnemonic,ops=i.mnemonic,i.op_str
  # Capstone 5 omits some SPARC v8 doubleword load/store instructions.
  w=int.from_bytes(i.bytes,'big')
  if i.mnemonic=='.byte' and len(i.bytes)==4 and w>>30==3 and (w>>19)&63 in [3,7]:
   regs=['g'+str(k) for k in range(8)]+['o'+str(k) for k in range(8)]+['l'+str(k) for k in range(8)]+['i'+str(k) for k in range(8)]
   regs[14]='sp';regs[30]='fp'
   rd=regs[(w>>25)&31];rs=regs[(w>>14)&31]
   if w&0x2000:
    imm=w&8191;imm=imm-8192 if imm&4096 else imm
    mem=f'[%{rs}{imm:+#x}]'
   else:mem=f'[%{rs}+%{regs[w&31]}]'
   mnemonic='ldd' if (w>>19)&63==3 else 'std'
   ops=f'{mem}, %{rd}' if mnemonic=='ldd' else f'%{rd}, {mem}'
  lines.append(f'{i.address:08x} | {original(i.address):08x} | {i.bytes.hex():8s} | {mnemonic:8s} {ops}')
 (out/(name+'.asm')).write_text('\n'.join(lines)+'\n')
 index[name]={'runtime_start':hex(start),'runtime_end_exclusive':hex(end),'container_file_start':hex(s),'container_file_end_exclusive':hex(e),'bytes_sha256':hashlib.sha256(b[start:end]).hexdigest()}
(out/'function-index.json').write_text(json.dumps(index,indent=2))
print('Exported',len(regions),'code regions')
