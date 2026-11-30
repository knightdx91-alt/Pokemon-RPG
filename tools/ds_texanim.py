#!/usr/bin/env python3
"""
Decode DS texture SRT animations (.nsbta, BTA0 > SRT0) for the game's DS-style shader. apicula leaves these
out (its glTF uses a non-standard extension Godot ignores), so the game applies them itself.

Per material, five channels in order: scaleS, scaleT, rotation, transS, transT. Each channel record is
(u16 frames, u8 pad, u8 flags, u32 data) with NitroSDK's SRT flags: 0x20 = constant (data is the value:
fx32 for scale / translation, packed sin<<16|cos fx16 for rotation), 0x10 = values stored as fx16 (else fx32),
0x40 / 0x80 = one value every 2 / 4 frames; non-constant data is an offset from the animation block.
Translations are texture coordinates in whole-texture units (the title's loops end on whole numbers).

Usage: python3 tools/ds_texanim.py <file.nsbta> [...]  ->  JSON {model: {anim, frames, materials: {name:
{scaleS, scaleT, rot, transS, transT}}}} where each channel is a number or a list (one value per frame).
"""
import json, struct, sys
sys.path.insert(0, "/home/user/Pokemon-Game/tools")
import nitro_g3d as g

NAMES = ["scaleS", "scaleT", "rot", "transS", "transT"]


def channel(d, anim, frames, flags, data, idx):
    if flags & 0x20:
        if idx == 2:
            sin = struct.unpack("<h", struct.pack("<H", data & 0xFFFF))[0] / 4096
            cos = struct.unpack("<h", struct.pack("<H", data >> 16))[0] / 4096
            return round(__import__("math").degrees(__import__("math").atan2(sin, cos)), 4)
        return struct.unpack("<i", struct.pack("<I", data))[0] / 4096
    step = 4 if flags & 0x80 else 2 if flags & 0x40 else 1
    n = (frames + step - 1) // step
    a = anim + data
    if idx == 2:  # rotation arrays are packed sin/cos pairs (fx16 each)
        out = []
        for i in range(n):
            s, c = struct.unpack_from("<hh", d, a + 4 * i)
            out.append(round(__import__("math").degrees(__import__("math").atan2(s / 4096, c / 4096)), 4))
    elif flags & 0x10:
        out = [struct.unpack_from("<h", d, a + 2 * i)[0] / 4096 for i in range(n)]
    else:
        out = [struct.unpack_from("<i", d, a + 4 * i)[0] / 4096 for i in range(n)]
    return [round(out[min(f // step, n - 1)], 6) for f in range(frames)]


def decode(path):
    d = open(path, "rb").read()
    srt = [o for s, o in g.read_container(d) if s == b"SRT0"][0]
    names, elems = g.read_namelist(d, srt + 8, 4)
    a = srt + struct.unpack_from("<I", d, elems[0])[0]
    frames = struct.unpack_from("<H", d, a + 4)[0]
    mats = {}
    mn, me = g.read_namelist(d, a + 8, 40)
    for m, eo in zip(mn, me):
        mats[m] = {NAMES[i]: channel(d, a, *struct.unpack_from("<HxBI", d, eo + 8 * i), i) for i in range(5)}
    return {"anim": names[0], "frames": frames, "materials": mats}


if __name__ == "__main__":
    print(json.dumps({p.rsplit("/", 1)[-1].rsplit(".", 1)[0]: decode(p) for p in sys.argv[1:]}))
