import java.io.*;
import java.nio.file.*;
import java.util.*;

/** Decompiles many Lua chunks in one JVM. Args: list file with one input path per line. For each input X writes
 *  X.lua (decompiled) or, when unluac throws, X.err (the exception) and X.dis (disassembly). */
public class UnluacBatch {
  public static void main(String[] args) throws Exception {
    List<String> files = Files.readAllLines(Paths.get(args[0]));
    int n = 0;
    for (String f : files) {
      if (f.isEmpty()) continue;
      try {
        unluac.Main.decompile(f, f + ".lua", new unluac.Configuration());
      } catch (Throwable t) {
        new File(f + ".lua").delete();
        try (PrintWriter w = new PrintWriter(f + ".err")) { w.println(t.toString()); }
        try { unluac.Main.disassemble(f, f + ".dis"); } catch (Throwable t2) {
          try (PrintWriter w = new PrintWriter(f + ".dis")) { w.println("-- disassembly failed: " + t2); }
        }
      }
      if (++n % 500 == 0) System.err.println(args[0] + ": " + n + " / " + files.size());
    }
  }
}
