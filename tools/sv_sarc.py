#!/usr/bin/env python3
"""Nintendo SARC archives (Scarlet's UI layout archives: romfs arc/applidata*.arc packs).

SARC header: "SARC", u16 header size (0x14), u16 BOM (FF FE = little endian), u32 file size, u32 data offset, u16 version.
SFAT: "SFAT", u16 header size, u16 node count, u32 hash key; nodes (u32 name hash, u32 attributes: bit 24 = has name,
low 24 bits = name offset / 4, u32 data start, u32 data end). SFNT: "SFNT", u16 header size, pad, NUL-terminated names
padded to 4 bytes.

    python3 tools/sv_sarc.py <romfs> <pack name, e.g. arc/applidataresidentresident_xmenu_00.arc.trpak> [out dir]
"""
import os
import struct
import sys


def read(b):
    assert b[:4] == b"SARC", "not a SARC"
    hs, bom, size, data = struct.unpack_from("<HHII", b, 4)
    p = hs
    assert b[p:p + 4] == b"SFAT"
    fhs, count, key = struct.unpack_from("<HHI", b, p + 4)
    nodes = [struct.unpack_from("<IIII", b, p + fhs + 16 * i) for i in range(count)]
    q = p + fhs + 16 * count
    assert b[q:q + 4] == b"SFNT"
    names_at = q + struct.unpack_from("<H", b, q + 4)[0]
    out = {}
    for h, attr, s, e in nodes:
        if attr & 0x01000000:
            o = names_at + (attr & 0xFFFFFF) * 4
            name = b[o:b.index(b"\0", o)].decode("utf-8", "replace")
        else:
            name = "%08x" % h
        out[name] = b[data + s:data + e]
    return out


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import sv_trinity
    rf = sv_trinity.Romfs(sys.argv[1])
    files = rf.pack(rf.names.index(sys.argv[2]))
    for h, d in files.items():
        if d[:4] != b"SARC":
            continue
        for name, data in sorted(read(d).items()):
            print("%016x  %-60s %8d  %s" % (h, name, len(data), data[:4]))
            if len(sys.argv) > 3:
                path = os.path.join(sys.argv[3], name)
                os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
                open(path, "wb").write(data)
