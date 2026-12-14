"""world_plan: where every region goes in the Pokémon app's one world (PLAN ONLY), drawn as a top-down map.

  python3 tools/kit/world_plan_map.py <assets (pk/v1)> <out.png> [<notes.json>]

The app is built at Let's Go's own scale (Kanto ~600 m across). Wayfarer's WORLD_PLAN.md already places every region on
one planet (real geography, oceans shrunk, centres in km, Kanto x3 = ~1.6 km); the app uses the same placement at
WF_SCALE (Wayfarer km -> app metres: Johto comes out where it already is, ~740 m west of Kanto's middle).
Frame: metres, x east, z south, origin = the middle of Kanto (Let's Go's world). Kanto, Johto and the Sevii Islands are
drawn from their built chunk bounds; the rest are planned boxes. OURS: every planned number here.
"""
import json
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

WF_SCALE = 300.0                 # app metres per Wayfarer km
WRAP = 64.0 * WF_SCALE           # the world wraps east-west, as Wayfarer's (64 km -> 19.2 km)
HEIGHT = 40.0 * WF_SCALE         # 12 km north-south
K2J = (319.0, -47.0)             # Kanto -> Johto frame (sea_voyage / land_link)

# planned regions: Wayfarer centre (km), size here (m: the source game's own layout at Let's Go scale), inspiration,
# source game, port towns (ships) and airport (planes)
PLANNED = {
    'Hoenn':  ((-6.0, 4.0), (900, 700), 'Kyushu', 'Omega Ruby', ['Slateport', 'Lilycove'], 'Mossdeep (space centre field)'),
    'Sinnoh': ((1.5, -6.0), (800, 900), 'Hokkaido', 'Platinum / BDSP', ['Canalave', 'Snowpoint'], None),
    'Alola':  ((12.0, 3.0), (900, 700), 'Hawaii', 'Ultra Moon', ["Hau'oli", 'Heahea', 'Seafolk'], "Malie (OURS)"),
    'Unova':  ((22.0, -2.0), (900, 900), 'New York', 'Black / Black 2', ['Castelia', 'Undella'], 'Mistralton (cargo field)'),
    'Kalos':  ((-22.0, -4.0), (1000, 900), 'France', 'X', ['Coumarine', 'Ambrette'], 'Lumiose (OURS)'),
    'Galar':  ((-22.5, -9.0), (700, 1000), 'Britain', 'Shield', ['Hulbury'], 'Wyndon (OURS)'),
    'Paldea': ((-26.0, 0.5), (1100, 1000), 'Iberia', 'Scarlet', ['Porto Marinada'], 'Mesagoza (OURS)'),
}
HOME_PORTS = {'Vermilion': None, 'Olivine': None}
# sea lanes: (from, to, kind) kind ship = port to port; all lanes are also Sea Skim / fly routes with rest islands
LANES = [
    ('Johto', 'Hoenn', 'Olivine -> Slateport (ship) / Cianwood -> south-west by Sea Skim'),
    ('Kanto', 'Sinnoh', 'Vermilion -> Canalave (ship) / Route 25 north by Sea Skim'),
    ('Sevii', 'Alola', "Vermilion -> Hau'oli (ship) / Seven Island east by Sea Skim"),
    ('Alola', 'Unova', "Heahea -> Castelia (ship)"),
    ('Unova', 'Kalos', 'Undella -> Coumarine across the wrap (ship; the Atlantic)'),
    ('Kalos', 'Galar', 'Ambrette -> Hulbury (ship; the strait)'),
    ('Kalos', 'Paldea', 'on foot: a land border (Route-style wild strip)'),
    ('Hoenn', 'Alola', 'Lilycove -> Seafolk (ship)'),
]
REST_EVERY = 500.0               # m between rest islands on a crossing (~70 s on Sea Skim at ~7 m/s)


def built(assets):
    """Kanto / Sevii (Let's Go frame -> Kanto-middle frame) and Johto (its frame -> same), from the chunk bounds."""
    k = json.load(open(os.path.join(assets, 'world/index.json')))['chunks']
    kb = [c['bounds'] for c in k.values() if c.get('area') != 'area_sevii' and not str(c.get('area', '')).startswith('sea')]
    kx = (min(b[0] for b in kb) + max(b[2] for b in kb)) / 2
    kz = (min(b[1] for b in kb) + max(b[3] for b in kb)) / 2
    out = {'Kanto': [], 'Sevii': [], 'Johto': []}
    for c in k.values():
        b = c['bounds']
        key = 'Sevii' if c.get('area') == 'area_sevii' else 'Kanto'
        if key == 'Sevii' and str(c.get('id', '')).startswith('sevii_sea'):
            continue
        out[key].append([b[0] - kx, b[1] - kz, b[2] - kx, b[3] - kz])
    for cid, c in json.load(open(os.path.join(assets, 'johto/index.json')))['chunks'].items():
        if cid.startswith('edge'):
            continue
        b = c['bounds']
        out['Johto'].append([b[0] - K2J[0] - kx, b[1] - K2J[1] - kz, b[2] - K2J[0] - kx, b[3] - K2J[1] - kz])
    return out, (kx, kz)


