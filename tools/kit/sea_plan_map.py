"""A top-down plan picture: where Johto, Kanto, the land link (Routes 26 / 27 / 28) and the Sevii Islands would sit.

  python3 tools/kit/sea_plan_map.py <assets (pk/v1)> <pokeheartgold> <pokefirered> <out.png>

Metres, Johto's own coordinates (New Bark's corner = 0, 0; 1 HGSS tile = 1 m, a cell 32 m). Johto = our built chunks.
The link routes and Mt. Silver come from HGSS's own world matrix (map_matrix_0000: Johto and Kanto share it), so their
place next to New Bark is HGSS's. Kanto = the built Let's Go world, moved so that the west end of its Route 22 meets HGSS's
Route 22 (OURS: Let's Go's Kanto is drawn at its own scale, which is close to HGSS's over the whole region). The Sevii
Islands = FireRed's three region-map pages (src/data/region_map/region_map_layout_sevii_*.h, one square ~22 m, from Kindle
Road's 140 tiles over 6 squares), laid along the sea south of both regions (OURS: FireRed shows them on separate pages)."""
import json
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hgss_layout as H  # noqa: E402

CELL = 32
NEW_BARK = (21, 12)                        # HGSS matrix col / row of New Bark = Johto's 0, 0
LGE_ROUTE22_WEST = (-63.0, -65.0)          # Let's Go road022's west end (built world/index.json bounds)
SQUARE = 22.0
PAGES = {'123': (40, 130), '45': (-440, 130), '67': (-920, 130)}   # page top-left in metres (OURS)
LINK = {'ROUTE_26': 'Route 26', 'ROUTE_27': 'Route 27', 'ROUTE_28': 'Route 28', 'ROUTE_22': 'Route 22'}
X0, Z0, X1, Z1, PX = -1000, -420, 680, 520, 0.8


