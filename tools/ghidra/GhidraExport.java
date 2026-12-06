import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.Function;
import java.nio.file.*;
public class GhidraExport extends GhidraScript {
 public void run() throws Exception {
  Path output=Paths.get(getScriptArgs()[0]);Files.createDirectories(output);
  DecompInterface dec=new DecompInterface();dec.openProgram(currentProgram);
  String[] points={"de630","1298e0","129a24","129a30","129ed4","1465d4","14dbf4","103040","10153c","e8918","e8728","e87bc","1421b8","141d1c","100bdc","100d08","e86cc","e8ac0","fdfe8","fd308","140cd8"};
  for(String value:points){Function f=getFunctionAt(toAddr(Long.parseLong(value,16)));if(f==null){println("Missing function "+value);continue;}DecompileResults r=dec.decompileFunction(f,90,monitor);String code=r.decompileCompleted()?r.getDecompiledFunction().getC():"/* Decompilation failed: "+r.getErrorMessage()+" */";Files.writeString(output.resolve(value+"_"+f.getName()+".c"),code);println("Exported "+value+" "+f.getName());}
  dec.dispose();
 }
}
