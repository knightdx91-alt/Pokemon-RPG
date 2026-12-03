// Merge a Switch base game NSP with an update NCA (LibHac handles the compressed patch storage newer updates use)
// and write the romfs files out. Usage: merge <prod.keys> <title.keys> <base.nsp> <update program.nca> <out dir> [prefix...]
// The update may be "-" (base game only). A prefix "list" writes every path to <out dir>/paths.txt and extracts nothing.
// Prefixes (e.g. /bin/archive/field) limit what is written; "exefs" also writes the update's exefs to <out dir>/exefs.
using System;
using System.IO;
using LibHac.Common;
using LibHac.Common.Keys;
using LibHac;
using LibHac.Fs;
using LibHac.Fs.Fsa;
using LibHac.FsSystem;
using LibHac.Tools.Fs;
using LibHac.Tools.FsSystem;
using LibHac.Tools.FsSystem.NcaUtils;

var keySet = KeySet.CreateDefaultKeySet();
ExternalKeyReader.ReadKeyFile(keySet, args[0], args[1], null, (IProgressReport)null);

var nspStorage = new LocalStorage(args[2], FileAccess.Read);
var pfs = new PartitionFileSystem();
pfs.Initialize(nspStorage).ThrowIfFailure();

Nca baseNca = null;
foreach (var e in pfs.EnumerateEntries("/", "*.nca"))
{
    using var f = new UniqueRef<IFile>();
    pfs.OpenFile(ref f.Ref, e.FullPath.ToU8Span(), OpenMode.Read).ThrowIfFailure();
    var nca = new Nca(keySet, f.Release().AsStorage());
    if (nca.Header.ContentType == NcaContentType.Program) { baseNca = nca; Console.WriteLine("base " + e.Name); }
}

Nca patch = args[3] == "-" ? null : new Nca(keySet, new LocalStorage(args[3], FileAccess.Read));
IFileSystem fs = patch == null ? baseNca.OpenFileSystem(NcaSectionType.Data, IntegrityCheckLevel.None)
    : baseNca.OpenFileSystemWithPatch(patch, NcaSectionType.Data, IntegrityCheckLevel.None);

var prefixes = args.Length > 5 ? args[5..] : new string[0];
bool Wanted(string p) { if (prefixes.Length == 0) return true; foreach (var x in prefixes) if (x != "exefs" && x != "list" && p.StartsWith(x)) return true; return false; }

if (Array.IndexOf(prefixes, "list") >= 0)
{
    Directory.CreateDirectory(args[4]);
    using var w = new StreamWriter(System.IO.Path.Combine(args[4], "paths.txt"));
    foreach (var e in fs.EnumerateEntries("/", "*", SearchOptions.RecurseSubdirectories))
        if (e.Type == DirectoryEntryType.File) w.WriteLine($"{e.FullPath}\t{e.Size}");
    Console.WriteLine("listed");
    return;
}
if (patch != null && Array.IndexOf(prefixes, "exefs") >= 0)
{
    IFileSystem ex = baseNca.OpenFileSystemWithPatch(patch, NcaSectionType.Code, IntegrityCheckLevel.None);
    foreach (var e in ex.EnumerateEntries("/", "*", SearchOptions.RecurseSubdirectories))
    {
        if (e.Type != DirectoryEntryType.File) continue;
        string outPath = System.IO.Path.Combine(args[4], "exefs", e.FullPath.TrimStart('/'));
        Directory.CreateDirectory(System.IO.Path.GetDirectoryName(outPath));
        using var f = new UniqueRef<IFile>();
        ex.OpenFile(ref f.Ref, e.FullPath.ToU8Span(), OpenMode.Read).ThrowIfFailure();
        using var src = f.Get.AsStream();
        using var dst = File.Create(outPath);
        src.CopyTo(dst, 1 << 22);
        Console.WriteLine($"{e.Size,12} exefs{e.FullPath}");
    }
}

long total = 0;
foreach (var e in fs.EnumerateEntries("/", "*", SearchOptions.RecurseSubdirectories))
{
    if (e.Type != DirectoryEntryType.File) continue;
    if (!Wanted(e.FullPath)) continue;
    string outPath = System.IO.Path.Combine(args[4], e.FullPath.TrimStart('/'));
    Directory.CreateDirectory(System.IO.Path.GetDirectoryName(outPath));
    using var f = new UniqueRef<IFile>();
    fs.OpenFile(ref f.Ref, e.FullPath.ToU8Span(), OpenMode.Read).ThrowIfFailure();
    using var src = f.Get.AsStream();
    using var dst = File.Create(outPath);
    src.CopyTo(dst, 1 << 22);
    total += e.Size;
    Console.WriteLine($"{e.Size,12} {e.FullPath}");
}
Console.WriteLine("done " + total);
