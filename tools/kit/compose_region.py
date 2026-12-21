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
import field_objects as FO   # noqa: E402  (Johto part 2: item balls, hidden items, Cut trees, boulders)
import hgss_wild  # noqa: E402  (Johto part 3: time-of-day, Surf and Rock Smash tables)
import hgss_music  # noqa: E402  (Johto part 7: each map's own HGSS song)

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
    # the Pokémon League Reception Gate's Johto fronts (Route 26's door, Route 28's west wing; tools/kit/land_link.py):
    # Let's Go's own League gate, the room they lead into
    (r'^kn_gate', ['road022_area02_road022_build01']),
    # gatehouses: Let's Go's Route 22 gatehouse (a closed building with its own door model; Saffron's gate pieces are
    # open shells whose doorways show the sky, owner's 0.1.15 shots)
    (r'(^gate_|_gate0\d$|^poke_c_gate$|_aquagate$)', ['road022_area02_road022_build01', 'town011_combldg_gate01']),
    (r'(_h0\d[ab]?$|_h03x$|^r\d\d_h01$|_restaurant$|_pharmacy$|_photo$|_cycle$|_seimei$|_naya$)', HOUSE_PIECES),
    # big special buildings (department store, radio tower, school, theatre, research centre ...): the lab, for now
    (r'(_depart$|_radio$|_game$|_station$|_wifi$|_school$|_study$|_kabu$|_yake$|_mada$|_educate$|_moumou$|_sekia$|_center$)',
     ['town001_masaratown_house_labo']),
    # HGSS's sign models at its sign spots: board_a = a town's name board, board_b (and the rest) = a post sign; Let's Go's
    # own town / post signs, at their own size, facing the way HGSS's face (south, where they are read from)
    (r'^as_bench$', ['town004_bench01']),            # Olivine's benches: Let's Go's own (Johto part 7)
    (r'^board_a', ['town002_signboard_town']),
    (r'^board_', ['town002_signboard02', 'town002_signboard04']),
]
DECOR_SKIP = r'(kokage$|^msg_|^msp_|^wind$)'      # tree-shadow planes, editor markers, New Bark's 47 m wind overlay
SKIP = r'(_door\d*_?$|^p_door$|_door$)'          # HGSS door models: the kit buildings carry their own doors
# HGSS model -> a borrowed piece (tools/kit/kit_borrow.py, <kit>/kit/borrowed.json)
BORROW_RULES = [(r'^wk_sp1$', 'sv_windmill04'),        # New Bark's wind turbines: Scarlet's
                # Johto part 7: town decor (tools/kit/kit_borrow.py; fitted to the HGSS model's height, turned as HGSS turns it)
                (r'^ko_light$', 'sv_lamp01'),            # Goldenrod's street lights: Cabo Poco's lamp post
                (r'^(kk_tourou|en_light)$', 'sv_stonelantern01'),   # Violet's / Ecruteak's stone lanterns: Kitakami's
                (r'^ko_flag$', 'sv_flag01'),             # Goldenrod's flags
                (r'^as_hata$', 'sv_bunting01'),          # Olivine's lines of flags: a string of bunting
                (r'^hw_maki$', 'sv_firewood01'),         # Azalea's firewood piles
                (r'^as_yacht$', 'sv_yacht01')]           # Olivine's yachts
BORROW_SCALE = {'sv_windmill04': 0.105}   # 5.4 m with the hub at 3.9 m: above a 4.2 m house's eaves, not towering (OURS)
TREE = 'road009_tree006'
TREE_SCALE = 1.1              # Let's Go's round 2.2 m tree on an HGSS 2 x 2 tile tree (only when no single trees are in the kit)
TREE_H = (3.8, 4.6)           # tree heights (m): clean Let's Go silhouettes (~3x the 1.37 m hero) without towering over narrow routes
OVERHANG = 0.22               # m a canopy may hang over walkable ground so route corridors stay open and readable
LEDGE_H = 0.5                 # m: a ledge's lip (Let's Go's Route 1 ledges drop 0.5 m)
# HGSS's one-way ledges: behaviour -> the walk-grid value (5 hop south / +z, 6 north, 7 east / +x, 8 west; pk_field
# _try_hop hops only that way) and the tile corners (NW, NE, SE, SW) on its drop edge
LEDGE_DIR = {'JUMP_SOUTH': 5, 'JUMP_NORTH': 6, 'JUMP_EAST': 7, 'JUMP_WEST': 8}
LEDGE_EDGE = {'JUMP_SOUTH': (2, 3), 'JUMP_NORTH': (0, 1), 'JUMP_EAST': (1, 2), 'JUMP_WEST': (0, 3)}
TREE_MIN_H = 3.0              # smaller than this and the spot stays open (no tiny shrubs crammed under full trees)
TREE_GAP = 0.84               # trunks at least this x (canopy radius sum) apart: readable individual trees that gently touch
FLOWER = ('world/town001/decor_0.glb', (17.28, 10.39))  # Pallet's flower patch (Kanto decor) + its middle in Pallet
FENCE = 'town001_fence011'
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
# Let's Go songs for HGSS's places whose header has no song of its own (hgss_music.song_of first; OURS: by feel)
SONGS = {'NEW_BARK': 'lge_masara', 'CHERRYGROVE': 'lge_tokiwa', 'VIOLET': 'lge_nibi', 'AZALEA': 'lge_shion',
         'GOLDENROD': 'lge_tamamushi', 'ECRUTEAK': 'lge_shion', 'OLIVINE': 'lge_kuchiba', 'CIANWOOD': 'lge_kuchiba',
         'MAHOGANY': 'lge_tokiwa', 'BLACKTHORN': 'lge_nibi', 'LAKE_OF_RAGE': 'lge_road4', 'RUINS_OF_ALPH': 'lge_road2',
         'SAFARI': 'lge_go_park', 'MOUNT_SILVER': 'lge_otsukimi',
         'ROUTE_29': 'lge_road1', 'ROUTE_30': 'lge_road1', 'ROUTE_31': 'lge_road1', 'ROUTE_32': 'lge_road2',
         'ROUTE_33': 'lge_road2', 'ROUTE_34': 'lge_road2', 'ROUTE_35': 'lge_road2', 'ROUTE_36': 'lge_road2',
         'ROUTE_37': 'lge_road2', 'ROUTE_4': 'lge_road4', 'ROUTE_3': 'lge_road4', 'ROUTE': 'lge_road4'}


def _jit(x, z):
    """A fixed pseudo-random value in [-0.5, 0.5] for a point (the same for both walls sharing it)."""
    v = math.sin(round(x, 3) * 12.9898 + round(z, 3) * 78.233) * 43758.5453
    return v - math.floor(v) - 0.5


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


def _split(poly, i):
    """Cuts a convex polygon of vertex tuples where component i crosses 0: (part >= 0, part < 0), every component
    interpolated along the cut edges (the ground's rounded class borders)."""
    a, b = [], []
    n = len(poly)
    for t in range(n):
        p, q = poly[t], poly[(t + 1) % n]
        (a if p[i] >= 0 else b).append(p)
        if (p[i] >= 0) != (q[i] >= 0):
            f = p[i] / (p[i] - q[i])
            m = tuple(p[c] + (q[c] - p[c]) * f for c in range(len(p)))
            a.append(m)
            b.append(m)
    return a, b


def _fan(poly):
    """A convex polygon as quads (a triangle = a quad whose last corner repeats), for the ground buckets."""
    out = []
    if len(poly) == 4:
        return [poly]
    for t in range(1, len(poly) - 1):
        out.append([poly[0], poly[t], poly[t + 1], poly[t + 1]])
    return out


