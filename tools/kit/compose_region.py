#!/usr/bin/env python3
"""Region kit, part 3: the composer. Builds one open-world region for the "Pokémon" app from a layout (tools/kit/
hgss_layout.py) and the Let's Go kit (tools/kit/kit_lge.py), in the same files pk_field already streams for Kanto.

    python3 tools/kit/compose_region.py <layout.json> <kit dir (holds kit/index.json, kit/*.glb, tex/)>
        <assets out (pokemon/assets/v1)> <region (johto)> [--rules tools/kit/rules_<region>.json] [--preview out.png]

Writes <out>/<region>/index.json (chunks with bounds / walk box / door rooms, spawn, light, offsets, rooms, songs),
<out>/<region>/<chunk>/{ground.glb, chunk.json} (one chunk per layout cell), <out>/<region>/kit/*.glb (the Let's Go
pieces it uses), <out>/<region>/rooms/<name>/map.json (Let's Go rooms re-used for the region's interiors: their models,
their furniture, their staff; exits lead back into the region), <out>/<region>/report.json (checks + missing pieces).

What comes from where:
- the land's shape: the layout's per-tile heights (1 tile = 1 m); a tile's corner takes the mean of the tiles touching
  it whose height is within STEP of its own, so slopes run smooth and drops stay drops (a cliff wall is drawn there);
- the ground's look: Let's Go's FieldGround material (grass vs soil chosen through its BlendTex alpha on UV set 3, the
  way Let's Go's own ground meshes pick it), sand, Let's Go's sea material for water, its cliff material on the walls;
  which tile is path / grass / sand / water / tree / cliff = the HGSS land model's own texture at the tile's middle
  (layout tex_floor / tex_top) and its behaviour (tall grass, water, ledges);
- trees: Let's Go's tree piece on every HGSS tree tile pair; tall grass: Let's Go's encounter grass on every HGSS tall
  grass tile (one clump per 1 m square, as Let's Go grows it);
- buildings: a Let's Go piece per HGSS building kind (RULES below), turned so its door faces the way the HGSS door
  does and moved so its door stands on the HGSS warp; doors lead into a copy of a Let's Go room (ROOMS below);
- people / signs: HGSS's events with their own words (pokeheartgold msgdata, through the map's scripts), drawn with Let's
  Go townsfolk models by sprite kind (PEOPLE); wild Pokémon: HGSS's land tables (day slots).
OURS (not from either game): the rules tables, the heights' smoothing, which Let's Go room stands in for which HGSS room,
the walk grid's treatment of building footprints.
"""
import base64
import json
import math
import os
import re
import shutil
import sys
import zlib

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from sv_model import Glb     # noqa: E402

CELL = 32                     # tiles a layout cell
STEP = 0.6                    # height difference (m) up to which neighbouring tiles share a corner (else a wall)
WALK_CELL = 0.25

# HGSS building model name -> Let's Go kit piece (first that exists); None = left out (listed as missing)
HOUSE_PIECES = ['town003_bldg_nibi_minka01', 'town005_bldg_minka005_00', 'town001_masaratown_house_house2',
                'town003_bldg_nibi_minka02', 'town005_bldg_minka005_01']
RULES = [
    (r'^wk_labo', ['town001_masaratown_house_labo']),
    (r'^wk_hhouse', ['town001_masaratown_house_house2']),
    (r'(_pc$|^poly:39$)', ['town002_bldg_pc_002']),
    (r'(_fs$|^poly:40$)', ['town002_bldg_shop_002']),
    (r'_gym$', ['town002_bldg_gym_002']),
    (r'(^gate_|_gate0\d$|^poke_c_gate$|_aquagate$)', ['town011_combldg_gate01']),
    (r'(_h0\d[ab]?$|_h03x$|^r\d\d_h01$|_restaurant$|_pharmacy$|_photo$|_cycle$|_seimei$|_naya$)', HOUSE_PIECES),
    # big special buildings (department store, radio tower, school, theatre, research centre ...): the lab, for now
    (r'(_depart$|_radio$|_game$|_station$|_wifi$|_school$|_study$|_kabu$|_yake$|_mada$|_educate$|_moumou$|_sekia$|_center$)',
     ['town001_masaratown_house_labo']),
    (r'^board_', ['town001_signboard01']),
]
DECOR_SKIP = r'(kokage$|^msg_|^msp_)'             # tree-shadow planes and editor markers: nothing to draw
SKIP = r'(_door\d*_?$|^p_door$|_door$)'          # HGSS door models: the kit buildings carry their own doors
# HGSS model -> a borrowed piece (tools/kit/kit_borrow.py, <kit>/kit/borrowed.json)
BORROW_RULES = [(r'^wk_sp1$', 'sv_windmill04')]        # New Bark's wind turbines: Scarlet's
TREE = 'road009_tree006'
TREE_SCALE = 1.1              # Let's Go's round 2.2 m tree on an HGSS 2 x 2 tile tree
GRASS = ('world/road001/enc_grass01.glb', 'road001')       # Let's Go's tall grass clump (+ the chunk holding its material)

# HGSS interior -> Let's Go room template (by the interior map's name)
ROOMS = [
    (r'PLAYERS?_HOUSE_1F$', 't001r01'),
    (r'ELMS_LAB(_1F)?$', 't001r03'),
    (r'RIVAL_HOUSE_1F$', 't001r02'),
    (r'POKECENTER_1F$', 't003pc01'), (r'POKEMART$', 't003fs01'),
    (r'_GYM(_ENTRANCE|_ROOM_1)?$', 'GYMS'),
    (r'(GATEHOUSE|_GATE$|PORT_INTERIOR|ENTRANCE_INTERIOR)', 'r002g02'),
    (r'(CAVE|WELL|ICE_PATH|DEN_ENTRANCE|MOUNT_MORTAR|WHIRL_ISLANDS|TUNNEL)', 'r010d01'),
    (r'(EMBEDDED_TOWER|SINJOH)', None),                # event-only rooms
    (r'.', 'HOUSES'),                                  # everything else: a Let's Go house in turn
]
HOUSES = ['t002r01', 't003r01', 't004r01', 't005r01', 't006r01', 't007r02', 't008r01', 't009r01', 't011r01']
GYMS = ['t003gym', 't004gym', 't006gym', 't007gym', 't008gym', 't009gym', 't011gym', 't002gym']
SKIP_ROOMS = r'(_2F$|_B1F$|_3F$)'                # upper floors: the Let's Go room has its own stairs

# HGSS sprite -> Let's Go townsfolk (substring of chara/npc_*.glb names, first found)
PEOPLE = [
    ('GSMOM', ['mother']), ('MAMA', ['mother']), ('NURSE', ['_pc']), ('CLERK', ['shop', 'clerk']),
    ('OLDMAN', ['oldman', 'gentleman']), ('OLDWOMAN', ['oldwoman', 'madam', 'woman']), ('BABY', ['childf', 'childm']),
    ('BOY', ['childm', 'shortpants']), ('GIRL', ['childf', 'miniskirt']), ('LASS', ['miniskirt']),
    ('FISH', ['angler', 'fisherman']), ('SCIENT', ['researcher']), ('BIGMAN', ['skinhead', 'sailor', 'man']),
    ('MIDDLEMAN', ['gentleman', 'man']), ('WOMAN', ['woman', 'miniskirt']), ('MAN', ['man', 'pokemaniac', 'boyscout']),
]
STORY_SPRITES = ('SPRITE_POKE', 'SPRITE_BALL', 'SPRITE_TSURE', 'SPRITE_OBJ', 'SPRITE_VAR', 'SPRITE_FOLLOWER', 'SPRITE_GSRIVEL',
                 'SPRITE_DOCTOR', 'SPRITE_GSMAMA', 'SPRITE_TREE', 'SPRITE_MONSTARBALL', 'SPRITE_BONGURI')
