#!/usr/bin/env python3
"""Nintendo ui2d layouts (.bflyt) from Scarlet's UI archives (tools/sv_sarc.py) -> a pane tree.

Header: "FLYT", u16 BOM, u16 header size, u32 version, u32 size, u16 section count. Sections (4-char magic, u32 size):
lyt1 (layout size), txl1 (texture names), fnl1 (font names), mat1 (materials), pan1 / pic1 / txt1 / wnd1 / bnd1 / prt1
(panes; pas1 / pae1 open and close a pane's children), grp1 / grs1 / gre1 (groups), usd1 (user data), cnt1 (control).
Pane base (0x4C after the 8-byte section header): u8 flags (bit 0 visible), u8 origin (bits 0-1 x: 0 centre 1 left
2 right; bits 2-3 y: 0 centre 1 top 2 bottom; bits 4-7 the same for the anchor in the parent), u8 alpha, u8 ex flags,
name[24], user[8], translate xyz, rotate xyz, scale xy, size wh (floats). Picture: 4 corner colours (RGBA8), u16
material, u8 texcoord count, u8 flags, texcoords (4 x uv each). Text: buffer / string bytes, material, font, position,
alignment, flags, italic, string offset, top / bottom colours, font size, char / line spacing, text id offset. Window:
inflation, frame size, frame count, flags, content offset, frame table offset. Part: property count, magnify, properties
(40 bytes), then the part's layout name.
Material (v8; v9 adds 4 bytes after the flags): name[28], u32 flags (bits 0-1 texture maps, 2-3 SRTs, 4-5 texcoord gens, 6-8 TEV stages, 9 alpha compare,
10 blend mode ...), black colour, white colour (RGBA8), then texture maps (u16 texture, u8 wrap S, u8 wrap T) ...

    python3 tools/sv_bflyt.py <file.bflyt>     prints the tree
"""
import json
import struct
import sys


def cstr(b, o, n=None):
    e = b.index(b"\0", o) if n is None else o + n
    return b[o:e].split(b"\0")[0].decode("utf-8", "replace")


def pane_base(b, o):
    flags, origin, alpha, ex = struct.unpack_from("<BBBB", b, o)
    name = cstr(b, o + 4, 24)
    user = cstr(b, o + 28, 8)
    t = struct.unpack_from("<3f", b, o + 36)
    r = struct.unpack_from("<3f", b, o + 48)
    s = struct.unpack_from("<2f", b, o + 60)
    wh = struct.unpack_from("<2f", b, o + 68)
    return {"name": name, "visible": bool(flags & 1), "alpha": alpha, "origin": origin, "user": user,
            "pos": t, "rot": r, "scale": s, "size": wh, "children": []}


def colors(b, o, n=4):
    return [list(b[o + 4 * k:o + 4 * k + 4]) for k in range(n)]


