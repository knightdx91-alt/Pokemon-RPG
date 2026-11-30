#!/usr/bin/env python3
"""
Read the DS lighting values of every material in an NSBMD, for the game's DS-style shader.

Per material (NSBMD MDL0 material, nsbmd docs): 0x04 diffuse+ambient (RGB555 each; bit 15 = "diffuse is
the vertex colour"), 0x08 specular+emission (RGB555 each; bit 15 = shininess table), 0x0C polygon attributes
(bits 0-3 lights enabled, 4-5 mode, 6-7 faces drawn: 1 back, 2 front, 3 both; 16-20 alpha 0-31).

Usage: python3 tools/ds_materials.py <model.nsbmd> [...]  ->  JSON on stdout, keyed by model then material.
"""
import json, struct, sys
sys.path.insert(0, "/home/user/Pokemon-Game/tools")
import nitro_g3d as g


def rgb(v):
    return [round(((v >> s) & 31) / 31.0, 4) for s in (0, 5, 10)]


def materials(path):
    data = open(path, "rb").read()
    m = g.find_model(data)
    base = m.materials_off
    names, elems = g.read_namelist(data, base + 4, 4)
    out = {}
    for name, eo in zip(names, elems):
        mo = base + struct.unpack_from("<I", data, eo)[0]
        da, se, pa = struct.unpack_from("<III", data, mo + 4)
        out[name] = {
            "diffuse": rgb(da), "vertexColor": bool(da & 0x8000), "ambient": rgb(da >> 16),
            "specular": rgb(se), "shininessTable": bool(se & 0x8000), "emission": rgb(se >> 16),
            "lights": pa & 0xF, "mode": (pa >> 4) & 3, "cull": (pa >> 6) & 3, "alpha": (pa >> 16) & 31,
        }
    return out


if __name__ == "__main__":
    print(json.dumps({p.rsplit("/", 1)[-1].rsplit(".", 1)[0]: materials(p) for p in sys.argv[1:]}, indent=1))
