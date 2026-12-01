"""Scarlet / Violet-style test of Twinleaf Town + Route 201: Platinum's layout, Paldea's pieces.

  python3 tools/sv_town.py <romfs> <game/assets/sv>

Reads the three Platinum cells (Twinleaf 3,27; Route 201 3,26 and 4,26) from game/assets/field/sinnoh/map.json and
turns each 1-tile Platinum square into TILE metres: blocked border tiles -> trees, tall grass (behaviour 0x02) ->
scattered grass clumps, water (0x10) -> a pond, flowers (0xA9) -> flower clumps; the four houses sit on their
Platinum plots, doors south like the originals. Writes models/<name>.glb (sv_model / sv_character), the ground
splat textures and twinleaf.json (positions in metres, +x east, +z south, origin = Twinleaf's north-west corner).
"""
import sys, os, json, random
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import sv_model, sv_bntx, sv_character
import sv_fb as fb
from sv_trinity import Romfs

TILE = 4.0
CELLS = [(3, 26), (4, 26), (3, 27)]
ORIGIN = (3, 27)                           # Twinleaf's north-west corner is (0, 0)
TM = 'field_graphic/terrain_model/%s/%s.trmdl'
HOUSES = {   # Platinum warp tile (world) -> SV model; Twinleaf's doors are on the south side of each plot
    'player': ('objects_un_t01house01', (116, 885)),
    'rival': ('objects_un_t02house01', (105, 875)),
    'northeast': ('objects_un_t02house02', (116, 875)),
    'southwest': ('objects_un_t09house01', (106, 885)),
}
TREES = ['plants_me_tree_beech04', 'plants_me_tree_beech03', 'plants_me_tree_fir01']
GRASS = ['plants_me_main_grass01', 'plants_me_main_grass11', 'plants_me_main_grass21']
FLOWERS = ['plants_gardenflower01', 'plants_wildflower01']
SPLAT = {'grass': 5, 'grass_dark': 2, 'path': 20, 'soil': 16}


def bounds(rf, path):
    r = fb.root(rf.file(path)); base = path.rsplit('/', 1)[0] + '/'
    msh = fb.root(rf.file(base + r.vec_table(1)[0].string(0))); buf = fb.root(rf.file(base + msh.string(2)))
    lo, hi = np.full(3, 1e9), np.full(3, -1e9)
    for me, bb in zip(msh.vec_table(1), buf.vec_table(1)):
        v = sv_model.read_vertices(bb.vec_table(1)[0].vec_bytes(0), me.vec_table(3)[0])['pos'][:, :3]
        lo = np.minimum(lo, v.min(0)); hi = np.maximum(hi, v.max(0))
    return lo.tolist(), hi.tolist()


def convert(rf, name, out_dir, max_tex):
    path = TM % (name, name)
    if rf.file(path) is None:
        print('missing', name)
        return None
    sv_model.MAX_TEX = max_tex
    dst = os.path.join(out_dir, 'models', name + '.glb')
    if not os.path.exists(dst):
        sv_model.convert(rf, path, dst, lod=0)
    lo, hi = bounds(rf, path)
    return {'glb': 'models/%s.glb' % name, 'min': lo, 'max': hi}


