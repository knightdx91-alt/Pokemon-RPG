// Re-decompile chosen functions with a long timeout. Args: <addresses file> <out .c file> <timeout seconds>
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import ghidra.util.task.TaskMonitor;
import java.io.*;
import java.nio.file.*;

public class SvRetry extends GhidraScript {
  @Override
  public void run() throws Exception {
    String[] a = getScriptArgs();
    int to = Integer.parseInt(a[2]);
    DecompInterface d = new DecompInterface();
    DecompileOptions o = new DecompileOptions();
    o.setMaxPayloadMBytes(2000);
    o.setMaxInstructions(1000000);
    d.setOptions(o);
    d.openProgram(currentProgram);
    try (Writer w = new FileWriter(a[1])) {
      for (String l : Files.readAllLines(Paths.get(a[0]))) {
        if (l.isBlank()) continue;
        Function fn = getFunctionAt(toAddr(Long.parseLong(l.trim(), 16)));
        long t0 = System.currentTimeMillis();
        DecompileResults r = fn == null ? null : d.decompileFunction(fn, to, TaskMonitor.DUMMY);
        w.write("\n// @ " + l.trim() + "\n");
        if (r != null && r.decompileCompleted()) w.write(r.getDecompiledFunction().getC());
        else w.write("// decompile failed: " + (r == null ? "no function" : r.getErrorMessage()) + "\n");
        w.flush();
        println(l + " " + (r != null && r.decompileCompleted()) + " " + (System.currentTimeMillis() - t0) / 1000 + "s");
      }
    }
  }
}
