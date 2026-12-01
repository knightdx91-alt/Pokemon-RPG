#!/usr/bin/env python3
"""Legends Arceus archives (.gfpak, "GFLXPACK"): the container Legends Arceus uses where Scarlet has trpfs / trpak.
The files inside are the same Trinity formats (trmdl / trmsh / trmbf / trmtr / bntx / tranm ...), so tools/sv_model.py
reads them through `Pack` (it only needs .file(path)).

Header: "GFLXPACK", u32 version, u32 relocated, u32 file count, u32 folder count, u64 file table, u64 path-hash table,
u64 folder table offsets [folder count]. Path hashes: one u64 per file = FNV-1a 64 (Game Freak's basis) of the file's
full path. Folder: u64 folder hash, u32 entry count, u32 pad, entries (u64 hash of the file NAME, u32 file index, u32
pad). File table entry (24 bytes): u16 level, u16 compression (0 none, 1 zlib, 2 lz4, 3 Oodle), u32 size, u32 stored
size, u32 pad, u64 offset.

    python3 tools/la_gfpak.py <file.gfpak> [out dir]     lists (and extracts) the files, named by magic
"""
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sv_trinity import fnv1a, oodle  # noqa: E402

MAGIC_EXT = {b"BNTX": "bntx", b"FLYT": "bflyt", b"SARC": "sarc"}


def guess_ext(d):
    if d[:4] in MAGIC_EXT:
        return MAGIC_EXT[d[:4]]
    return "bin"


class Pack:
    def __init__(self, path):
        self.path = path
        b = open(path, "rb").read()
        assert b[:8] == b"GFLXPACK", "not a gfpak"
        ver, rel, nfile, nfold, ftab, htab = struct.unpack_from("<IIIIQQ", b, 8)
        self.b = b
        self.path_hashes = list(struct.unpack_from("<%dQ" % nfile, b, htab))
        self.entries = [struct.unpack_from("<HHIIIQ", b, ftab + 24 * i) for i in range(nfile)]
        self.folders = {}
        foffs = struct.unpack_from("<%dQ" % nfold, b, 0x28)
        self.name_hash = {}
        for fo in foffs:
            fh, n = struct.unpack_from("<QI", b, fo)
            items = [struct.unpack_from("<QI", b, fo + 16 + 16 * k) for k in range(n)]
            self.folders[fh] = [i for _, i in items]
            for nh, i in items:
                self.name_hash[nh] = i
        self.by_path = {h: i for i, h in enumerate(self.path_hashes)}
        self.names = {}     # index -> known path

    def data(self, i):
        lvl, comp, size, csize, _, off = self.entries[i]
        raw = self.b[off:off + csize]
        if comp == 0:
            return raw
        if comp == 1:
            return zlib.decompress(raw)
        if comp == 3:
            return oodle(raw, size)
        if comp == 2:
            import lz4.block
            return lz4.block.decompress(raw, uncompressed_size=size)
        raise ValueError("compression %d" % comp)

    def index_of(self, path):
        """By full path hash, else by the file name alone (folders hash names; unique enough inside one pack)."""
        p = path.replace("\\", "/")
        i = self.by_path.get(fnv1a(p))
        if i is None:
            i = self.name_hash.get(fnv1a(p.split("/")[-1]))
        return i

    def file(self, path):
        p = os.path.normpath(path).replace("\\", "/")
        i = self.index_of(p)
        if i is None:
            raise KeyError(path)
        return self.data(i)


class Loose:
    """Files on disk (Legends Arceus also ships many loose under romfs/bin) with gfpak fallbacks, same .file(path)."""
    def __init__(self, root, packs=()):
        self.root = root
        self.packs = [Pack(p) if isinstance(p, str) else p for p in packs]

    def file(self, path):
        p = os.path.normpath(path)
        for c in (os.path.join(self.root, p), os.path.join(self.root, "bin", p)):
            if os.path.isfile(c):
                return open(c, "rb").read()
        for pk in self.packs:
            try:
                return pk.file(p)
            except KeyError:
                pass
        raise KeyError(path)


if __name__ == "__main__":
    pk = Pack(sys.argv[1])
    out = sys.argv[2] if len(sys.argv) > 2 else None
    print("%d files, %d folders" % (len(pk.entries), len(pk.folders)))
    for i, (lvl, comp, size, csize, _, off) in enumerate(pk.entries):
        d = pk.data(i)
        ext = guess_ext(d)
        print("%4d %016x comp %d %9d  %s" % (i, pk.path_hashes[i], comp, size, d[:8]))
        if out:
            os.makedirs(out, exist_ok=True)
            open(os.path.join(out, "%04d_%016x.%s" % (i, pk.path_hashes[i], ext)), "wb").write(d)