def parse(b):
    assert b[:4] == b"FLYT"
    hs, = struct.unpack_from("<H", b, 6)
    version, size, nsec = struct.unpack_from("<IIH", b, 8)
    out = {"version": hex(version), "textures": [], "fonts": [], "materials": [], "root": None, "groups": []}
    p = hs
    stack, last = [], None
    for _ in range(nsec):
        magic = b[p:p + 4].decode()
        ssize, = struct.unpack_from("<I", b, p + 4)
        d = p + 8
        if magic == "lyt1":
            out["layout"] = {"center": b[d], "width": struct.unpack_from("<f", b, d + 4)[0],
                             "height": struct.unpack_from("<f", b, d + 8)[0], "name": cstr(b, d + 20)}
        elif magic in ("txl1", "fnl1"):
            n, = struct.unpack_from("<H", b, d)
            offs = struct.unpack_from("<%dI" % n, b, d + 4)
            names = [cstr(b, d + 4 + o) for o in offs]
            out["textures" if magic == "txl1" else "fonts"] = names
        elif magic == "mat1":
            n, = struct.unpack_from("<H", b, d)
            offs = struct.unpack_from("<%dI" % n, b, d + 4)
            for o in offs:
                m = p + o
                flags, = struct.unpack_from("<I", b, m + 28)
                ntex = flags & 3
                c0 = m + (36 if version >= 0x9000000 else 32)    # v9 puts 4 more bytes after the flags
                q = c0 + 8
                maps = [struct.unpack_from("<HBB", b, q + 4 * k) for k in range(ntex)]
                q += 4 * ntex
                nsrt = (flags >> 2) & 3
                srts = [struct.unpack_from("<5f", b, q + 20 * k) for k in range(nsrt)]
                out["materials"].append({"name": cstr(b, m, 28), "flags": hex(flags),
                                         "black": list(b[c0:c0 + 4]), "white": list(b[c0 + 4:c0 + 8]),
                                         "textures": [{"tex": t, "wrap": [ws, wt]} for t, ws, wt in maps],
                                         "srt": srts})
        elif magic in ("pan1", "pic1", "txt1", "wnd1", "bnd1", "prt1", "ali1", "scr1"):
            pane = pane_base(b, d)
            pane["type"] = magic[:3]
            e = d + 0x4C
            if magic == "pic1":
                pane["colors"] = colors(b, e)
                pane["material"], ntc, pf = struct.unpack_from("<HBB", b, e + 16)
                pane["uv"] = [struct.unpack_from("<8f", b, e + 20 + 32 * k) for k in range(ntc)]
            elif magic == "txt1":
                buf, strb, mat, font, tpos, talign, tflag, _ = struct.unpack_from("<HHHHBBBB", b, e)
                italic, soff = struct.unpack_from("<fI", b, e + 12)
                tcols = colors(b, e + 20, 2)
                fw, fh, cs, ls, idoff = struct.unpack_from("<4fI", b, e + 28)
                text = b[p + soff:p + soff + strb].decode("utf-16-le", "replace").rstrip("\0") if soff else ""
                pane.update({"material": mat, "font": font, "text": text, "text_pos": tpos, "align": talign,
                             "colors": tcols, "font_size": [fw, fh], "char_space": cs, "line_space": ls,
                             "text_id": cstr(b, p + idoff) if idoff else ""})
            elif magic == "wnd1":
                infl = struct.unpack_from("<4h", b, e)
                fsize = struct.unpack_from("<4H", b, e + 8)
                nframe, wflag = struct.unpack_from("<BB", b, e + 16)
                coff, ftab = struct.unpack_from("<II", b, e + 20)
                c = p + coff
                content = {"colors": colors(b, c), "material": struct.unpack_from("<H", b, c + 16)[0]}
                frames = []
                for k in range(nframe):
                    fo, = struct.unpack_from("<I", b, p + ftab + 4 * k)
                    mi, flip = struct.unpack_from("<HB", b, p + fo)
                    frames.append({"material": mi, "flip": flip})
                pane.update({"inflation": infl, "frame_size": fsize, "window_flags": wflag, "content": content,
                             "frames": frames})
            elif magic == "prt1":
                nprop, mx, my = struct.unpack_from("<Iff", b, e)
                props = []
                for k in range(nprop):
                    q = e + 12 + 40 * k
                    props.append({"name": cstr(b, q, 24), "flags": list(b[q + 24:q + 28])})
                pane.update({"props": props, "magnify": [mx, my],
                             "part": cstr(b, e + 12 + 40 * nprop)})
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
            out["groups"].append(cstr(b, d, 33))
        p += ssize
    return out


def show(node, depth=0):
    extra = ""
    if node["type"] == "pic":
        extra = "mat %d" % node["material"]
    elif node["type"] == "txt":
        extra = "text %r id %r" % (node["text"][:30], node["text_id"])
    elif node["type"] == "prt":
        extra = "part %s" % node["part"]
    elif node["type"] == "wnd":
        extra = "window mat %d, %d frames" % (node["content"]["material"], len(node["frames"]))
    print("%s%s %s pos %s size %s %s%s" % ("  " * depth, node["type"], node["name"],
                                          tuple(round(v) for v in node["pos"][:2]),
                                          tuple(round(v) for v in node["size"]), extra,
                                          "" if node["visible"] else " (hidden)"))
    for c in node["children"]:
        show(c, depth + 1)


if __name__ == "__main__":
    L = parse(open(sys.argv[1], "rb").read())
    print(json.dumps({k: L[k] for k in ("version", "layout", "textures", "fonts")}, indent=1))
    print(len(L["materials"]), "materials")
    show(L["root"])
