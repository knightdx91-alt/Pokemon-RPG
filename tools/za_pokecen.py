#!/usr/bin/env python3
"""Legends Z-A's Pokémon Center as one model: the corner building's facade (out), its inside shell (in), the counter and
shelves (komono) and the healing machine, in Z-A's own coordinates (metres; floor at y 0.5; the entrance is the arch on the
+x / +z corner, facing (1, 1)).

    python3 tools/za_pokecen.py <Z-A romfs> [out.glb]       (default build/sv/za_pokecen.glb)

Z-A places the machine with a scene file we don't read; it goes behind the counter here (MACHINE_AT).
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sv_trinity, sv_model

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
BASE = 'field/model/t1/t1_b/t1_b_pokemon_center/t1_b_pokemon_center_%s.trmdl'
PARTS = ['out', 'in', 'komono']
MACHINE_AT = (-1.0, 0.5, -4.85)


def main():
    rf = sv_trinity.Romfs(sys.argv[1])
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'build/sv/za_pokecen.glb')
    sv_model.MAX_TEX = 1024
    g = sv_model.Glb()
    cache = {}
    for p in PARTS:
        sv_model.convert(rf, BASE % p, None, glb=g, tex_cache=cache)
    m = np.eye(4); m[:3, 3] = MACHINE_AT
    sv_model.convert(rf, BASE % 'machine', None, glb=g, transform=m, tex_cache=cache)
    g.write(out)
    print(out, os.path.getsize(out) >> 10, 'KB')


if __name__ == '__main__':
    main()