# Let's Go songs for HGSS's places (OURS: by feel, the town's size and mood): towns, then routes by stretch
SONGS = {'NEW_BARK': 'lge_masara', 'CHERRYGROVE': 'lge_tokiwa', 'VIOLET': 'lge_nibi', 'AZALEA': 'lge_shion',
         'GOLDENROD': 'lge_tamamushi', 'ECRUTEAK': 'lge_shion', 'OLIVINE': 'lge_kuchiba', 'CIANWOOD': 'lge_kuchiba',
         'MAHOGANY': 'lge_tokiwa', 'BLACKTHORN': 'lge_nibi', 'LAKE_OF_RAGE': 'lge_road4', 'RUINS_OF_ALPH': 'lge_road2',
         'SAFARI': 'lge_go_park', 'MOUNT_SILVER': 'lge_otsukimi',
         'ROUTE_29': 'lge_road1', 'ROUTE_30': 'lge_road1', 'ROUTE_31': 'lge_road1', 'ROUTE_32': 'lge_road2',
         'ROUTE_33': 'lge_road2', 'ROUTE_34': 'lge_road2', 'ROUTE_35': 'lge_road2', 'ROUTE_36': 'lge_road2',
         'ROUTE_37': 'lge_road2', 'ROUTE_4': 'lge_road4', 'ROUTE_3': 'lge_road4', 'ROUTE': 'lge_road4'}


def b64z(a):
    return base64.b64encode(zlib.compress(a.tobytes(), 9)).decode()


