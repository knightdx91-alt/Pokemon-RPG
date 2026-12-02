"""Scarlet / Violet-style test of Twinleaf Town + Route 201: Platinum's layout, Paldea's pieces.

  python3 tools/sv_town.py <romfs> <game/assets/sv> [<models dir, default build/sv>]
  then: tools/r2_upload.sh build/sv sv/v2   (the game downloads the models on first use, scripts/sv_assets.gd)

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
import re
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


def convert(rf, name, models_dir, max_tex):
    path = TM % (name, name)
    if rf.file(path) is None:
        print('missing', name)
        return None
    sv_model.MAX_TEX = max_tex
    dst = os.path.join(models_dir or MODELS, name + '.glb')
    if not os.path.exists(dst):
        sv_model.convert(rf, path, dst, lod=0)
    lo, hi = bounds(rf, path)
    return {'min': lo, 'max': hi}


MODELS = 'build/sv'
# Platinum person type -> a Paldea townsperson (chara/model_uq/<folder>)
NPC_MODELS = {
    'OBJ_EVENT_GFX_POKEMON_BREEDER_F': 'tr1510_villagerf', 'OBJ_EVENT_GFX_POKEMON_BREEDER_M': 'tr1500_villagerm',
    'OBJ_EVENT_GFX_COLLECTOR': 'tr1500_villagerm', 'OBJ_EVENT_GFX_GUITARIST': 'tr1000_brother',
    'OBJ_EVENT_GFX_SCHOOL_KID_M': 'tr1320_jchildm', 'OBJ_EVENT_GFX_LASS': 'tr1340_jyouthf',
    'OBJ_EVENT_GFX_CASHIER_M': 'tr1000_brother',
}
SKIP_PEOPLE = ('LOCALID_RIVAL', 'LOCALID_PROF_ROWAN', 'LOCALID_COUNTERPART', 'LOCALID_BRIEFCASE')
DIRS = {'DIR_NORTH': 3.14159, 'DIR_SOUTH': 0.0, 'DIR_WEST': -1.5708, 'DIR_EAST': 1.5708}


def script_lines(game_dir, map_name, label):
    """What someone says on a new game: walk their Platinum script from the label, taking every branch's
    fall-through (the not-yet-happened state), collecting Message / NPCMessage / sign texts. {PLAYER} / {RIVAL}
    mark the names (BufferPlayerName / BufferRivalName)."""
    path = os.path.join(game_dir, 'data', 'scripts', map_name + '.json')
    if not os.path.exists(path):
        return [], None
    d = json.load(open(path))
    texts = {}
    for b in (d.get('bank', ''), 'common_strings'):
        tp = os.path.join(game_dir, 'data', 'text', b + '.json')
        if b and os.path.exists(tp):
            texts.update(json.load(open(tp)))
    code, labels = d['code'], d['labels']
    if label not in labels:
        return [], None
    pc, bufs, out, kind = labels[label], {}, [], None
    for _ in range(60):
        if pc >= len(code):
            break
        c = code[pc]; pc += 1
        cmd = c[0]
        if cmd in ('End', 'Return', 'ReleaseAll') and out:
            break
        if cmd == 'GoTo' and c[1] in labels:
            pc = labels[c[1]]
        elif cmd == 'BufferPlayerName':
            bufs[int(c[1])] = '@PLAYER@'
        elif cmd in ('BufferRivalName', 'BufferCounterpartName'):
            bufs[int(c[1])] = '@RIVAL@'
        elif cmd in ('Message', 'NPCMessage', 'EventMessage') or cmd.startswith('Show') and cmd.endswith('Sign'):
            t = texts.get(c[1], '')
            for k, v in bufs.items():
                t = t.replace('{STRVAR_1 3, %d, 0}' % k, v)
            import re as _re
            t = _re.sub(r'\{[^}]*\}', '', t)
            t = t.replace('@PLAYER@', '{PLAYER}').replace('@RIVAL@', '{RIVAL}')
            pages = [p.replace('\n', ' ').replace('\f', ' ').strip() for p in t.split('\r')]
            out += [p for p in pages if p]
            kind = 'sign' if cmd.startswith('Show') else 'talk'
            if cmd in ('NPCMessage', 'EventMessage') or kind == 'sign':
                break
        elif cmd.startswith('GoToIfCannot') or cmd.startswith('Give') or cmd.startswith('Start'):
            break
    return out, kind


def main(romfs, out_dir):
    rf = Romfs(romfs)
    os.makedirs(MODELS, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    here = os.path.dirname(os.path.abspath(__file__))
    region = json.load(open(os.path.join(here, '..', 'game', 'assets', 'field', 'sinnoh', 'map.json')))
    cells = {(c['col'], c['row']): c for c in region['cells']}
    models = {}
    for k, (name, _) in HOUSES.items():
        models[name] = convert(rf, name, None, 1024)
    for name in TREES + GRASS + FLOWERS:
        m = convert(rf, name, None, 512)
        if m:
            models[name] = m
    # the player
    sv_model.MAX_TEX = 1024
    # rooms (scripts/sv_field.gd INTERIORS): Cabo Poco's own house room is huge, so its textures are kept small
    for room, tex in (('a_t01_i01', 256), ('a_com_house_a01', 1024), ('a_com_house_a02', 1024), ('a_com_house_a03', 1024)):
        dst = os.path.join(MODELS, room + '.glb')
        if not os.path.exists(dst):
            sv_model.MAX_TEX = tex
            sv_model.convert(rf, 'field_graphic/common_model/%s/%s.trmdl' % (room, room), dst)
    for look, parts in sv_character.LOOKS.items():
        speeds = sv_character.build(rf, os.path.join(MODELS, 'player2_%s.glb' % look), parts)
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
    # terrain: flat where you walk, hills rising behind the forest edge, a dip under the pond. Heights at tile CORNERS of
    # the grid padded by PAD tiles on every side (the ground mesh covers the padding too).
    PAD = 16
    PW, PH = W + 2 * PAD, H + 2 * PAD
    fr = np.zeros((PH, PW), bool)
    fr[PAD:PAD + H, PAD:PAD + W] = (grid >= 0) & (((grid & 0x8000) == 0) | ((grid & 0xFF) == 0x10))
    dd = np.where(fr, 0.0, 99.0)
    cur = fr.copy()
    for d in range(1, 40):
        g2 = cur.copy()
        g2[1:, :] |= cur[:-1, :]; g2[:-1, :] |= cur[1:, :]; g2[:, 1:] |= cur[:, :-1]; g2[:, :-1] |= cur[:, 1:]
        dd[g2 & ~cur] = d
        cur = g2
    rng = np.random.default_rng(201)
    noise = rng.random((PH // 4 + 2, PW // 4 + 2))
    big = np.kron(noise, np.ones((4, 4)))[:PH, :PW]
    hts = np.where(dd <= 1.5, 0.0, np.minimum(18.0, np.maximum(dd - 1.5, 0) ** 1.25 * 1.1) + big * np.clip((dd - 1.5) / 3, 0, 1) * 3)
    wat = np.zeros((PH, PW), bool)
    wat[PAD:PAD + H, PAD:PAD + W] = (grid >= 0) & ((grid & 0xFF) == 0x10)
    hts[wat] = -0.9
    for _ in range(3):        # soften
        hts[1:-1, 1:-1] = (hts[1:-1, 1:-1] * 4 + hts[:-2, 1:-1] + hts[2:, 1:-1] + hts[1:-1, :-2] + hts[1:-1, 2:]) / 8
    walk_mask = np.zeros((PH, PW), bool)
    walk_mask[PAD:PAD + H, PAD:PAD + W] = (grid >= 0) & ((grid & 0x8000) == 0) & ((grid & 0xFF) != 0x10)
    hts[walk_mask] = np.minimum(hts[walk_mask], 0.0) * 0 + 0.0       # where you walk stays at 0
    corners = np.zeros((PH + 1, PW + 1))
    corners[:-1, :-1] += hts; corners[1:, :-1] += hts; corners[:-1, 1:] += hts; corners[1:, 1:] += hts
    corners /= 4
    for (tz, tx) in zip(*np.nonzero(walk_mask)):   # keep walkable tiles' corners flat
        corners[tz:tz + 2, tx:tx + 2] = np.minimum(corners[tz:tz + 2, tx:tx + 2], 0.0) * 0
    def height(x, z):
        fx, fz = x / TILE + ox + PAD, z / TILE + oz + PAD
        ix, iz = int(np.clip(np.floor(fx), 0, PW - 1)), int(np.clip(np.floor(fz), 0, PH - 1))
        u, v = fx - ix, fz - iz
        c = corners
        return float((c[iz, ix] * (1 - u) + c[iz, ix + 1] * u) * (1 - v) + (c[iz + 1, ix] * (1 - u) + c[iz + 1, ix + 1] * u) * v)
    for t in trees:
        t['pos'][1] = round(height(t['pos'][0], t['pos'][2]) - 0.1, 3)
    # trees on the hills too (sparser, further out), so the edge reads as forest, not a wall
    for tz in range(PH):
        for tx in range(PW):
            if 4 <= dd[tz, tx] <= 14 and rnd.random() < 0.22:
                x, z = (tx - PAD - ox + 0.5) * TILE + rnd.uniform(-1.5, 1.5), (tz - PAD - oz + 0.5) * TILE + rnd.uniform(-1.5, 1.5)
                trees.append({'model': rnd.choice(TREES), 'pos': [x, round(height(x, z) - 0.1, 3), z],
                              'rot': rnd.uniform(0, 360), 'scale': rnd.uniform(0.7, 1.05)})
    # people and signs (Platinum's objects for these maps) -> townsfolk models + their lines
    game_dir = os.path.join(here, '..', 'game')
    people, signs, npc_models = [], [], {}
    seen = set()
    for o in region.get('objects', []):
        if o.get('map') not in ('twinleaf_town', 'route_201') or o['id'] in SKIP_PEOPLE or (o['x'], o['z']) in seen:
            continue
        seen.add((o['x'], o['z']))       # the same person can be listed by both maps
        tx, tz = o['x'] - ORIGIN[0] * 32 + ox, o['z'] - ORIGIN[1] * 32 + oz
        p = metres(tx, tz)
        lines, kind = script_lines(game_dir, o.get('script_map') or o['map'], o.get('script') or '')
        if not lines:
            continue
        if kind == 'sign' or 'SIGN' in o['id'] or 'MAILBOX' in o['id']:
            signs.append({'pos': [p[0], height(p[0], p[1]), p[1]], 'lines': lines})
            continue
        folder = NPC_MODELS.get(o.get('graphics_id'))
        if not folder:
            print('no model for', o['id'], o.get('graphics_id'))
            continue
        name = 'npc_' + folder
        if name not in npc_models:
            dst = os.path.join(models_dir or MODELS, name + '.glb')
            sv_character.townsperson(rf, dst, folder)
            npc_models[name] = folder
        people.append({'id': o['id'], 'model': name, 'pos': [p[0], height(p[0], p[1]), p[1]],
                       'heading': DIRS.get(o.get('initial_dir'), 0.0), 'lines': lines,
                       'wander': o.get('movement_type', '') == 'MOVEMENT_TYPE_WANDER_AROUND'})
    sv_model.MAX_TEX = 1024
    print('people', len(people), 'signs', len(signs))
    layout_extra = {'pad': PAD, 'heights': np.round(corners, 2).tolist(), 'people': people, 'signs': signs,
                    'people_models': sorted(npc_models)}
    layout = {'tile': TILE, 'size': [W * TILE, H * TILE], 'origin_tiles': [ox, oz], **layout_extra,
              'models': models, 'houses': houses, 'trees': trees, 'grass_tiles': grass,
              'flower_tiles': flowers, 'water_tiles': water, 'walk_tiles': walk,
              'grid': grid.tolist(), 'player_speeds': speeds,
              'spawn': houses[0]['door'][:1] + [0.0] + [houses[0]['door'][1] + TILE]}
    json.dump(layout, open(os.path.join(out_dir, 'twinleaf.json'), 'w'))
    print('houses', len(houses), 'trees', len(trees), 'grass tiles', len(grass), 'water', len(water))


if __name__ == '__main__':
    if len(sys.argv) > 3:
        MODELS = sys.argv[3]
    main(sys.argv[1], sys.argv[2])
