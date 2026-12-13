"""On-foot check of a composed region's routes: can you walk from each town to the next by HGSS's routes?

  python3 tools/kit/route_check.py <assets (pk/v1)> <region> [report.txt]

A directed search over the region's merged walk grids: ground (1) is walked, a one-way ledge (5-8, compose_region
LEDGE_DIR) is hopped only its own way to the ground beyond, rooms (gatehouses, caves) join every door with the same
destination (as compose_region's door check assumes). Each town's start = the walkable spot nearest the middle of its
doors. Pairs are HGSS's on-foot links (Surf, Cut, Strength, Rock Smash, Whirlpool and story blocks excluded, listed
separately). Prints PASS / FAIL per pair; the walked route for each pass goes into the report."""
import base64
import collections
import json
import math
import os
import sys
import zlib

import numpy as np

# (from, to, routes between, note): HGSS's walks between towns
PAIRS = [
    ('new_bark', 'cherrygrove', 'Route 29', ''),
    ('cherrygrove', 'new_bark', 'Route 29', ''),
    ('cherrygrove', 'violet', 'Routes 30, 31', ''),
    ('violet', 'cherrygrove', 'Routes 31, 30', ''),
    ('violet', 'azalea', 'Route 32, Union Cave, Route 33', ''),
    ('azalea', 'violet', 'Route 33, Union Cave, Route 32', ''),
    ('violet', 'ruins_of_alph', 'Route 32 / 36', ''),
    ('goldenrod', 'ecruteak', 'Route 35, National Park, Route 36, Route 37', ''),
    ('ecruteak', 'goldenrod', 'Route 37, 36, National Park, 35', ''),
    ('violet', 'ecruteak', 'Route 36, Route 37', 'Sudowoodo blocks Route 36 in HGSS until the SquirtBottle'),
    ('ecruteak', 'olivine', 'Routes 38, 39', ''),
    ('olivine', 'ecruteak', 'Routes 39, 38', ''),
    ('mahogany', 'lake_of_rage', 'Route 43', 'the Rocket toll gate in HGSS'),
    ('lake_of_rage', 'mahogany', 'Route 43', ''),
    ('blackthorn', 'route_29', 'Routes 45, 46 (one way down the ledges)', ''),
]
# walks HGSS doesn't allow on foot because its ledges only go down (they must FAIL here)
ONE_WAY = [
    ('route_46', 'blackthorn', 'up the Route 45 / 46 ledges'),
]
GATED = [
    ('azalea', 'goldenrod', 'Ilex Forest needs Cut'),
    ('ecruteak', 'mahogany', 'Route 42 needs Surf (or Mt. Mortar)'),
    ('mahogany', 'blackthorn', 'Route 44 + Ice Path (Strength)'),
    ('olivine', 'cianwood', 'Routes 40, 41 by Surf'),
    ('new_bark', 'mount_silver', 'Route 27 by Surf / Waterfall, Kanto'),
    ('violet', 'route_45', 'Dark Cave needs Rock Smash / Flash'),
]


def load(assets, region):
    rdir = os.path.join(assets, region)
    index = json.load(open(os.path.join(rdir, 'index.json')))
    ch = index['chunks']
    x0 = min(c['bounds'][0] for c in ch.values())
    z0 = min(c['bounds'][1] for c in ch.values())
    x1 = max(c['bounds'][2] for c in ch.values())
    z1 = max(c['bounds'][3] for c in ch.values())
    n = 4
    G = np.zeros((int((z1 - z0) * n), int((x1 - x0) * n)), np.uint8)
    owner = np.full(G.shape, '', object)
    doors = []
    global people
    people = []
    for cid in ch:
        c = json.load(open(os.path.join(rdir, cid, 'chunk.json')))
        w = c['walk']
        g = np.frombuffer(zlib.decompress(base64.b64decode(w['walk'])), np.uint8).reshape(w['h'], w['w'])
        ox, oz = int(round((w['origin'][0] - x0) * n)), int(round((w['origin'][1] - z0) * n))
        G[oz:oz + w['h'], ox:ox + w['w']] = g
        town = cid.rsplit('_', 2)[0]
        owner[oz:oz + w['h'], ox:ox + w['w']] = town
        doors += [(town, d) for d in c['doors']]
        people.extend((town, q['pos']) for q in c.get('people', []))
    return G, owner, doors, x0, z0, n


WAY = {5: (1, 0), 6: (-1, 0), 7: (0, 1), 8: (0, -1)}      # (dj, dk)


def search(G, starts, door_at, door_cells):
    """Directed flood from starts; returns the reached mask and parents (for the walked route)."""
    H, W = G.shape
    seen = np.zeros(G.shape, bool)
    par = {}
    q = collections.deque()
    for s in starts:
        seen[s] = True
        q.append(s)
    used = set()
    while q:
        j, k = q.popleft()
        dest = door_at.get((j, k))
        if dest and dest not in used:
            used.add(dest)
            for c in door_cells[dest]:
                if not seen[c]:
                    seen[c] = True
                    par[c] = (j, k)
                    q.append(c)
        for dj, dk in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            jj, kk = j + dj, k + dk
            if not (0 <= jj < H and 0 <= kk < W):
                continue
            v = G[jj, kk]
            if v in WAY:
                if WAY[v] != (dj, dk):
                    continue
                while 0 <= jj < H and 0 <= kk < W and G[jj, kk] in WAY and WAY[G[jj, kk]] == (dj, dk):
                    jj, kk = jj + dj, kk + dk
                if not (0 <= jj < H and 0 <= kk < W) or G[jj, kk] != 1:
                    continue
            elif v != 1:
                continue
            if not seen[jj, kk]:
                seen[jj, kk] = True
                par[(jj, kk)] = (j, k)
                q.append((jj, kk))
    return seen, par


