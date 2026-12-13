"""HGSS reference pictures for a region's routes: every land cell of the layout converted with apicula (glb + its PNGs)
and a placement list in OUR world metres, for tools/kit/hgss_top.gd to draw top-down beside our own top-downs.

  python3 tools/kit/hgss_render.py <HGSS extraction (johto)> <layout.json> <out dir>

-> <out>/<land>/<model>.glb (+ textures) and <out>/cells.json [{glb, x, y, z, map}] (cell centre; 16 HGSS units = 1 m).
Nothing here is committed: the converted HGSS files stay in <out> (ephemeral)."""
import json
import os
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hgss_layout import APICULA  # noqa: E402
import compose_region as C  # noqa: E402


def main():
    ext, layout, out = sys.argv[1:4]
    os.makedirs(out, exist_ok=True)
    man = json.load(open(os.path.join(ext, 'MANIFEST.json')))['maps']
    L = json.load(open(layout))
    # the cells compose_region keeps: named maps + filler cells touching one (they take their neighbour's texture set)
    named = {(c['col'], c['row']): c for c in L['cells'] if c['map'] != 'MAP_EVERYWHERE'}
    cells = [c for c in L['cells'] if c['map'] != 'MAP_EVERYWHERE' or any(
        (c['col'] + dc, c['row'] + dr) in named for dc in (-1, 0, 1) for dr in (-1, 0, 1))]
    c0, r0 = min(c['col'] for c in cells), min(c['row'] for c in cells)
    first = next((c for c in cells if c['map'] == 'MAP_NEW_BARK'), cells[0])
    ox, oz = (first['col'] - c0) * C.CELL, (first['row'] - r0) * C.CELL

    def texset_of(c):
        if c['map'] in man:
            return man[c['map']].get('texset')
        nb = [named[(c['col'] + dc, c['row'] + dr)] for dc in (-1, 0, 1) for dr in (-1, 0, 1)
              if (c['col'] + dc, c['row'] + dr) in named]
        return next((man[n['map']].get('texset') for n in nb if n['map'] in man), None)
    res = []
    for c in cells:
        texset = texset_of(c)
        if texset is None:
            continue
        d = os.path.join(out, '%04d' % c['land'])
        if not os.path.isdir(d) or not any(f.endswith('.glb') for f in os.listdir(d)):
            raw = open(os.path.join(ext, 'land', '%04d.bin' % c['land']), 'rb').read()
            a, p, m, b = struct.unpack_from('<4I', raw, 0)
            base = 0x14 + struct.unpack_from('<H', raw, 0x12)[0]
            os.makedirs(d, exist_ok=True)
            src = os.path.join(d, 'land.nsbmd')
            open(src, 'wb').write(raw[base + a + p:base + a + p + m])
            subprocess.run([APICULA, 'convert', src, os.path.join(ext, 'textures', '%04d.nsbtx' % texset), '-o', d, '-f',
                            'glb', '--overwrite'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            os.remove(src)
        g = [f for f in os.listdir(d) if f.endswith('.glb')]
        if not g:
            continue
        x = (c['col'] - c0) * C.CELL + C.CELL / 2 - ox
        z = (c['row'] - r0) * C.CELL + C.CELL / 2 - oz
        res.append({'glb': os.path.join(d, g[0]), 'x': x, 'y': c.get('alt', 0) * 0.5, 'z': z, 'map': c['map']})
    json.dump(res, open(os.path.join(out, 'cells.json'), 'w'))
    print(len(res), 'cells')


if __name__ == '__main__':
    main()
