import javassist.*;
public class PatchBreak {
  public static void main(String[] a) throws Exception {
    ClassPool cp = ClassPool.getDefault();
    cp.insertClassPath(a[0]);
    CtClass c = cp.get("unluac.decompile.ControlFlowHandler");
    CtMethod m = c.getDeclaredMethod("enclosing_breakable_block");
    // is_break_jmp dereferences this without a check; wrap is_break_jmp instead
    CtMethod b = c.getDeclaredMethod("is_break_jmp");
    b.insertBefore("{ if (unluac.decompile.ControlFlowHandler.enclosing_breakable_block($1, $2) == null) return false; }");
    c.writeFile(a[1]);
  }
}