def main():
    assets, region = sys.argv[1:3]
    rep = sys.argv[3] if len(sys.argv) > 3 else None
    G, owner, doors, x0, z0, n = load(assets, region)
    walk = G == 1
    # doors: the walkable cells within 1.5 m of each door; any of them reached = every door to that room reached
    door_cells = collections.defaultdict(list)
    door_at = {}
    for town, d in doors:
        j, k = int((d['pos'][2] - z0) * n), int((d['pos'][0] - x0) * n)
        r = 6
        w = walk[max(0, j - r):j + r + 1, max(0, k - r):k + r + 1]
        for a, b in zip(*np.nonzero(w)):
            c = (max(0, j - r) + a, max(0, k - r) + b)
            door_cells[d['dest']].append(c)
            door_at[c] = d['dest']
    # a place's start: its walkable cell nearest the middle of its doors (or of its ground)
    import scipy.ndimage as nd
    starts = {}
    for t in set(owner.ravel()) - {''}:
        m = (owner == t) & walk
        if not m.any():
            continue
        # its main open area: the one holding most of its doors and people (a corner behind a Cut tree, across water,
        # or HGSS's unreachable border strips aren't the town), then the largest
        lab, nl = nd.label(m)
        marks = [d['pos'] for tt, d in doors if tt == t] + [q for tt, q in people if tt == t]
        score = np.zeros(nl + 1)
        for x, _, z in marks:
            j, k = int((z - z0) * n), int((x - x0) * n)
            w = lab[max(0, j - 6):j + 7, max(0, k - 6):k + 7]
            for v in np.unique(w[w > 0]):
                score[v] += 1
        size = np.bincount(lab.ravel(), minlength=nl + 1).astype(float)
        size[0] = 0
        m = lab == int(np.argmax(score * 1e9 + size))

        def inside(d):
            j, k = int((d['pos'][2] - z0) * n), int((d['pos'][0] - x0) * n)
            return m[max(0, j - 6):j + 7, max(0, k - 6):k + 7].any()
        ds = [d for tt, d in doors if tt == t and inside(d)]
        if ds:
            cx = np.mean([d['pos'][0] for d in ds]); cz = np.mean([d['pos'][2] for d in ds])
            cj, ck = (cz - z0) * n, (cx - x0) * n
        else:
            jj, kk = np.nonzero(m)
            cj, ck = jj.mean(), kk.mean()
        jj, kk = np.nonzero(m)
        i = int(np.argmin((jj - cj) ** 2 + (kk - ck) ** 2))
        starts[t] = (int(jj[i]), int(kk[i]))
    lines, bad = [], 0
    cache = {}
    for a, b, via, note in PAIRS:
        if a not in starts or b not in starts:
            lines.append('SKIP  %s -> %s (%s): not in this build' % (a, b, via))
            continue
        if a not in cache:
            cache[a] = search(G, [starts[a]], door_at, door_cells)
        seen, par = cache[a]
        sj, sk = starts[b]
        near = seen[max(0, sj - 12):sj + 13, max(0, sk - 12):sk + 13].any()     # within 3 m of its middle
        if near:
            # the walked route: the places it passes through, in order
            jj, kk = np.nonzero(seen[max(0, sj - 12):sj + 13, max(0, sk - 12):sk + 13])
            c = (max(0, sj - 12) + int(jj[0]), max(0, sk - 12) + int(kk[0]))
            path, steps = [], 0
            while c in par:
                t = owner[c] or '?'
                if not path or path[-1] != t:
                    path.append(t)
                c = par[c]
                steps += 1
            lines.append('PASS  %s -> %s (%s): %.0f m via %s' % (a, b, via, steps / n, ' > '.join(reversed(path))))
        else:
            bad += 1
            reached = sorted({owner[c] for c in zip(*np.nonzero(seen))} - {''})
            lines.append('FAIL  %s -> %s (%s)%s; reached: %s' % (a, b, via, ' [' + note + ']' if note else '',
                                                                ', '.join(reached)))
    for a, b, why in ONE_WAY:
        if a not in starts or b not in starts:
            continue
        if a not in cache:
            cache[a] = search(G, [starts[a]], door_at, door_cells)
        sj, sk = starts[b]
        if cache[a][0][max(0, sj - 12):sj + 13, max(0, sk - 12):sk + 13].any():
            bad += 1
            lines.append('FAIL  %s -> %s should be blocked (%s) but can be walked' % (a, b, why))
        else:
            lines.append('PASS  %s -> %s is blocked, as in HGSS (%s)' % (a, b, why))
    for a, b, why in GATED:
        lines.append('GATED %s -> %s: %s (not checked on foot)' % (a, b, why))
    txt = '\n'.join(lines)
    print(txt)
    if rep:
        open(rep, 'w').write(txt + '\n')
    return bad


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
