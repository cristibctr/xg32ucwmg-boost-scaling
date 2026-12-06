import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.data.*;
import ghidra.program.model.symbol.SourceType;
import java.util.*;
public class GhidraFix extends GhidraScript {
 void fix(long entry,long end,String name,int count,DataType ret) throws Exception {
  Address a=toAddr(entry);
  Function f=getFunctionAt(a);
  if(end>entry){
   AddressSet body=new AddressSet(a,toAddr(end-1));
   Iterator<Function> it=currentProgram.getFunctionManager().getFunctionsOverlapping(body);
   ArrayList<Address> remove=new ArrayList<>();while(it.hasNext())remove.add(it.next().getEntryPoint());
   for(Address x:remove)currentProgram.getFunctionManager().removeFunction(x);
   disassemble(a);
   f=currentProgram.getFunctionManager().createFunction(name,a,body,SourceType.USER_DEFINED);
  }
  if(f==null){disassemble(a);f=createFunction(a,name);}
  if(f==null){println("Cannot create "+name);return;}
  f.setName(name,SourceType.USER_DEFINED);f.setNoReturn(false);f.setCallingConvention("__stdcall");
  f.setReturnType(ret,SourceType.USER_DEFINED);
  Parameter[] params=new Parameter[count];for(int i=0;i<count;i++)params[i]=new ParameterImpl("arg"+i,UnsignedIntegerDataType.dataType,currentProgram);
  f.replaceParameters(Function.FunctionUpdateType.DYNAMIC_STORAGE_ALL_PARAMS,true,SourceType.USER_DEFINED,params);
 }
 public void run() throws Exception {
  DataType v=VoidDataType.dataType,u=UnsignedIntegerDataType.dataType,p=new PointerDataType(VoidDataType.dataType);
  fix(0xe8728,0xe87bc,"ScalerWrite8",3,v);
  fix(0xe87bc,0xe8918,"ScalerMask8",4,v);
  fix(0xe8918,0xe8ac0,"ScalerWrite16",3,v);
  fix(0xe86cc,0xe8728,"ScalerRead8",2,u);
  fix(0xe8ac0,0xe8bec,"ScalerRead16",2,u);
  fix(0xe3844,0,"DebugPrintf",1,v);getFunctionAt(toAddr(0xe3844)).setVarArgs(true);
  fix(0x140cd8,0,"CopyMemory",3,p);
  fix(0xfdfe8,0,"GetPixelClock",1,u);
  fix(0xfd308,0,"SetPixelClock",3,v);
  fix(0x100bdc,0x100d08,"ScalerInputGeometry",7,v);
  fix(0x100d08,0x100d60,"ScalerOutputGeometry",5,v);
  fix(0x103040,0x10377c,"drv_Scaler_ModeSel",4,v);
  fix(0x10153c,0x101bf0,"drv_Disp_ConfigPostScaler",2,v);
  fix(0x1421b8,0,"DisplayModeWorkflow",1,v);
  fix(0x141d1c,0x1421b8,"GeometryApply",1,v);
  fix(0x129a24,0x129a30,"PanelConfigGet",0,p);
  fix(0x129ed4,0x129ef4,"PanelTimingTableGet",1,p);
  fix(0x129a30,0x129b30,"PanelTimingCallbackApply",1,v);
  fix(0x14dbf4,0x14dc20,"SYSAPI_ChangePanelParamsByIdx",1,v);
  fix(0xde630,0xde9a0,"User_SelPanel",1,v);
  fix(0x149d08,0,"InputTimingGet",2,u);
  fix(0x1465d4,0x146770,"PanelTimingToScaler",0,v);
  println("Applied verified entry ranges and register-argument signatures.");
 }
}
