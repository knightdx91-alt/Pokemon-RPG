// Merge a Switch base game NSP with an update NCA (LibHac handles the compressed patch storage newer updates use)
// and write the romfs files out. Usage: merge <prod.keys> <title.keys> <base.nsp> <update program.nca> <out dir>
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

var patch = new Nca(keySet, new LocalStorage(args[3], FileAccess.Read));
IFileSystem fs = baseNca.OpenFileSystemWithPatch(patch, NcaSectionType.Data, IntegrityCheckLevel.None);

long total = 0;
foreach (var e in fs.EnumerateEntries("/", "*", SearchOptions.RecurseSubdirectories))
{
    if (e.Type != DirectoryEntryType.File) continue;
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
