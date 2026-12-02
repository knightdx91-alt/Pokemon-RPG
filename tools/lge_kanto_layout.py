#!/usr/bin/env python3
"""Where each of Let's Go's Kanto areas sits in one open world.

    python3 tools/lge_kanto_layout.py [out.json]      (default game/data/kanto_layout.json)

Let's Go splits Kanto into areas (romfs bin/archive/field/areaNN/*.gfpak + forest/), each in its own coordinates (cm,
+x east, -z north). They meet only through gates and dungeons: Route 2's halves have Viridian Forest between them, Route 4's
Mt Moon, Route 10's Rock Tunnel, Routes 7 / 8 / 5 / 6 / 11 / 15 / 16 / 18 have gate houses. So no edges line up exactly;
each connection below says which point of one area meets which point of the other, and the world gap expected between them
(gates ~8 m, Mt Moon / Rock Tunnel ~30 m). A weighted least-squares fit of every connection at once gives one offset per
area; the loops (Saffron -> Route 8 -> Lavender -> Route 12..15 -> Fuchsia -> Route 18 -> Cycling Road -> Celadon ->
Route 7 -> Saffron) close to within ~10-20 m, absorbed by gate and tunnel lengths. Two soft priors keep the Cycling Road
(area05) clear of Pallet / Viridian (Pallet and Fuchsia are fixed relative to each other inside area02). Points are the
middle of each route's zone edge, read from field/model/<area>/<zone>_00_zone.gfbcol and the pieces' mesh bounds.
Result: {area: [x, z]} in cm, the world being about 545 x 500 m. Let's Go's art is never shown: this is only the layout.
"""
import json, os, sys
import numpy as np

AREAS = ['area02', 'forest', 'area03', 'area04', 'area07', 'area09', 'area08', 'area06', 'area05', 'area01']
LINKS = [  # area A, point in A (x, z), area B, point in B, expected world delta B - A, weight, what
    ('area02', (2100, -11700), 'forest', (2600, 8371), (0, -1000), 1, 'Route 2 south gate -> Viridian Forest'),
    ('forest', (2600, -2500), 'area03', (2400, 8700), (0, -1000), 1, 'Viridian Forest -> Route 2 north gate'),
    ('area03', (13400, 100), 'area04', (-900, 1150), (3000, 0), .3, 'Mt Moon'),
    ('area04', (10650, 7362), 'area07', (3146, -57), (0, 800), 1, 'Route 5 -> Saffron'),
    ('area07', (3146, 7602), 'area09', (800, -2500), (0, 800), 1, 'Saffron -> Route 6'),
    ('area09', (11800, 5513), 'area08', (5200, 9600), (800, 0), 1, 'Route 11 gate'),
    ('area07', (7462, 3772), 'area08', (-1200, 355), (800, 0), 1, 'Saffron -> Route 8'),
    ('area08', (8262, -4100), 'area04', (21450, 6300), (0, -3000), .3, 'Rock Tunnel'),
    ('area06', (9800, 1400), 'area07', (-1169, 3772), (800, 0), 1, 'Route 7 -> Saffron'),
    ('area06', (-4000, 1400), 'area05', (4000, -278), (-800, 0), .05, 'Route 16 gate (Cycling Road)'),
    ('area05', (5200, 19019), 'area02', (10600, 5300), (-300, 0), .3, 'Route 18 gate'),
    ('area08', (-7300, 18605), 'area02', (21600, 5110), (-800, 0), 1, 'Route 15 gate'),
    ('area02', (-6300, -6545), 'area01', (1200, 16810), (-1500, -1500), .2, 'Route 22 -> Route 23'),
]
PRIORS = [('area05', (7200, -14500), 2), ('forest', (-1800, -20500), .5)]


def solve():
    idx = {a: i for i, a in enumerate(AREAS)}
    sol = []
    for ax in (0, 1):
        rows, rhs, w = [], [], []
        r = np.zeros(len(AREAS)); r[0] = 1; rows.append(r); rhs.append(0); w.append(100)   # Pallet's area stays put
        for a, pa, b, pb, d, wt, _ in LINKS:
            r = np.zeros(len(AREAS)); r[idx[b]] += 1; r[idx[a]] -= 1
            rows.append(r); rhs.append(d[ax] - pb[ax] + pa[ax]); w.append(wt)
        for a, v, wt in PRIORS:
            r = np.zeros(len(AREAS)); r[idx[a]] = 1; rows.append(r); rhs.append(v[ax]); w.append(wt)
        W = np.sqrt(np.array(w))
        sol.append(np.linalg.lstsq(np.array(rows) * W[:, None], np.array(rhs) * W, rcond=None)[0])
    off = {a: [int(round(sol[0][i])), int(round(sol[1][i]))] for a, i in idx.items()}
    for a, pa, b, pb, d, _, what in LINKS:
        res = (np.array(pb) + off[b]) - (np.array(pa) + off[a]) - np.array(d)
        print('%-40s off by %5.1f m, %5.1f m' % (what, res[0] / 100, res[1] / 100))
    return off


if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), '..', 'game/data/kanto_layout.json')
    json.dump({'units': 'cm', 'axes': '+x east, -z north', 'areas': solve()}, open(out, 'w'), indent=1)
    print('->', out)