def centre(boxes):
    return ((min(b[0] for b in boxes) + max(b[2] for b in boxes)) / 2, (min(b[1] for b in boxes) + max(b[3] for b in boxes)) / 2)


def main():
    assets, outp = sys.argv[1:3]
    notes = sys.argv[3] if len(sys.argv) > 3 else None
    have, (kx, kz) = built(assets)
    regions = {n: {'centre': centre(bx), 'boxes': bx, 'built': True} for n, bx in have.items()}
    for n, ((cx, cz), (w, h), insp, src, ports, air) in PLANNED.items():
        x, z = cx * WF_SCALE, cz * WF_SCALE
        regions[n] = {'centre': (x, z), 'boxes': [[x - w / 2, z - h / 2, x + w / 2, z + h / 2]], 'built': False,
                      'inspiration': insp, 'source': src, 'ports': ports, 'airport': air}
    W, H = 2400, 1500
    s = W / WRAP

    def px(x, z):
        return ((x + WRAP / 2) * s, (z + HEIGHT / 2) * s)
    im = Image.new('RGB', (W, H), (40, 90, 150))
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 22)
        small = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 15)
    except OSError:
        font = small = ImageFont.load_default()
    for gx in range(-9, 10):                                  # 1 km grid
        a = px(gx * 1000, 0)[0]
        d.line([(a, 0), (a, H)], fill=(52, 102, 162))
    for gz in range(-6, 7):
        b = px(0, gz * 1000)[1]
        d.line([(0, b), (W, b)], fill=(52, 102, 162))
    # lanes + rest islands
    lanes_out = []
    for a, b, how in LANES:
        (ax, az), (bx, bz) = regions[a]['centre'], regions[b]['centre']
        if abs(bx - ax) > WRAP / 2:                          # the short way round, across the wrap
            bx += -WRAP if bx > ax else WRAP
        dist = math.hypot(bx - ax, bz - az)
        n = max(0, int(dist / REST_EVERY) - 1)
        isles = []
        for i in range(1, n + 1):
            t = i / (n + 1)
            x, z = ax + (bx - ax) * t, az + (bz - az) * t
            x = (x + WRAP / 2) % WRAP - WRAP / 2
            isles.append([round(x), round(z)])
        segs = [(ax, az, bx, bz)]
        if abs(bx) > WRAP / 2:
            sh = WRAP if bx < 0 else -WRAP
            segs.append((ax + sh, az, bx + sh, bz))
        for x0, z0, x1, z1 in segs:
            d.line([px(x0, z0), px(x1, z1)], fill=(200, 225, 255), width=2)
        for x, z in isles:
            p = px(x, z)
            d.ellipse([p[0] - 4, p[1] - 4, p[0] + 4, p[1] + 4], fill=(235, 215, 150), outline=(90, 70, 30))
        lanes_out.append({'from': a, 'to': b, 'how': how, 'length_m': round(dist), 'rest_islands': isles})
    for n, r in regions.items():
        col = (110, 170, 90) if r['built'] else (180, 160, 110)
        for b in r['boxes']:
            p0, p1 = px(b[0], b[1]), px(b[2], b[3])
            d.rectangle([p0, (max(p1[0], p0[0] + 1), max(p1[1], p0[1] + 1))], fill=col)
        cx, cz = r['centre']
        p = px(cx, cz)
        label = n + ('' if r['built'] else ' (%s)' % r['inspiration'])
        d.text((p[0] + 8, p[1] - 30), label, fill=(255, 255, 255), font=font, stroke_width=2, stroke_fill=(20, 40, 60))
    d.text((12, 10), 'The Pokemon app\'s world (PLAN): 19.2 x 12 km, wraps east-west. Green = built, tan = planned. '
           'Lines = ship lanes (also Sea Skim / flying routes), dots = rest islands every ~%d m. Grid 1 km.' % REST_EVERY,
           fill=(255, 255, 255), font=small)
    im.save(outp)
    if notes:
        json.dump({'frame': 'metres, x east, z south, origin = the middle of Kanto (Let\'s Go world (%.1f, %.1f))' % (kx, kz),
                   'wrap_m': WRAP, 'height_m': HEIGHT, 'wf_scale_m_per_km': WF_SCALE,
                   'regions': {n: {k: v for k, v in r.items() if k != 'boxes'} for n, r in regions.items()},
                   'lanes': lanes_out}, open(notes, 'w'), indent=1)
    print('->', outp)


if __name__ == '__main__':
    main()