def main():
    assets, hg, frlg, out = sys.argv[1:5]
    img = Image.new('RGB', (int((X1 - X0) * PX), int((Z1 - Z0) * PX)), (52, 110, 170))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 13)
        small = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 11)
    except OSError:
        font = small = ImageFont.load_default()

    def P(x, z):
        return ((x - X0) * PX, (z - Z0) * PX)

    def box(b, fill, outline=None):
        d.rectangle([P(b[0], b[1]), P(b[2], b[3])], fill=fill, outline=outline)

    def label(x, z, t, f=None, col=(255, 255, 255)):
        px, pz = P(x, z)
        d.text((px + 1, pz + 1), t, font=f or font, fill=(0, 0, 0))
        d.text((px, pz), t, font=f or font, fill=col)
    # Johto: our chunks
    jx = json.load(open(os.path.join(assets, 'johto/index.json')))
    towns = {}
    for cid, c in jx['chunks'].items():
        name = cid.rsplit('_', 2)[0]
        land = name != 'edge'
        box(c['bounds'], (96, 150, 80) if land else (70, 120, 70))
        if land:
            towns.setdefault(name, []).append(c['bounds'])
    # Kanto: the Let's Go world, Route 22's west end on HGSS's Route 22
    w, h, hdr, alt, landids = H.matrix(hg)
    nm = H.map_names(hg)
    r22 = [(i % w, i // w) for i in range(w * h) if nm.get(hdr[i], ('', ''))[0].replace('MAP_', '') == 'ROUTE_22']
    c22 = min(r22)
    hx, hz = (c22[0] - NEW_BARK[0]) * CELL, (c22[1] - NEW_BARK[1]) * CELL + CELL / 2
    ox, oz = hx - LGE_ROUTE22_WEST[0], hz - LGE_ROUTE22_WEST[1]
    kx = json.load(open(os.path.join(assets, 'world/index.json')))
    ktowns = {}
    for cid, c in kx['chunks'].items():
        if cid.startswith('sea'):
            continue
        b = c['bounds']
        bb = [b[0] + ox, b[1] + oz, b[2] + ox, b[3] + oz]
        box(bb, (200, 170, 90))
        ktowns[cid] = bb
    # the link routes + Mt. Silver from HGSS's matrix (to build with the kit from the HGSS Kanto extraction)
    link = {}
    for i in range(w * h):
        n = nm.get(hdr[i], ('', ''))[0].replace('MAP_', '')
        if n in LINK or n == 'MOUNT_SILVER':
            col, row = i % w, i // w
            x, z = (col - NEW_BARK[0]) * CELL, (row - NEW_BARK[1]) * CELL
            if n == 'ROUTE_22':
                continue
            box([x, z, x + CELL, z + CELL], (235, 120, 40), (255, 255, 255))
            link.setdefault(n, []).append((x, z))
    for n, cs in link.items():
        x = min(a for a, _ in cs)
        z = min(b for _, b in cs)
        label(x, z - 14, LINK.get(n, 'Mt. Silver'), small)
    label(150, 40, 'Tohjo Falls', small, (255, 230, 200))
    # Sevii: FireRed's region-map pages
    for page, (px0, pz0) in PAGES.items():
        t = open(os.path.join(frlg, 'src/data/region_map/region_map_layout_sevii_%s.h' % page)).read().split('[LAYER_DUNGEON]')[0]
        rows = re.findall(r'\{(MAPSEC_[^}]*)\}', t)
        secs = {}
        for r, row in enumerate(rows):
            for c, s in enumerate(x.strip() for x in row.split(',') if x.strip()):
                if s != 'MAPSEC_NONE':
                    secs.setdefault(s, []).append((c, r))
        for s, sq in secs.items():
            for c, r in sq:
                x, z = px0 + c * SQUARE, pz0 + r * SQUARE
                town = 'ISLAND' in s and 'ISLE' not in s or s == 'MAPSEC_THREE_ISLE_PORT'
                box([x, z, x + SQUARE, z + SQUARE], (240, 220, 120) if town else (130, 190, 110), (40, 60, 40))
            c, r = min(sq)
            nmx = s.replace('MAPSEC_', '').replace('_', ' ').title()
            label(px0 + c * SQUARE, pz0 + r * SQUARE + SQUARE + 1, nmx, small)
        label(px0, pz0 - 2, 'Sevii %s' % '-'.join(page), font, (255, 240, 160))
    # names
    for n, bs in sorted(towns.items()):
        if n.startswith('route') or n in ('edge',):
            continue
        x = sum(b[0] for b in bs) / len(bs)
        z = sum(b[1] for b in bs) / len(bs)
        label(x, z, n.replace('_', ' ').title(), small)
    for cid, nmk in (('town001', 'Pallet'), ('town002', 'Viridian'), ('town006', 'Vermilion'), ('town009', 'Cinnabar'),
                     ('town010', 'Indigo'), ('town011', 'Saffron'), ('town004', 'Cerulean'), ('town007', 'Celadon'),
                     ('town008', 'Fuchsia'), ('town003', 'Pewter'), ('town005', 'Lavender')):
        if cid in ktowns:
            b = ktowns[cid]
            label(b[0], b[1], nmk, font, (255, 255, 200))
    label(-560, -400, 'JOHTO (built, HGSS layout)', font)
    label(330, -400, 'KANTO (built, Let\'s Go)', font)
    # the ferry line (S.S. Aqua) and the voyage through Sevii
    ver = ktowns.get('town006')
    olv = [b for n, bs in towns.items() if n == 'olivine' for b in bs]
    cia = [b for n, bs in towns.items() if n == 'cianwood' for b in bs]
    if ver and olv and cia:
        pts = [((ver[0] + ver[2]) / 2, ver[3]), ((ver[0] + ver[2]) / 2, 120), (430, 420), (-90, 400), (-540, 250),
               (-500, 0), ((min(b[0] for b in olv) + 20), max(b[3] for b in olv))]
        d.line([P(x, z) for x, z in pts], fill=(255, 255, 255), width=3)
        label(-60, 455, 'Voyage: Vermilion -> Sevii 1-2-3 -> 4-5 -> 6-7 -> Cianwood / Olivine', small, (255, 255, 255))
    # scale bar
    d.line([P(-960, 480), P(-760, 480)], fill=(255, 255, 255), width=3)
    label(-960, 486, '200 m (Sea Skim ~7 m/s: 30 s)', small)
    img.save(out)
    print(out, img.size, 'Kanto offset', round(ox), round(oz))


if __name__ == '__main__':
    main()
