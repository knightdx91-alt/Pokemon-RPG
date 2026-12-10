#!/usr/bin/env python3
"""Let's Go's own fence and ledge lines (WORLD_DRESSING_PLAN.md step 3), as world-metre segments for tools/town_dress.py.

    python3 tools/lge_kanto_lines.py <Let's Go romfs> [piece prefix ...]      e.g. town001   (default: every piece)

Let's Go draws a town's fences as their own material inside the town's map model (found by listing a piece's materials:
"fence01_01_area02" in Pallet; every area's is named fence*), and its jump ledges / raised garden edges as low cliff
strips ("block*" materials, 0.3-0.6 m high). Both lie on the game's tile grid, so the triangles are put on a 0.5 m world
grid and read back as straight runs along x or z. Only the LINES are kept (the art is never shown): town_dress lays
Scarlet fence pieces along them.

Writes build/world/kanto_lines.json {piece: {"fences": [[x1, z1, x2, z2]...], "edges": [[x1, z1, x2, z2, height]...]}}
(world metres, through the same warp() as the land; existing pieces in the file are kept).
"""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import lge_kanto as K

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
OUT = os.path.join(ROOT, 'build/world/kanto_lines.json')
CELL = 0.5
MIN_RUN = 1.5            # metres: shorter runs are posts / corners of the crossing direction


def runs(tris, origin):
    """Axis-aligned runs of a thin mesh: [[x1, z1, x2, z2]] in world metres."""
    if not len(tris):
        return []
    q = tris.reshape(-1, 3)
    x0, z0 = np.floor(q[:, 0].min()) - 2, np.floor(q[:, 2].min()) - 2
    w = int((q[:, 0].max() - x0) / CELL) + 6; h = int((q[:, 2].max() - z0) / CELL) + 6
    occ = np.zeros((h, w), bool)
    # sample each triangle's edges and middle (fence triangles are far smaller than a cell row is long)
    for a, b in ((0, 1), (1, 2), (2, 0)):
        for t in np.linspace(0, 1, 7):
            p = tris[:, a] * (1 - t) + tris[:, b] * t
            occ[((p[:, 2] - z0) / CELL).astype(int), ((p[:, 0] - x0) / CELL).astype(int)] = True
    out = []
    used = np.zeros_like(occ)
    for axis in (0, 1):
        o = occ if axis == 0 else occ.T
        u = used if axis == 0 else used.T
        for j in range(o.shape[0]):
            i = 0
            while i < o.shape[1]:
                if o[j, i]:
                    k = i
                    while k < o.shape[1] and o[j, k]:
                        k += 1
                    if (k - i) * CELL >= MIN_RUN and not u[j, i:k].all():
                        # a fence two cells thick gives the same run on the next row: keep one (mark both rows used)
                        u[j, i:k] = True
                        if j + 1 < o.shape[0]:
                            both = o[j + 1, i:k]
                            u[j + 1, i:k] |= both
                        a0 = (i * CELL, (j + 0.5) * CELL); a1 = (k * CELL, (j + 0.5) * CELL)
                        if axis == 0:
                            out.append([a0[0] + x0, a0[1] + z0, a1[0] + x0, a1[1] + z0])
                        else:
                            out.append([a0[1] + x0, a0[0] + z0, a1[1] + x0, a1[0] + z0])
                    i = k
                else:
                    i += 1
    ox, oz = origin
    return [[round(s[0] + ox, 2), round(s[1] + oz, 2), round(s[2] + ox, 2), round(s[3] + oz, 2)] for s in out]


POINTS = {'lamp': 'lamps', 'roadbench': 'benches', 'flower': 'flowers', 'plant': 'planters', 'roadstone': 'stones',
          'tree07': 'street_trees', 'bm_signboard': 'boards'}


def spots(tris, origin):
    """Separate things of one material (lamps, benches, flower patches...): [[x, z, width, depth]] in world metres,
    one per connected patch on a 0.5 m grid. Only WHERE they stand is kept."""
    from scipy import ndimage
    q = tris.reshape(-1, 3)
    x0, z0 = np.floor(q[:, 0].min()) - 2, np.floor(q[:, 2].min()) - 2
    w = int((q[:, 0].max() - x0) / CELL) + 6; h = int((q[:, 2].max() - z0) / CELL) + 6
    occ = np.zeros((h, w), bool)
    for a, b in ((0, 1), (1, 2), (2, 0)):
        for t in np.linspace(0, 1, 7):
            pnt = tris[:, a] * (1 - t) + tris[:, b] * t
            occ[((pnt[:, 2] - z0) / CELL).astype(int), ((pnt[:, 0] - x0) / CELL).astype(int)] = True
    lab, n = ndimage.label(ndimage.binary_dilation(occ, iterations=1))
    out = []
    for sl in ndimage.find_objects(lab):
        zc = (sl[0].start + sl[0].stop) / 2 * CELL + z0 + origin[1]
        xc = (sl[1].start + sl[1].stop) / 2 * CELL + x0 + origin[0]
        out.append([round(xc, 2), round(zc, 2), round((sl[1].stop - sl[1].start - 2) * CELL, 1), round((sl[0].stop - sl[0].start - 2) * CELL, 1)])
    return out


def main():
    romfs = sys.argv[1]
    want = sys.argv[2:]
    layout = json.load(open(os.path.join(ROOT, 'game/data/kanto_layout.json')))['areas']
    world = json.load(open(os.path.join(ROOT, 'game/data/world.json')))
    reg = next(r for r in world['regions'] if r['id'] == 'kanto')
    res = json.load(open(OUT)) if os.path.exists(OUT) else {}
    for area, ox, oz, pk in K.pieces(romfs, layout):
        piece = os.path.basename(pk)[:-6]
        if want and not any(piece.startswith(w) for w in want):
            continue
        fence, edge = [], []
        pts = {}
        for shader, mname, tris, cols in K.walk_piece(pk, ox, oz):
            if mname.startswith('fence') or mname.startswith('roadfence'):
                fence.append(tris)
            elif 'Water' in shader and mname.startswith('sea'):
                pts.setdefault('water', []).append(tris)
            elif any(mname.startswith(k) for k in POINTS) and 'Shadow' not in shader and 'Window' not in shader:
                pts.setdefault(next(v for k, v in POINTS.items() if mname.startswith(k)), []).append(tris)
            elif mname.startswith('block') and 'Cliff' in shader:
                y = tris[:, :, 1]
                if 0.2 < float(y.max() - y.min()) < 2.5:
                    edge.append(tris)
        f = runs(np.concatenate(fence), reg['origin']) if fence else []
        rec = {"fences": f}
        for k, v in pts.items():
            rec[k] = spots(np.concatenate(v), reg['origin'])
        res[piece.rsplit('_', 1)[0] if piece[-3] == '_' else piece] = rec
        print('  ', {k: len(v) for k, v in rec.items()})
        print(piece, len(f), 'fence runs,', round(sum(abs(s[2] - s[0]) + abs(s[3] - s[1]) for s in f), 1), 'm', flush=True)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, 'w'), indent=0)


if __name__ == '__main__':
    main()
