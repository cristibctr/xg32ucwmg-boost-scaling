import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.mem.MemoryBlock;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.SourceType;
import java.nio.file.*;
import java.util.*;
public class GhidraPrepare extends GhidraScript {
 public void run() throws Exception {
  String[] args=getScriptArgs();
  byte[] flash=Files.readAllBytes(Paths.get(args[0]));
  byte[] rom=Arrays.copyOfRange(flash,0x206000,0x2107a0);
  MemoryBlock service=currentProgram.getMemory().createInitializedBlock("service_runtime",toAddr(0xa0028000L),new java.io.ByteArrayInputStream(rom),rom.length,monitor,false);
  service.setExecute(true);service.setRead(true);service.setWrite(false);
  MemoryBlock ram=currentProgram.getMemory().createUninitializedBlock("DRAM_globals",toAddr(0xa8000000L),0x100000,false);ram.setRead(true);ram.setWrite(true);
  MemoryBlock mmio=currentProgram.getMemory().createUninitializedBlock("MMIO",toAddr(0xcf000000L),0x100000,false);mmio.setRead(true);mmio.setWrite(true);mmio.setVolatile(true);
  for(String line:Files.readAllLines(Paths.get(args[1]))) {
   if(monitor.isCancelled())break;
   Address a=toAddr(Long.parseLong(line.trim(),16));
   try {disassemble(a);if(getFunctionAt(a)==null)createFunction(a,null);}catch(Exception e){}
  }
  for(int off=0;off+4<rom.length;off+=4){int w=((rom[off]&255)<<24)|((rom[off+1]&255)<<16)|((rom[off+2]&255)<<8)|(rom[off+3]&255);if((w&0xffffe000)==0x9de3a000){Address a=toAddr(0xa0028000L+off);try{disassemble(a);if(getFunctionAt(a)==null)createFunction(a,null);}catch(Exception e){}}}
  String[][] names={{"bf2c8","DFR_Ready"},{"bf318","DFR_Display"},{"de630","User_SelPanel"},{"1298e0","PanelTemplateInit"},{"129a30","PanelTimingCallbackApply"},{"129ed4","PanelTimingTableGet"},{"14dbf4","UNKNOWN_do_not_use"},{"103040","drv_Scaler_ModeSel"},{"101f3c","drv_Disp_ConfigPostScaler"},{"e8918","ScalerWrite16"},{"e8728","ScalerWrite8"},{"e87bc","ScalerMask8"},{"142bb8","DisplayModeWorkflow"},{"141d1c","GeometryApply"},{"1465d4","PanelTimingToScaler"},{"14dbf4",""}};
  for(String[] pair:names){if(pair[1].isEmpty()||pair[1].startsWith("UNKNOWN"))continue;Function f=getFunctionAt(toAddr(Long.parseLong(pair[0],16)));if(f!=null)f.setName(pair[1],SourceType.USER_DEFINED);}
  println("Prepared code seeds and service runtime.");
 }
}
