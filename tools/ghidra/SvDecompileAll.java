// Ghidra headless: create Scarlet's functions from tools/sv_code.py's list, then decompile every one to C.
// Args: <funcs.tsv> <outdir> <threads> [limit]
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.mem.*;
import ghidra.program.model.symbol.*;
import ghidra.util.task.TaskMonitor;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
import java.util.zip.GZIPOutputStream;

public class SvDecompileAll extends GhidraScript {
  @Override
  public void run() throws Exception {
    String[] a = getScriptArgs();
    List<String> lines = Files.readAllLines(Paths.get(a[0]));
    File outDir = new File(a[1]); outDir.mkdirs();
    int threads = Integer.parseInt(a[2]);
    int limit = a.length > 3 ? Integer.parseInt(a[3]) : lines.size();
    AddressSpace sp = currentProgram.getAddressFactory().getDefaultAddressSpace();
    Memory mem = currentProgram.getMemory();
    // sections: .text rx, .rodata r, .data/.bss rw
    // section starts (hex: rodata, data) from segs.txt beside funcs.tsv; main's by default
    long ro = 0x3440000L, da = 0x4383000L;
    File sf = new File(new File(a[0]).getParentFile(), "segs.txt");
    if (sf.exists()) {
      String[] q = Files.readAllLines(sf.toPath()).get(0).trim().split("\\s+");
      ro = Long.parseLong(q[0], 16); da = Long.parseLong(q[1], 16);
    }
    MemoryBlock b = mem.getBlocks()[0];
    if (mem.getBlocks().length == 1) {
      mem.split(b, sp.getAddress(ro));
      mem.split(mem.getBlock(sp.getAddress(ro)), sp.getAddress(da));
      for (MemoryBlock x : mem.getBlocks()) {
        long s = x.getStart().getOffset();
        x.setExecute(s == 0); x.setWrite(s >= da); x.setRead(true);
        x.setName(s == 0 ? ".text" : s == ro ? ".rodata" : ".data");
      }
    }
    List<Address> entries = new ArrayList<>();
    SymbolTable st = currentProgram.getSymbolTable();
    FunctionManager fm = currentProgram.getFunctionManager();
    int made = 0;
    for (int i = 0; i < Math.min(limit, lines.size()); i++) {
      String[] p = lines.get(i).split("\t", -1);
      Address ad = sp.getAddress(Long.parseLong(p[0], 16));
      entries.add(ad);
      if (fm.getFunctionAt(ad) != null) continue;
      new DisassembleCommand(ad, null, true).applyTo(currentProgram, TaskMonitor.DUMMY);
      Function f = createFunction(ad, null);
      if (f != null && p.length > 2 && !p[2].isEmpty()) {
        try { f.setName(p[2].replace("::", "__"), SourceType.IMPORTED); } catch (Exception e) {}
      }
      if (++made % 5000 == 0) println("functions made: " + made);
    }
    println("functions made: " + made + ", decompiling " + entries.size());
    File lf = new File(new File(a[0]).getParentFile(), "labels.tsv");
    if (lf.exists()) {
      int nl = 0;
      for (String l : Files.readAllLines(lf.toPath())) {
        String[] p = l.split("\t");
        try { st.createLabel(sp.getAddress(Long.parseLong(p[0], 16)), p[1], SourceType.IMPORTED); nl++; } catch (Exception e) {}
      }
      println("labels: " + nl);
    }
    // decompile in parallel, one DecompInterface per thread, output in batches of 1000 functions
    int batch = 1000;
    ExecutorService ex = Executors.newFixedThreadPool(threads);
    AtomicInteger done = new AtomicInteger(), failed = new AtomicInteger();
    ThreadLocal<DecompInterface> tl = ThreadLocal.withInitial(() -> {
      DecompInterface d = new DecompInterface();
      DecompileOptions o = new DecompileOptions();
      o.setMaxPayloadMBytes(200);
      d.setOptions(o);
      d.toggleCCode(true); d.toggleSyntaxTree(false);
      d.openProgram(currentProgram);
      return d;
    });
    List<Future<?>> fut = new ArrayList<>();
    for (int s0 = 0; s0 < entries.size(); s0 += batch) {
      final int s = s0;
      fut.add(ex.submit(() -> {
        File f = new File(outDir, String.format("%06d.c.gz", s / batch));
        if (f.exists()) { done.addAndGet(Math.min(batch, entries.size() - s)); return; }
        File tmp = new File(outDir, f.getName() + ".part");
        try (Writer w = new OutputStreamWriter(new GZIPOutputStream(new FileOutputStream(tmp)), "UTF-8")) {
          DecompInterface d = tl.get();
          for (int i = s; i < Math.min(s + batch, entries.size()); i++) {
            Function fn = fm.getFunctionAt(entries.get(i));
            w.write("\n// @ " + entries.get(i) + "\n");
            if (fn == null) { w.write("// (no function)\n"); failed.incrementAndGet(); continue; }
            DecompileResults r = d.decompileFunction(fn, 60, TaskMonitor.DUMMY);
            if (r != null && r.decompileCompleted() && r.getDecompiledFunction() != null) w.write(r.getDecompiledFunction().getC());
            else { w.write("// decompile failed: " + (r == null ? "null" : r.getErrorMessage()) + "\n"); failed.incrementAndGet(); }
            int n = done.incrementAndGet();
            if (n % 2000 == 0) println("decompiled " + n + " / " + entries.size() + " (failed " + failed.get() + ")");
          }
        } catch (Exception e) { println("batch " + s + ": " + e); return; }
        tmp.renameTo(f);
      }));
    }
    for (Future<?> x : fut) x.get();
    ex.shutdown();
    println("DONE decompiled " + done.get() + " failed " + failed.get());
  }
}
