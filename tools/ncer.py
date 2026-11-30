"""Nitro sprite cells (the decomp's *_cell.json / *_anim.json + nitrogfx PNG + JASC .pal) -> RGBA images.

OAM sizes from the GBA/DS OBJ shape x size table; positions are signed (X 9-bit, Y 8-bit) around the cell origin.
1D tile mapping: each OAM's tiles are consecutive from CharName (in 8x8 4bpp tiles, shifted by the mapping
boundary for mappingType > 0), row-major within the object.
"""
import json
from PIL import Image

SIZES = {0: [(8, 8), (16, 16), (32, 32), (64, 64)], 1: [(16, 8), (32, 8), (32, 16), (64, 32)],
         2: [(8, 16), (8, 32), (16, 32), (32, 64)]}


def jasc(path):
    L = open(path).read().split()
    n = int(L[2])
    return [(int(L[3 + i * 3]), int(L[4 + i * 3]), int(L[5 + i * 3])) for i in range(n)]


class Cells:
    def __init__(self, png, cell_json, pal, anim_json=None):
        im = Image.open(png)
        self.w, self.h = im.size
        px = im.load()
        self.tiles = []
        for ty in range(self.h // 8):
            for tx in range(self.w // 8):
                self.tiles.append([px[tx * 8 + x, ty * 8 + y] & 15 for y in range(8) for x in range(8)])
        c = json.load(open(cell_json))
        self.cells = c['cells']
        self.shift = {0: 0, 1: 0, 2: 1, 3: 2, 4: 3}.get(c.get('mappingType', 0), 0)
        self.pal = jasc(pal) if isinstance(pal, str) else pal
        a = json.load(open(anim_json)) if anim_json else {}
        self.anims = a.get('sequences', [])
        self.results = a.get('animationResults', [])

    def frames(self, seq):
        """[(cell index, delay)] for an animation sequence (resultId -> animationResults[].index)."""
        out = []
        for f in self.anims[seq]['frameData']:
            r = self.results[f['resultId']] if self.results else {'index': f['resultId']}
            out.append((r['index'], f['frameDelay']))
        return out

    def bounds(self, idx):
        xs, ys = [], []
        for o in self.cells[idx]['OAM']:
            w, h = SIZES[o['Attr0']['Shape']][o['Attr1']['Size']]
            x = o['Attr1']['XCoordinate']; y = o['Attr0']['YCoordinate']
            x = x - 512 if x >= 256 else x; y = y - 256 if y >= 128 else y
            xs += [x, x + w]; ys += [y, y + h]
        return (min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 0, 0)

    def render(self, idx, pal_override=None):
        """-> (image, origin_x, origin_y): the cell drawn with its origin at (ox, oy) in the image."""
        x0, y0, x1, y1 = self.bounds(idx)
        img = Image.new('RGBA', (max(1, x1 - x0), max(1, y1 - y0)), (0, 0, 0, 0))
        p = img.load()
        for o in reversed(self.cells[idx]['OAM']):
            w, h = SIZES[o['Attr0']['Shape']][o['Attr1']['Size']]
            x = o['Attr1']['XCoordinate']; y = o['Attr0']['YCoordinate']
            x = x - 512 if x >= 256 else x; y = y - 256 if y >= 128 else y
            base = o['Attr2']['CharName'] << self.shift
            bank = o['Attr2']['Palette'] if pal_override is None else pal_override
            hf = o['Attr1'].get('HFlip', False) if isinstance(o['Attr1'], dict) else False
            for ty in range(h // 8):
                for tx in range(w // 8):
                    ti = base + ty * (w // 8) + tx
                    if ti >= len(self.tiles):
                        continue
                    t = self.tiles[ti]
                    for yy in range(8):
                        for xx in range(8):
                            v = t[yy * 8 + xx]
                            if v:
                                p[x - x0 + tx * 8 + xx, y - y0 + ty * 8 + yy] = self.pal[bank * 16 + v] + (255,)
        return img, -x0, -y0
