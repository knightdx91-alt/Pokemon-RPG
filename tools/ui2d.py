#!/usr/bin/env python3
"""Nintendo ui2d (LayoutKit) layouts and animations -> JSON + PNG for the game's layout player (game/scripts/ui2d.gd).
Used for Pokémon Legends Z-A's menus (owner, 1 Dec 2026: "the menus need to be exactly like Legends Z-A").

    python3 tools/ui2d.py <archive dir (tools/sv_sarc.py out)> <out dir> [--lib <shared archive dir> ...]

An archive dir holds blyt/*.bflyt, anim/*.bflan, timg/__Combined.bntx (every texture), fcpx/*.bfcpx (font names).
Writes <out>/layouts/<name>.json (pane tree, materials, textures, fonts, groups), <out>/anims/<name>.json, and every
texture to <out>/tex/<name>.png. Formats (version 0x09000000, little endian):

BFLYT: "FLYT", BOM, header size, version, size, section count. Sections: lyt1 (u8 origin, size w h), txl1 / fnl1 (names),
mat1 (materials), pan1 / pic1 / txt1 / wnd1 / bnd1 / prt1 / ali1 / scr1 (panes; pas1 / pae1 = children of the last pane),
grp1 (groups; grs1 / gre1 = subgroups), usd1 (user data of the last pane), cnt1 (control).
Pane: u8 flags (bit0 visible, bit1 influenced alpha), u8 origin (bits 0-1 x: centre/left/right, 2-3 y: centre/top/bottom,
4-7 the same for the parent's anchor), u8 alpha, u8 flags2, name[24], user[8], translate xyz, rotate xyz, scale xy, size wh.
Material (v9): name[28], u32 flags (0-1 texture maps, 2-3 texture SRTs, 4-5 coord gens, 6-8 TEV stages, 9 alpha compare,
10 blend mode, 11 texture only, 12 blend logic, 13 indirect, 14-15 projection maps, 16 font shadow, 17 detailed combiner,
18 combiner user shader), u32 v9 extra, black colour, white colour, then texture maps (u16 texture, u8 wrap S, u8 wrap T),
SRTs (translate xy, rotate, scale xy), coord gens (u8 matrix, u8 source, u16, then 8 bytes from v8), TEV stages (4 B),
alpha compare (u8 function, pad, f32 ref), blend mode / logic (u8 op, src, dst, logic).
BFLAN: "FLAN" ... pat1 (u16 order, u16 group count, u32 name offset, u32 groups offset, s16 start, s16 end, u8 binding),
pai1 (u16 frames, u8 loop, pad, u16 texture count, u16 entry count, u32 entries offset, texture names; entries: name[28],
u8 info count, u8 kind (0 pane, 1 material, 2 user data), pad 2, offsets -> info: tag (FLPA FLVC FLVI FLMC FLTS FLTP ...),
u8 target count, pad 3, offsets -> target: u8 index, u8 target, u8 curve (0 constant, 1 step, 2 hermite), pad, u16 keys,
pad 2, u32 keys offset; keys: hermite = frame, value, slope (f32); step = frame (f32), value u16, pad.
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def cstr(b, o, n=None):
    e = b.index(b"\0", o) if n is None else o + n
    return b[o:e].split(b"\0")[0].decode("utf-8", "replace")


def color(b, o):
    return list(b[o:o + 4])


def pane_base(b, o):
    flags, origin, alpha, ex = struct.unpack_from("<BBBB", b, o)
    return {"name": cstr(b, o + 4, 24), "visible": bool(flags & 1), "influence_alpha": bool(flags & 2),
            "alpha": alpha, "origin": origin, "user": cstr(b, o + 28, 8),
            "pos": list(struct.unpack_from("<3f", b, o + 36)), "rot": list(struct.unpack_from("<3f", b, o + 48)),
            "scale": list(struct.unpack_from("<2f", b, o + 60)), "size": list(struct.unpack_from("<2f", b, o + 68)),
            "children": []}


def material(b, m, version):
    flags, = struct.unpack_from("<I", b, m + 28)
    q = m + (36 if version >= 0x8000000 else 32)
    out = {"name": cstr(b, m, 28), "flags": flags, "black": color(b, q), "white": color(b, q + 4), "maps": [], "srt": [],
           "gens": [], "blend": None, "alpha_cmp": None}
    q += 8
    for k in range(flags & 3):
        t, ws, wt = struct.unpack_from("<HBB", b, q)
        out["maps"].append({"tex": t, "wrap": [ws, wt]})
        q += 4
    for k in range((flags >> 2) & 3):
        out["srt"].append(list(struct.unpack_from("<5f", b, q)))
        q += 20
    for k in range((flags >> 4) & 3):
        out["gens"].append(list(struct.unpack_from("<BB", b, q)))
        q += 4 + (8 if version >= 0x8000000 else 0)
    q += 4 * ((flags >> 6) & 7)                    # TEV stages
    if flags & (1 << 9):
        f, ref = struct.unpack_from("<B3xf", b, q)
        out["alpha_cmp"] = [f, ref]
        q += 8
    if flags & (1 << 10):
        out["blend"] = list(b[q:q + 4])           # op, src, dst, logic
        q += 4
    if flags & (1 << 12):
        out["blend_alpha"] = list(b[q:q + 4])
        q += 4
    return out


def pane_section(b, p, magic, version):
    d = p + 8
    pane = pane_base(b, d)
    pane["type"] = magic[:3]
    e = d + 0x4C
    if magic == "pic1":
        pane["colors"] = [color(b, e + 4 * k) for k in range(4)]
        pane["material"], ntc, pf = struct.unpack_from("<HBB", b, e + 16)
        pane["uv"] = [list(struct.unpack_from("<8f", b, e + 20 + 32 * k)) for k in range(ntc)]
    elif magic == "txt1":
        buf, strb, mat, font, tpos, talign, tflag, _ = struct.unpack_from("<HHHHBBBB", b, e)
        italic, soff = struct.unpack_from("<fI", b, e + 12)
        fw, fh, cs, ls, idoff = struct.unpack_from("<4fI", b, e + 28)
        text = b[p + soff:p + soff + strb].decode("utf-16-le", "replace").rstrip("\0") if soff and strb else ""
        pane.update({"material": mat, "font": font, "text": text, "text_pos": tpos, "align": talign, "text_flags": tflag,
                     "colors": [color(b, e + 20), color(b, e + 24)], "font_size": [fw, fh], "char_space": cs,
                     "line_space": ls, "text_id": cstr(b, p + idoff) if idoff and p + idoff < len(b) else "",
                     "max_chars": buf // 2})
    elif magic == "wnd1":
        infl = struct.unpack_from("<4h", b, e)
        fsize = struct.unpack_from("<4H", b, e + 8)
        nframe, wflag = struct.unpack_from("<BB", b, e + 16)
        coff, ftab = struct.unpack_from("<II", b, e + 20)
        c = p + coff
        nuv = b[c + 18]
        content = {"colors": [color(b, c + 4 * k) for k in range(4)], "material": struct.unpack_from("<H", b, c + 16)[0],
                   "uv": [list(struct.unpack_from("<8f", b, c + 20 + 32 * k)) for k in range(nuv)]}
        frames = []
        for k in range(nframe):
            fo, = struct.unpack_from("<I", b, p + ftab + 4 * k)
            mi, flip = struct.unpack_from("<HB", b, p + fo)
            frames.append({"material": mi, "flip": flip})
        pane.update({"inflation": list(infl), "frame_size": list(fsize), "window_flags": wflag, "content": content,
                     "frames": frames})
    elif magic == "ali1":                             # alignment pane: lays its children out in a row
        if struct.unpack_from("<I", b, p + 4)[0] >= 0x54 + 12:
            ah, av, _, _, sp, fl0, fl1, _, _ = struct.unpack_from("<BBBBfBBBB", b, e)
            pane.update({"align_h": ah, "align_v": av, "spacing": sp, "ali_flags": [fl0, fl1]})
    elif magic == "prt1":
        nprop, mx, my = struct.unpack_from("<Iff", b, e)
        props = []
        for k in range(nprop):
            q = e + 12 + 40 * k
            name = cstr(b, q, 24)
            usage = list(b[q + 24:q + 28])
            poff, uoff, boff = struct.unpack_from("<III", b, q + 28)
            prop = {"name": name, "usage": usage}
            if poff:                                  # a pane that replaces the part's own pane of this name
                mg = b[p + poff:p + poff + 4].decode("ascii", "replace")
                if mg in ("pic1", "txt1", "wnd1", "pan1", "bnd1", "prt1"):
                    prop["pane"] = pane_section(b, p + poff, mg, version)
            if boff:                                  # basic info override: user name, translate, rotate, scale, size, alpha
                prop["basic"] = {"user": cstr(b, p + boff, 8), "pos": list(struct.unpack_from("<3f", b, p + boff + 8)),
                                 "rot": list(struct.unpack_from("<3f", b, p + boff + 20)),
                                 "scale": list(struct.unpack_from("<2f", b, p + boff + 32)),
                                 "size": list(struct.unpack_from("<2f", b, p + boff + 40)),
                                 "alpha": b[p + boff + 48]}
            props.append(prop)
        pane.update({"props": props, "magnify": [mx, my], "part": cstr(b, e + 12 + 40 * nprop)})
    return pane


def parse_layout(b):
    assert b[:4] == b"FLYT"
    hs, = struct.unpack_from("<H", b, 6)
    version, size, nsec = struct.unpack_from("<IIH", b, 8)
    out = {"version": version, "textures": [], "fonts": [], "materials": [], "root": None, "groups": []}
    p = hs
    stack, last, gstack = [], None, []
    for _ in range(nsec):
        magic = b[p:p + 4].decode("ascii", "replace")
        ssize, = struct.unpack_from("<I", b, p + 4)
        d = p + 8
        if magic == "lyt1":
            out["layout"] = {"center": b[d], "width": struct.unpack_from("<f", b, d + 4)[0],
                             "height": struct.unpack_from("<f", b, d + 8)[0]}
        elif magic in ("txl1", "fnl1"):
            n, = struct.unpack_from("<H", b, d)
            offs = struct.unpack_from("<%dI" % n, b, d + 4)
            out["textures" if magic == "txl1" else "fonts"] = [cstr(b, d + 4 + o) for o in offs]
        elif magic == "mat1":
            n, = struct.unpack_from("<H", b, d)
            for o in struct.unpack_from("<%dI" % n, b, d + 4):
                out["materials"].append(material(b, p + o, version))
        elif magic in ("pan1", "pic1", "txt1", "wnd1", "bnd1", "prt1", "ali1", "scr1"):
            pane = pane_section(b, p, magic, version)
            if stack:
                stack[-1]["children"].append(pane)
            else:
                out["root"] = pane
            last = pane
        elif magic == "pas1":
            stack.append(last)
        elif magic == "pae1":
            stack.pop()
        elif magic == "grp1":
            name = cstr(b, d, 34)
            n, = struct.unpack_from("<H", b, d + 34)
            panes = [cstr(b, d + 36 + 24 * k, 24) for k in range(n)]
            g = {"name": name, "panes": panes, "children": []}
            (gstack[-1]["children"] if gstack else out["groups"]).append(g)
            last_g = g
        elif magic == "grs1":
            gstack.append(last_g)
        elif magic == "gre1":
            gstack.pop()
        p += ssize
    return out


TAGS = {"FLPA", "FLVC", "FLVI", "FLMC", "FLTS", "FLTP", "FLIM", "FLAC", "FLCT", "FLEU", "FLMA", "FLFS"}


def parse_anim(b):
    assert b[:4] == b"FLAN"
    hs, = struct.unpack_from("<H", b, 6)
    version, size, nsec = struct.unpack_from("<IIH", b, 8)
    out = {"tag": None, "frames": 0, "loop": False, "textures": [], "panes": {}, "materials": {}}
    p = hs
    for _ in range(nsec):
        magic = b[p:p + 4].decode("ascii", "replace")
        ssize, = struct.unpack_from("<I", b, p + 4)
        d = p + 8
        if magic == "pat1":
            order, ng, noff, goff, start, end = struct.unpack_from("<HHIIhh", b, d)
            out["tag"] = {"name": cstr(b, p + noff), "start": start, "end": end,
                          "groups": [cstr(b, p + goff + 28 * k, 28) for k in range(ng)]}
        elif magic == "pai1":
            frames, loop = struct.unpack_from("<HB", b, d)
            ntex, nent, eoff = struct.unpack_from("<HHI", b, d + 4)
            out["frames"], out["loop"] = frames, bool(loop)
            toffs = struct.unpack_from("<%dI" % ntex, b, d + 12)
            out["textures"] = [cstr(b, d + 12 + o) for o in toffs]
            for eo in struct.unpack_from("<%dI" % nent, b, p + eoff):
                e = p + eo
                name = cstr(b, e, 28)
                ninfo, kind = struct.unpack_from("<BB", b, e + 28)
                tracks = []
                for io in struct.unpack_from("<%dI" % ninfo, b, e + 32):
                    i = e + io
                    tag = b[i:i + 4].decode("ascii", "replace")
                    ntar = b[i + 4]
                    for to in struct.unpack_from("<%dI" % ntar, b, i + 8):
                        t = i + to
                        idx, target, curve = struct.unpack_from("<BBB", b, t)
                        nkeys, = struct.unpack_from("<H", b, t + 4)
                        koff, = struct.unpack_from("<I", b, t + 8)
                        keys = []
                        for k in range(nkeys):
                            kq = t + koff + (12 if curve == 2 else 8) * k
                            if curve == 2:
                                keys.append(list(struct.unpack_from("<3f", b, kq)))
                            else:
                                f, v = struct.unpack_from("<fH", b, kq)
                                keys.append([f, v, 0.0])
                        tracks.append({"tag": tag, "index": idx, "target": target, "curve": curve, "keys": keys})
                (out["materials"] if kind == 1 else out["panes"]).setdefault(name, []).extend(tracks)
        p += ssize
    return out


def export(src, out, libs=()):
    import sv_bntx
    os.makedirs(os.path.join(out, "layouts"), exist_ok=True)
    os.makedirs(os.path.join(out, "anims"), exist_ok=True)
    os.makedirs(os.path.join(out, "tex"), exist_ok=True)
    n_l = n_a = n_t = 0
    for f in sorted(os.listdir(os.path.join(src, "blyt"))):
        L = parse_layout(open(os.path.join(src, "blyt", f), "rb").read())
        json.dump(L, open(os.path.join(out, "layouts", f[:-6] + ".json"), "w"), separators=(",", ":"))
        n_l += 1
    if os.path.isdir(os.path.join(src, "anim")):
        for f in sorted(os.listdir(os.path.join(src, "anim"))):
            A = parse_anim(open(os.path.join(src, "anim", f), "rb").read())
            json.dump(A, open(os.path.join(out, "anims", f[:-6] + ".json"), "w"), separators=(",", ":"))
            n_a += 1
    for f in (os.listdir(os.path.join(src, "timg")) if os.path.isdir(os.path.join(src, "timg")) else []):
        b = open(os.path.join(src, "timg", f), "rb").read()
        k = 0
        while True:
            try:
                name, img, info = sv_bntx.read(b, tex=k)
            except Exception:
                break
            img = sv_bntx.apply_channels(img, info.get("channels", ()))
            img.save(os.path.join(out, "tex", name + ".png"))
            k += 1
            n_t += 1
    print("%s: %d layouts, %d animations, %d textures" % (os.path.basename(src.rstrip("/")), n_l, n_a, n_t))


def index(root):
    """Keep each texture once (first archive in name order that has it), drop textures no layout or animation names,
    and write <root>/tex_index.json {texture: archive} for ui2d.gd."""
    refs = set()
    arcs = sorted(a for a in os.listdir(root) if os.path.isdir(os.path.join(root, a, "layouts")))
    for a in arcs:
        for f in os.listdir(os.path.join(root, a, "layouts")):
            refs |= set(json.load(open(os.path.join(root, a, "layouts", f)))["textures"])
        for f in os.listdir(os.path.join(root, a, "anims")):
            refs |= set(json.load(open(os.path.join(root, a, "anims", f))).get("textures", []))
    idx = {}
    for a in arcs:
        td = os.path.join(root, a, "tex")
        for f in sorted(os.listdir(td)):
            if not f.endswith(".png"):
                continue
            n = f[:-4]
            if n not in refs or n in idx:
                os.remove(os.path.join(td, f))
                continue
            idx[n] = a
    json.dump(idx, open(os.path.join(root, "tex_index.json"), "w"), separators=(",", ":"), sort_keys=True)
    print(len(idx), "textures indexed")


if __name__ == "__main__":
    if sys.argv[1] == "--index":
        index(sys.argv[2])
    else:
        export(sys.argv[1], sys.argv[2])
