import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import java.nio.file.*;
public class ExportAddresses extends GhidraScript {
  public void run() throws Exception {
    String[] args=getScriptArgs(); Path out=Paths.get(args[0]); Files.createDirectories(out);
    DecompInterface d=new DecompInterface(); d.openProgram(currentProgram);
    for(int i=1;i<args.length;i++) {
      Function f=getFunctionAt(toAddr(args[i])); if(f==null) f=getFunctionContaining(toAddr(args[i]));
      if(f==null){println("Missing "+args[i]);continue;}
      DecompileResults r=d.decompileFunction(f,45,monitor);
      if(r.decompileCompleted()) Files.writeString(out.resolve(args[i]+".c"),r.getDecompiledFunction().getC());
    }
    d.dispose();
  }
}
