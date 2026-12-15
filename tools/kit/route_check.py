"""On-foot check of a composed region's routes: can you walk from each town to the next by HGSS's routes?

  python3 tools/kit/route_check.py <assets (pk/v1)> <region> [report.txt]

A directed search over the region's merged walk grids: ground (1) is walked, a one-way ledge (5-8, compose_region
LEDGE_DIR) is hopped only its own way to the ground beyond, doors jump to where they let you out, and rooms (gatehouses, caves,
every floor of a dungeon) are walked on their own grids. Each town's start = the walkable spot nearest the middle of its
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
    # Johto part 6 (tools/kit/johto_outskirts.py): HGSS's places on their own matrices, reached through their gatehouses
    ('olivine', 'battle_frontier', 'Route 40 gatehouse, Frontier Access, its gatehouse', ''),
    ('battle_frontier', 'olivine', 'back through the gatehouses and Route 40', ''),
    ('goldenrod', 'pokeathlon_dome', 'Route 35, the National Park / Pokéathlon gatehouse', ''),
]
# walks HGSS doesn't allow on foot because its ledges only go down (they must FAIL here)
# (the search keeps to the listed places, so the long way round through Mt. Mortar and the Ice Path doesn't count)
ONE_WAY = [
    ('route_46', 'blackthorn', 'up the Route 45 / 46 ledges', ('route_46', 'route_45', 'blackthorn')),
]
# HGSS's field-move links, checked with the moves our field has (PkAbilities): Sea Skim crosses water (walk 3 / 4); Cut trees,
# Strength boulders and Rock Smash rocks are HGSS objects our rooms don't place, so those stretches are open on foot
GATED = [
    ('azalea', 'goldenrod', 'Ilex Forest (Cut in HGSS)', False),
    ('goldenrod', 'azalea', 'Ilex Forest (Cut in HGSS)', False),
    ('ecruteak', 'mahogany', 'Route 42 (Surf, or through Mt. Mortar)', True),
    ('mahogany', 'ecruteak', 'Route 42 (Surf, or through Mt. Mortar)', True),
    ('mahogany', 'blackthorn', 'Route 44 + Ice Path (Strength in HGSS)', False),
    ('blackthorn', 'mahogany', 'Ice Path + Route 44', False),
    ('olivine', 'cianwood', 'Routes 40, 41 by Surf (Whirl Islands on the way)', True),
    ('cianwood', 'olivine', 'Routes 41, 40 by Surf', True),
    ('violet', 'route_45', 'Dark Cave (Surf + Rock Smash / Flash in HGSS)', True),
    ('mount_silver', 'mount_silver', 'Mt. Silver from its Center', True),
    # with OBJECTS=1 (field_objects.py placed): Route 28 -> Mt. Silver has HGSS's Cut tree in the way (route_28 pair below)
    # the land link to Kanto (tools/kit/land_link.py): Route 27 by Surf and up Tohjo Falls (Waterfall) in HGSS
    ('new_bark', 'route_26', 'Route 27 + Tohjo Falls (Surf, Waterfall in HGSS)', True),
    ('route_26', 'route_28', 'through the League Reception Gate (Kanto\'s League gate hall); Route 28 needs Surf', True),
    ('route_28', 'route_26', 'back through the League Reception Gate', True),
    ('cianwood', 'safari_zone_05', 'Route 47 / Cliff Cave (Surf in HGSS), Route 48, the Safari gate and entrance hall', True),
    ('route_28', 'mount_silver', 'Route 28 to Mt. Silver', False),
]


# OBJECTS=1: Cut trees, Strength boulders and Rock Smash rocks (tools/kit/field_objects.py) block their spot, as before
# the technique is used (what you can reach with no techniques at all)
OBJECTS = os.environ.get('OBJECTS', '') == '1'


def _block_objects(G, d, x0, z0, n, top, col):
    spots = [(x['pos'], 0.75) for x in d.get('decor', []) if str(x.get('model', '')).startswith('iaigiri_tree')]
    spots += [(x['pos'], 0.72) for x in d.get('rocks', [])] + [(x['pos'], 0.6) for x in d.get('smash', [])]
    for p, r in spots:
        j0, i0 = int((p[2] - z0) * n) + top, int((p[0] - x0) * n) + col
        k = int(r * n) + 1
        for j in range(j0 - k, j0 + k + 1):
            for i in range(i0 - k, i0 + k + 1):
                if 0 <= j < G.shape[0] and 0 <= i < G.shape[1] and ((j - j0) ** 2 + (i - i0) ** 2) <= (r * n) ** 2:
                    G[j, i] = 0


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
        if OBJECTS:
            _block_objects(G, c, x0, z0, n, 0, 0)
        town = cid.rsplit('_', 2)[0]
        owner[oz:oz + w['h'], ox:ox + w['w']] = town
        doors += [(town, d) for d in c['doors']]
        people.extend((town, q['pos']) for q in c.get('people', []))
    # rooms (caves, gatehouses, houses): each room's own walk grid is laid out below the outdoor grid, so a door is a
    # jump from its cells to the cell where it lets you out (its 'to'), outdoors or in another room
    place = {region and 'area_' + region: (x0, z0, 0, 0)}
    # + rooms of another region this one's doors lead into (Kanto's League gate, tools/kit/land_link.py): their doors back
    # into this region count, the rest (into the other region) aren't followed
    links = sorted({d['dest'] for _, d in doors if d.get('region')})
    rooms = [r for r in index.get('rooms', []) + links if os.path.exists(os.path.join(assets, r, 'map.json'))]
    maps = {r: json.load(open(os.path.join(assets, r, 'map.json'))) for r in rooms}
    row_h, col, top = 0, 0, (G.shape[0] + 8 + 3) // 4 * 4    # rooms on 4-cell (1 m tile) lines: ice slides
    blocks = []
    for r in rooms:
        w = maps[r]['walk']
        if w.get('cell', 0.25) != 1 / n:
            continue
        if col + w['w'] > 4096:
            col, top, row_h = 0, (top + row_h + 8 + 3) // 4 * 4, 0
        blocks.append((r, w, top, col))
        place[r] = (w['origin'][0] - col / n, w['origin'][1] - top / n, top, col)
        col += (w['w'] + 8 + 3) // 4 * 4
        row_h = max(row_h, w['h'])
    H = max(G.shape[0], top + row_h)
    W = max(G.shape[1], 4096)
    G2 = np.zeros((H, W), np.uint8)
    G2[:G.shape[0], :G.shape[1]] = G
    o2 = np.full(G2.shape, '', object)
    o2[:G.shape[0], :G.shape[1]] = owner
    for r, w, t, c in blocks:
        g = np.frombuffer(zlib.decompress(base64.b64decode(w['walk'])), np.uint8).reshape(w['h'], w['w'])
        G2[t:t + w['h'], c:c + w['w']] = g
        if OBJECTS:
            _block_objects(G2, maps[r], w['origin'][0], w['origin'][1], n, t, c)
        o2[t:t + w['h'], c:c + w['w']] = r.rsplit('/', 1)[-1]
        ox, oz = place[r][:2]
        for d in maps[r].get('doors', []):
            doors.append((r, dict(d, pos=[d['pos'][0] - ox + x0, d['pos'][1], d['pos'][2] - oz + z0])))
    # door targets in the merged grid's metres
    for _, d in doors:
        tgt = d.get('dest')
        if 'to' in d and tgt in place:
            ox, oz = place[tgt][:2]
            d['to_g'] = [d['to'][0] - ox + x0, d['to'][2] - oz + z0]
    return G2, o2, doors, x0, z0, n


WAY = {5: (1, 0), 6: (-1, 0), 7: (0, 1), 8: (0, -1)}      # (dj, dk)


def search(G, starts, door_at, door_cells, surf=False):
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
        if dest is not None and dest not in used:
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
                if not (0 <= jj < H and 0 <= kk < W) or (G[jj, kk] != 1 and not (surf and G[jj, kk] in (3, 4))):
                    continue
            elif v == ICE:
                # Ice Path: slide on until ground (stop on it) or a wall (stop before it), on the 1 m tile's middle
                # line as pk_field does (rooms sit on 4-cell lines in this grid)
                if dk:
                    jj = jj // 4 * 4 + 2
                else:
                    kk = kk // 4 * 4 + 2
                if G[jj, kk] not in (1, ICE):
                    continue
                while G[jj, kk] == ICE:
                    nj, nk = jj + dj, kk + dk
                    if not (0 <= nj < H and 0 <= nk < W) or G[nj, nk] not in (1, ICE):
                        break
                    jj, kk = nj, nk
            elif v != 1 and v != CLIMB and not (surf and v in (3, 4)):
                continue
            if not seen[jj, kk]:
                seen[jj, kk] = True
                par[(jj, kk)] = (j, k)
                q.append((jj, kk))
    return seen, par


ICE = 9                                  # walk value of ice (hgss_rooms.py)
CLIMB = 10                               # Rock Climb walls: counted as climbable (a Rock / Ground / Fighting Pokémon)


def main():
    assets, region = sys.argv[1:3]
    rep = sys.argv[3] if len(sys.argv) > 3 else None
    G, owner, doors, x0, z0, n = load(assets, region)
    walk = G == 1
    # doors: the walkable cells within 1.5 m of each door; any of them reached = every door to that room reached
    door_cells = collections.defaultdict(list)
    door_at = {}
    # a door: its walkable cells within 1.5 m jump to the walkable cells within 1 m of where it lets you out
    for i, (town, d) in enumerate(doors):
        if 'to_g' not in d:
            continue
        j, k = int((d['to_g'][1] - z0) * n), int((d['to_g'][0] - x0) * n)
        r = 4
        w = walk[max(0, j - r):j + r + 1, max(0, k - r):k + r + 1]
        door_cells[i] = [(max(0, j - r) + a, max(0, k - r) + b) for a, b in zip(*np.nonzero(w))]
        j, k = int((d['pos'][2] - z0) * n), int((d['pos'][0] - x0) * n)
        r = 6
        w = walk[max(0, j - r):j + r + 1, max(0, k - r):k + r + 1]
        for a, b in zip(*np.nonzero(w)):
            door_at[(max(0, j - r) + a, max(0, k - r) + b)] = i
    # a place's start: its walkable cell nearest the middle of its doors (or of its ground)
    import scipy.ndimage as nd
    starts = {}
    for t in set(owner.ravel()) - {''} - {os.path.basename(r) for r, _ in doors if '/' in r}:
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
    for a, b, why, keep in ONE_WAY:
        if a not in starts or b not in starts:
            continue
        Gk = np.where(np.isin(owner, keep), G, 0).astype(np.uint8)
        sj, sk = starts[b]
        if search(Gk, [starts[a]], door_at, door_cells)[0][max(0, sj - 12):sj + 13, max(0, sk - 12):sk + 13].any():
            bad += 1
            lines.append('FAIL  %s -> %s should be blocked (%s) but can be walked' % (a, b, why))
        else:
            lines.append('PASS  %s -> %s is blocked, as in HGSS (%s)' % (a, b, why))
    surf_cache = {}
    for a, b, why, surf in GATED:
        if a not in starts or b not in starts:
            lines.append('SKIP  %s -> %s (%s): not in this build' % (a, b, why))
            continue
        cc = surf_cache if surf else cache
        if a not in cc:
            cc[a] = search(G, [starts[a]], door_at, door_cells, surf=surf)
        sj, sk = starts[b]
        ok = cc[a][0][max(0, sj - 12):sj + 13, max(0, sk - 12):sk + 13].any()
        if not ok:
            bad += 1
        lines.append('%s  %s -> %s (%s)%s' % ('PASS' if ok else 'FAIL', a, b, why, ' with Sea Skim' if surf else ' on foot'))
    txt = '\n'.join(lines)
    print(txt)
    if rep:
        open(rep, 'w').write(txt + '\n')
    return bad


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
