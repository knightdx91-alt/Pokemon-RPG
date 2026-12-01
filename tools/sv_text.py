#!/usr/bin/env python3
"""Scarlet / Violet message text (romfs message/dat/<Language>/<group>/<name>.dat, labels in <name>.tbl).

.dat (same layout as Sword / Shield): u16 sections (1), u16 lines, u32 total length, u32 initial key, u32 offset of the
section; the section = u32 length, then per line (u32 offset from the section start, u16 length in UTF-16 units, u16 pad),
then the text. Each line is XOR-encrypted: key = 0x7C89 + line * 0x2983, every character ^= key, then key = rol16(key, 3).
Inline commands start with 0x0010 (u16 length in units, then the command); they come out as [VAR xxxx(args)]. 0xE07F = a
non-breaking space, 0xE08D = ellipsis, 0xE08E / 0xE08F = male / female signs.

.tbl ("AHTB"): u32 magic, u32 count, then per entry u64 FNV-1a hash, u16 name length, the name (with a NUL).

    python3 tools/sv_text.py <romfs> <path without extension>   e.g. message/dat/English/common/monsname
"""
import struct
import sys

SPECIAL = {0xE07F: " ", 0xE08D: "…", 0xE08E: "♂", 0xE08F: "♀"}


def decode_line(units):
    out = []
    i = 0
    while i < len(units):
        c = units[i]
        if c == 0x10:                                 # command: length, then type + args
            n = units[i + 1]
            body = units[i + 2:i + 2 + n]
            if body and body[0] == 0xBE00 and n == 1:
                out.append("\n")                      # scroll
            elif body and body[0] == 0xBE01 and n == 1:
                out.append("\n")                      # clear
            else:
                out.append("[VAR %s]" % " ".join("%04X" % u for u in body))
            i += 2 + n
            continue
        if c == 0:
            break
        out.append(SPECIAL.get(c, chr(c)))
        i += 1
    return "".join(out).replace("\\n", "\n")


def read_dat(b):
    sections, lines, total, key0, sec = struct.unpack_from("<HHIII", b, 0)
    base = sec
    out = []
    for n in range(lines):
        off, length, _ = struct.unpack_from("<IHH", b, base + 4 + 8 * n)
        raw = struct.unpack_from("<%dH" % length, b, base + off)
        key = (0x7C89 + n * 0x2983) & 0xFFFF
        units = []
        for u in raw:
            units.append(u ^ key)
            key = ((key << 3) | (key >> 13)) & 0xFFFF
        out.append(decode_line(units))
    return out


def read_tbl(b):
    if b[:4] != b"AHTB":
        return []
    count = struct.unpack_from("<I", b, 4)[0]
    p, out = 8, []
    for _ in range(count):
        _, n = struct.unpack_from("<QH", b, p)
        p += 10
        out.append(b[p:p + n].rstrip(b"\0").decode("utf-8", "replace"))
        p += n
    return out


def load(rf, path):
    """Lines of a message file; with labels when the .tbl exists: list of (label, text)."""
    lines = read_dat(rf.file(path + ".dat"))
    try:
        labels = read_tbl(rf.file(path + ".tbl"))
    except Exception:
        labels = []
    if labels and 0 <= len(labels) - len(lines) <= 1:      # some .tbl files carry one extra label at the end
        return list(zip(labels, lines))
    return [(None, t) for t in lines]


if __name__ == "__main__":
    sys.path.insert(0, __file__.rsplit("/", 1)[0])
    import sv_trinity
    rf = sv_trinity.Romfs(sys.argv[1])
    for i, (lab, t) in enumerate(load(rf, sys.argv[2])):
        print(i, lab or "", repr(t))
