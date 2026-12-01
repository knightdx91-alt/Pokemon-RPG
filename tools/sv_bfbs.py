#!/usr/bin/env python3
"""Read FlatBuffers binary schemas (.bfbs, magic "BFBS" at byte 4) that Scarlet ships next to some data tables.

They give the real table / field / enum names for the data files beside them. Layout = flatbuffers reflection.fbs:
Schema {0 objects, 1 enums, 2 file_ident, 3 file_ext, 4 root_table}; Object {0 name, 1 fields, 2 is_struct, 3 minalign,
4 bytesize}; Field {0 name, 1 type, 2 id, 3 offset, 4 default_integer, 5 default_real}; Type {0 base_type, 1 element,
2 index}; Enum {0 name, 1 values {0 name, 1 value}, 2 is_union, 3 underlying_type}.

    python3 tools/sv_bfbs.py <file.bfbs>                  prints the schema as .fbs-like text
    python3 tools/sv_bfbs.py <romfs> <path/x_array.bin>     decodes a data file with its x_array.bfbs -> JSON

decode(data, schema_bytes) turns a data file into Python objects with the schema's own field names (enums as their names).
"""
import json
import struct
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sv_fb as fb  # noqa: E402

BASE = ["none", "utype", "bool", "byte", "ubyte", "short", "ushort", "int", "uint", "long", "ulong", "float", "double",
        "string", "vector", "obj", "union", "array", "vector64"]


def parse(b):
    if b[4:8] != b"BFBS":
        return None
    r = fb.root(b)
    objs, enums = r.vec_table(0), r.vec_table(1)
    enum_names = [e.string(0) for e in enums]
    obj_names = [o.string(0) for o in objs]

    def tname(t):
        bt, el, ix = t.scalar(0, "B"), t.scalar(1, "B"), t.scalar(2, "i", -1)
        def one(code):
            if code == 15 and 0 <= ix < len(obj_names):
                return obj_names[ix]
            if code in (3, 4, 5, 6, 7, 8, 9, 10) and 0 <= ix < len(enum_names):
                return enum_names[ix]
            return BASE[code] if code < len(BASE) else str(code)
        if bt == 14:
            return "[%s]" % one(el)
        return one(bt)

    out = {"root": r.table(4).string(0) if r.table(4) else None, "objects": {}, "enums": {}}
    for o in objs:
        fields = sorted(((f.scalar(2, "H"), f.string(0), tname(f.table(1))) for f in o.vec_table(1)))
        raw = sorted(((f.scalar(2, "H"), f.string(0), f.table(1).scalar(0, "B"), f.table(1).scalar(1, "B"),
                       f.table(1).scalar(2, "i", -1), f.scalar(3, "H")) for f in o.vec_table(1)))
        out["objects"][o.string(0)] = {"struct": bool(o.scalar(2, "B")), "fields": fields, "raw": raw,
                                       "size": o.scalar(4, "i")}
    out["_objs"] = obj_names
    out["_enums"] = enum_names
    for e in enums:
        out["enums"][e.string(0)] = [(v.string(0), v.scalar(1, "q")) for v in e.vec_table(1)]
    return out


SCALAR = {2: "?", 3: "b", 4: "B", 5: "h", 6: "H", 7: "i", 8: "I", 9: "q", 10: "Q", 11: "f", 12: "d"}
SIZE = {2: 1, 3: 1, 4: 1, 5: 2, 6: 2, 7: 4, 8: 4, 9: 8, 10: 8, 11: 4, 12: 8}


def decode(data, schema_bytes):
    s = parse(schema_bytes)
    objs, enums = s["objects"], s["enums"]

    def enum_name(ix, v):
        if 0 <= ix < len(s["_enums"]):
            for n, val in enums[s["_enums"][ix]]:
                if val == v:
                    return n
        return v

    def struct_at(name, pos):
        o = objs[name]
        out = {}
        for fid, fname, bt, el, ix, off in o["raw"]:
            p = pos + off
            if bt == 15:
                out[fname] = struct_at(s["_objs"][ix], p)
            elif bt in SCALAR:
                v = struct.unpack_from("<" + SCALAR[bt], data, p)[0]
                out[fname] = enum_name(ix, v) if ix >= 0 and bt != 11 else v
        return out

    def table(name, t):
        o = objs[name]
        out = {}
        for fid, fname, bt, el, ix, off in o["raw"]:
            if bt in SCALAR:
                v = t.scalar(fid, SCALAR[bt])
                out[fname] = enum_name(ix, v) if ix >= 0 and bt not in (11, 12) else v
            elif bt == 13:
                out[fname] = t.string(fid) if t.has(fid) else ""
            elif bt == 15:
                sub = s["_objs"][ix]
                if not t.has(fid):
                    out[fname] = None
                elif objs[sub]["struct"]:
                    out[fname] = struct_at(sub, t.pos + t.off(fid))
                else:
                    out[fname] = table(sub, t.table(fid))
            elif bt == 14:
                p, n = t.vec_raw(fid)
                if p is None:
                    out[fname] = []
                elif el == 15:
                    sub = s["_objs"][ix]
                    if objs[sub]["struct"]:
                        size = objs[sub]["size"]
                        out[fname] = [struct_at(sub, p + size * k) for k in range(n)]
                    else:
                        out[fname] = [table(sub, x) for x in t.vec_table(fid)]
                elif el == 13:
                    out[fname] = t.vec_string(fid)
                elif el in SCALAR:
                    vals = list(struct.unpack_from("<%d%s" % (n, SCALAR[el]), data, p))
                    out[fname] = [enum_name(ix, v) for v in vals] if ix >= 0 and el not in (11, 12) else vals
        return out

    return table(s["root"], fb.root(data))


def text(s):
    lines = ["// root: %s" % s["root"]]
    s = {k: v for k, v in s.items() if not k.startswith("_")}
    for name, vals in s["enums"].items():
        lines.append("enum %s { %s }" % (name, ", ".join("%s = %d" % v for v in vals)))
    for name, o in s["objects"].items():
        lines.append("%s %s {" % ("struct" if o["struct"] else "table", name))
        lines += ["  %s: %s; // field %d" % (n, t, i) for i, n, t in o["fields"]]
        lines.append("}")
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        print(text(parse(open(sys.argv[1], "rb").read())))
    else:
        import sv_trinity
        rf = sv_trinity.Romfs(sys.argv[1])
        print(json.dumps(decode(rf.file(sys.argv[2]), rf.file(sys.argv[2][:-4] + ".bfbs")), ensure_ascii=False, indent=1))