def blend_rows(tex_dir, name):
    """(full row v, empty row v) of a BlendTex: the material shows its first texture where alpha is 1 (grass) and the
    second where it is 0 (soil / rock) - Let's Go's ground meshes pick by pointing UV set 3 into this atlas."""
    a = np.asarray(Image.open(os.path.join(tex_dir, name + '.png')).convert('RGBA'))[:, :, 3].astype(int)
    h = a.shape[0]
    full = [r for r in range(1, h - 1) if a[r - 1:r + 2].min() >= 250]
    empty = [r for r in range(1, h - 1) if a[r - 1:r + 2].max() <= 3]
    pick = lambda rs: (rs[len(rs) // 2] + 0.5) / h if rs else 0.5
    return pick(full), pick(empty)


def blend_ramp(tex_dir, name):
    """(soil row v, grass row v) of the BlendTex's longest smooth ramp from transparent to opaque (glassmask01: rows
    264 -> 338 of 1024): any v between them is a partial blend, so a triangle can fade from path to grass."""
    a = np.asarray(Image.open(os.path.join(tex_dir, name + '.png')).convert('RGBA'))[:, :, 3].astype(float).mean(1)
    best, cur = (0, 0), None
    for r in range(1, len(a)):
        if a[r] >= a[r - 1] - 1.0 and a[r] > a[r - 1] - 1.0:
            if cur is None:
                cur = r - 1
            if a[cur] < 8 and a[r] > 240 and r - cur > best[1] - best[0]:
                best = (cur, r)
        else:
            cur = None
    if best == (0, 0):
        return blend_rows(tex_dir, name)[::-1]
    h = len(a)
    return ((best[0] + 1.5) / h, (best[1] - 0.5) / h)


def tile_class(top, floor, beh):
    t, f, b = top or '', floor or '', beh or ''
    if 'WATER' in b or 'SEA' in b or 'POND' in b or 'RIVER' in b or 'WATERFALL' in b \
            or re.match(r'(sea|pond|river|swave|water)', f):
        return 'water'
    if t.startswith('tree'):
        return 'tree'
    if re.match(r'(beach|sand)', f):
        return 'sand'
    if re.match(r'(road|tile|stone)', f):
        return 'path'
    if re.match(r'(wall|cliff|rock)', t):
        return 'cliff'
    return 'grass'


class Region:
    def __init__(self, layout, kit_dir, out, name):
        self.L = json.load(open(layout))
        # HGSS's filler cells (MAP_EVERYWHERE: sea, forest walls) only where they touch a named area: one cell of border
        named = {(c['col'], c['row']) for c in self.L['cells'] if c['map'] != 'MAP_EVERYWHERE'}
        self.L['cells'] = [c for c in self.L['cells'] if c['map'] != 'MAP_EVERYWHERE' or any(
            (c['col'] + dc, c['row'] + dr) in named for dc in (-1, 0, 1) for dr in (-1, 0, 1))]
        self.kit_dir = kit_dir
        self.kit = json.load(open(os.path.join(kit_dir, 'kit', 'index.json')))
        self.pieces = {p['id']: p for p in self.kit['pieces']}
        self.out = out
        self.name = name
        self.rdir = os.path.join(out, name)
        self.missing = {}
        self.door_mats = {}
        bp = os.path.join(kit_dir, 'kit', 'borrowed.json')
        self.borrowed = json.load(open(bp)) if os.path.isfile(bp) else {}
        self.report = {'checks': [], 'missing': []}
        cells = self.L['cells']
        self.c0 = min(c['col'] for c in cells)
        self.r0 = min(c['row'] for c in cells)
        self.W = (max(c['col'] for c in cells) - self.c0 + 1) * CELL
        self.H = (max(c['row'] for c in cells) - self.r0 + 1) * CELL
        W, H = self.W, self.H
        self.h = np.full((H, W), np.nan, np.float32)
        self.cls = np.full((H, W), '', object)
        self.beh = np.full((H, W), '', object)
        self.block = np.ones((H, W), np.uint8)
        self.slope = np.zeros((H, W, 2), np.float32)
        for c in cells:
            ox, oz = (c['col'] - self.c0) * CELL, (c['row'] - self.r0) * CELL
            alt = c.get('alt', 0) * 0.5        # matrix altitude (8 units = half a tile, as in Platinum's land_data)
            for j in range(CELL):
                for k in range(CELL):
                    i = j * CELL + k
                    self.h[oz + j, ox + k] = c['h'][i] + alt
                    if 'slope' in c:
                        self.slope[oz + j, ox + k] = c['slope'][i]
                    self.beh[oz + j, ox + k] = c['beh'][i]
                    self.block[oz + j, ox + k] = c['block'][i]
                    self.cls[oz + j, ox + k] = tile_class(c['tex_top'][i], c['tex_floor'][i], c['beh'][i])
        # the origin: the first named map's cell (New Bark) corner = world 0, 0
        # spikes: a blocked tile far above every neighbour carries the height of something standing on it (a turbine's
        # base, a sign): it takes its highest neighbour's height
        hh = self.h.copy()
        for j in range(2, H - 2):
            for k in range(2, W - 2):
                if np.isnan(hh[j, k]) or self.cls[j, k] == 'cliff':
                    continue
                nb = hh[j - 2:j + 3, k - 2:k + 3].ravel()
                nb = nb[~np.isnan(nb)]
                med = float(np.median(nb))
                # a tile standing out of flat ground (most of its 5 x 5 within 0.3 m of their middle height)
                if abs(hh[j, k] - med) > 0.9 and (np.abs(nb - med) < 0.3).mean() >= 0.6:
                    self.h[j, k] = med
        # bridges over water are walked on: path; each connected body of water lies at one level (its lowest tile)
        for j in range(H):
            for k in range(W):
                if 'BRIDGE' in self.beh[j, k]:
                    self.cls[j, k] = 'path'
        import scipy.ndimage as nd
        lab, nl = nd.label(self.cls == 'water')
        if nl:
            lows = nd.minimum(np.nan_to_num(self.h, nan=1e9), lab, index=np.arange(1, nl + 1))
            wl = np.concatenate([[0], lows]).astype(np.float32)
            m = lab > 0
            self.h[m] = wl[lab[m]]
        first = next((c for c in cells if c['map'] == 'MAP_NEW_BARK'), cells[0])
        self.ox = (first['col'] - self.c0) * CELL
        self.oz = (first['row'] - self.r0) * CELL
        self.corners = self._corners()

    # --- coordinates -------------------------------------------------------------------------------------------------
    def wtile(self, X, Z):
        """HGSS world tile (events' x / z) -> grid tile."""
        return X - self.c0 * CELL, Z - self.r0 * CELL

    def tpos(self, gx, gz):
        """Grid tile (fractional allowed) -> world metres (x, z) of that point."""
        return gx - self.ox, gz - self.oz

    def height(self, x, z):
        """Ground height (m) at world x / z, from the tile corners."""
        gx, gz = x + self.ox, z + self.oz
        k, j = int(math.floor(gx)), int(math.floor(gz))
        if not (0 <= j < self.H and 0 <= k < self.W) or np.isnan(self.h[j, k]):
            return 0.0
        fx, fz = gx - k, gz - j
        c = self.corners[j, k]
        return float((c[0] * (1 - fx) + c[1] * fx) * (1 - fz) + (c[3] * (1 - fx) + c[2] * fx) * fz)

    def _weights(self):
        """Grass weight at every 0.5 m vertex of the region (grid 2H+1 x 2W+1): 1 grass, 0 path / sand, blurred and
        stirred with a little noise so path edges come out rounded and uneven, not tile squares (OURS)."""
        import scipy.ndimage as nd
        H, W = self.H, self.W
        g = np.zeros((H, W))
        for j in range(H):
            for k in range(W):
                g[j, k] = 0.0 if self.cls[j, k] in ('path', 'sand') else 1.0
        up = np.kron(g, np.ones((2, 2)))                        # 0.5 m cells
        up = np.pad(up, ((0, 1), (0, 1)), mode='edge')          # vertices
        up = nd.gaussian_filter(up, 1.1)
        rng = np.random.default_rng(7)
        noise = nd.gaussian_filter(rng.standard_normal(up.shape), 2.0)
        noise = noise / (np.abs(noise).max() + 1e-9) * 0.18
        return np.clip((up + noise - 0.32) / 0.36, 0.0, 1.0)

    def _corners(self):
        """Per tile its four corner heights (NW, NE, SE, SW)."""
        H, W = self.H, self.W
        out = np.zeros((H, W, 4), np.float32)
        offs = [((-1, -1), (-1, 0), (0, -1), (0, 0)), ((-1, 0), (-1, 1), (0, 0), (0, 1)),
                ((0, 0), (0, 1), (1, 0), (1, 1)), ((0, -1), (0, 0), (1, -1), (1, 0))]
        for j in range(H):
            for k in range(W):
                me = self.h[j, k]
                if np.isnan(me):
                    continue
                for ci, ns in enumerate(offs):
                    vals = []
                    for dj, dk in ns:
                        jj, kk = j + dj, k + dk
                        if 0 <= jj < H and 0 <= kk < W and not np.isnan(self.h[jj, kk]) and abs(self.h[jj, kk] - me) <= STEP:
                            vals.append(self.h[jj, kk])
                    sx, sz = self.slope[j, k] if hasattr(self, 'slope') else (0.0, 0.0)
                    own = me + sx * (-0.5 if ci in (0, 3) else 0.5) + sz * (-0.5 if ci in (0, 1) else 0.5)
                    out[j, k, ci] = own if (sx or sz) else (np.mean(vals) if vals else me)
        return out

    # --- ground ------------------------------------------------------------------------------------------------------
    def ground(self, cell, path):
        """The cell's ground as one glb: per tile a quad (own corners), cliff walls where a neighbour is lower."""
        tex = os.path.join(self.out, 'tex')
        mats = self.kit['materials']
        gname = 'grass01_com_soil01_com'
        sname = 'grass01_com_sand02_com'
        cname = 'cliff01_com_grass01_com'
        wname = 'sea_com'
        g_full, g_empty = blend_rows(tex, mats[gname]['tex']['BlendTex'])
        s_full, s_empty = blend_rows(tex, mats[sname]['tex']['BlendTex'])
        c_full, c_empty = blend_rows(tex, mats[cname]['tex'].get('BorderTex') or mats[cname]['tex']['BlendTex'])
        g_ramp = blend_ramp(tex, mats[gname]['tex']['BlendTex'])
        s_ramp = blend_ramp(tex, mats[sname]['tex']['BlendTex'])
        if not hasattr(self, 'wmask'):
            self.wmask = self._weights()
        buckets = {gname: [], sname: [], cname: [], wname: []}
        gx0, gz0 = (cell['col'] - self.c0) * CELL, (cell['row'] - self.r0) * CELL
        for j in range(gz0, gz0 + CELL):
            for k in range(gx0, gx0 + CELL):
                if np.isnan(self.h[j, k]):
                    continue
                c = self.corners[j, k]
                x0, z0 = self.tpos(k, j)
                P = [(x0, c[0], z0), (x0 + 1, c[1], z0), (x0 + 1, c[2], z0 + 1), (x0, c[3], z0 + 1)]
                cl = self.cls[j, k]
                if cl == 'water':
                    buckets[wname].append(([(p[0], self.h[j, k] - 0.1, p[2]) for p in P], 0.5, (0, 1, 0)))
                else:
                    # 2 x 2 sub-quads per tile; each vertex's grass weight from the smoothed mask, mapped into the
                    # BlendTex's soft soil -> grass strip (Let's Go's own ground blends its path edges that way)
                    m = sname if cl == 'sand' else gname
                    lo_v, hi_v = (s_ramp if cl == 'sand' else g_ramp)
                    for sj in (0, 1):
                        for sk in (0, 1):
                            Q, V = [], []
                            for dz, dx in ((0, 0), (0, 1), (1, 1), (1, 0)):
                                fx, fz = (sk + dx) * 0.5, (sj + dz) * 0.5
                                y = (c[0] * (1 - fx) + c[1] * fx) * (1 - fz) + (c[3] * (1 - fx) + c[2] * fx) * fz
                                Q.append((x0 + fx, float(y), z0 + fz))
                                w = self.wmask[2 * j + sj + dz, 2 * k + sk + dx]
                                V.append(lo_v + w * (hi_v - lo_v))
                            buckets[m].append((Q, V, (0, 1, 0)))
                # walls toward lower neighbours (N, E, S, W edges)
                for (dj, dk), (a, b), nrm in (((-1, 0), (0, 1), (0, 0, -1)), ((0, 1), (1, 2), (1, 0, 0)),
                                              ((1, 0), (2, 3), (0, 0, 1)), ((0, -1), (3, 0), (-1, 0, 0))):
                    jj, kk = j + dj, k + dk
                    if not (0 <= jj < self.H and 0 <= kk < self.W) or np.isnan(self.h[jj, kk]):
                        continue
                    nc = self.corners[jj, kk]
                    # the neighbour's corners on the shared edge
                    pair = {(0, 1): (3, 2), (1, 2): (0, 3), (2, 3): (1, 0), (3, 0): (2, 1)}[(a, b)]
                    ta, tb = P[a][1] if cl != 'water' else c[a], P[b][1] if cl != 'water' else c[b]
                    ba, bb = nc[pair[0]], nc[pair[1]]
                    if cl == 'water':
                        continue
                    if ta - ba > 0.05 or tb - bb > 0.05:
                        Q = [(P[a][0], ta, P[a][2]), (P[b][0], tb, P[b][2]), (P[b][0], min(bb, tb), P[b][2]), (P[a][0], min(ba, ta), P[a][2])]
                        buckets[cname].append((Q, c_empty, nrm))
        g = Glb()
        used = []
        for m, quads in buckets.items():
            if not quads:
                continue
            Pv, Nv, U0, U1, U2, Cv, I = [], [], [], [], [], [], []
            for n, (Q, v3, nrm) in enumerate(quads):
                top = max(p[1] for p in Q)
                for p in Q:
                    Pv.append(p)
                    if nrm == (0, 1, 0):
                        U0.append((p[0] / 3.0, p[2] / 3.0))
                        U1.append((p[0] / 10.0, p[2] / 10.0))
                    else:          # walls: along the edge, down from the top (the cliff texture's grass lip at the top)
                        U0.append(((p[0] + p[2]) / 3.0, (top - p[1]) / 3.0))
                        U1.append(((p[0] + p[2]) / 3.0, (top - p[1]) / 3.0))
                    U2.append((p[0] / 4.0 + p[2] / 9.0, v3[len(Pv) - 1 - n * 4] if isinstance(v3, list) else v3))
                    Nv.append(nrm)
                    Cv.append((1, 1, 1, 1))
                b = n * 4
                I += [b, b + 2, b + 1, b, b + 3, b + 2] if nrm != (0, 1, 0) else [b, b + 1, b + 2, b, b + 2, b + 3]
            f32 = lambda a: np.ascontiguousarray(np.array(a, np.float32))
            # quads wind so their front faces up / out (Godot culls back faces)
            Pa = f32(Pv)
            Ia = np.array(I, np.uint32).reshape(-1, 3)
            tri = Pa[Ia]
            fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            want = f32(Nv)[Ia[:, 0]]
            flip = (fn * want).sum(1) < 0
            Ia[flip] = Ia[flip][:, [0, 2, 1]]
            attrs = {'POSITION': g.acc(Pa, 5126, 'VEC3', minmax=True), 'NORMAL': g.acc(f32(Nv), 5126, 'VEC3'),
                     'TEXCOORD_0': g.acc(f32(U0), 5126, 'VEC2'), 'TEXCOORD_1': g.acc(f32(U1), 5126, 'VEC2'),
                     'TEXCOORD_2': g.acc(f32(U2), 5126, 'VEC2'), 'COLOR_0': g.acc(f32(Cv), 5126, 'VEC4')}
            g.mats.append({'name': m})
            g.meshes.append({'name': m, 'primitives': [{'attributes': attrs, 'material': len(g.mats) - 1,
                                                         'indices': g.acc(np.ascontiguousarray(Ia.ravel()), 5125, 'SCALAR', 34963)}]})
            g.nodes.append({'name': m, 'mesh': len(g.meshes) - 1})
            used.append(m)
        g.write(path)
        return used

    # --- kit pieces --------------------------------------------------------------------------------------------------
    def piece_for(self, name, model):
        key = 'poly:%d' % model if name == 'poly' else name
        if re.search(SKIP, name) or re.search(DECOR_SKIP, name) or not name:
            return None
        for pat, ids in RULES:
            if re.search(pat, key):
                ids = [i for i in ids if i in self.pieces]
                if not ids:
                    break
                n = 0
                if ids is HOUSE_PIECES or len(ids) > 1:
                    n = self._house_n = getattr(self, '_house_n', -1) + 1
                return self.pieces[ids[n % len(ids)]]
        self.missing[key] = self.missing.get(key, 0) + 1
        return None

    def use_piece(self, pid):
        """Copies a kit piece into <region>/kit/ (+ the textures its materials use) and returns (rel path, materials)."""
        p = self.pieces[pid]
        src = os.path.join(self.kit_dir, p['glb'])
        rel = '%s/kit/%s.glb' % (self.name, pid)
        dst = os.path.join(self.out, rel)
        if not os.path.isfile(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy(src, dst)
        import glb_read
        mats = {}
        for pr in glb_read.load(src).values():
            m = pr['mat']
            if m and m in self.kit['materials']:
                mats[m] = self.kit['materials'][m]
                for t in mats[m]['tex'].values():
                    s = os.path.join(self.kit_dir, 'tex', t + '.png')
                    d = os.path.join(self.out, 'tex', t + '.png')
                    if os.path.isfile(s) and not os.path.isfile(d):
                        shutil.copy(s, d)
        return rel, mats


def rot_vec(v, deg):
    a = math.radians(deg)
    return (v[0] * math.cos(a) + v[1] * math.sin(a), -v[0] * math.sin(a) + v[1] * math.cos(a))


def species_ids(hg):
    out = {}
    for ln in open(os.path.join(hg, 'include/constants/species.h')):
        m = re.match(r'#define (SPECIES_\w+)\s+(\d+)', ln)
        if m:
            out[m.group(1)] = int(m.group(2))
    return out


def map_texts(hg, code):
    """script number -> pages of the first message that script shows (HGSS's own words)."""
    import glob
    sf = glob.glob(os.path.join(hg, 'files/fielddata/script/scr_seq/scr_seq_*_%s.s' % code))
    mf = glob.glob(os.path.join(hg, 'files/msgdata/msg/msg_*_%s.json' % code))
    if not sf or not mf:
        return {}
    msgs = {}
    for m in json.load(open(mf[0]))['messages']:
        msgs[m['id']] = ''.join(m.get('en_US', []))
    out, cur = {}, None
    for ln in open(sf[0]):
        m = re.match(r'scr_seq_%s_(\d+):' % re.escape(code), ln)
        if m:
            cur = int(m.group(1))
            continue
        if cur is not None and cur not in out:
            mm = re.search(r'(msg_\d+_%s_\d+)' % re.escape(code), ln)
            if mm and mm.group(1) in msgs:
                out[cur] = pages(msgs[mm.group(1)])
    return out


def script_no(s):
    """'_EV_scr_seq_R29_006 + 1' -> 6 (the script's number in the map's scr_seq file); -1 when it names none."""
    m = re.search(r'scr_seq_\w+?_(\d+)\b', str(s or ''))
    return int(m.group(1)) if m else -1


def pages(t):
    t = re.sub(r'\{STRVAR_1 3, 0, 0\}', '{PLAYER}', t)
    out = []
    for p in re.split(r'[\r\f]', t):
        p = re.sub(r'\{(?!PLAYER\})[^}]*\}', '', p).replace('\n', ' ').strip()
        p = re.sub(r'\s+', ' ', p)
        if p:
            out.append(p)
    return out


def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    opts = dict(x[2:].split('=', 1) for x in sys.argv[1:] if x.startswith('--') and '=' in x)
    layout, kit_dir, out, name = a[:4]
    hg = opts.get('hg', '/home/user/pokeheartgold')
    R = Region(layout, kit_dir, out, name)
    os.makedirs(R.rdir, exist_ok=True)
    spec = species_ids(hg)
    charas = sorted(f[:-4] for f in os.listdir(os.path.join(out, 'chara')) if f.startswith('npc_') and f.endswith('.glb'))
    kanto_index = json.load(open(os.path.join(out, 'world', 'index.json')))
    grass_mats = {k: v for k, v in json.load(open(os.path.join(out, 'world', GRASS[1], 'chunk.json')))['materials'].items()
                  if k.startswith('encgrass')}
    tree_rel, tree_mats = R.use_piece(TREE)
    grass_rel = '%s/kit/enc_grass01.glb' % name
    shutil.copy(os.path.join(out, GRASS[0]), os.path.join(out, grass_rel))
    index = {'chunks': {}, 'light': kanto_index.get('light', {}), 'offsets': {'area_' + name: [0, 0]}, 'rooms': [],
             'songs': {}, 'region': name}
    room_n = {}
    house_i = 0
    all_doors = []
    maps = R.L['maps']
    # rooms: each HGSS interior a copy of a Let's Go room (ROOMS); doors need their arrival points first
    room_of, gym_i = {}, 0
    for mname, m in maps.items():
        for w in m['warps']:
            dest = w.get('header', '')
            if not isinstance(dest, str) or re.search(SKIP_ROOMS, dest) or dest in room_of or dest in maps:
                continue
            tpl = next((t for pat, t in ROOMS if re.search(pat, dest)), None)
            if tpl == 'HOUSES':
                tpl = HOUSES[house_i % len(HOUSES)]
                house_i += 1
            elif tpl == 'GYMS':
                tpl = GYMS[gym_i % len(GYMS)]
                gym_i += 1
            if tpl is None:
                R.missing['room:' + dest] = R.missing.get('room:' + dest, 0) + 1
            room_of[dest] = tpl
    rooms = {}
    for dest, tpl in room_of.items():
        if tpl is None or not os.path.isfile(os.path.join(out, tpl, 'map.json')):
            continue
        key = '%s/rooms/%s' % (name, dest.lower().replace('map_', ''))
        m = json.load(open(os.path.join(out, tpl, 'map.json')))
        exits = [d for d in m['doors'] if str(d.get('dest', '')).startswith(('area', 'forest'))]
        exits.sort(key=lambda d: (round(d['pos'][2], 1), d['pos'][0]))
        m['doors'] = [dict(d, dest=key) if d.get('dest') == tpl else d for d in m['doors'] if d not in exits]
        m['doors'] = [d for d in m['doors'] if d.get('dest') == key]        # its own stairs / ladders stay
        m['_exits'] = exits
        m['people'] = [p for p in m.get('people', []) if p.get('action')]          # the staff stay (nurse, clerk)
        m['template'] = tpl
        rooms[dest] = (key, m)
        if 'pc0' in tpl:
            index['songs'][key] = 'lge_pokecen'
        elif tpl == 't001r03':
            index['songs'][key] = 'lge_labo'
        elif 'gym' in tpl:
            index['songs'][key] = 'lge_gym'
        elif tpl == 'r010d01':
            index['songs'][key] = 'lge_otsukimi'
    # warp groups: neighbouring warp tiles of one map into one interior = one doorway (a gate's two tiles)
    groups = []
    for mname, m in maps.items():
        for w in m['warps']:
            dest = w.get('header', '')
            if not isinstance(dest, str) or re.search(SKIP_ROOMS, dest) or dest in maps:
                continue
            gx, gz = R.wtile(w['x'], w['z'])
            if not (0 <= gx < R.W and 0 <= gz < R.H) or np.isnan(R.h[gz, gx]):
                continue
            g = next((g for g in groups if g['dest'] == dest and g['map'] == mname
                      and any(abs(gx - a) + abs(gz - b) <= 1 for a, b in g['tiles'])), None)
            if g is None:
                groups.append({'dest': dest, 'map': mname, 'tiles': [(gx, gz)]})
            else:
                g['tiles'].append((gx, gz))
    for g in groups:
        tx = sum(t[0] for t in g['tiles']) / len(g['tiles']) + 0.5
        tz = sum(t[1] for t in g['tiles']) / len(g['tiles']) + 0.5
        g['pos'] = R.tpos(tx, tz)
        g['cell'] = (int(tx) // CELL + R.c0, int(tz) // CELL + R.r0)
        # outside = the neighbouring tile you can stand on (south first: most HGSS doors face south)
        g['out'] = (0.0, 1.0)
        for dx, dz in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            ok = all(0 <= t[0] + dx < R.W and 0 <= t[1] + dz < R.H and not R.block[t[1] + dz, t[0] + dx]
                     and (t[0] + dx, t[1] + dz) not in g['tiles'] and R.cls[t[1] + dz, t[0] + dx] != 'water' for t in g['tiles'])
            if ok:
                g['out'] = (float(dx), float(dz))
                break
    by_dest = {}
    for g in groups:
        by_dest.setdefault(g['dest'], []).append(g)
    for dest, gs in by_dest.items():
        gs.sort(key=lambda g: (round(g['pos'][1]), g['pos'][0]))
        if dest not in rooms:
            continue
        key, rm = rooms[dest]
        ex = rm['_exits']
        for i, g in enumerate(gs):
            if not ex:
                break
            e = ex[min(i, len(ex) - 1)]
            mid = room_middle(rm)
            dx, dz = mid[0] - e['pos'][0], mid[1] - e['pos'][2]
            ln = math.hypot(dx, dz) or 1.0
            g['to'] = open_floor(rm, e['pos'][0] + 1.3 * dx / ln, e['pos'][2] + 1.3 * dz / ln)
            if i < len(ex):            # this exit leads back out to this doorway
                rm['doors'].append(dict(e, dest='area_' + name,
                                        to=[round(g['pos'][0] + 1.3 * g['out'][0], 2), 0.0, round(g['pos'][1] + 1.3 * g['out'][1], 2)]))
    for cell in R.L['cells']:
        mname = cell['map']
        cid = '%s_%d_%d' % (mname.lower().replace('map_', '').replace('everywhere', 'edge'), cell['col'], cell['row'])
        cdir = os.path.join(R.rdir, cid)
        os.makedirs(cdir, exist_ok=True)
        gm = R.ground(cell, os.path.join(cdir, 'ground.glb'))
        mats = {k: R.kit['materials'][k] for k in gm}
        for v in mats.values():
            for t in v['tex'].values():
                s, d = os.path.join(kit_dir, 'tex', t + '.png'), os.path.join(out, 'tex', t + '.png')
                if os.path.isfile(s) and not os.path.isfile(d):
                    shutil.copy(s, d)
        gx0, gz0 = (cell['col'] - R.c0) * CELL, (cell['row'] - R.r0) * CELL
        ch = {'id': cid, 'area': 'area_' + name, 'pieces': [{'file': '%s/%s/ground.glb' % (name, cid)}], 'doors': [],
              'decor': [], 'people': [], 'spots': [], 'signs': [], 'instances': {}, 'grass': {}}
        # walk grid
        n = int(CELL / WALK_CELL)
        walk = np.zeros((n, n), np.uint8)
        hgt = np.zeros((n, n), np.float16)
        sub = int(1 / WALK_CELL)
        for j in range(CELL):
            for k in range(CELL):
                J, K = gz0 + j, gx0 + k
                if np.isnan(R.h[J, K]):
                    continue
                b, cl = R.beh[J, K], R.cls[J, K]
                v = 1
                if 'SHALLOW' in b:
                    v = 1                    # HGSS's shallow water is walked through
                elif cl == 'water' or 'WATER' in b or 'SEA' in b or 'POND' in b:
                    v = 3
                elif 'JUMP' in b:
                    v = 2
                elif R.block[J, K]:
                    v = 0
                walk[j * sub:(j + 1) * sub, k * sub:(k + 1) * sub] = v
                x0, z0 = R.tpos(K, J)
                for a2 in range(sub):
                    for b2 in range(sub):
                        hgt[j * sub + a2, k * sub + b2] = R.height(x0 + (b2 + 0.5) * WALK_CELL, z0 + (a2 + 0.5) * WALK_CELL)
        # trees: one Let's Go tree per 2 x 2 HGSS tree block (else per tile)
        trees = []
        used = np.zeros((CELL, CELL), bool)
        for j in range(CELL):
            for k in range(CELL):
                if used[j, k] or R.cls[gz0 + j, gx0 + k] != 'tree':
                    continue
                if j + 1 < CELL and k + 1 < CELL and all(R.cls[gz0 + j + a2, gx0 + k + b2] == 'tree' and not used[j + a2, k + b2]
                                                         for a2 in (0, 1) for b2 in (0, 1)):
                    used[j:j + 2, k:k + 2] = True
                    x, z = R.tpos(gx0 + k + 1.0, gz0 + j + 1.0)
                    s = TREE_SCALE
                else:
                    used[j, k] = True
                    x, z = R.tpos(gx0 + k + 0.5, gz0 + j + 0.5)
                    s = TREE_SCALE * 0.6
                trees.append([round(x, 2), round(R.height(x, z), 2), round(z, 2), float((j * 37 + k * 91) % 360), s])
        if trees:
            ch['instances'][tree_rel] = trees
            mats.update(tree_mats)
        # tall grass
        gr = []
        for j in range(CELL):
            for k in range(CELL):
                if 'TALL_GRASS' in R.beh[gz0 + j, gx0 + k] or 'LONG_GRASS' in R.beh[gz0 + j, gx0 + k]:
                    x, z = R.tpos(gx0 + k + 0.5, gz0 + j + 0.5)
                    gr.append([round(x, 2), round(R.height(x, z), 2), round(z, 2)])
        if gr:
            ch['grass'][grass_rel] = gr
            mats.update(grass_mats)
        # buildings: a kit piece per HGSS building, its door on the HGSS doorway it owns, shrunk to HGSS's footprint
        m = maps.get(mname, {})
        mine = [g for g in groups if g['cell'] == (cell['col'], cell['row'])]
        for b in cell['buildings']:
            bx, bz = R.tpos(gx0 + b['x'], gz0 + b['z'])
            bw = next((v for k, v in BORROW_RULES if re.search(k, b['name'])), None)
            if bw and bw in R.borrowed:
                bo = R.borrowed[bw]
                brel = '%s/%s' % (name, bo['glb'])
                os.makedirs(os.path.dirname(os.path.join(out, brel)), exist_ok=True)
                shutil.copy(os.path.join(R.kit_dir, bo['glb']), os.path.join(out, brel))
                d = {'file': brel, 'at': [round(bx, 2), round(R.height(bx, bz), 2), round(bz, 2)],
                     'rot': 0.0, 'model': bw, 'own': True, 'scale': bo.get('scale', 1.0)}
                if bo.get('spin'):
                    d['spin'] = bo['spin']
                ch['decor'].append(d)
                continue
            p = R.piece_for(b['name'], b['model'])
            if p is None:
                continue
            rel, pm = R.use_piece(p['id'])
            mats.update(pm)
            if p['kind'] == 'sign' or p.get('door') is None:
                ch['decor'].append({'file': rel, 'at': [round(bx, 2), round(R.height(bx, bz), 2), round(bz, 2)], 'rot': 0.0,
                                    'model': p['id']})
                continue
            # the doorway this building owns: the nearest free warp group within 6 tiles of its middle
            cand = sorted((g for g in groups if not g.get('owner') and math.hypot(g['pos'][0] - bx, g['pos'][1] - bz) < 6.0),
                          key=lambda g: math.hypot(g['pos'][0] - bx, g['pos'][1] - bz))
            kd = p['door']
            hs = b.get('size') or p['size']
            if cand:
                g = cand[0]
                g['owner'] = p['id']
                ox_, oz_ = g['out']
                rot = round((math.degrees(math.atan2(ox_, oz_)) - math.degrees(math.atan2(kd[0], kd[1]))) / 90.0) * 90.0 % 360.0
            else:
                g, rot = None, 0.0
            kw, kdp = (p['size'][2], p['size'][0]) if rot % 180 else (p['size'][0], p['size'][2])
            sc = max(0.6, min(1.0, (hs[0] + 0.3) / kw, (hs[2] + 0.3) / kdp))
            rdx, rdz = rot_vec((kd[0] * sc, kd[1] * sc), rot)
            if g:
                ex, ez = g['pos'][0] + 0.5 * g['out'][0], g['pos'][1] + 0.5 * g['out'][1]
                px, pz = ex - rdx, ez - rdz
                y = R.height(g['pos'][0], g['pos'][1])
            else:
                px, pz = bx, bz
                ex, ez = px + rdx, pz + rdz
                y = R.height(bx, bz)
            dsc = {} if sc == 1.0 else {'scale': round(sc, 3)}
            ch['decor'].append(dict({'file': rel, 'at': [round(px, 2), round(y, 2), round(pz, 2)], 'rot': rot, 'model': p['id']}, **dsc))
            if p.get('door_glb'):            # Let's Go's own door for this building, at its door spot
                drel = '%s/%s' % (name, p['door_glb'])
                if not os.path.isfile(os.path.join(out, drel)):
                    shutil.copy(os.path.join(R.kit_dir, p['door_glb']), os.path.join(out, drel))
                    import glb_read
                    for pr in glb_read.load(os.path.join(R.kit_dir, p['door_glb'])).values():
                        if pr['mat'] in R.kit['materials']:
                            R.door_mats[pr['mat']] = R.kit['materials'][pr['mat']]
                            for t in R.door_mats[pr['mat']]['tex'].values():
                                s_, d_ = os.path.join(R.kit_dir, 'tex', t + '.png'), os.path.join(out, 'tex', t + '.png')
                                if os.path.isfile(s_) and not os.path.isfile(d_):
                                    shutil.copy(s_, d_)
                mats.update(R.door_mats)
                ch['decor'].append(dict({'file': drel, 'at': [round(ex, 2), round(y, 2), round(ez, 2)], 'rot': rot,
                                         'model': os.path.basename(p['door_glb'])[:-4]}, **dsc))
        # doors: every doorway whose interior exists (buildings, gates' far sides, cave mouths)
        for g in mine:
            if g['dest'] in rooms and g.get('to'):
                key, rm = rooms[g['dest']]
                y = R.height(*g['pos'])
                ch['doors'].append({'pos': [round(g['pos'][0], 2), round(y, 2), round(g['pos'][1], 2)],
                                    'rot': [0, math.degrees(math.atan2(g['out'][0], g['out'][1])), 0], 'dest': key, 'to': g['to'],
                                    'side': abs(g['out'][0]) > 0.5})
                all_doors.append((cid, key))
            else:
                R.missing['warp:' + g['dest']] = R.missing.get('warp:' + g['dest'], 0) + 1
        # people + signs with HGSS's words
        texts = map_texts(hg, m.get('code', '')) if m else {}
        for o in m.get('objects', []):
            gx_, gz_ = R.wtile(o['x'], o['z'])
            if not (gx0 <= gx_ < gx0 + CELL and gz0 <= gz_ < gz0 + CELL):
                continue
            sid = script_no(o.get('scriptId'))
            lines = texts.get(sid, [])
            if not lines or o.get('spriteId', '').startswith(STORY_SPRITES) or re.match(r'(Lyra|Ethan|Prof\. Elm|Mom):', lines[0]):
                continue        # story people (the friend, the rival, Elm, Mom, follower Pokémon) wait for the story scenes
            mdl = None
            for key_, subs in PEOPLE:
                if key_ in o['spriteId']:
                    for s_ in subs:
                        mdl = next((c for c in charas if s_ in c), None)
                        if mdl:
                            break
                if mdl:
                    break
            mdl = mdl or next((c for c in charas if 'woman' in c), charas[0])
            x, z = R.tpos(gx_ + 0.5, gz_ + 0.5)
            ch['people'].append({'pos': [round(x, 2), round(R.height(x, z), 2), round(z, 2)],
                                 'heading': {0: 180.0, 1: 0.0, 2: -90.0, 3: 90.0}.get(o.get('facingDirection', 1), 0.0),
                                 'model': 'chara/%s.glb' % mdl, 'role': o['spriteId'].replace('SPRITE_', '').lower(), 'lines': lines})
        for bg in m.get('bgs', []):
            gx_, gz_ = R.wtile(bg['x'], bg['z'])
            if not (gx0 <= gx_ < gx0 + CELL and gz0 <= gz_ < gz0 + CELL):
                continue
            sid = script_no(bg.get('scriptId'))
            if texts.get(sid):
                x, z = R.tpos(gx_ + 0.5, gz_ + 0.5)
                ch['signs'].append({'pos': [round(x, 2), round(R.height(x, z), 2), round(z, 2)], 'lines': texts[sid]})
        # wild Pokémon (HGSS's land slots, day species; weights = HGSS's slot odds)
        land = m.get('wild', {}).get('land', {})
        odds = [20, 20, 10, 10, 10, 10, 5, 5, 4, 4, 1, 1]
        tab = {}
        for i, s in enumerate(land.get('mons', [])):
            sp = s['species'].get('day') if isinstance(s['species'], dict) else s['species']
            if isinstance(sp, dict):
                sp = sp.get('HEARTGOLD')              # version slots: HeartGold's
            lv = s['level'].get('HEARTGOLD', 2) if isinstance(s['level'], dict) else s['level']
            s = dict(s, level=lv)
            d = spec.get(sp)
            if not d:
                continue
            e = tab.setdefault(d, {'dex': d, 'weight': 0, 'min': s['level'], 'max': s['level']})
            e['weight'] += odds[i] if i < len(odds) else 1
            e['min'], e['max'] = min(e['min'], s['level']), max(e['max'], s['level'])
        if tab and gr:
            ch['wild'] = sorted(tab.values(), key=lambda e: -e['weight'])
        ox_, oz_ = R.tpos(gx0, gz0)
        ch['walk'] = {'origin': [ox_, oz_], 'cell': WALK_CELL, 'w': n, 'h': n, 'walk': b64z(walk), 'height': b64z(hgt.astype(np.float16))}
        ch['bounds'] = [ox_, oz_, ox_ + CELL, oz_ + CELL]
        ch['attrs'] = []
        ch['materials'] = mats
        json.dump(ch, open(os.path.join(cdir, 'chunk.json'), 'w'), separators=(',', ':'))
        index['chunks'][cid] = {'area': 'area_' + name, 'bounds': ch['bounds'], 'walk': ch['bounds'],
                                'doors': [d['dest'] for d in ch['doors']]}
        song = next((v for k, v in SONGS.items() if k in mname), None)
        if song:
            index['songs'][cid] = song
        print('%s: %d trees, %d grass, %d buildings, %d doors, %d people, %d signs' % (
            cid, len(trees), len(gr), sum(1 for d in ch['decor'] if 'sign' not in d['model']), len(ch['doors']),
            len(ch['people']), len(ch['signs'])))
    for dest, (key, rm) in rooms.items():
        rm.pop('_exits', None)
        os.makedirs(os.path.join(out, key), exist_ok=True)
        json.dump(rm, open(os.path.join(out, key, 'map.json'), 'w'), separators=(',', ':'))
        index['rooms'].append(key)
    # spawn: in front of the player's house in New Bark (else the first door)
    sp = None
    for c in index['chunks']:
        ch = json.load(open(os.path.join(R.rdir, c, 'chunk.json')))
        for d in ch['doors']:
            if 'player_house' in d['dest'] or sp is None:
                sp = [d['pos'][0], d['pos'][1], round(d['pos'][2] + 1.3, 2)]
    index['spawn'] = sp or [16, 0, 16]
    json.dump(index, open(os.path.join(R.rdir, 'index.json'), 'w'), separators=(',', ':'))
    rep = check(R, index)
    rep['missing'] = sorted(R.missing.items())
    json.dump(rep, open(os.path.join(R.rdir, 'report.json'), 'w'), indent=1)
    if 'preview' in opts:
        preview(R, index, opts['preview'])
    print('missing:', rep['missing'])
    for c in rep['checks']:
        print(('PASS  ' if c[0] else 'FAIL  ') + c[1])


def room_middle(m):
    """The middle of a room's walkable floor (x, z)."""
    w = m['walk']
    g = np.frombuffer(zlib.decompress(base64.b64decode(w['walk'])), np.uint8).reshape(w['h'], w['w'])
    jj, ii = np.nonzero(g == 1)
    if not len(jj):
        return (0.0, 0.0)
    return (w['origin'][0] + (ii.mean() + 0.5) * w['cell'], w['origin'][1] + (jj.mean() + 0.5) * w['cell'])


def open_floor(m, x, z, clear=0.5):
    """The walkable point of a room's walk grid nearest (x, z) with `clear` m of floor all round (pk_field.open_spot)."""
    w = m['walk']
    g = np.frombuffer(zlib.decompress(base64.b64decode(w['walk'])), np.uint8).reshape(w['h'], w['w'])
    r = int(math.ceil(clear / w['cell']))
    best, bd = None, 1e9
    for j in range(r, w['h'] - r):
        for i in range(r, w['w'] - r):
            px, pz = w['origin'][0] + (i + 0.5) * w['cell'], w['origin'][1] + (j + 0.5) * w['cell']
            d = math.hypot(px - x, pz - z)
            if d < bd and (g[j - r:j + r + 1, i - r:i + r + 1] == 1).all():
                best, bd = [round(px, 2), 0.0, round(pz, 2)], d
    return best or [round(x, 2), 0.0, round(z, 2)]


def walk_of(path):
    ch = json.load(open(path))
    w = ch['walk']
    g = np.frombuffer(zlib.decompress(base64.b64decode(w['walk'])), np.uint8).reshape(w['h'], w['w'])
    return ch, w, g


def check(R, index):
    """Door check (every door leads to a room that leads back), walk check (flood fill over the region's walk grids
    from the spawn reaches every door and person)."""
    out = {'checks': []}
    # one big grid
    x0 = min(c['bounds'][0] for c in index['chunks'].values())
    z0 = min(c['bounds'][1] for c in index['chunks'].values())
    x1 = max(c['bounds'][2] for c in index['chunks'].values())
    z1 = max(c['bounds'][3] for c in index['chunks'].values())
    n = int(1 / WALK_CELL)
    G = np.zeros((int((z1 - z0) * n), int((x1 - x0) * n)), np.uint8)
    doors, people = [], []
    for cid in index['chunks']:
        ch, w, g = walk_of(os.path.join(R.rdir, cid, 'chunk.json'))
        ox, oz = int(round((w['origin'][0] - x0) * n)), int(round((w['origin'][1] - z0) * n))
        G[oz:oz + w['h'], ox:ox + w['w']] = g
        doors += [(cid, d) for d in ch['doors']]
        people += [(cid, p) for p in ch['people']]
    bad = []
    for cid, d in doors:
        mp = os.path.join(R.out, d['dest'], 'map.json')
        if not os.path.isfile(mp):
            bad.append(d['dest'])
            continue
        m = json.load(open(mp))
        if not any(str(e.get('dest', '')).startswith('area') for e in m['doors']):
            bad.append(d['dest'] + ' (no way out)')
    out['checks'].append((not bad, 'every door leads into a room with a way back out (%d doors%s)' % (
        len(doors), ', bad: ' + ', '.join(bad) if bad else '')))
    sx, sz = index['spawn'][0], index['spawn'][2]
    start = (int((sz - z0) * n), int((sx - x0) * n))
    def flood(ok):
        seen = np.zeros(G.shape, bool)
        stack = [start] if G[start] in ok else []
        while stack:
            j, k = stack.pop()
            if seen[j, k]:
                continue
            seen[j, k] = True
            for dj, dk in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                jj, kk = j + dj, k + dk
                if 0 <= jj < G.shape[0] and 0 <= kk < G.shape[1] and not seen[jj, kk] and G[jj, kk] in ok:
                    stack.append((jj, kk))
        return seen
    seen = flood((1, 2))
    surf = flood((1, 2, 3, 4))
    # through the rooms: a room joins every outdoor area its doors open onto (gatehouses, caves with two mouths)
    import scipy.ndimage as nd
    lab, nl = nd.label(np.isin(G, (1, 2)))

    def comp(x, z, r=1.2):
        j, k = int((z - z0) * n), int((x - x0) * n)
        rr = int(r * n)
        w = lab[max(0, j - rr):j + rr + 1, max(0, k - rr):k + rr + 1]
        v = w[w > 0]
        return int(np.bincount(v).argmax()) if len(v) else 0
    links = {}
    for _, d in doors:
        c = comp(d['pos'][0], d['pos'][2])
        if c:
            links.setdefault(d['dest'], set()).add(c)
    start_c = lab[start] if G[start] in (1, 2) else 0
    reached, frontier = {start_c}, [start_c]
    while frontier:
        c = frontier.pop()
        for comps in links.values():
            if c in comps:
                for c2 in comps - reached:
                    reached.add(c2)
                    frontier.append(c2)
    seen = np.isin(lab, list(reached))
    lab2, _ = nd.label(np.isin(G, (1, 2, 3, 4)))          # on the water too (Sea Skim) from anywhere reached
    surf = np.isin(lab2, np.unique(lab2[seen & (lab2 > 0)]))

    def reach(x, z, r=1.1, s=seen):
        j, k = int((z - z0) * n), int((x - x0) * n)
        rr = int(r * n)
        return s[max(0, j - rr):j + rr + 1, max(0, k - rr):k + rr + 1].any()
    nd = [d['dest'] for _, d in doors if not reach(d['pos'][0], d['pos'][2])]
    npl = ['%s %s' % (p['role'], p['pos']) for _, p in people if not reach(p['pos'][0], p['pos'][2], 1.5, surf)]
    sur = ['%s %s' % (p['role'], p['pos']) for _, p in people if not reach(p['pos'][0], p['pos'][2], 1.5)
           and reach(p['pos'][0], p['pos'][2], 1.5, surf)]
    out['checks'].append((not nd, 'every door can be walked to from the spawn (%d of %d%s)' % (
        len(doors) - len(nd), len(doors), ': ' + ', '.join(nd) if nd else '')))
    out['checks'].append((not npl, 'every person can be reached (%d of %d%s; by Sea Skim only: %s)' % (
        len(people) - len(npl), len(people), ': ' + ', '.join(npl) if npl else '', ', '.join(sur) or 'none')))
    out['walkable_m2'] = int(seen.sum() / (n * n))
    R.reach_grid = (seen, G, x0, z0, n)
    return out


def preview(R, index, path):
    """Top-down land picture: 4 px a tile; ground class colours shaded by height, buildings, doors, people."""
    S = 4
    col = {'grass': (110, 180, 90), 'path': (210, 190, 140), 'sand': (230, 215, 160), 'water': (70, 140, 210),
           'tree': (40, 110, 50), 'cliff': (140, 130, 110), '': (0, 0, 0)}
    img = np.zeros((R.H * S, R.W * S, 3), np.uint8)
    hmin, hmax = np.nanmin(R.h), np.nanmax(R.h)
    for j in range(R.H):
        for k in range(R.W):
            c = np.array(col.get(R.cls[j, k], (0, 0, 0)), float)
            if not np.isnan(R.h[j, k]):
                c *= 0.75 + 0.25 * (R.h[j, k] - hmin) / max(hmax - hmin, 1e-3)
                if 'TALL_GRASS' in R.beh[j, k]:
                    c = c * 0.7
            img[j * S:(j + 1) * S, k * S:(k + 1) * S] = np.clip(c, 0, 255)
    if getattr(R, 'reach_grid', None) is not None:        # walkable but not reachable from the spawn: red
        seen, G, x0, z0, n = R.reach_grid
        for j in range(R.H):
            for k in range(R.W):
                x, z = R.tpos(k + 0.5, j + 0.5)
                jj, kk = int((z - z0) * n), int((x - x0) * n)
                if 0 <= jj < G.shape[0] and 0 <= kk < G.shape[1] and G[jj, kk] == 1 and not seen[jj, kk]:
                    img[j * S:(j + 1) * S, k * S:(k + 1) * S] = (220, 40, 40)
    im = Image.fromarray(img)
    from PIL import ImageDraw
    dr = ImageDraw.Draw(im)
    for cid in index['chunks']:
        ch = json.load(open(os.path.join(R.rdir, cid, 'chunk.json')))
        for d in ch['decor']:
            p = R.pieces.get(d['model'])
            if not p:
                continue
            x, z = d['at'][0] + R.ox, d['at'][2] + R.oz
            sx, sz = p['size'][0] / 2, p['size'][2] / 2
            pts = [rot_vec(v, d['rot']) for v in ((-sx, -sz), (sx, -sz), (sx, sz), (-sx, sz))]
            dr.polygon([((x + a) * S, (z + b) * S) for a, b in pts], fill=(200, 80, 70), outline=(60, 20, 20))
        for d in ch['doors']:
            x, z = d['pos'][0] + R.ox, d['pos'][2] + R.oz
            dr.rectangle([x * S - 3, z * S - 3, x * S + 3, z * S + 3], fill=(255, 255, 0))
        for p in ch['people']:
            x, z = p['pos'][0] + R.ox, p['pos'][2] + R.oz
            dr.ellipse([x * S - 3, z * S - 3, x * S + 3, z * S + 3], fill=(250, 250, 250))
    im.save(path)


if __name__ == '__main__':
    main()