def tile_class(top, floor, beh):
    t, f, b = top or '', floor or '', beh or ''
    if 'WHIRLPOOL' in b:
        return 'water'      # HGSS's whirlpools (Whirlpool move): open water for Sea Skim here (no move gates)
    if t.startswith('bridge'):
        return 'path'       # a bridge drawn into the land model over a river (Blackthorn's south exit): walked on
    if not any(w in b for w in ('WATER', 'SEA', 'POND', 'RIVER', 'WATERFALL')) and \
            re.match(r'(sea|pond|river|swave|water)', f) and re.match(r'(wall|cliff|rock|cave|beach|sand)', t):
        # rock walls / cave mouths / beaches HGSS draws over a sea floor texture are land: the Whirl Islands on Route 41
        # (their cave doors stood in open water), sea rocks off Route 27, Blackthorn's cliffs
        f = t
    if 'WATER' in b or 'SEA' in b or 'POND' in b or 'RIVER' in b or 'WATERFALL' in b \
            or (re.match(r'(sea|pond|river|swave|water)', f) and not re.match(r'(road|grass|tree)', t)):
        # (a road / grass / tree top over a pond floor texture is land: Route 44's road off its bridge)
        return 'water'
    if 'tree' in t:
        return 'tree'
    if re.match(r'(beach|sand)', f):
        return 'sand'
    if re.search(r'(road|tile|stone|ko_land|as_fe|as_hato)', f) or re.search(r'(road|ko_land|opass)', t):
        return 'path'       # HGSS's roads & paved city streets (Ecruteak en_road*, Goldenrod ko_land*/ko_road*, Olivine as_fe*, Violet aa_roadkk*)
    if re.search(r'(wall|cliff|rock)', t):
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
        self.tex_top = np.full((H, W), '', object)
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
                    self.tex_top[oz + j, ox + k] = c['tex_top'][i] or ''
                    self.cls[oz + j, ox + k] = tile_class(c['tex_top'][i], c['tex_floor'][i], c['beh'][i])
        # tree-textured tiles HGSS leaves walkable are the canopy drawn over open ground (a corridor's border, the tile
        # behind a lone tree): open ground here, so trees stand only on HGSS's blocked tree tiles and corridors keep their
        # width. HGSS also leaves tree tiles unblocked past a map's edges, where nobody can go: an unblocked patch made of
        # tree tiles only stays trees (and blocked, compose_region's walk grid)
        import scipy.ndimage as nd
        tr = self.cls == 'tree'
        lab, nl = nd.label(self.block == 0)
        real = np.zeros(nl + 1, bool)
        real[np.unique(lab[(lab > 0) & ~tr])] = True
        self.cls[tr & real[lab] & (lab > 0)] = 'grass'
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
                # (or a blocked one 0.4 m+ off, the plate under a building's step, as in front of Elm's lab)
                lim = 0.4 if self.block[j, k] else 0.9
                if abs(hh[j, k] - med) > lim and (np.abs(nb - med) < 0.3).mean() >= 0.6:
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
        # a BDHC slope counts only where the neighbouring tiles' heights follow it (a real ramp); elsewhere (a plate under
        # a building's back, Elm's lab) each tile tilting alone made a sawtooth of little walls
        sl = self.slope
        for j, k in zip(*np.nonzero(np.abs(sl).sum(2) > 0)):
            ok = True
            for ax, (dj, dk) in ((0, (0, 1)), (1, (1, 0))):
                if abs(sl[j, k, ax]) < 1e-3:
                    continue
                a = self.h[min(H - 1, j + dj), min(W - 1, k + dk)]
                b = self.h[max(0, j - dj), max(0, k - dk)]
                if np.isnan(a) or np.isnan(b) or abs((a - b) / 2.0 - sl[j, k, ax]) > 0.3:
                    ok = False
            if not ok:
                sl[j, k] = 0.0
        first = next((c for c in cells if c['map'] == self.L.get('origin_map', 'MAP_NEW_BARK')), cells[0])
        org = self.L.get('origin', [0, 0])        # where that cell's corner lies in the world (a region placed in another)
        self.ox = (first['col'] - self.c0) * CELL - org[0]
        self.oz = (first['row'] - self.r0) * CELL - org[1]
        self.corners = self._corners()
        self.shelved = self._shelve()
        # what the ground mesh draws: HGSS's ledges are flat tiles with a painted step, so each ledge tile's drop edge is
        # raised LEDGE_H into a lip (a grassy ramp up from the uphill side, a leaning rock face down the drop side, as
        # Let's Go's 0.5 m ledges look); walking heights keep HGSS's flat corners
        self.vcorners = self.corners.copy()
        for j, k in zip(*np.nonzero(np.vectorize(lambda b: b in LEDGE_DIR)(self.beh))):
            for ci in LEDGE_EDGE[self.beh[j, k]]:
                self.vcorners[j, k, ci] += LEDGE_H

    def nearest_land(self, j, k):
        """The nearest walkable land tile (not water, not tree / cliff, not blocked) to tile j, k."""
        ok = ~np.isin(self.cls, ('water', 'tree', 'cliff', '')) & (self.block == 0)
        jj, kk = np.nonzero(ok[max(0, j - 12):j + 13, max(0, k - 12):k + 13])
        if not len(jj):
            return j, k
        jj, kk = jj + max(0, j - 12), kk + max(0, k - 12)
        # dry at the tile middle (the shore band's rounded waterline can drown a beach tile's edge)
        dry = np.array([not self.under_water(*self.tpos(b + 0.5, a + 0.5)) for a, b in zip(jj, kk)])
        if dry.any():
            jj, kk = jj[dry], kk[dry]
        i = int(np.argmin((jj - j) ** 2 + (kk - k) ** 2))
        return int(jj[i]), int(kk[i])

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
        if self.band[j, k]:
            fh = self.fine_height(x, z)
            if fh is not None:
                return fh
        fx, fz = gx - k, gz - j
        c = self.corners[j, k]
        return float((c[0] * (1 - fx) + c[1] * fx) * (1 - fz) + (c[3] * (1 - fx) + c[2] * fx) * fz)

    SUB = 4                      # weight grid cells a tile (0.25 m)

    def _weights(self):
        """Grass weight at every 0.25 m vertex of the region (grid SUB*H+1 x SUB*W+1): 1 grass, 0 path / sand, blurred
        over ~0.8 m and stirred with a little noise, so path edges come out round and uneven like HGSS's, not tile
        steps (OURS: the blur, the noise, the ramp width)."""
        import scipy.ndimage as nd
        S = self.SUB
        g = np.array([[0.0 if c in ('path', 'sand') else 1.0 for c in row] for row in self.cls])
        up = np.kron(g, np.ones((S, S)))
        up = np.pad(up, ((0, 1), (0, 1)), mode='edge')
        up = nd.gaussian_filter(up, 0.8 * S)
        rng = np.random.default_rng(7)
        noise = nd.gaussian_filter(rng.standard_normal(up.shape), 1.2 * S)
        noise = noise / (np.abs(noise).max() + 1e-9) * 0.16
        return np.clip((up + noise - 0.22) / 0.56, 0.0, 1.0)

    def _class_fields(self):
        """Sand and rock (cliff-class soil) shares at every 0.25 m vertex: each class mask blurred over ~0.8 m and stirred
        by noise, so the borders between sand, soil and grass come out round like the paths, not tile steps (a lone tile
        of one class inside another melts away). (OURS: blur, noise.)"""
        import scipy.ndimage as nd
        S = self.SUB
        out = []
        for i, cls in enumerate(('sand', 'cliff')):
            g = (self.cls == cls).astype(np.float32)
            up = np.pad(np.kron(g, np.ones((S, S), np.float32)), ((0, 1), (0, 1)), mode='edge')
            up = nd.gaussian_filter(up, 0.8 * S)
            rng = np.random.default_rng(23 + i)
            nz = nd.gaussian_filter(rng.standard_normal(up.shape), 1.5 * S)
            out.append(up + nz / (np.abs(nz).max() + 1e-9) * 0.18)
        return out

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

    SHELF = 2.5                 # m over which shore land eases down to the waterline
    SHORE_BAND = 4              # tiles from water drawn from the fine shore grid
    SHELF_MAX = 1.3             # m: higher banks stay cliffs (river gorges, sea cliffs)

    def _shelve(self):
        """Shores as Let's Go draws its coasts (owner's 0.1.18 shots: beaches stood as square blocks / slabs): tiles of
        sand / grass / path / low rock within SHORE_BAND of the waterline (and at most SHELF_MAX above it) plus the water
        tiles beside them form a band drawn from a 0.25 m height grid instead of tile corners. The waterline is the 0.5
        line of a blurred, noise-stirred land mask (round and irregular, not the tile grid); land eases down to just over
        the water within SHELF m of it and keeps going under it as a sandy floor (to 0.6 m deep), and the water over the
        band carries its depth so the shader can show the shallows (OURS: widths, depths, noise). Fills self.band
        (tiles), self.fine (vertex heights, nan outside), self.fwl (water level); returns the band's land tile count."""
        import scipy.ndimage as nd
        H, W, S = self.H, self.W, self.SUB
        water = self.cls == 'water'
        self.band = np.zeros((H, W), bool)
        self.fine = np.full((H * S + 1, W * S + 1), np.nan, np.float32)
        self.fwl = np.full((H * S + 1, W * S + 1), np.nan, np.float32)
        if not water.any():
            return 0
        dw, iw = nd.distance_transform_edt(~water, return_indices=True)
        wl_t = self.h[iw[0], iw[1]] - 0.1                     # level of the nearest water tile's drawn surface
        shore_ok = np.isin(self.cls, ('sand', 'grass', 'path', 'cliff')) & ~np.isnan(self.h) & \
            (np.nanmax(self.corners, axis=2) - wl_t <= self.SHELF_MAX)
        shore_ok &= ~np.vectorize(lambda t: t.startswith('bridge'))(self.tex_top)
        land_band = shore_ok & (dw <= self.SHORE_BAND)
        dl = nd.distance_transform_edt(~land_band)
        wat_band = water & (dl <= 3)
        self.band = land_band | wat_band
        if not land_band.any():
            return 0
        # the waterline: land vs water on the 0.25 m grid, blurred and stirred by noise
        land = (~water & ~np.isnan(self.h)).astype(np.float32)
        up = np.pad(np.kron(land, np.ones((S, S), np.float32)), ((0, 1), (0, 1)), mode='edge')
        f = nd.gaussian_filter(up, 0.9 * S)
        rng = np.random.default_rng(11)
        nz = nd.gaussian_filter(rng.standard_normal(up.shape), 2.0 * S)
        f = f + nz / (np.abs(nz).max() + 1e-9) * 0.22
        m = f > 0.5
        # walked land the blur must not drown: bridges and the ground at their ends, and land strips too narrow to keep
        # (3 tiles or less between waters: a crossing such as Route 44's bridge)
        brg = np.vectorize(lambda t: bool(t) and t.startswith('bridge'))(self.tex_top) & ~water
        lb = land.astype(bool)
        narrow = lb & ~nd.binary_opening(lb, np.ones((4, 4), bool))
        keep = (nd.binary_dilation(brg, np.ones((3, 3), bool)) | narrow) & lb & (self.block == 0)
        m |= np.pad(np.kron(keep, np.ones((S, S), bool)), ((0, 1), (0, 1)), mode='edge')
        sd = (nd.distance_transform_edt(m) - nd.distance_transform_edt(~m)) / S      # metres, + inland
        sd = nd.gaussian_filter(sd, 0.7 * S)            # smooth: the 0.25 m distance steps drew a staircase waterline
        # each vertex's tile-corner height (bilinear) and water level
        bj, bk = np.nonzero(self.band)
        for j, k in zip(bj, bk):
            c = self.corners[j, k]
            for a in range(S + 1):
                for b in range(S + 1):
                    fz, fx = a / S, b / S
                    base = (c[0] * (1 - fx) + c[1] * fx) * (1 - fz) + (c[3] * (1 - fx) + c[2] * fx) * fz
                    J, K = j * S + a, k * S + b
                    wl = float(wl_t[j, k])
                    d = sd[J, K]
                    if water[j, k]:
                        base = wl + 0.3                     # a bulge of the blurred land into a water tile: low sand
                    if d >= 0:
                        t = min(1.0, d / self.SHELF)
                        t = t * t * (3 - 2 * t)
                        hh = wl + 0.03 + (max(base, wl + 0.03) - wl - 0.03) * t
                    else:
                        hh = wl - min(0.6, 0.45 * -d)
                    v = self.fine[J, K]
                    self.fine[J, K] = hh if np.isnan(v) else max(v, hh) if d >= 0 else min(v, hh)
                    self.fwl[J, K] = wl
        return int(land_band.sum())

    def fine_height(self, x, z):
        """Height from the shore band's 0.25 m grid, or None outside the band."""
        S = self.SUB
        gx, gz = (x + self.ox) * S, (z + self.oz) * S
        k, j = int(math.floor(gx)), int(math.floor(gz))
        if not (0 <= j < self.fine.shape[0] - 1 and 0 <= k < self.fine.shape[1] - 1):
            return None
        q = self.fine[j:j + 2, k:k + 2]
        if np.isnan(q).any():
            return None
        fx, fz = gx - k, gz - j
        return float((q[0, 0] * (1 - fx) + q[0, 1] * fx) * (1 - fz) + (q[1, 0] * (1 - fx) + q[1, 1] * fx) * fz)

    def under_water(self, x, z):
        """True where the shore band's ground lies below its waterline."""
        h = self.fine_height(x, z)
        if h is None:
            return None
        S = self.SUB
        wl = self.fwl[int((z + self.oz) * S), int((x + self.ox) * S)]
        return h < wl + 0.02

    # --- ground ------------------------------------------------------------------------------------------------------
    RELIEF = 0.5                # m: the relief grid (rounded cave walls, border mountains)
    # HGSS's mountain border cells (MAP_EVERYWHERE, mostly rock): Let's Go-style tiered flat-topped cliff terraces with
    # lush green grassy mesas on top and warm rock cliff walls on the steep sides (no spiky cones)
    MOUNTAIN = {'look': 'mountain', 'g': 'grass01_com_soil01_com', 'c': 'cliff01_com_grass01_com',
                'r': 'grass01_com_soil01_com', 'rise': 2.8, 'top': 0.45, 'reach': 2.2, 'rough': 0.55, 'void': False}

    BIG_ROCK = 60               # tiles: rock areas at least this big get the relief (smaller ones stay tile walls)

    def _mountain_cell(self, cell):
        if cell['map'] != 'MAP_EVERYWHERE':
            return False
        gx0, gz0 = (cell['col'] - self.c0) * CELL, (cell['row'] - self.r0) * CELL
        win = self.cls[gz0:gz0 + CELL, gx0:gx0 + CELL]
        return (win == 'cliff').mean() > 0.6

    def _relief_fields(self, rise, top, reach, rough, only=None, void=True):
        """The relief heightfield over the whole map, on vertices every RELIEF m: open ground (walkable, water) keeps its
        floor; rock (cliff tiles) rises from the floor along the distance into it (`reach` m to full height), rounded by
        a smoothstep and stirred by noise, to `rise` m + up to `top` m of bumps. Vertices deeper in than reach + 1.5 m
        are left out (the dark void over cave walls). OURS: the profile and the noise."""
        import scipy.ndimage as nd
        f = int(round(1 / self.RELIEF))
        H, W = self.H * f, self.W * f
        rock_t = (self.cls == 'cliff') | np.isnan(self.h) if only is None else (self.cls == 'cliff')
        rock = np.kron(rock_t, np.ones((f, f), bool))     # rooms: the void counts as rock
        have = np.kron(~np.isnan(self.h), np.ones((f, f), bool))
        floor_t = np.where(self.cls == 'water', self.h - 0.6, self.h)
        floor = np.kron(np.nan_to_num(floor_t, nan=0.0), np.ones((f, f), np.float32))
        din = nd.distance_transform_edt(rock) * self.RELIEF          # m into the rock (sub-cell centres)
        _, (ij, ik) = nd.distance_transform_edt(rock, return_indices=True)
        fl = floor[ij, ik]                                            # rock: the nearest open floor's height
        fl = nd.uniform_filter(fl, 3)
        rng = np.random.default_rng(7)
        def noise(scale_m, amp):
            n = rng.standard_normal((H // max(1, int(scale_m * f)) + 3, W // max(1, int(scale_m * f)) + 3))
            n = nd.zoom(n, (H / (n.shape[0] - 2), W / (n.shape[1] - 2)), order=3)[:H, :W]
            return n * amp
        n1, n2 = noise(1.5, 1.0), noise(4.0, 1.0)
        t = np.clip((din - 0.1 + rough * n1) / reach, 0, 1)
        sm = t * t * (3 - 2 * t)
        if only is not None:
            # Overworld rock: Let's Go-style flat-topped tiered cliff terraces (a crisp ~2.5 m first terrace matching
            # HGSS's own cliff height, plus a clean second ~2.8 m upper mesa deeper inside large mountain ranges, with
            # gentle low-frequency wobble on the cliff edge—zero sharp conical spikes).
            own = np.kron(np.nan_to_num(self.h, nan=0.0), np.ones((f, f), np.float32))
            rk = rock & have
            target = nd.gaussian_filter(own * rk, 3) / np.maximum(nd.gaussian_filter(rk * 1.0, 3), 1e-3)
            tier1_h = np.maximum(target - fl, 2.4)
            t1 = np.clip((din - 0.1 + rough * 0.5 * n2) / 1.4, 0, 1)
            s1 = t1 * t1 * (3 - 2 * t1)
            t2 = np.clip((din - 5.2 + rough * n2) / reach, 0, 1)
            s2 = t2 * t2 * (3 - 2 * t2)
            hh = np.where(rock, fl + tier1_h * s1 + s2 * rise + (s1 * top * 0.5 * np.tanh(n2)), floor)
        else:
            hh = np.where(rock, fl + sm * (rise + top * (0.5 + 0.5 * np.tanh(n2))), floor)
        hh[~have] = np.nan
        if void:
            hh[rock & (din > reach + 1.5)] = np.nan

        # sub-cell centres -> vertices (mean of the up to four cells round each)
        P = np.pad(hh, 1, constant_values=np.nan)
        stack = np.stack([P[:-1, :-1], P[:-1, 1:], P[1:, :-1], P[1:, 1:]])
        with np.errstate(all='ignore'):
            vh = np.nanmean(stack, 0)
        bad = np.isnan(stack).all(0) | (np.isnan(stack).sum(0) >= 3)
        vh[bad] = np.nan
        Pf = np.pad(floor * 1.0, 1, mode='edge')
        vf = (Pf[:-1, :-1] + Pf[:-1, 1:] + Pf[1:, :-1] + Pf[1:, 1:]) / 4
        return (vh, vf, np.pad(noise(3.0, 1.0), ((0, 1), (0, 1)), mode='edge'))

    def relief_ground(self, cell, path, ms):
        """A cell drawn from the relief heightfield: one continuous surface (no gaps at corners), steep parts in the
        cliff material, high tops in the rock material, the floor in its ground material with patches of its second
        layer (floor variety), water tiles as water quads. Smooth vertex normals."""
        if not hasattr(self, '_reliefs'):
            self._reliefs = {}
        rk = ms.get('look', 'room')
        if rk not in self._reliefs:
            self._reliefs[rk] = self._relief_fields(ms.get('rise', 2.0), ms.get('top', 0.5), ms.get('reach', 1.1),
                                                    ms.get('rough', 0.25), ms.get('only'), ms.get('void', True))
        vh, vf, nv = self._reliefs[rk]
        tex = os.path.join(self.out, 'tex')
        mats = self.kit['materials']
        gname, cname, rname, wname = ms['g'], ms['c'], ms['r'], ms.get('w', 'sea_com')
        def rows(m):           # an object material (towers' wood) has no blend atlas: any row
            t_ = mats[m]['tex'].get('BorderTex') or mats[m]['tex'].get('BlendTex')
            return blend_rows(tex, t_) if t_ else (0.5, 0.5)
        bt = mats[gname]['tex'].get('BlendTex')
        g_ramp = blend_ramp(tex, bt) if bt else (0.5, 0.5)
        g_full, g_empty = rows(gname) if not bt else blend_rows(tex, bt)
        c_full, c_empty = rows(cname)
        r_full, r_face = rows(rname)
        f = int(round(1 / self.RELIEF))
        R = self.RELIEF
        gx0, gz0 = (cell['col'] - self.c0) * CELL, (cell['row'] - self.r0) * CELL
        a0, b0 = gz0 * f, gx0 * f
        n = CELL * f
        Vh = vh[a0:a0 + n + 1, b0:b0 + n + 1]
        Vf = vf[a0:a0 + n + 1, b0:b0 + n + 1]
        # normals from the whole field (continuous across cells)
        A = vh[max(0, a0 - 1):a0 + n + 2, max(0, b0 - 1):b0 + n + 2]
        gz_, gx_ = np.gradient(np.nan_to_num(A, nan=np.nanmean(A) if np.isfinite(A).any() else 0.0), R)
        oa, ob = a0 - max(0, a0 - 1), b0 - max(0, b0 - 1)
        gx_, gz_ = gx_[oa:oa + n + 1, ob:ob + n + 1], gz_[oa:oa + n + 1, ob:ob + n + 1]
        N = np.stack([-gx_, np.ones_like(gx_), -gz_], -1)
        N /= np.linalg.norm(N, axis=-1, keepdims=True)
        lo_v, hi_v = g_ramp
        nvv = nv[a0:a0 + n + 1, b0:b0 + n + 1]
        out = {gname: [], cname: [], rname: [], wname: []}
        onl = ms.get('only')
        steep = 0.8 - N[..., 1]                                  # > 0: cliff face
        topf = (Vh - Vf) - 0.9                                   # > 0 (and not steep): rock top
        for a in range(n):
            for b in range(n):
                q = Vh[a:a + 2, b:b + 2]
                if np.isnan(q).any():
                    continue
                if onl is not None and not onl[(a0 + a) // f, (b0 + b) // f]:
                    continue
                poly = []
                for da, db in ((0, 0), (0, 1), (1, 1), (1, 0)):
                    wx, wz = self.tpos((b0 + b + db) * R, (a0 + a + da) * R)
                    w_ = float(np.clip(0.5 + 0.9 * nvv[a + da, b + db], 0, 1))
                    v_ = g_full if w_ >= 0.97 else g_empty if w_ <= 0.03 else lo_v + w_ * (hi_v - lo_v)
                    nr = N[a + da, b + db]
                    poly.append((wx, float(Vh[a + da, b + db]), wz, v_, float(steep[a + da, b + db]),
                                 float(topf[a + da, b + db]), float(nr[0]), float(nr[1]), float(nr[2])))
                cliff, rest = _split(poly, 4)
                rock, flo = _split(rest, 5)
                r_top_v = r_full if rk == 'mountain' else r_face
                for part, m, vv in ((cliff, cname, c_empty), (rock, rname, r_top_v), (flo, gname, None)):
                    if len(part) < 3:
                        continue
                    for tri in _fan(part):
                        out[m].append(([(t_[0], t_[1], t_[2]) for t_ in tri],
                                       [t_[3] for t_ in tri] if vv is None else vv,
                                       [(t_[6], t_[7], t_[8]) for t_ in tri]))
        # water tiles: their own quads at the surface (rooms; the overworld draws its own water)
        for j in (range(gz0, gz0 + CELL) if onl is None else []):
            for k in range(gx0, gx0 + CELL):
                if self.cls[j, k] == 'water' and not np.isnan(self.h[j, k]):
                    x0, z0 = self.tpos(k, j)
                    y = float(self.h[j, k]) - 0.1
                    out[wname].append(([(x0, y, z0), (x0 + 1, y, z0), (x0 + 1, y, z0 + 1), (x0, y, z0 + 1)], 0.5,
                                       [(0.0, 1.0, 0.0)] * 4))
        g = Glb()
        used = []
        for m, quads in out.items():
            if not quads:
                continue
            Pv, Nv, U0, U1, U2, Cv, I = [], [], [], [], [], [], []
            for qi, (Q, v3, nr) in enumerate(quads):
                # faces: along the face's own run (its normal's minor axis), by height; ONE axis per triangle (chosen
                # per vertex, a triangle mixed two projections and the rounded walls drew stretched streaks)
                snx = sum(abs(x_[0]) for x_ in nr)
                sny = sum(abs(x_[1]) for x_ in nr)
                snz = sum(abs(x_[2]) for x_ in nr)
                flat = sny > max(snx, snz)          # a shallow face: projected from above (no stretch down a slope)
                for vi, p in enumerate(Q):
                    Pv.append(p)
                    Nv.append(nr[vi])
                    if m == cname and flat:
                        U0.append((p[0] / 3.0, p[2] / 3.0))
                        U1.append((p[0] / 3.0, p[2] / 3.0))
                    elif m == cname:
                        u_ = p[0] if snz >= snx else p[2]
                        U0.append((u_ / 3.0, -p[1] / 3.0))
                        U1.append((u_ / 3.0, -p[1] / 3.0))
                    else:
                        U0.append((p[0] / 3.0, p[2] / 3.0))
                        U1.append((p[0] / 10.0, p[2] / 10.0))
                    U2.append((p[0] / 4.0 + p[2] / 9.0, v3[vi] if isinstance(v3, list) else v3))
                    Cv.append((1, 1, 1, 1))
                bb = qi * 4
                I += [bb, bb + 1, bb + 2, bb, bb + 2, bb + 3]
            f32 = lambda x_: np.ascontiguousarray(np.array(x_, np.float32))
            Pa = f32(Pv)
            Ia = np.array(I, np.uint32).reshape(-1, 3)
            tri = Pa[Ia]
            fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            flip = fn[:, 1] < 0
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

    def ground(self, cell, path):
        """The cell's ground as one glb: per tile a quad (own corners), cliff walls where a neighbour is lower."""
        tex = os.path.join(self.out, 'tex')
        mats = self.kit['materials']
        ms = getattr(self, 'matset', {})                 # a style's materials (hgss_rooms: caves / towers)
        if ms.get('relief'):
            return self.relief_ground(cell, path, ms)
        relief_used = []
        if not ms:
            if not hasattr(self, '_mtn_only'):
                # big connected rock (HGSS's plateaus and mountain borders): drawn by the relief
                import scipy.ndimage as nd
                lab, nl = nd.label(self.cls == 'cliff')
                size = np.bincount(lab.ravel(), minlength=nl + 1)
                size[0] = 0
                self._mtn_only = (size[lab] >= self.BIG_ROCK) & ~np.isnan(self.h)
            gx0_, gz0_ = (cell['col'] - self.c0) * CELL, (cell['row'] - self.r0) * CELL
            if self._mtn_only[gz0_:gz0_ + CELL, gx0_:gx0_ + CELL].any():
                relief_used = self.relief_ground(cell, path[:-4] + '_r.glb', dict(self.MOUNTAIN, only=self._mtn_only))
        skip_t = getattr(self, '_mtn_only', None) if not ms else None
        gname = ms.get('g', 'grass01_com_soil01_com')
        sname = ms.get('s', 'grass01_com_sand02_com')
        cname = ms.get('c', 'cliff01_com_grass01_com')
        wname = ms.get('w', 'sea_com')
        g_full, g_empty = blend_rows(tex, mats[gname]['tex']['BlendTex'])
        s_full, s_empty = blend_rows(tex, mats[sname]['tex']['BlendTex'])
        c_full, c_empty = blend_rows(tex, mats[cname]['tex'].get('BorderTex') or mats[cname]['tex']['BlendTex'])
        g_ramp = blend_ramp(tex, mats[gname]['tex']['BlendTex'])
        s_ramp = blend_ramp(tex, mats[sname]['tex']['BlendTex'])
        if not hasattr(self, 'wmask'):
            self.wmask = self._weights()
            self.fsand, self.frock = self._class_fields()
        bname = 'bridge01_area02'                 # Let's Go's wooden bridge planks
        rname = ms.get('r', 'cliff04_com_soil09_com')
        r_full, r_face = blend_rows(tex, mats[rname]['tex'].get('BorderTex') or mats[rname]['tex']['BlendTex'])
        if ms.get('rock_face'):
            r_full = r_face                      # caves: the rock masses' tops in the cliff's own rock, not floor
        sh_name = 'sea_com_shore'                 # Johto's copy of sea_com that shows its shallows (PkMaterial "shore")
        if sh_name not in self.kit['materials']:
            self.kit['materials'][sh_name] = dict(self.kit['materials'][wname], shore=True)
        buckets = {gname: [], sname: [], cname: [], wname: [], bname: [], rname: [], sh_name: []}
        gx0, gz0 = (cell['col'] - self.c0) * CELL, (cell['row'] - self.r0) * CELL
        for j in range(gz0, gz0 + CELL):
            for k in range(gx0, gx0 + CELL):
                if np.isnan(self.h[j, k]):
                    continue
                if skip_t is not None and skip_t[j, k]:
                    # drawn by the relief (ground_r.glb); underneath it, a flat floor below the lowest relief point round
                    # this tile, so a seam in the relief shows ground, not the sea plane far below (the blue triangle
                    # by Cianwood's rocks, owner 0.1.37)
                    rv = self._reliefs.get(self.MOUNTAIN.get('look', 'room')) if hasattr(self, '_reliefs') else None
                    if rv is not None:
                        f_ = int(round(1 / self.RELIEF))
                        with np.errstate(all='ignore'):
                            lo = np.nanmin(rv[0][max(0, j - 1) * f_:(j + 2) * f_ + 1, max(0, k - 1) * f_:(k + 2) * f_ + 1])
                        if not np.isnan(lo):
                            x0, z0 = self.tpos(k, j)
                            y_ = float(lo) - 0.08   # lowest relief / floor point of this tile and its neighbours
                            e_ = 0.15        # reaching a little under the neighbours: no slit at the tile's edge
                            buckets[rname].append(([(x0 - e_, y_, z0 - e_), (x0 + 1 + e_, y_, z0 - e_), (x0 + 1 + e_, y_, z0 + 1 + e_),
                                                    (x0 - e_, y_, z0 + 1 + e_)],
                                                   r_full, (0, 1, 0)))
                    continue
                c = self.vcorners[j, k]
                x0, z0 = self.tpos(k, j)
                P = [(x0, c[0], z0), (x0 + 1, c[1], z0), (x0 + 1, c[2], z0 + 1), (x0, c[3], z0 + 1)]
                cl = self.cls[j, k]
                if self.tex_top[j, k].startswith('bridge'):
                    # a bridge drawn into HGSS's land model: Let's Go's plank deck at the walking height, the river
                    # under it at the nearest water's level, no cliff walls dropping from the deck
                    y = float(self.h[j, k])
                    # one plank panel a tile: the texture's planks are its lower half (v 0.45..0.98, u 0.02..0.83)
                    buckets[bname].append(([(p[0], y, p[2]) for p in P], 0.5, (0, 1, 0), None,
                                           [(0.02, 0.45), (0.83, 0.45), (0.83, 0.98), (0.02, 0.98)]))
                    win = self.h[max(0, j - 3):j + 4, max(0, k - 3):k + 4]
                    wc = self.cls[max(0, j - 3):j + 4, max(0, k - 3):k + 4] == 'water'
                    if wc.any():
                        wy = float(np.nanmin(np.where(wc, win, np.nan)))
                        buckets[wname].append(([(p[0], wy - 0.1, p[2]) for p in P], 0.5, (0, 1, 0)))
                    continue
                if self.band[j, k]:
                    self._shore_tile(j, k, x0, z0, cl, buckets, sname, s_empty, gname, g_full, g_empty, g_ramp,
                                     rname, r_full, sh_name)
                    continue                     # the shore band slopes into the water: no walls from it
                if cl == 'water':
                    buckets[wname].append(([(p[0], self.h[j, k] - 0.1, p[2]) for p in P], 0.5, (0, 1, 0)))
                else:
                    # sub-quads (0.25 m) where the ground varies (path edges, sand / soil / grass borders), one quad
                    # elsewhere; grass vs path through the BlendTex ramp (Let's Go's ground blends that way), sand and
                    # HGSS's rocky ground (Let's Go's brown soil, its cliff material's ground half) by the rounded class
                    # fields, chosen per sub-quad
                    S = self.SUB
                    wt = self.wmask[S * j:S * j + S + 1, S * k:S * k + S + 1]
                    fs = self.fsand[S * j:S * j + S + 1, S * k:S * k + S + 1]
                    fr = self.frock[S * j:S * j + S + 1, S * k:S * k + S + 1]
                    if ms.get('tile_classes'):        # caves: the walls make the borders, one quad a tile by its class
                        fs = np.full_like(fs, 1.0 if cl == 'sand' else 0.0)
                        fr = np.full_like(fr, 1.0 if cl == 'cliff' else 0.0)
                    mixed = (fs.max() > 0.5) != (fs.min() > 0.5) or (fr.max() > 0.5) != (fr.min() > 0.5)
                    n = S if mixed or (wt.max() - wt.min()) > 0.02 or 0.03 < wt.min() < 0.97 else 1
                    if ms.get('tile_classes'):
                        n, wt = 1, np.zeros_like(wt)       # one quad, the floor's own ground
                    st = S // n
                    lo_v, hi_v = g_ramp
                    for sj in range(n):
                        for sk in range(n):
                            poly = []
                            for dz, dx in ((0, 0), (0, 1), (1, 1), (1, 0)):
                                fx, fz = (sk + dx) / n, (sj + dz) / n
                                y = (c[0] * (1 - fx) + c[1] * fx) * (1 - fz) + (c[3] * (1 - fx) + c[2] * fx) * fz
                                a_, b_ = (sj + dz) * st, (sk + dx) * st
                                w = wt[a_, b_]
                                # all grass / all soil on the atlas' solid rows; only the edges use its soft ramp
                                v = g_full if w >= 0.97 else g_empty if w <= 0.03 else lo_v + w * (hi_v - lo_v)
                                poly.append((x0 + fx, float(y), z0 + fz, v, fr[a_, b_] - 0.5, fs[a_, b_] - 0.5))
                            # cut along the rounded borders (the fields' 0.5 lines): rock first, then sand, grass the rest
                            rock, rest = _split(poly, 4)
                            sand, grass = _split(rest, 5)
                            for part, m_, vv in ((rock, rname, r_full), (sand, sname, s_empty), (grass, gname, None)):
                                for tri in _fan(part):
                                    Q = [(q[0], q[1], q[2]) for q in tri]
                                    buckets[m_].append((Q, [q[3] for q in tri] if vv is None else vv, (0, 1, 0)))
                # walls toward lower neighbours (N, E, S, W edges): a rock face leaning out (its foot up to 0.5 m into
                # the lower tile) in 0.5 m columns with a little unevenness, so drops read as Let's Go's rocky banks
                # rather than boxes (OURS: the lean and the jitter)
                walls = []
                for (dj, dk), (a, b), nrm in (((-1, 0), (0, 1), (0, 0, -1)), ((0, 1), (1, 2), (1, 0, 0)),
                                              ((1, 0), (2, 3), (0, 0, 1)), ((0, -1), (3, 0), (-1, 0, 0))):
                    jj, kk = j + dj, k + dk
                    if cl == 'water' or not (0 <= jj < self.H and 0 <= kk < self.W) or np.isnan(self.h[jj, kk]):
                        continue
                    nc = self.vcorners[jj, kk]
                    pair = {(0, 1): (3, 2), (1, 2): (0, 3), (2, 3): (1, 0), (3, 0): (2, 1)}[(a, b)]
                    ta, tb = c[a], c[b]
                    ba, bb = min(nc[pair[0]], ta), min(nc[pair[1]], tb)
                    if ta - ba <= 0.05 and tb - bb <= 0.05:
                        continue
                    walls.append(nrm)
                    for col in (0, 1):
                        f0, f1 = col * 0.5, col * 0.5 + 0.5
                        pts = []
                        for f in (f0, f1):
                            x = P[a][0] + (P[b][0] - P[a][0]) * f
                            z = P[a][2] + (P[b][2] - P[a][2]) * f
                            t = ta + (tb - ta) * f
                            bo = ba + (bb - ba) * f
                            drop = t - bo
                            lean = min(0.5, 0.35 * drop) * (1.0 + 0.5 * _jit(x, z))
                            mid = 0.55 * lean + 0.12 * _jit(z + 3.1, x)
                            pts.append(((x, t, z), (x + nrm[0] * mid, t - 0.5 * drop, z + nrm[2] * mid),
                                        (x + nrm[0] * lean, bo - 0.02, z + nrm[2] * lean)))
                        for r in (0, 1):
                            Q = [pts[0][r], pts[1][r], pts[1][r + 1], pts[0][r + 1]]
                            buckets[cname].append((Q, c_empty, nrm))
                # outer corners between two leaning faces: a wedge closing the gap
                for n1, n2, ci in (((0, 0, -1), (1, 0, 0), 1), ((1, 0, 0), (0, 0, 1), 2), ((0, 0, 1), (-1, 0, 0), 3),
                                   ((-1, 0, 0), (0, 0, -1), 0)):
                    if n1 in walls and n2 in walls:
                        x, t, z = P[ci]
                        lo_y = min(self.vcorners[min(self.H - 1, max(0, j + int(n1[2] + n2[2]))),
                                                min(self.W - 1, max(0, k + int(n1[0] + n2[0])))]) if True else t
                        lo_y = min(lo_y, t)
                        drop = t - lo_y
                        lean = min(0.5, 0.35 * drop) * (1.0 + 0.5 * _jit(x, z))
                        p1 = (x + n1[0] * lean, lo_y - 0.02, z + n1[2] * lean)
                        p2 = (x + n2[0] * lean, lo_y - 0.02, z + n2[2] * lean)
                        nn = (n1[0] + n2[0], 0, n1[2] + n2[2])
                        buckets[cname].append(([(x, t, z), p1, p2, p2], c_empty, nn))
        g = Glb()
        used = []
        for m, quads in buckets.items():
            if not quads:
                continue
            Pv, Nv, U0, U1, U2, Cv, I = [], [], [], [], [], [], []
            for n, qd in enumerate(quads):
                Q, v3, nrm = qd[:3]
                u1 = qd[3] if len(qd) > 3 else None          # per-vertex UV set 1 (the shore water's depth)
                u0 = qd[4] if len(qd) > 4 else None          # per-vertex UV set 0 (a bridge plank panel)
                for vi, p in enumerate(Q):
                    Pv.append(p)
                    if nrm == (0, 1, 0):
                        U0.append(u0[vi] if u0 else (p[0] / 3.0, p[2] / 3.0))
                        U1.append(u1[vi] if u1 else (p[0] / 10.0, p[2] / 10.0))
                    else:          # walls: along the edge, by height (continuous over the face's rows and columns)
                        U0.append(((p[0] + p[2]) / 3.0, -p[1] / 3.0))
                        U1.append(((p[0] + p[2]) / 3.0, -p[1] / 3.0))
                    U2.append((p[0] / 4.0 + p[2] / 9.0, v3[len(Pv) - 1 - n * 4] if isinstance(v3, list) else v3))
                    if nrm == (0, 1, 0):
                        Nv.append(nrm)
                    else:          # leaning faces catch some of the light from above
                        ln = math.sqrt(nrm[0] ** 2 + nrm[2] ** 2 + 0.2) or 1.0
                        Nv.append((nrm[0] / ln, 0.447 / ln, nrm[2] / ln))
                    Cv.append((1, 1, 1, 1))
                b = n * 4
                I += [b, b + 2, b + 1, b, b + 3, b + 2] if nrm != (0, 1, 0) else [b, b + 1, b + 2, b, b + 2, b + 3]
            f32 = lambda a: np.ascontiguousarray(np.array(a, np.float32))
            # quads wind so their front faces up / out (Godot culls back faces)
            Pa = f32(Pv)
            Ia = np.array(I, np.uint32).reshape(-1, 3)
            tri = Pa[Ia]
            fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            want = f32(Nv)[Ia[:, 0]] * np.array([1, 0, 1], np.float32) + np.array([0, 1e-3, 0], np.float32) * (f32(Nv)[Ia[:, 0], 1:2] > 0.9)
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
        return used + [m for m in relief_used if m not in used]

    def _shore_tile(self, j, k, x0, z0, cl, buckets, sname, s_empty, gname, g_full, g_empty, g_ramp, rname, r_full,
                    sh_name):
        """One shore-band tile from the 0.25 m grid: the ground (sand for water tiles and sand land, the land's own
        material otherwise, sand where it runs under the water) and the water over any part below the waterline, its
        UV set 1 x = how shallow (1 at the waterline, 0 at 0.6 m), for the shallows tint."""
        S = self.SUB
        wt = self.wmask[S * j:S * j + S + 1, S * k:S * k + S + 1]
        lo_v, hi_v = g_ramp
        for sj in range(S):
            for sk in range(S):
                Q, D, WQ, poly = [], [], [], []
                for dz, dx in ((0, 0), (0, 1), (1, 1), (1, 0)):
                    J, K = S * j + sj + dz, S * k + sk + dx
                    y = float(self.fine[J, K])
                    wl = float(self.fwl[J, K])
                    px, pz = x0 + (sk + dx) / S, z0 + (sj + dz) / S
                    Q.append((px, y, pz))
                    WQ.append((px, wl, pz))
                    D.append(wl - y)
                    w = wt[sj + dz, sk + dx]
                    v = g_full if w >= 0.97 else g_empty if w <= 0.03 else lo_v + w * (hi_v - lo_v)
                    # the sand field also takes in the wet edge (ground near / under the waterline is sand)
                    poly.append((px, y, pz, v, self.frock[J, K] - 0.5,
                                 max(self.fsand[J, K] - 0.5, 0.5 - (y - wl) / 0.25) if cl != 'water' else 1.0))
                if cl == 'water':
                    buckets[sname].append((Q, s_empty, (0, 1, 0)))
                else:
                    rock, rest = _split(poly, 4)
                    sand, grass = _split(rest, 5)
                    for part, m_, vv in ((rock, rname, r_full), (sand, sname, s_empty), (grass, gname, None)):
                        for tri in _fan(part):
                            buckets[m_].append(([(q[0], q[1], q[2]) for q in tri],
                                                [q[3] for q in tri] if vv is None else vv, (0, 1, 0)))
                if max(D) > -0.02:
                    sh = [(max(0.0, min(1.0, 1.0 - d / 0.6)), 0.0) for d in D]
                    buckets[sh_name].append((WQ, 0.5, (0, 1, 0), sh))

    # --- trees -------------------------------------------------------------------------------------------------------
    def plant_trees(self, keep_out):
        """Let's Go's single trees over HGSS's tree tiles, region-wide: a dart-throwing (Poisson disc) fill so the rows
        touch without a grid, every trunk on tree ground at least 0.7 m from any other ground, no canopy over a building
        footprint or a doorway front (keep_out: [(x0, z0, x1, z1)] world metres). Heights TREE_H at random; the kind of
        tree varies per tree. Returns [(piece id, x, z, yaw, scale)] (OURS: spacing, mix and heights; the tree models and
        their size are Let's Go's)."""
        import scipy.ndimage as nd
        # Let's Go's full-size single trees only (4 m+): its small round trees blown up 3x lost their shading
        kinds = [p for p in self.kit['pieces'] if p['kind'] == 'ltree' and p['size'][1] >= 4.0]
        if not kinds:
            return []
        tree = (self.cls == 'tree')
        # trunk ground: tree tiles whose 3 x 3 block is all tree (or off the map); room = distance (m) to the nearest
        # ground that isn't tree: a canopy may hang at most OVERHANG over it, so narrow tree strips get smaller trees
        ok = tree.copy()
        room = nd.distance_transform_edt(np.pad(tree, 1, constant_values=True))[1:-1, 1:-1]
        # each tile's own random draws, seeded by its world tile, and the tiles visited in an order hashed from the same:
        # adding land elsewhere (Johto part 6) leaves every other tree where it was (one region-wide stream re-shuffled
        # them all)
        def seed(j, k):
            wx, wz = int(round(k - self.ox)), int(round(j - self.oz))
            return ((wx * 73856093) ^ (wz * 19349663) ^ 29) & 0xFFFFFFFF
        cells = {}
        out = []
        G = 2.0
        jj, kk = np.nonzero(ok)
        # Prefer HeartGold's native 2x2 tree-grid centers first (even world tiles, centered at +1.0 with gentle +-0.22 m
        # jitter) so route and town borders form tidy rhythmic rows like Let's Go, Eevee! rather than clumped piles;
        # remaining tree tiles only fill genuine gaps that still pass TREE_GAP and TREE_MIN_H.
        grid_pts = []
        fill_pts = []
        for idx_i in range(len(jj)):
            j, k = int(jj[idx_i]), int(kk[idx_i])
            wx, wz = int(round(k - self.ox)), int(round(j - self.oz))
            if (wx & 1) == 0 and (wz & 1) == 0:
                grid_pts.append((j, k, True))
            else:
                fill_pts.append((j, k, False))
        grid_pts.sort(key=lambda t: (seed(t[0], t[1]) * 2654435761) & 0xFFFFFFFF)
        fill_pts.sort(key=lambda t: (seed(t[0], t[1]) * 2654435761) & 0xFFFFFFFF)
        boxes = np.array(keep_out, np.float32).reshape(-1, 4)
        for j, k, is_grid in grid_pts + fill_pts:
            rng = np.random.default_rng(seed(j, k))
            if is_grid:
                # Center on the 2x2 block if its neighbors are also tree tiles, else on this tile
                has_2x2 = (j + 1 < self.H and k + 1 < self.W and
                           tree[j, k + 1] and tree[j + 1, k] and tree[j + 1, k + 1])
                cx_t = k + (1.0 if has_2x2 else 0.5)
                cz_t = j + (1.0 if has_2x2 else 0.5)
                gx = cx_t + rng.uniform(-0.22, 0.22)
                gz = cz_t + rng.uniform(-0.22, 0.22)
            else:
                gx = k + 0.5 + rng.uniform(-0.2, 0.2)
                gz = j + 0.5 + rng.uniform(-0.2, 0.2)
            p = kinds[int(rng.integers(len(kinds)))]
            h = rng.uniform(*TREE_H)
            sc = h / max(p['size'][1], 0.5)
            r0 = 0.5 * max(p['size'][0], p['size'][2])
            d = float(room[min(self.H - 1, max(0, int(gz))), min(self.W - 1, max(0, int(gx)))]) - 0.5
            sc = min(sc, (d + OVERHANG) / r0)
            if sc * p['size'][1] < TREE_MIN_H:
                continue
            r = r0 * sc
            x, z = self.tpos(gx, gz)
            if len(boxes) and ((boxes[:, 0] - r < x) & (x < boxes[:, 2] + r) & (boxes[:, 1] - r < z) & (z < boxes[:, 3] + r)).any():
                continue
            cx, cz = int(x // G), int(z // G)
            bad = False
            for a in range(-3, 4):
                for b in range(-3, 4):
                    for (x2, z2, r2) in cells.get((cx + a, cz + b), ()):
                        if math.hypot(x - x2, z - z2) < TREE_GAP * (r + r2):
                            bad = True
                            break
                    if bad:
                        break
                if bad:
                    break
            if bad:
                continue
            cells.setdefault((cx, cz), []).append((x, z, r))
            out.append((p['id'], x, z, float(rng.uniform(0, 360)), sc))
        return out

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
                if ids is HOUSE_PIECES:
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
        if not os.path.isfile(dst) or os.path.getmtime(dst) < os.path.getmtime(src) or \
                os.path.getsize(dst) != os.path.getsize(src):          # a re-cut kit piece replaces the old copy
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


def hgss_trainers(hg):
    """TRAINER_* constant -> {name, team [[dex, level]], lines, lose, after} from pokeheartgold's trainers.json (index =
    the constant's number in include/constants/trainers.h); names = class (trainer_class.h constant, title-cased) + name."""
    ids = {}
    for ln in open(os.path.join(hg, 'include/constants/trainers.h')):
        m = re.match(r'#define (TRAINER_\w+)\s+(\d+)', ln)
        if m:
            ids[m.group(1)] = int(m.group(2))
    data = json.load(open(os.path.join(hg, 'files/poketool/trainer/trainers.json')))['trainers']
    spec = species_ids(hg)
    def txt(t):
        return pages(t.replace('\\n', '\n').replace('\\r', '\r').replace('\\f', '\f'))
    out = {}
    for key, n in ids.items():
        if n >= len(data):
            continue
        t = data[n]
        cls = t.get('class', '').replace('TRAINERCLASS_', '').replace('_', ' ').title()
        cls = re.sub(r'\b(M|F|Gs)$', '', cls).strip()          # BIRD_KEEPER_GS -> Bird Keeper
        nm = re.sub(r'\{[^}]*\}', '', t.get('name', '')).strip()
        msgs = {}
        for m in t.get('messages', []):
            msgs.setdefault(m['type'], txt(m['message']))
        team = [[spec[p['species']], p['level']] for p in t.get('party', []) if p.get('species') in spec]
        if team:
            out[key] = {'id': key, 'name': (cls + ' ' + nm).strip(), 'team': team,
                        'lines': msgs.get('TRMSG_INTRO', []), 'lose': msgs.get('TRMSG_LOSE', []),
                        'after': msgs.get('TRMSG_AFTER', [])}
    return out


def object_words(o, texts, trainers):
    """A person's lines and trainer record: given with the object (a layout from another game, tools/kit/frlg_sevii.py),
    else HGSS's own from its script and trainers.json."""
    if 'lines' in o or 'trainer' in o:
        return o.get('lines', []), o.get('trainer')
    lines = texts.get(script_no(o.get('scriptId')), [])
    tm = re.match(r'std_trainer\((TRAINER_\w+)\)', str(o.get('scriptId', '')))
    tr = trainers.get(tm.group(1)) if (tm and o.get('type') == 1) else None
    return lines, tr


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
    trainers = hgss_trainers(hg)
    trainer_list = []
    charas = sorted(f[:-4] for f in os.listdir(os.path.join(out, 'chara')) if f.startswith('npc_') and f.endswith('.glb'))
    kanto_index = json.load(open(os.path.join(out, 'world', 'index.json')))
    flower_mats = {k: v for k, v in json.load(open(os.path.join(out, 'world', 'town001', 'chunk.json')))['materials'].items()
                   if k.startswith('flower')}
    grass_mats = {k: v for k, v in json.load(open(os.path.join(out, 'world', GRASS[1], 'chunk.json')))['materials'].items()
                  if k.startswith('encgrass')}
    grass_rel = '%s/kit/enc_grass01.glb' % name
    os.makedirs(os.path.join(out, name, 'kit'), exist_ok=True)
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
        if hgss_music.song_of(hg, dest):
            index['songs'][key] = hgss_music.song_of(hg, dest)     # HGSS's own song for that room
        elif 'pc0' in tpl:
            index['songs'][key] = 'lge_pokecen'
        elif tpl == 't001r03':
            index['songs'][key] = 'lge_labo'
        elif 'gym' in tpl:
            index['songs'][key] = 'lge_gym'
        elif tpl == 'r010d01':
            index['songs'][key] = 'lge_otsukimi'
    # HGSS's own caves / forest / towers built by tools/kit/hgss_rooms.py (run first): they replace the Kanto copies
    bp = os.path.join(out, name, 'rooms', 'built.json')
    built = json.load(open(bp)) if os.path.isfile(bp) else {}
    for dest, b in built.items():
        m = json.load(open(os.path.join(out, b['key'], 'map.json')))
        m['_exits'] = b['exits']
        m['_built'] = True
        rooms[dest] = (b['key'], m)
        index['songs'][b['key']] = hgss_music.song_of(hg, dest) or b['song']
    for dest, b in built.items():
        if b['key'] not in index['rooms']:
            index['rooms'].append(b['key'])      # inner floors (reached from other built floors)
    # warp groups: neighbouring warp tiles of one map into one interior = one doorway (a gate's two tiles)
    groups = []
    for mname, m in maps.items():
        for wi, w in enumerate(m['warps']):
            dest = w.get('header', '')
            if not isinstance(dest, str) or re.search(SKIP_ROOMS, dest) or dest in maps:
                continue
            gx, gz = R.wtile(w['x'], w['z'])
            if not (0 <= gx < R.W and 0 <= gz < R.H) or np.isnan(R.h[gz, gx]):
                continue
            g = next((g for g in groups if g['dest'] == dest and g['map'] == mname
                      and any(abs(gx - a) + abs(gz - b) <= 1 for a, b in g['tiles'])), None)
            if g is None:
                groups.append({'dest': dest, 'map': mname, 'tiles': [(gx, gz)], 'warps': [wi]})
            else:
                g['tiles'].append((gx, gz))
                g['warps'].append(wi)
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
        if rm.get('_built'):
            # HGSS's own room: each doorway pairs with the exit whose warp leads to it (warp anchor = this map's warp)
            for g in gs:
                e = next((e for e in ex if e['map'] == g['map'] and e['anchor'] in g['warps']), None)
                if e is None:
                    continue
                g['to'] = e['arrive']
                rm['doors'].append({'pos': e['pos'], 'rot': [0.0, 0.0, 0.0], 'floor': 0, 'dest': 'area_' + name,
                                    'to': [round(g['pos'][0] + 1.3 * g['out'][0], 2), 0.0, round(g['pos'][1] + 1.3 * g['out'][1], 2)]})
            continue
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
    # trees, planted once for the region: kept off every building (HGSS's model box, square, 0.8 m margin) and every
    # doorway's front (3.6 m square in front of it)
    keep = []
    for cell in R.L['cells']:
        gx0, gz0 = (cell['col'] - R.c0) * CELL, (cell['row'] - R.r0) * CELL
        for b in cell['buildings']:
            if re.search(SKIP, b['name']) or re.search(DECOR_SKIP, b['name']):
                continue
            bx, bz = R.tpos(gx0 + b['x'], gz0 + b['z'])
            hs = b.get('size') or [3.0, 3.0, 3.0]
            r = 0.5 * max(hs[0], hs[2]) + 0.8
            keep.append((bx - r, bz - r, bx + r, bz + r))
    # what we actually stand on the land (HGSS's building / sign / turbine boxes, which our pieces are fitted to) and
    # HGSS's fence tiles: the only blocked ground tiles that stay blocked (below)
    R.solid = np.zeros((R.H, R.W), bool)
    for cell in R.L['cells']:
        gx0, gz0 = (cell['col'] - R.c0) * CELL, (cell['row'] - R.r0) * CELL
        for b in cell['buildings']:
            if re.search(SKIP, b['name']) or re.search(DECOR_SKIP, b['name']):
                continue
            hs = b.get('size') or [1.0, 1.0, 1.0]
            x0_, x1_ = gx0 + b['x'] - hs[0] / 2 - 0.3, gx0 + b['x'] + hs[0] / 2 + 0.3
            z0_, z1_ = gz0 + b['z'] - hs[2] / 2 - 0.3, gz0 + b['z'] + hs[2] / 2 + 0.3
            ks = np.arange(max(0, int(math.floor(x0_))), min(R.W, int(math.ceil(x1_))))
            js = np.arange(max(0, int(math.floor(z0_))), min(R.H, int(math.ceil(z1_))))
            for j in js:
                for k in ks:
                    if x0_ <= k + 0.5 <= x1_ and z0_ <= j + 0.5 <= z1_:
                        R.solid[j, k] = True
    R.solid |= np.vectorize(lambda t: t.startswith('fence'))(R.tex_top)
    for g in groups:
        fx, fz = g['pos'][0] + 1.8 * g['out'][0], g['pos'][1] + 1.8 * g['out'][1]
        keep.append((fx - 1.8, fz - 1.8, fx + 1.8, fz + 1.8))
    R.trees = R.plant_trees(keep)
    R.moved = []
    R.off_water, R.swim_land = [], []
    R.fo_skipped = []
    R.fo_mats = FO.shared(out, name, os.path.join(kit_dir, 'kit', 'item_ball.glb'))
    print('trees planted:', len(R.trees))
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
        ox0, oz0 = R.tpos(gx0, gz0)
        ch = {'id': cid, 'area': 'area_' + name, 'pieces': [{'file': '%s/%s/ground.glb' % (name, cid)}] + (
            [{'file': '%s/%s/ground_r.glb' % (name, cid)}] if os.path.isfile(os.path.join(cdir, 'ground_r.glb')) else []), 'doors': [],
              'decor': [], 'people': [], 'spots': [], 'signs': [], 'instances': {}, 'grass': {}}
        # walk grid
        n = int(CELL / WALK_CELL)
        walk = np.zeros((n, n), np.uint8)
        opened = np.zeros((n, n), bool)        # HGSS-blocked cells opened as open ground (re-blocked under our buildings)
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
                elif b in LEDGE_DIR:
                    v = LEDGE_DIR[b]         # a one-way ledge (5-8 = the way it hops)
                elif 'ROCK_CLIMB' in b:
                    v = 10                   # HGSS's Rock Climb wall (pk_field.gd CLIMB)
                elif 'JUMP' in b:
                    v = 2
                elif cl == 'tree':
                    v = 0                    # under our trees (HGSS leaves some tree tiles unblocked past its edges)
                elif R.block[J, K] and (cl not in ('path', 'grass', 'sand') or R.solid[J, K]):
                    # HGSS blocks tiles under its roofs' overhang and its props; where we draw open ground and nothing
                    # of ours stands, it's walkable (a roof overhang across New Bark's road stopped the owner, 0.1.17)
                    v = 0
                walk[j * sub:(j + 1) * sub, k * sub:(k + 1) * sub] = v
                if v == 1 and R.block[J, K]:
                    opened[j * sub:(j + 1) * sub, k * sub:(k + 1) * sub] = True
                x0, z0 = R.tpos(K, J)
                for a2 in range(sub):
                    for b2 in range(sub):
                        px_, pz_ = x0 + (b2 + 0.5) * WALK_CELL, z0 + (a2 + 0.5) * WALK_CELL
                        hgt[j * sub + a2, k * sub + b2] = R.height(px_, pz_)
                        # the shore band's own waterline: ground under it is water (Sea Skim), not floor
                        if v == 1 and R.band[J, K] and R.under_water(px_, pz_):
                            walk[j * sub + a2, k * sub + b2] = 3
        # trees: the region's planted trees standing in this cell
        trees = 0
        for pid, x, z, yaw, sc in R.trees:
            if ox0 <= x < ox0 + CELL and oz0 <= z < oz0 + CELL:
                rel, tm = R.use_piece(pid)
                ch['instances'].setdefault(rel, []).append([round(x, 2), round(R.height(x, z) - 0.05, 2), round(z, 2),
                                                             round(yaw, 1), round(sc, 3)])
                mats.update(tm)
                trees += 1
        # HGSS's flower tiles: Pallet's own flower patch (Kanto decor flowers01, 1.2 m: its glb is in Pallet's world
        # coordinates, so the instance is moved by the difference); fence tiles: Let's Go's 1 m picket piece along the run
        fl = []
        for j in range(CELL):
            for k in range(CELL):
                t_ = R.tex_top[gz0 + j, gx0 + k]
                if t_.startswith('flower'):
                    x, z = R.tpos(gx0 + k + 0.5, gz0 + j + 0.5)
                    fl.append([round(x - FLOWER[1][0], 2), round(R.height(x, z), 2), round(z - FLOWER[1][1], 2), 0.0, 1.0])
                elif t_.startswith('fence') and FENCE in R.pieces:
                    x, z = R.tpos(gx0 + k + 0.5, gz0 + j + 0.5)
                    horiz = R.tex_top[gz0 + j, max(0, gx0 + k - 1)].startswith('fence') or \
                        R.tex_top[gz0 + j, min(R.W - 1, gx0 + k + 1)].startswith('fence') or \
                        not (R.tex_top[max(0, gz0 + j - 1), gx0 + k].startswith('fence') or
                             R.tex_top[min(R.H - 1, gz0 + j + 1), gx0 + k].startswith('fence'))
                    rel, pm = R.use_piece(FENCE)
                    mats.update(pm)
                    ch['decor'].append({'file': rel, 'at': [round(x, 2), round(R.height(x, z), 2), round(z, 2)],
                                        'rot': 0.0 if horiz else 90.0, 'model': FENCE})
        if fl:
            frel = '%s/kit/flowers01.glb' % name
            if not os.path.isfile(os.path.join(out, frel)):
                shutil.copy(os.path.join(out, FLOWER[0]), os.path.join(out, frel))
            ch['instances'][frel] = fl
            mats.update(flower_mats)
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
                sc_ = BORROW_SCALE.get(bw, bo.get('scale', 1.0))
                if bo.get('fit') and bo.get('size') and b.get('size'):
                    sc_ = round(b['size'][1] / max(bo['size'][1], 0.01), 3)     # HGSS's own height
                d = {'file': brel, 'at': [round(bx, 2), round(R.height(bx, bz), 2), round(bz, 2)],
                     'rot': round(-float(b.get('rot', 0.0)), 1) if bo.get('fit') else 0.0, 'model': bw, 'own': True,
                     'scale': sc_}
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
                # the side of the footprint the kit door is on (Let's Go fronts face +z; an off-centre door on the front,
                # like the lab's, still means +z)
                hz = p['size'][2] / 2
                if kd[1] > 0.25 * hz:
                    kf = (0.0, 1.0)
                elif kd[1] < -0.25 * hz:
                    kf = (0.0, -1.0)
                else:
                    kf = (1.0 if kd[0] > 0 else -1.0, 0.0)
                rot = round((math.degrees(math.atan2(ox_, oz_)) - math.degrees(math.atan2(kf[0], kf[1]))) / 90.0) * 90.0 % 360.0
            else:
                g, rot = None, 0.0
            kw, kdp = (p['size'][2], p['size'][0]) if rot % 180 else (p['size'][0], p['size'][2])
            # fitted to HGSS's footprint, shrunk or enlarged (up to 1.3: Elm's lab and the player's house are bigger in
            # HGSS than Let's Go's pieces; more would make the doors giant beside the hero)
            sc = max(0.6, min(1.3, (hs[0] + 0.3) / kw, (hs[2] + 0.3) / kdp))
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
                if not os.path.isfile(os.path.join(out, drel)) or os.path.getsize(os.path.join(out, drel)) != \
                        os.path.getsize(os.path.join(R.kit_dir, p['door_glb'])):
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
        links = R.L.get('links', {})        # doorways into another region's room (tools/kit/land_link.py)
        for g in mine:
            lk = links.get(g['dest'], {}).get(g['map'])
            if lk:
                y = R.height(*g['pos'])
                ch['doors'].append({'pos': [round(g['pos'][0], 2), round(y, 2), round(g['pos'][1], 2)],
                                    'rot': [0, math.degrees(math.atan2(g['out'][0], g['out'][1])), 0], 'dest': lk['room'],
                                    'region': lk['region'], 'to': lk['to'], 'side': abs(g['out'][0]) > 0.5,
                                    'link': g['map'], 'face': lk.get('face', 0.0)})
                continue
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
            lines, tr = object_words(o, texts, trainers)
            if tr:
                lines = tr['lines'] or ['...']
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
            mdl = o.get('model') or mdl or next((c for c in charas if 'woman' in c), charas[0])
            x, z = R.tpos(gx_ + 0.5, gz_ + 0.5)
            pp = {'pos': [round(x, 2), round(R.height(x, z), 2), round(z, 2)],
                  'heading': {0: 180.0, 1: 0.0, 2: -90.0, 3: 90.0}.get(o.get('facingDirection', 1), 0.0),
                  'model': 'chara/%s.glb' % mdl, 'role': o['spriteId'].replace('SPRITE_', '').lower(), 'lines': lines}
            # nobody stands on water but swimmers (owner's 0.1.18 shot: a biker in the sea): to the nearest open land tile
            if (R.cls[gz_, gx_] == 'water' or R.under_water(x, z)) and not re.search(r'SWIM|GYARADOS|LAPRAS', o['spriteId']):
                lj, lk = R.nearest_land(gz_, gx_)
                if (lj, lk) != (gz_, gx_):
                    R.off_water.append((cid, o['spriteId'], round(x, 2), round(z, 2)))
                    x, z = R.tpos(lk + 0.5, lj + 0.5)
                    pp['pos'] = [round(x, 2), round(R.height(x, z), 2), round(z, 2)]
            elif R.cls[gz_, gx_] != 'water' and 'SWIM' in o['spriteId']:
                R.swim_land.append((cid, o['spriteId'], round(x, 2), round(z, 2)))
            if tr:
                # HGSS's own trainer: team, words, sight (object param0, tiles = m); prize OURS (20 x top level)
                pp['role'] = 'trainer'
                pp['trainer'] = {'id': tr['id'], 'name': tr['name'], 'team': tr['team'],
                                 'prize': 20 * max(lv for _, lv in tr['team']), 'sight': float(o.get('param0') or 0),
                                 'source': o.get('source') or 'pokeheartgold %s object %s' % (m.get('code', mname), o.get('id'))}
                pp['champion_only'] = False
                pp['lose'] = tr['lose']
                pp['after'] = tr['after']
                trainer_list.append((cid, tr['id'], tr['name'], pp['trainer']['source']))
            ch['people'].append(pp)
        for bg in m.get('bgs', []):
            gx_, gz_ = R.wtile(bg['x'], bg['z'])
            if not (gx0 <= gx_ < gx0 + CELL and gz0 <= gz_ < gz0 + CELL):
                continue
            sl = bg.get('lines') or texts.get(script_no(bg.get('scriptId')))
            if sl:
                x, z = R.tpos(gx_ + 0.5, gz_ + 0.5)
                ch['signs'].append({'pos': [round(x, 2), round(R.height(x, z), 2), round(z, 2)], 'lines': sl})
        # field objects: item balls, hidden items, Cut trees, Strength / Rock Smash rocks (field_objects.py)
        def _tile_ok(x_, z_, gx0=gx0, gz0=gz0):
            t_ = R.wtile(x_, z_)
            return t_ if (gx0 <= t_[0] < gx0 + CELL and gz0 <= t_[1] < gz0 + CELL) else None
        if FO.place(m.get('objects', []) if m else [], m.get('bgs', []) if m else [], _tile_ok, R.tpos, R.height, name, ch,
                    R.fo_skipped):
            mats.update(R.fo_mats)
        # wild Pokémon (HGSS's land slots, day species; weights = HGSS's slot odds)
        land = m.get('wild', {}).get('land', {})
        odds = [20, 20, 10, 10, 10, 10, 5, 5, 4, 4, 1, 1]
        lm = land.get('mons', [])
        if isinstance(lm, dict):                  # the Safari Zone's tables (per time of day, 10 equal slots)
            lm, odds = lm.get('day', []), hgss_wild.SAFARI_ODDS
        tab = {}
        for i, s in enumerate(lm):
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
        # time-of-day land tables, Surf and Rock Smash (hgss_wild.py; same as the johto_wild.py patch)
        for k_, v_ in hgss_wild.tables(m.get('wild') if m else None, spec).items():
            if k_ != 'wild_time' or ch.get('wild'):
                ch[k_] = v_
        ox_, oz_ = R.tpos(gx0, gz0)
        # signs / small decor / flower patches / people / sign spots that ended up inside one of our buildings (our pieces
        # are fitted to HGSS's, not identical: New Bark's mailbox post stood in the player's house wall, owner 0.1.17) move
        # straight out in front of that building, keeping their side of the door
        blds = []
        for d in ch['decor']:
            pc = R.pieces.get(d.get('model'))
            if pc and pc['kind'] in ('house', 'lab', 'pc', 'mart', 'gym', 'gate'):
                sc = d.get('scale', 1.0)
                blds.append((d['at'][0], d['at'][2], pc['size'][0] * sc / 2, pc['size'][2] * sc / 2, math.radians(d.get('rot', 0.0))))

        def inside(x, z, pad):
            for bx, bz, hx, hz, a in blds:
                ca, sa = math.cos(a), math.sin(a)
                lx, lz = (x - bx) * ca - (z - bz) * sa, (x - bx) * sa + (z - bz) * ca
                if abs(lx) <= hx + pad and abs(lz) <= hz + pad:
                    return (bx, bz, hx, hz, a, lx, lz)
            return None

        def out_front(x, z, pad):
            hit = inside(x, z, pad)
            if not hit:
                return None
            bx, bz, hx, hz, a, lx, lz = hit
            lz = hz + pad + 0.35                     # just in front of the front wall (+z in the piece's own frame)
            ca, sa = math.cos(a), math.sin(a)
            return (bx + lx * ca + lz * sa, bz - lx * sa + lz * ca)
        moved = []
        for d in ch['decor']:
            pc = R.pieces.get(d.get('model'))
            kind = pc['kind'] if pc else ('turbine' if d.get('model') == 'sv_windmill04' else '')
            if kind in ('house', 'lab', 'pc', 'mart', 'gym', 'gate', 'turbine') or d.get('model', '').startswith('door_'):
                continue
            half = 0.5 * max(pc['size'][0], pc['size'][2]) if pc else 0.4
            if kind == 'fence' and inside(d['at'][0], d['at'][2], half):
                d['_drop'] = True              # HGSS ground decoration our (differently shaped) building covers
                moved.append((d['model'], d['at'][0], d['at'][2], ('removed',)))
                continue
            nw = out_front(d['at'][0], d['at'][2], half)
            if nw:
                moved.append((d['model'], d['at'][0], d['at'][2], nw))
                d['at'] = [round(nw[0], 2), round(R.height(*nw), 2), round(nw[1], 2)]
                if kind == 'sign':              # the post blocks walking where it now stands
                    i0, j0 = int((nw[0] - ox_) / WALK_CELL), int((nw[1] - oz_) / WALK_CELL)
                    walk[max(0, j0 - 1):j0 + 2, max(0, i0 - 2):i0 + 3] = 0
                    for sg in ch['signs']:
                        if math.hypot(sg['pos'][0] - moved[-1][1], sg['pos'][2] - moved[-1][2]) < 1.2:
                            fz = nw[1] + 0.9 if abs(nw[1] - moved[-1][2]) >= abs(nw[0] - moved[-1][1]) else nw[1]
                            sg['pos'] = [round(nw[0], 2), sg['pos'][1], round(fz, 2)]
        for rel, lst in ch['instances'].items():
            if 'flowers01' in rel:
                for e in lst:
                    x, z = e[0] + FLOWER[1][0], e[2] + FLOWER[1][1]
                    if inside(x, z, 0.6):
                        e.append('drop')
                        moved.append(('flowers01', x, z, ('removed',)))
                ch['instances'][rel] = [e for e in lst if e[-1] != 'drop']
        for pp in ch['people']:
            nw = out_front(pp['pos'][0], pp['pos'][2], 0.3)
            if nw:
                moved.append((pp.get('role'), pp['pos'][0], pp['pos'][2], nw))
                pp['pos'] = [round(nw[0], 2), round(R.height(*nw), 2), round(nw[1], 2)]
        for sg in ch['signs']:
            nw = out_front(sg['pos'][0], sg['pos'][2], 0.2)
            if nw:
                moved.append(('sign spot', sg['pos'][0], sg['pos'][2], nw))
                sg['pos'] = [round(nw[0], 2), sg['pos'][1], round(nw[1], 2)]
        ch['decor'] = [d for d in ch['decor'] if not d.pop('_drop', False)]
        for m_ in moved:
            R.moved.append((cid,) + m_)
        # our own buildings stand where they stand (fitted to HGSS, not identical): opened cells under one are walls again
        for d in ch['decor']:
            pc = R.pieces.get(d.get('model'))
            if not pc or pc['kind'] not in ('house', 'lab', 'pc', 'mart', 'gym', 'gate'):
                continue
            sc = d.get('scale', 1.0)
            hx, hz = pc['size'][0] * sc / 2, pc['size'][2] * sc / 2
            a = math.radians(d.get('rot', 0.0))
            ca, sa = math.cos(a), math.sin(a)
            jj, ii = np.nonzero(opened)
            for j2, i2 in zip(jj, ii):
                x = ox_ + (i2 + 0.5) * WALK_CELL - d['at'][0]
                z = oz_ + (j2 + 0.5) * WALK_CELL - d['at'][2]
                lx, lz = x * ca - z * sa, x * sa + z * ca
                if abs(lx) <= hx and abs(lz) <= hz:
                    walk[j2, i2] = 0
        ch['walk'] = {'origin': [ox_, oz_], 'cell': WALK_CELL, 'w': n, 'h': n, 'walk': b64z(walk), 'height': b64z(hgt.astype(np.float16))}
        ch['bounds'] = [ox_, oz_, ox_ + CELL, oz_ + CELL]
        ch['attrs'] = []
        if 'grass01_com_soil01_com' in mats:
            _gm = json.loads(json.dumps(mats['grass01_com_soil01_com']))
            _cground = {'MAP_ECRUTEAK': ('tile01_area06', 'tile01_area06'),
                        'MAP_GOLDENROD': ('tile01_01_area03', 'tile01_01_area03'),
                        'MAP_VIOLET': ('tile01_01_area09', 'tile01_01_area09'),
                        'MAP_OLIVINE': ('tile01_01_area09', 'tile01_01_area09')}
            _t1, _t2 = _cground.get(mname, ('soil05_com', 'soil11_com'))
            _gm.setdefault('tex', {})['GroundTex01'] = _t1
            _gm['tex']['GroundTex02'] = _t2
            mats['grass01_com_soil01_com'] = _gm
        if mname == 'MAP_ECRUTEAK':
            for _tk, _tc in (('tree001_newsha1', [1.68, 0.56, 0.22, 1.0]),
                             ('tree004_sha', [1.55, 0.94, 0.24, 1.0]),
                             ('tree005_sha', [1.48, 0.48, 0.20, 1.0])):
                if _tk in mats:
                    _tm = json.loads(json.dumps(mats[_tk]))
                    _tm.setdefault('colors', {})['Color01'] = _tc
                    mats[_tk] = _tm
        ch['materials'] = mats
        json.dump(ch, open(os.path.join(cdir, 'chunk.json'), 'w'), separators=(',', ':'))
        index['chunks'][cid] = {'area': 'area_' + name, 'bounds': ch['bounds'], 'walk': ch['bounds'],
                                'doors': [d['dest'] for d in ch['doors']]}
        song = hgss_music.song_of(hg, mname) or next((v for k, v in SONGS.items() if k in mname), None)
        if song:
            index['songs'][cid] = song
        print('%s: %d trees, %d grass, %d buildings, %d doors, %d people, %d signs' % (
            cid, trees, len(gr), sum(1 for d in ch['decor'] if 'sign' not in d['model']), len(ch['doors']),
            len(ch['people']), len(ch['signs'])))
    for dest, (key, rm) in rooms.items():
        rm.pop('_exits', None)
        rm.pop('_built', None)
        os.makedirs(os.path.join(out, key), exist_ok=True)
        json.dump(rm, open(os.path.join(out, key, 'map.json'), 'w'), separators=(',', ':'))
        if key not in index['rooms']:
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
    rep['trainers'] = trainer_list
    rep['moved_out_of_buildings'] = [[m[0], m[1], [round(m[2], 2), round(m[3], 2)],
                                      'removed' if m[4][0] == 'removed' else [round(m[4][0], 2), round(m[4][1], 2)]]
                                     for m in R.moved]
    rep['items_left_out'] = sorted(set(R.fo_skipped))   # HGSS items the game has no copy of (TMs, Repel...)
    rep['off_water'] = R.off_water          # non-swimmers HGSS had on water tiles, moved to the nearest land
    rep['swimmers_on_land'] = R.swim_land
    rep['shelving_tiles'] = int(R.shelved)
    # shore edges still dropping straight into water: land tile next to water with a corner > 0.3 m above the waterline
    drops = []
    for j, k in zip(*np.nonzero(np.isin(R.cls, ('sand', 'grass', 'path')))):
        nb = [(j + a, k + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)) if 0 <= j + a < R.H and 0 <= k + b < R.W]
        ws = [R.h[q] for q in nb if R.cls[q] == 'water']
        if ws and R.corners[j, k].max() - (min(ws) - 0.1) > 0.3 + R.SHELF_MAX:
            drops.append([R.cls[j, k]] + [round(v, 1) for v in R.tpos(k + 0.5, j + 0.5)] + [round(float(R.corners[j, k].max() - min(ws)), 1)])
    rep['shore_cliffs'] = drops
    print('shelving tiles %d, people moved off water %d, swimmers on land %d, shore cliffs left %d (sand %d)' % (
        R.shelved, len(R.off_water), len(R.swim_land), len(drops), sum(d[0] == 'sand' for d in drops)))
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
    seen = flood((1, 2, 5, 6, 7, 8))
    surf = flood((1, 2, 3, 4, 5, 6, 7, 8))
    # through the rooms: a room joins every outdoor area its doors open onto (gatehouses, caves with two mouths)
    import scipy.ndimage as nd
    lab, nl = nd.label(np.isin(G, (1, 2, 5, 6, 7, 8)))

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
    start_c = lab[start] if G[start] in (1, 2, 5, 6, 7, 8) else 0
    reached, frontier = {start_c}, [start_c]
    while frontier:
        c = frontier.pop()
        for comps in links.values():
            if c in comps:
                for c2 in comps - reached:
                    reached.add(c2)
                    frontier.append(c2)
    seen = np.isin(lab, list(reached))
    lab2, _ = nd.label(np.isin(G, (1, 2, 3, 4, 5, 6, 7, 8)))          # on the water too (Sea Skim) from anywhere reached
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