def main(romfs, out_dir):
    rf = Romfs(romfs)
    os.makedirs(os.path.join(out_dir, 'models'), exist_ok=True)
    here = os.path.dirname(os.path.abspath(__file__))
    region = json.load(open(os.path.join(here, '..', 'game', 'assets', 'field', 'sinnoh', 'map.json')))
    cells = {(c['col'], c['row']): c for c in region['cells']}
    models = {}
    for k, (name, _) in HOUSES.items():
        models[name] = convert(rf, name, out_dir, 1024)
    for name in TREES + GRASS + FLOWERS:
        m = convert(rf, name, out_dir, 512)
        if m:
            models[name] = m
    # the player
    sv_model.MAX_TEX = 1024
    speeds = sv_character.build(rf, os.path.join(out_dir, 'models', 'player.glb'))
    # ground textures from the splat array
    i = [k for k, n in enumerate(rf.names) if n.endswith('terrain_splat_texglobal_color_layer_arrayglobal_color_layer_array.bntx.trpak')][0]
    arr = [d for d in rf.pack(i).values() if d[:4] == b'BNTX'][0]
    for key, layer in SPLAT.items():
        sv_bntx.read(arr, layer)[1].convert('RGB').save(os.path.join(out_dir, 'ground_%s.png' % key))
    # tiles of the three cells -> metres
    W = (max(c for c, _ in CELLS) - min(c for c, _ in CELLS) + 1) * 32
    rows = sorted({r for _, r in CELLS})
    H = len(rows) * 32
    ox, oz = (ORIGIN[0] - min(c for c, _ in CELLS)) * 32, (ORIGIN[1] - rows[0]) * 32
    grid = np.full((H, W), -1, np.int32)          # -1 = outside the cells (void)
    for (col, row) in CELLS:
        c = cells[(col, row)]
        x0, z0 = (col - min(cc for cc, _ in CELLS)) * 32, (row - rows[0]) * 32
        a = np.array(c['attrs'], np.int64).reshape(32, 32)
        grid[z0:z0 + 32, x0:x0 + 32] = a
    def metres(tx, tz):                           # tile centre -> metres, Twinleaf's NW corner at 0
        return [(tx - ox + 0.5) * TILE, (tz - oz + 0.5) * TILE]
    rnd = random.Random(201)
    houses, plots = [], set()
    for key, (name, (wx, wz)) in HOUSES.items():
        tx = wx - (ORIGIN[0] * 32) + ox
        tz = wz - (ORIGIN[1] * 32) + oz
        m = models[name]
        door = metres(tx, tz)
        # the model's front (+z) faces south; its front edge sits one tile north of the door tile's south edge
        x, z = door[0], door[1] + TILE * 0.5 - m['max'][2] - 0.5
        houses.append({'key': key, 'model': name, 'pos': [x, 0.0, z], 'door': door})
        # the plot's tiles (blocked in Platinum) shouldn't sprout trees
        for dz in range(-5, 1):
            for dx in range(-3, 3):
                plots.add((tx + dx, tz + dz))
    # how far each tile is from a tile you can stand on (trees deeper in the border forest aren't drawn)
    free = (grid >= 0) & ((grid & 0x8000) == 0)
    near = free.copy()
    dist = np.where(free, 0, 99)
    for d in range(1, 4):
        g2 = near.copy()
        g2[1:, :] |= near[:-1, :]; g2[:-1, :] |= near[1:, :]; g2[:, 1:] |= near[:, :-1]; g2[:, :-1] |= near[:, 1:]
        dist[(g2 & ~near)] = d
        near = g2
    trees, grass, flowers, water, walk = [], [], [], [], []
    for tz in range(H):
        for tx in range(W):
            a = grid[tz, tx]
            if a < 0:
                continue
            b = a & 0xFF
            p = metres(tx, tz)
            if a & 0x8000 and b != 0x10:
                if (tx, tz) in plots or dist[tz, tx] > 3:
                    continue
                # thin the border forest: a tree on about every other blocked tile, jittered
                if dist[tz, tx] <= 2 or (tx + tz) % 2 == 0:
                    trees.append({'model': rnd.choice(TREES[:2]) if rnd.random() < 0.8 else TREES[2],
                                  'pos': [p[0] + rnd.uniform(-1.2, 1.2), 0.0, p[1] + rnd.uniform(-1.2, 1.2)],
                                  'rot': rnd.uniform(0, 360), 'scale': rnd.uniform(0.6, 0.95)})
                continue
            if b == 0x10:
                water.append(p)
                continue
            if b == 0x02:
                grass.append(p)
            elif b == 0xA9:
                flowers.append(p)
            walk.append(p)
    # dirt paths: the shortest walkable route from each door to the top of Route 201's grass, drawn 1-2 tiles wide
    from collections import deque
    def tile_of(p):
        return int(p[0] / TILE + ox), int(p[1] / TILE + oz)
    def bfs(start, goal_fn):
        """Cheapest walk (tall grass costs 8 a tile, so paths skirt it when they can)."""
        import heapq
        best = {start: 0}; prev = {start: None}; q = [(0, start)]
        while q:
            cost, cur = heapq.heappop(q)
            if cost > best.get(cur, 1e9):
                continue
            if goal_fn(cur):
                path = []
                while cur is not None:
                    path.append(cur); cur = prev[cur]
                return path
            for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (cur[0] + d[0], cur[1] + d[1])
                if 0 <= n[0] < W and 0 <= n[1] < H and free[n[1], n[0]]:
                    c = cost + (8 if (grid[n[1], n[0]] & 0xFF) == 0x02 else 1)
                    if c < best.get(n, 1e9):
                        best[n] = c; prev[n] = cur; heapq.heappush(q, (c, n))
        return []
    splat = np.zeros((H, W), np.uint8)
    exit_row = min(tz for tz in range(H) for tx in range(W) if free[tz, tx])
    for h in houses:
        t = tile_of(h['door'])
        for (x, z) in bfs((t[0], t[1] + 1), lambda c: c[0] >= W - 1):
            if (grid[z, x] & 0xFF) == 0x02:
                continue                      # no dirt under the tall grass
            splat[z, x] = 255
            for dx, dz in ((1, 0), (0, 1)):
                if 0 <= x + dx < W and 0 <= z + dz < H and free[z + dz, x + dx]:
                    splat[z + dz, x + dx] = max(splat[z + dz, x + dx], 160)
        splat[t[1], t[0]] = 255
    from PIL import Image
    Image.fromarray(splat).save(os.path.join(out_dir, 'ground_paths.png'))
    layout = {'tile': TILE, 'size': [W * TILE, H * TILE], 'origin_tiles': [ox, oz],
              'models': models, 'houses': houses, 'trees': trees, 'grass_tiles': grass,
              'flower_tiles': flowers, 'water_tiles': water, 'walk_tiles': walk,
              'grid': grid.tolist(), 'player_speeds': speeds,
              'spawn': houses[0]['door'][:1] + [0.0] + [houses[0]['door'][1] + TILE]}
    json.dump(layout, open(os.path.join(out_dir, 'twinleaf.json'), 'w'))
    print('houses', len(houses), 'trees', len(trees), 'grass tiles', len(grass), 'water', len(water))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
