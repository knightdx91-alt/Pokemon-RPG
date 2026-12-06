// Maxwell (NVN) shader programs -> readable GLSL, with Ryujinx's shader translator (Ryujinx.Graphics.Shader, MIT).
// Input: a directory of <stage>_<key>.bin files = a stage's GPU code from a .bnsh with NVN's 0x30-byte prefix removed
// (so the 0x50-byte shader program header is at 0 for vertex/pixel; compute has no header).
// Output per program: <stage>_<key>.glsl and <stage>_<key>.res (constant buffers, textures, images, inputs, outputs).
// Usage: ZaShaderGlsl <in dir> <out dir>      Contains no game data.
using System;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Runtime.InteropServices;
using Ryujinx.Graphics.Shader;
using Ryujinx.Graphics.Shader.Translation;

class Accessor : IGpuAccessor
{
    readonly ulong[] _code;
    public Accessor(byte[] bytes)
    {
        var padded = new byte[(bytes.Length + 7) & ~7];
        Buffer.BlockCopy(bytes, 0, padded, 0, bytes.Length);
        _code = MemoryMarshal.Cast<byte, ulong>(padded).ToArray();
    }
    public ReadOnlySpan<ulong> GetCode(ulong address, int minimumSize)
    {
        int start = (int)(address / 8);
        return start < _code.Length ? _code.AsSpan(start) : ReadOnlySpan<ulong>.Empty;
    }
    public void Log(string message) { }
    static readonly ResourceReservationCounts Rrc = new(false, false);
    int _tex, _img, _cb, _sb;
    public SetBindingPair CreateConstantBufferBinding(int index) => new(0, Rrc.ReservedConstantBuffers + _cb++);
    public SetBindingPair CreateStorageBufferBinding(int index) => new(1, Rrc.ReservedStorageBuffers + _sb++);
    public SetBindingPair CreateTextureBinding(int count, bool isBuffer) { var r = new SetBindingPair(2, Rrc.ReservedTextures + _tex); _tex += count; return r; }
    public SetBindingPair CreateImageBinding(int count, bool isBuffer) { var r = new SetBindingPair(3, Rrc.ReservedImages + _img); _img += count; return r; }
    public bool QueryHostSupportsImageLoadFormatted() => true;
    public bool QueryHostSupportsFragmentShaderInterlock() => false;
    public bool QueryHostSupportsFragmentShaderOrderingIntel() => false;
    public GpuGraphicsState QueryGraphicsState() => new GpuGraphicsState(
        false, InputTopology.Triangles, false, TessPatchType.Triangles, TessSpacing.EqualSpacing,
        false, false, false, false, false, 1f, AlphaTestOp.Always, 0f, default, true, default,
        false, false, true, false);
    public int QuerySamplerArrayLengthFromPool() => 0;
    public int QueryTextureArrayLengthFromBuffer(int slot) => 0;
    public int QueryTextureArrayLengthFromPool() => 0;
}

class P
{
    static int Main(string[] a)
    {
        Directory.CreateDirectory(a[1]);
        int ok = 0, fail = 0;
        var files = Directory.GetFiles(a[0], "*.bin");
        var log = new System.Collections.Concurrent.ConcurrentBag<string>();
        Parallel.ForEach(files, f =>
        {
            string name = Path.GetFileNameWithoutExtension(f);
            string outg = Path.Combine(a[1], name + ".glsl");
            if (File.Exists(outg) || File.Exists(Path.Combine(a[1], name + ".spv"))) { System.Threading.Interlocked.Increment(ref ok); return; }
            try
            {
                bool compute = name.StartsWith("compute");
                var opts = new TranslationOptions(TargetLanguage.Glsl, TargetApi.OpenGL, compute ? TranslationFlags.Compute : TranslationFlags.None);
                var acc = new Accessor(File.ReadAllBytes(f));
                var ctx = Translator.CreateContext(0, acc, opts);
                ShaderProgram prog = ctx.Translate();
                File.WriteAllText(outg, prog.Code);
                using (var w = new StreamWriter(Path.Combine(a[1], name + ".res")))
                {
                    w.WriteLine($"stage {prog.Info.Stage}");
                    foreach (var b in prog.Info.CBuffers) w.WriteLine($"cb slot {b.Slot} binding {b.Binding}");
                    foreach (var b in prog.Info.SBuffers) w.WriteLine($"sb slot {b.Slot} binding {b.Binding}");
                    foreach (var t in prog.Info.Textures) w.WriteLine($"tex binding {t.Binding} type {t.Type} cbuf {t.CbufSlot} handle {t.HandleIndex} array {t.ArrayLength}");
                    foreach (var t in prog.Info.Images) w.WriteLine($"img binding {t.Binding} type {t.Type} cbuf {t.CbufSlot} handle {t.HandleIndex} array {t.ArrayLength}");
                }
                System.Threading.Interlocked.Increment(ref ok);
            }
            catch (Exception e0)
            {
                // Ryujinx's GLSL backend fails on some cbuf loads; its SPIR-V backend does not. Write SPIR-V instead
                // (turn it into GLSL with spirv-cross).
                try
                {
                    bool compute = name.StartsWith("compute");
                    var opts = new TranslationOptions(TargetLanguage.Spirv, TargetApi.Vulkan, compute ? TranslationFlags.Compute : TranslationFlags.None);
                    var ctx = Translator.CreateContext(0, new Accessor(File.ReadAllBytes(f)), opts);
                    ShaderProgram prog = ctx.Translate();
                    File.WriteAllBytes(Path.Combine(a[1], name + ".spv"), prog.BinaryCode);
                    using (var w = new StreamWriter(Path.Combine(a[1], name + ".res")))
                    {
                        w.WriteLine($"stage {prog.Info.Stage} (via spirv)");
                        foreach (var b in prog.Info.CBuffers) w.WriteLine($"cb slot {b.Slot} binding {b.Binding}");
                        foreach (var b in prog.Info.SBuffers) w.WriteLine($"sb slot {b.Slot} binding {b.Binding}");
                        foreach (var t in prog.Info.Textures) w.WriteLine($"tex binding {t.Binding} type {t.Type} cbuf {t.CbufSlot} handle {t.HandleIndex} array {t.ArrayLength}");
                        foreach (var t in prog.Info.Images) w.WriteLine($"img binding {t.Binding} type {t.Type} cbuf {t.CbufSlot} handle {t.HandleIndex} array {t.ArrayLength}");
                    }
                    log.Add($"{name}\tSPIRV");
                    System.Threading.Interlocked.Increment(ref ok);
                    return;
                }
                catch (Exception e1) { if (Environment.GetEnvironmentVariable("ST_TRACE") != null) Console.Error.WriteLine(e1.ToString()); }
                var e = e0;
                log.Add($"{name}\tFAILED\t{e.GetType().Name}: {e.Message.Split('\n')[0]}"); if (Environment.GetEnvironmentVariable("ST_TRACE") != null) Console.Error.WriteLine(e.ToString());
                System.Threading.Interlocked.Increment(ref fail);
            }
        });
        foreach (var l in log) Console.WriteLine(l);
        Console.Error.WriteLine($"translated {ok}, failed {fail}");
        return 0;
    }
}
