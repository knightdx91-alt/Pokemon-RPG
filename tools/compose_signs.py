#!/usr/bin/env python3
"""
Platinum's signposts, rebuilt from the decomp (res/graphics/signposts: signpost_frame.png = 18 frame tiles, signpost.pal
= one 16-colour row per type, city_map_*.png / route_map_NN.png = the 6x4-tile pictures), laid out as
src/render_window.c does:
  - SIGNPOST_TYPE_MAP (0, brown) / ARROW (1, green): window at tile (9, 19), 20 x 4 (FieldMessage_AddSignpostWindow),
    frame by DrawSignpostFrame (tiles at x-9 .. x+w+2, the picture's 6 x 4 tiles at x-7, inner edge tile 8 at x-1);
  - LANDMARK (2, grey) / SCROLLING (3, blue): window at (2, 19), 27 x 4, frame by DrawMessageBoxFrame;
  - the window is filled with colour 15 of the type's row and text uses colours 1 (white) / 2 (shadow).
Outputs in <out>: frame_<type>.png (256x192, transparent elsewhere), city_<name>.png / route_<NN>.png (48x32, the
picture in its type's colours) and signs.json ({type: {fill, fg, shadow, win: [x, w]}}, picture order lists).
Usage: python3 tools/compose_signs.py <pokeplatinum> <out_dir>
"""
import json, os, sys
from PIL import Image


def main():
    repo, out = sys.argv[1:3]
    os.makedirs(out, exist_ok=True)
    d = os.path.join(repo, 'res/graphics/signposts')
    rows = open(os.path.join(d, 'signpost.pal')).read().split('\n')[3:]
    pal = [tuple(map(int, r.split())) for r in rows if r.strip()]
    frame = Image.open(os.path.join(d, 'signpost_frame.png'))
    tiles = [frame.crop(((i % 6) * 8, (i // 6) * 8, (i % 6) * 8 + 8, (i // 6) * 8 + 8)) for i in range(18)]

    def rgba(im, t):
        o = Image.new('RGBA', im.size, (0, 0, 0, 0))
        for y in range(im.height):
            for x in range(im.width):
                v = im.getpixel((x, y)) & 15
                if v:
                    o.putpixel((x, y), pal[t * 16 + v] + (255,))
        return o

    meta = {}
    for t in range(4):
        img = Image.new('RGBA', (256, 192), (0, 0, 0, 0))
        def put(i, x, y, w=1, h=1):
            for yy in range(h):
                for xx in range(w):
                    img.alpha_composite(rgba(tiles[i], t), ((x + xx) * 8, (y + yy) * 8))
        if t in (0, 1):
            x, y, w, h = 9, 19, 20, 4
            put(0, x - 9, y - 1); put(1, x - 8, y - 1); put(2, x - 7, y - 1, w + 7, 1); put(3, x + w, y - 1)
            put(4, x + w + 1, y - 1); put(5, x + w + 2, y - 1)
            put(6, x - 9, y, 1, h); put(7, x - 8, y, 1, h); put(8, x - 1, y, 1, h); put(9, x + w, y, 1, h)
            put(10, x + w + 1, y, 1, h); put(11, x + w + 2, y, 1, h)
            put(12, x - 9, y + h); put(13, x - 8, y + h); put(14, x - 7, y + h, w + 7, 1); put(15, x + w, y + h)
            put(16, x + w + 1, y + h); put(17, x + w + 2, y + h)
        else:
            x, y, w, h = 2, 19, 27, 4
            put(0, x - 2, y - 1); put(1, x - 1, y - 1); put(2, x, y - 1, w, 1); put(3, x + w, y - 1)
            put(4, x + w + 1, y - 1); put(5, x + w + 2, y - 1)
            put(6, x - 2, y, 1, h); put(7, x - 1, y, 1, h); put(9, x + w, y, 1, h); put(10, x + w + 1, y, 1, h)
            put(11, x + w + 2, y, 1, h)
            put(12, x - 2, y + h); put(13, x - 1, y + h); put(14, x, y + h, w, 1); put(15, x + w, y + h)
            put(16, x + w + 1, y + h); put(17, x + w + 2, y + h)
        fill = pal[t * 16 + 15]
        for yy in range(y * 8, (y + h) * 8):
            for xx in range(x * 8, (x + w) * 8):
                img.putpixel((xx, yy), fill + (255,))
        img.save(os.path.join(out, 'frame_%d.png' % t))
        meta[t] = {'fill': fill, 'fg': pal[t * 16 + 1], 'shadow': pal[t * 16 + 2], 'win': [x * 8, w * 8]}
    order = open(os.path.join(d, 'field_board.order')).read().split()
    cities = [n[len('city_map_'):-5] for n in order if n.startswith('city_map_')]
    routes = [n[len('route_map_'):-5] for n in order if n.startswith('route_map_')]
    for n in cities:
        rgba(Image.open(os.path.join(d, 'city_map_%s.png' % n)), 0).save(os.path.join(out, 'city_%s.png' % n))
    for n in routes:
        rgba(Image.open(os.path.join(d, 'route_map_%s.png' % n)), 1).save(os.path.join(out, 'route_%s.png' % n))
    meta['cities'] = cities
    meta['routes'] = routes
    json.dump(meta, open(os.path.join(out, 'signs.json'), 'w'), indent=0)
    print(len(cities), 'city pictures,', len(routes), 'route pictures')


if __name__ == '__main__':
    main()
