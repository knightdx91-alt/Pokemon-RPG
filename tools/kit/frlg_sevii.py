"""The Sevii Islands from FireRed (pret/pokefirered, the public decomp) in the Let's Go kit, placed in Kanto's sea.

  python3 tools/kit/frlg_sevii.py <pokefirered> <pokeheartgold> <kit> <assets (pk/v1)> [--preview=out.png]

What it reads (all FireRed's own, nothing made up but where marked OURS):
- data/maps/<Map>/map.json: connections (how a town and its routes join), warps, people (object_events), signs
  (bg_events); data/layouts/layouts.json + <layout>/map.bin: one u16 a tile = metatile (10 bits), collision (2), elevation
  (4); data/tilesets/<primary|secondary>/<set>/metatile_attributes.bin (u32 a metatile, behaviour in bits 0-8, names from
  include/constants/metatile_behaviors.h), metatiles.bin (8 tiles a metatile: 4 bottom, 4 top; u16 = tile 10 bits, flips,
  palette 4 bits), tiles.png + palettes/*.pal: the metatile's colour.
- data/maps/*/scripts.inc + data/scripts/*.inc (msgbox / trainerbattle) and data/maps/*/text.inc + data/text/*.inc: what
  each person and sign says; src/data/trainers.h + trainer_parties.h + text/trainer_class_names.h: the trainers;
  src/data/wild_encounters.json (FireRed's tables): wild Pokémon.

How it is built (the same kit as Johto from HGSS):
- Each island's town and routes are joined by FireRed's own map connections into one piece of land; tiles become the
  HGSS-shaped layout compose_region reads: walkable tiles grass / path / sand by their metatile's colour and behaviour,
  water, tall grass, ledges (MB_JUMP_*), blocked tiles: a building where a door warp leads in, a tree when the metatile is
  green, else rock; heights from FireRed's elevation (1 m a level above 3: OURS).
- The islands sit at FireRed's region-map squares (three pages, one square ~24 m: Kindle Road's 140 tiles over 6 squares),
  each page placed south-west of Cinnabar in Kanto's sea (PAGES: OURS), joined by open sea lanes you cross on Sea Skim
  (LANES: OURS) from Kanto's Route 21 sea.
- Caves, mountains and forests that aren't joined by connections (Mt. Ember, Berry Forest, Pattern Bush ...) and every room
  are built by tools/kit/hgss_rooms.py (cave / mountain / forest styles, interiors in Let's Go room shells) from layouts
  given here (hgss_rooms.LAYOUTS / STYLES).
- compose_region builds the islands as region "sevii"; the chunks are then moved into Kanto's world (world/<chunk>,
  world/index.json: area "area_sevii"), so Sevii is part of the one open world. The Seagallop ferry: each island harbour's
  sailor and a sailor on Vermilion's dock carry pk_field action "train" with a `ferry` list of harbours.
Navel Rock and Birth Island are in (owner, 14 Dec 2026: no tickets; reached by the ferry), Trainer Tower with its floors.
Item balls, Strength boulders, Rock Smash rocks and Cut trees are placed like Johto's (tools/kit/field_objects.py). Left out:
Pokémon Center 2F (the link rooms), story people (Bill, Blue, Celio's ruby / sapphire
quests' sprites), Pokémon sprites."""
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compose_region as C  # noqa: E402
import hgss_rooms as HR  # noqa: E402

ISLANDS = ('OneIsland', 'TwoIsland', 'ThreeIsland', 'FourIsland', 'FiveIsland', 'SixIsland', 'SevenIsland', 'MtEmber',
           'TrainerTower', 'NavelRock', 'BirthIsland')
SKIP_MAPS = r'(PokemonCenter_2F|UnusedHouse)'
FERRY_ONLY = ('MAP_NAVEL_ROCK_HARBOR', 'MAP_BIRTH_ISLAND_HARBOR')     # islands the ferry alone reaches
SQ = 24                                       # metres a FireRed region-map square (OURS, from Kindle Road)
PAGES = {'123': (-260, 150), '45': (-840, 240), '67': (-900, 560)}     # page top-left in Kanto world metres (OURS)
PAGE_OF = {'ONE_ISLAND': '123', 'TWO_ISLAND': '123', 'THREE_ISLAND': '123', 'FOUR_ISLAND': '45', 'FIVE_ISLAND': '45',
           'SIX_ISLAND': '67', 'SEVEN_ISLAND': '67'}
JOHTO_SEA = (-655.0, 168.0)                   # the lane north to Johto's sea (tools/kit/sea_voyage.py: Johto's Route 41 sea
#                                               meets it here, Kanto (x, z) = Johto (x + 319, z - 47) as on the sea plan)
KANTO_SEA = (-12.0, 150.0)                    # a point in Kanto's Route 21 sea (world/sea chunk), south of Cinnabar
WATER = ('POND_WATER', 'FAST_WATER', 'DEEP_WATER', 'WATERFALL', 'OCEAN_WATER', 'UNUSED_WATER', 'SEAWEED',
         'EASTWARD_CURRENT', 'WESTWARD_CURRENT', 'NORTHWARD_CURRENT', 'SOUTHWARD_CURRENT', 'CYCLING_ROAD_WATER')
# FireRed person graphics -> Let's Go townsfolk (substrings of chara/npc_*.glb, first found; OURS)
PEOPLE = [('NURSE', ['_pc']), ('CLERK', ['clerkm']), ('SEAGALLOP', ['sailor']), ('SAILOR', ['sailor']),
          ('HIKER', ['muscle', 'fat']), ('OLD_WOMAN', ['oldf']), ('OLD_MAN', ['oldm']), ('BALDING', ['middlem']),
          ('LITTLE_GIRL', ['childf']), ('LITTLE_BOY', ['childm']), ('GBA_KID', ['childm']), ('TUBER_F', ['childf']),
          ('TUBER', ['childm']), ('BOY', ['childm']), ('YOUNGSTER', ['shortpants']), ('LASS', ['miniskirt']),
          ('PICNICKER', ['girlscout']), ('CAMPER', ['boyscout']), ('BUG_CATCHER', ['bugcatcher']), ('ROCKER', ['denkigroup']),
          ('BIKER', ['gang']), ('BEAUTY', ['youngf']), ('FAT_MAN', ['fat']), ('BLACK_BELT', ['karate']),
          ('CRUSH_GIRL', ['karate']), ('GENTLEMAN', ['gentleman']), ('COOLTRAINER_F', ['elitef']),
          ('COOLTRAINER_M', ['elitem']), ('FISHER', ['angler']), ('SWIMMER_F', ['youngf']), ('SWIMMER_M', ['juvenilem']),
          ('SCIENTIST', ['scientist']), ('ROCKET_M', ['rocketm']), ('ROCKET_F', ['rocketf']), ('POKE_MANIAC', ['pokemaniac']),
          ('CHANNELER', ['shaman']), ('CHEF', ['cook']), ('LORELEI', ['ice']), ('CELIO', ['nresearcher', 'researcher']),
          ('TRAINER_TOWER_DUDE', ['staffm']), ('WOMAN', ['adultf', 'woman']), ('MAN', ['adultm', 'middlem'])]
NOT_PEOPLE = r'(ITEM_BALL|ROCK_SMASH|BOULDER|CUT_TREE|VAR_|CABLE_CLUB|UNION_ROOM|MG_DELIVERY|BILL|BLUE|RUBY|SAPPHIRE|' \
             r'MOLTRES|CHANSEY|DODUO|NIDORAN|PSYDUCK|WIGGLYTUFF|SEEL|PIKACHU|SLOWPOKE|SLOWBRO|MEOWTH|JIGGLYPUFF|PIDGEOT|' \
             r'FEAROW|LAPRAS_DOLL|^0$|OBJ_EVENT_GFX_SEAGALLOP)'


# --- FireRed's files ---------------------------------------------------------------------------------------------------

def behaviours(fr):
    out = {}
    for m in re.finditer(r'#define MB_(\w+)\s+(0x[0-9A-Fa-f]+)', open(os.path.join(fr, 'include/constants/metatile_behaviors.h')).read()):
        out[int(m.group(2), 16)] = m.group(1)
    return out


def snake(sym):
    return re.sub(r'(?<!^)(?=[A-Z])', '_', sym.replace('gTileset_', '')).lower().replace('islands_1_2_3', 'islands_123') \
        .replace('islands_4_5', 'islands_45').replace('islands_6_7', 'islands_67')


def tileset_dir(fr, sym, secondary):
    base = os.path.join(fr, 'data/tilesets', 'secondary' if secondary else 'primary')
    name = snake(sym)
    for cand in (name, re.sub(r'_(\d)', r'\1', name), name.replace('_', '')):
        if os.path.isdir(os.path.join(base, cand)):
            return os.path.join(base, cand)
    for d in os.listdir(base):
        if d.replace('_', '') == name.replace('_', ''):
            return os.path.join(base, d)
    raise FileNotFoundError(sym)


def read_pal(path):
    ln = open(path).read().split('\n')[3:19]
    return [tuple(int(v) for v in s.split()[:3]) for s in ln if s.strip()]


class Tiles:
    """A primary + secondary tileset pair: behaviour and mean colour of every metatile."""
    def __init__(self, fr, prim, sec, names):
        self.attr, self.colour = [], []
        dirs = [tileset_dir(fr, prim, False), tileset_dir(fr, sec, True)]
        tiles = []
        pals = [[(0, 0, 0)] * 16 for _ in range(16)]
        for i, d in enumerate(dirs):
            tp = os.path.join(d, 'tiles.png')
            im = np.array(Image.open(tp)) if os.path.isfile(tp) else np.zeros((8, 128), np.uint8)   # (some rooms' sets: no picture)
            if im.ndim == 3:
                im = im[..., 0]
            tw = im.shape[1] // 8
            for t in range((im.shape[0] // 8) * tw):
                tiles.append(im[(t // tw) * 8:(t // tw) * 8 + 8, (t % tw) * 8:(t % tw) * 8 + 8])
            if i == 0:
                tiles += [np.zeros((8, 8), np.uint8)] * max(0, 640 - len(tiles))
            pdir = os.path.join(d, 'palettes')
            rng = range(0, 7) if i == 0 else range(7, 13)
            for p in rng:
                f = os.path.join(pdir, '%02d.pal' % p)
                if os.path.isfile(f):
                    pals[p] = read_pal(f)
        for i, d in enumerate(dirs):
            at = open(os.path.join(d, 'metatile_attributes.bin'), 'rb').read()
            mt = open(os.path.join(d, 'metatiles.bin'), 'rb').read()
            n = len(at) // 4
            attrs = struct.unpack('<%dI' % n, at)
            for m in range(n):
                self.attr.append(names.get(attrs[m] & 0x1FF, 'NORMAL'))
                img = np.zeros((16, 16, 3), np.float32)
                ent = struct.unpack_from('<8H', mt, m * 16)
                for layer in (0, 1):
                    for q in range(4):
                        v = ent[layer * 4 + q]
                        t, pal = v & 0x3FF, v >> 12
                        tile = tiles[t] if t < len(tiles) else np.zeros((8, 8), np.uint8)
                        if v & 0x400:
                            tile = tile[:, ::-1]
                        if v & 0x800:
                            tile = tile[::-1]
                        col = np.array(pals[pal], np.float32)
                        oy, ox = (q // 2) * 8, (q % 2) * 8
                        px = col[np.clip(tile, 0, 15)]
                        if layer == 0:
                            img[oy:oy + 8, ox:ox + 8] = px
                        else:
                            mask = tile > 0
                            img[oy:oy + 8, ox:ox + 8][mask] = px[mask]
                self.colour.append(img.reshape(-1, 3).mean(0))
            if i == 0:
                while len(self.attr) < 640:
                    self.attr.append('NORMAL')
                    self.colour.append(np.zeros(3))


def strings(fr):
    """label -> text from every text.inc / data/text/*.inc."""
    out = {}
    files = [os.path.join(fr, 'data/maps', d, 'text.inc') for d in os.listdir(os.path.join(fr, 'data/maps'))]
    files += [os.path.join(fr, 'data/text', f) for f in os.listdir(os.path.join(fr, 'data/text'))]
    for f in files:
        if not os.path.isfile(f):
            continue
        cur = None
        for ln in open(f, encoding='utf-8', errors='replace'):
            m = re.match(r'(\w+)::', ln)
            if m:
                cur = m.group(1)
                out[cur] = ''
                continue
            m = re.match(r'\s*\.string "(.*)"', ln)
            if m and cur:
                out[cur] += m.group(1)
    return out


def pages(t):
    """FireRed text -> pages: \\p a new page, \\n / \\l a line break inside it, $ the end; {PLAYER} / {RIVAL} kept."""
    t = t.split('$')[0]
    out = []
    for p in t.split('\\p'):
        p = p.replace('\\n', ' ').replace('\\l', ' ')
        p = re.sub(r'\{(?!PLAYER\}|RIVAL\})[^}]*\}', '', p)
        p = re.sub(r'\s+', ' ', p).strip()
        if p:
            out.append(p)
    return out


def scripts(fr):
    """label -> its lines (the body up to end / return)."""
    out = {}
    files = [os.path.join(fr, 'data/maps', d, 'scripts.inc') for d in os.listdir(os.path.join(fr, 'data/maps'))]
    files += [os.path.join(fr, 'data/scripts', f) for f in os.listdir(os.path.join(fr, 'data/scripts')) if f.endswith('.inc')]
    for f in files:
        if not os.path.isfile(f):
            continue
        cur = None
        for ln in open(f, encoding='utf-8', errors='replace'):
            m = re.match(r'(\w+)::', ln)
            if m:
                cur = m.group(1)
                out[cur] = []
                continue
            if cur is not None and ln.strip():
                out[cur].append(ln.strip())
    return out


def trainers_frlg(fr, spec):
    src = open(os.path.join(fr, 'src/data/trainers.h')).read()
    parties = open(os.path.join(fr, 'src/data/trainer_parties.h')).read()
    classes = dict(re.findall(r'\[(TRAINER_CLASS_\w+)\]\s*=\s*_\("([^"]*)"\)', open(os.path.join(fr, 'src/data/text/trainer_class_names.h')).read()))
    party = {}
    for m in re.finditer(r'(sParty_\w+)\[\] = \{(.*?)\n\};', parties, re.S):
        party[m.group(1)] = [(spec.get(sp), int(lv)) for lv, sp in re.findall(r'\.lvl = (\d+),\s*\.species = (SPECIES_\w+)', m.group(2))]
    out = {}
    for m in re.finditer(r'\[(TRAINER_\w+)\] = \{(.*?)\n    \},', src, re.S):
        b = m.group(2)
        cl = re.search(r'\.trainerClass = (TRAINER_CLASS_\w+)', b)
        nm = re.search(r'\.trainerName = _\("([^"]*)"\)', b)
        pt = re.search(r'(sParty_\w+)', b)
        if not (cl and nm and pt):
            continue
        cname = classes.get(cl.group(1), '').title().replace('Pokémaniac', 'PokéManiac')
        team = [[d, lv] for d, lv in party.get(pt.group(1), []) if d]
        out[m.group(1)] = {'name': ('%s %s' % (cname, nm.group(1).title())).strip(), 'team': team}
    return out


def words(label, scr, txt, trs):
    """(lines, trainer record) for a person / sign script: FireRed's msgbox texts; trainers: intro / defeat / after."""
    body = scr.get(label, [])
    seen = 0
    for _ in range(3):                     # follow a goto / call or two to the script that speaks
        for ln in body:
            m = re.match(r'trainerbattle_\w+ (TRAINER_\w+), (\w+), (\w+)', ln)
            if m and m.group(1) in trs:
                after = []
                for l2 in body:
                    mm = re.match(r'msgbox (\w+)', l2)
                    if mm:
                        after = pages(txt.get(mm.group(1), ''))
                        break
                t = trs[m.group(1)]
                if not t['team']:
                    return [], None
                return pages(txt.get(m.group(2), '')), {
                    'id': m.group(1), 'name': t['name'], 'team': t['team'], 'lines': pages(txt.get(m.group(2), '')),
                    'lose': pages(txt.get(m.group(3), '')), 'after': after}
        for ln in body:
            m = re.match(r'(?:msgbox|message) (\w+)', ln)
            if m and m.group(1) in txt:
                return pages(txt[m.group(1)]), None
        nxt = None
        for ln in body:
            m = re.match(r'(?:goto|call|goto_if_\w+|call_if_\w+) .*?(\w+)$', ln)
            if m and m.group(1) in scr:
                nxt = m.group(1)
                break
        if not nxt:
            break
        body = scr[nxt]
        seen += 1
    return [], None


def wild_frlg(fr):
    w = json.load(open(os.path.join(fr, 'src/data/wild_encounters.json')))
    out = {}
    for g in w['wild_encounter_groups']:
        for e in g['encounters']:
            if 'LeafGreen' in e.get('base_label', ''):
                continue
            t = {}
            for k, kk in (('land_mons', 'land'), ('water_mons', 'surf')):
                if k in e:
                    t[kk] = {'rate': e[k]['encounter_rate'],
                             'mons': [{'level': m['max_level'], 'species': m['species']} for m in e[k]['mons']]}
            out.setdefault(e['map'], t)
    return out


# --- maps -> HGSS-shaped tiles ------------------------------------------------------------------------------------------

def hname(mid):
    """FireRed map id -> the name the kit's room templates know (POKECENTER, MART ...)."""
    return mid.replace('POKEMON_CENTER', 'POKECENTER')


class Fr:
    def __init__(self, fr, hg):
        self.fr = fr
        self.names = behaviours(fr)
        self.layouts = {l['id']: l for l in json.load(open(os.path.join(fr, 'data/layouts/layouts.json')))['layouts'] if 'id' in l}
        self.maps = {}
        for d in os.listdir(os.path.join(fr, 'data/maps')):
            p = os.path.join(fr, 'data/maps', d, 'map.json')
            if os.path.isfile(p):
                m = json.load(open(p))
                self.maps[m['id']] = m
        self.tilesets = {}
        self.txt = strings(fr)
        self.scr = scripts(fr)
        self.spec = C.species_ids(hg)
        self.trs = trainers_frlg(fr, self.spec)
        self.wild = wild_frlg(fr)

    def tiles(self, mid):
        m = self.maps[mid]
        lay = self.layouts[m['layout']]
        key = (lay['primary_tileset'], lay['secondary_tileset'])
        if key not in self.tilesets:
            self.tilesets[key] = Tiles(self.fr, key[0], key[1], self.names)
        ts = self.tilesets[key]
        w, h = lay['width'], lay['height']
        raw = struct.unpack('<%dH' % (w * h), open(os.path.join(self.fr, lay['blockdata_filepath']), 'rb').read()[:2 * w * h])
        a = np.array(raw, np.uint16).reshape(h, w)
        mt, coll, elev = a & 0x3FF, (a >> 10) & 3, a >> 12
        beh = np.vectorize(lambda t: ts.attr[t] if t < len(ts.attr) else 'NORMAL', otypes=[object])(mt)
        col = np.array([[ts.colour[t] if t < len(ts.colour) else (0, 0, 0) for t in row] for row in mt], np.float32)
        return w, h, beh, coll, elev, col

    def kind(self, mid):
        t = self.maps[mid]['map_type']
        return 'out' if t in ('MAP_TYPE_TOWN', 'MAP_TYPE_ROUTE', 'MAP_TYPE_OCEAN_ROUTE') else \
            'cave' if t == 'MAP_TYPE_UNDERGROUND' else 'room'


def classify(fr, mid, doors_in):
    """Per tile: tex_top, tex_floor, beh, block, h for one FireRed map (its own tile coordinates); buildings as
    [{name, x, z, size}] (footprints of blocked tiles behind each door warp)."""
    w, h, beh, coll, elev, col = fr.tiles(mid)
    top = np.full((h, w), 'grass01', object)
    floor = np.full((h, w), 'grass01', object)
    bh = np.full((h, w), '0', object)
    block = (coll != 0).astype(np.uint8)
    hh = np.where((elev >= 3) & (elev <= 14), (elev.astype(np.float32) - 3.0) * 1.0, np.nan)
    r, g, b = col[..., 0], col[..., 1], col[..., 2]
    green = (g > r * 1.06) & (g > b * 1.02)
    water = np.vectorize(lambda x: x in WATER)(beh) | ((elev == 1) & (coll == 0) & (b > g))
    # buildings: blocked, not green, connected to the tile above a door warp
    bld = np.zeros((h, w), bool)
    buildings = []
    for (x, y, dest) in doors_in:
        if not (0 <= x < w and 0 < y < h) or not block[y - 1, x] or green[y - 1, x]:
            continue
        seen = {(x, y - 1)}
        st = [(x, y - 1)]
        while st:
            cx, cy = st.pop()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = cx + dx, cy + dy
                if (nx, ny) in seen or not (0 <= nx < w and 0 <= ny < h) or abs(nx - x) > 6 or ny > y - 1 or ny < y - 9:
                    continue
                if block[ny, nx] and not green[ny, nx] and not water[ny, nx]:
                    seen.add((nx, ny))
                    st.append((nx, ny))
        xs = [p[0] for p in seen]
        ys = [p[1] for p in seen]
        if len(seen) < 4:
            continue
        for p in seen:
            bld[p[1], p[0]] = True
        nm = '_pc' if 'POKEMON_CENTER' in dest else '_fs' if 'MART' in dest else 'xx_h01'
        buildings.append({'name': 'fr' + nm, 'x': (min(xs) + max(xs) + 1) / 2.0, 'z': (min(ys) + max(ys) + 1) / 2.0,
                          'size': [max(xs) - min(xs) + 1.0, 3.5, max(ys) - min(ys) + 1.0], 'dest': dest})
    for j in range(h):
        for k in range(w):
            bn = beh[j, k]
            if water[j, k]:
                top[j, k], floor[j, k], bh[j, k] = 'sea01', 'sea01', 'OCEAN_WATER'
                block[j, k] = 0
                hh[j, k] = 0.0
            elif bn == 'TALL_GRASS':
                bh[j, k] = 'TALL_GRASS'
            elif bn.startswith('JUMP_'):
                bh[j, k] = bn
            elif bn in ('SAND', 'SAND_CAVE') or (not block[j, k] and r[j, k] > 150 and g[j, k] > 130 and b[j, k] < 140 and
                                                   r[j, k] >= g[j, k] and not green[j, k] and r[j, k] - b[j, k] > 60):
                floor[j, k] = 'sand01'
                top[j, k] = 'sand01'
            elif block[j, k]:
                if bld[j, k]:
                    top[j, k], floor[j, k] = 'road01', 'road01'
                elif green[j, k]:
                    top[j, k], floor[j, k], bh[j, k] = 'tree01', 'tree01', 'HEADBUTT'
                else:
                    top[j, k], floor[j, k] = 'wall01', 'wall01'
            elif not green[j, k]:
                top[j, k], floor[j, k] = 'road01', 'road01'
            if 'WARP' in bn or bn in ('CAVE_DOOR', 'LADDER'):
                bh[j, k] = bn
    # heights: FireRed's levels; tiles without one (bridges, stairs, water edges) take their nearest neighbour's
    import scipy.ndimage as nd
    bad = np.isnan(hh)
    if bad.all():
        hh[:] = 0.0
    elif bad.any():
        idx = nd.distance_transform_edt(bad, return_distances=False, return_indices=True)
        hh = hh[idx[0], idx[1]]
    # rocks stand up out of the ground around them (OURS: 1.2 m)
    rock = (top == 'wall01') & ~bld
    ground = np.where(rock, -1e9, hh)
    hh = np.where(rock, nd.maximum_filter(ground, size=3) + 1.2, hh)
    hh = np.where(np.isfinite(hh) & (hh > -1e8), hh, 0.0)
    return w, h, top, floor, bh, block, hh.astype(np.float32), buildings

# FireRed object graphics -> HGSS sprites field_objects.py places (item ball, Rock Smash rock, Strength boulder, Cut tree)
FIELD_OBJECTS = {'ITEM_BALL': 'SPRITE_MONSTARBALL', 'ROCK_SMASH_ROCK': 'SPRITE_BREAKROCK', 'PUSHABLE_BOULDER': 'SPRITE_ROCK',
                 'CUT_TREE': 'SPRITE_TREE'}
_balls = {}


def item_balls(fr):
    """FireRed's item-ball scripts: label -> ITEM_X (data/scripts/item_ball_scripts.inc, `finditem`)."""
    if not _balls:
        t = open(os.path.join(fr.fr, 'data/scripts/item_ball_scripts.inc')).read()
        for lab, it in re.findall(r'(\w+)::\s*\n\s*finditem (ITEM_\w+)', t):
            _balls[lab] = it
    return _balls


def people(fr, m, ox, oz, charas):
    """FireRed's people and signs of one map, in tile coordinates offset by (ox, oz), with their own words."""
    objs, bgs = [], []
    for i, o in enumerate(m.get('object_events', [])):
        gid = str(o.get('graphics_id', ''))
        fo = FIELD_OBJECTS.get(gid.replace('OBJ_EVENT_GFX_', ''))
        if fo and o.get('type') == 'object':
            # field objects in HGSS's form for tools/kit/field_objects.py (compose_region / hgss_rooms place them):
            # item balls carry their item as std_itemball_<item> (the script's finditem), the flag as their id
            ob = {'id': '%s_%d' % (m['id'], i), 'spriteId': fo, 'x': ox + o['x'], 'z': oz + o['y'],
                  'eventFlag': o.get('flag') or '%s_%d' % (m['id'], i)}
            if fo == 'SPRITE_MONSTARBALL':
                it = item_balls(fr).get(o.get('script', ''))
                if not it:
                    continue
                ob['scriptId'] = 'std_itemball_' + it[len('ITEM_'):].lower()
            objs.append(ob)
            continue
        if re.search(NOT_PEOPLE, gid.replace('OBJ_EVENT_GFX_', '')) or o.get('type') != 'object':
            continue
        lines, tr = words(o.get('script', ''), fr.scr, fr.txt, fr.trs)
        if tr:
            tr['sight'] = float(o.get('trainer_sight_or_berry_tree_id') or 0)
        if not lines and not tr:
            continue
        sprite = 'SPRITE_' + gid.replace('OBJ_EVENT_GFX_', '')
        if 'SWIMMER' in gid and 'WATER' in gid:
            sprite = 'SPRITE_SWIM_' + gid.replace('OBJ_EVENT_GFX_', '')
        face = {'MOVEMENT_TYPE_FACE_UP': 1, 'MOVEMENT_TYPE_FACE_DOWN': 0, 'MOVEMENT_TYPE_FACE_LEFT': 2,
                'MOVEMENT_TYPE_FACE_RIGHT': 3}.get(o.get('movement_type'), 0)
        ob = {'id': '%s_%d' % (m['id'], i), 'spriteId': sprite, 'type': 1 if tr else 0, 'x': ox + o['x'], 'z': oz + o['y'],
              'facingDirection': face, 'param0': float(o.get('trainer_sight_or_berry_tree_id') or 0), 'lines': lines,
              'source': 'pokefirered %s object %d' % (m['name'], i), 'script': o.get('script')}
        if tr:
            ob['trainer'] = tr
        ob['model'] = model_for(sprite, charas)
        objs.append(ob)
    for bg in m.get('bg_events', []):
        if bg.get('type') != 'sign':
            continue
        lines, _ = words(bg.get('script', ''), fr.scr, fr.txt, {})
        if lines:
            bgs.append({'x': ox + bg['x'], 'z': oz + bg['y'], 'lines': lines})
    return objs, bgs


def model_for(sprite, charas):
    s = sprite.replace('SPRITE_SWIM_', 'SPRITE_')
    for key, subs in PEOPLE:
        if key in s:
            for sub in subs:
                c = next((c for c in charas if sub in c), None)
                if c:
                    return c
    return next((c for c in charas if 'adultm' in c), charas[0])


# --- placing the islands --------------------------------------------------------------------------------------------------

def region_squares(fr):
    """MAPSEC -> (page, col, row) of its first square on FireRed's Sevii region-map pages."""
    out = {}
    for page in ('123', '45', '67'):
        t = open(os.path.join(fr, 'src/data/region_map/region_map_layout_sevii_%s.h' % page)).read().split('[LAYER_DUNGEON]')[0]
        for r, row in enumerate(re.findall(r'\{(MAPSEC_[^}]*)\}', t)):
            for c, s in enumerate(x.strip() for x in row.split(',') if x.strip()):
                if s != 'MAPSEC_NONE' and s not in out:
                    out[s] = (page, c, r)
    return out


def groups(fr, outdoor):
    """Outdoor maps joined by FireRed's connections -> [{map: (x, y)}] (tile offsets in the group)."""
    left = set(outdoor)
    out = []
    while left:
        s = sorted(left)[0]
        pos = {s: (0, 0)}
        st = [s]
        while st:
            a = st.pop()
            ma = fr.maps[a]
            la = fr.layouts[ma['layout']]
            for c in ma.get('connections') or []:
                b = c['map']
                if b not in outdoor or b in pos:
                    continue
                lb = fr.layouts[fr.maps[b]['layout']]
                x, y = pos[a]
                off = int(c['offset'])
                d = c['direction']
                if d == 'right':
                    pos[b] = (x + la['width'], y + off)
                elif d == 'left':
                    pos[b] = (x - lb['width'], y + off)
                elif d == 'down':
                    pos[b] = (x + off, y + la['height'])
                elif d == 'up':
                    pos[b] = (x + off, y - lb['height'])
                else:
                    continue
                st.append(b)
        left -= set(pos)
        out.append(pos)
    return out


COAST_MAX = 3                                 # tiles a sea-facing map edge may give up to the sea (OURS)


def rough_coasts(cells, world, maps):
    """FireRed fills an island map with land to its edge and draws border water beyond, so our coasts came out as dead
    straight lines along the map rectangles. Along every map edge that faces open sea (no other overworld map there), a
    band 0..COAST_MAX tiles deep, varied smoothly along the edge, becomes sea; compose_region's shore band then makes a
    beach of it. Tiles within 2 of a warp, person or sign, and buildings with a tile round them, stay land. (OURS)"""
    rects = list(world.values())

    def inside(x, z):
        return any(ox <= x < ox + w and oz <= z < oz + h for (ox, oz, w, h) in rects)

    keep = set()
    for m in maps.values():
        for e in m['warps'] + m['objects'] + m['bgs']:
            for a in range(-2, 3):
                for b in range(-2, 3):
                    keep.add((e['x'] + a, e['z'] + b))
    for c in cells.values():
        for bd in c['buildings']:
            X, Z = c['col'] * 32 + bd['x'], c['row'] * 32 + bd['z']
            for a in range(int(X - bd['size'][0] / 2) - 1, int(X + bd['size'][0] / 2) + 2):
                for b in range(int(Z - bd['size'][2] / 2) - 1, int(Z + bd['size'][2] / 2) + 2):
                    keep.add((a, b))

    def tile(x, z):
        c = cells.get((x // 32, z // 32))
        return (c, (z % 32) * 32 + x % 32) if c else (None, 0)

    def depth(name, t):
        sd = sum(map(ord, name))
        v = 0.5 + 0.22 * math.sin(t * 0.21 + sd) + 0.18 * math.sin(t * 0.53 + sd * 0.7) + 0.1 * math.sin(t * 1.3 + sd * 1.9)
        return int(round(max(0.0, min(1.0, v)) * COAST_MAX))

    n = 0
    for name, (ox, oz, w, h) in world.items():
        edges = [((ox + k, oz), (0, 1), (ox + k, oz - 1), k) for k in range(w)] + \
                [((ox + k, oz + h - 1), (0, -1), (ox + k, oz + h), k) for k in range(w)] + \
                [((ox, oz + j), (1, 0), (ox - 1, oz + j), j) for j in range(h)] + \
                [((ox + w - 1, oz + j), (-1, 0), (ox + w, oz + j), j) for j in range(h)]
        for (x, z), (dx, dz), out_, t in edges:
            if inside(*out_):
                continue
            for d in range(depth(name + str(dx) + str(dz), t)):
                X, Z = x + dx * d, z + dz * d
                c, i = tile(X, Z)
                if c is None or (X, Z) in keep or c['beh'][i] == 'OCEAN_WATER':
                    break
                c['tex_top'][i], c['tex_floor'][i], c['beh'][i] = 'sea01', 'sea01', 'OCEAN_WATER'
                c['block'][i], c['h'][i] = 0, 0.0
                n += 1
    print('rough coasts: %d tiles given to the sea' % n)


def main():
    fr_dir, hg, kit_dir, out = sys.argv[1:5]
    preview = next((a.split('=', 1)[1] for a in sys.argv[5:] if a.startswith('--preview=')), None)
    fr = Fr(fr_dir, hg)
    charas = sorted(f[:-4] for f in os.listdir(os.path.join(out, 'chara')) if f.startswith('npc_') and f.endswith('.glb'))
    sevii = [mid for mid, m in fr.maps.items() if m['name'].startswith(ISLANDS) and not re.search(SKIP_MAPS, m['name'])]
    # the maps reachable from the island towns by warps (rooms, caves, mountains joined only by doors)
    todo = [mid for mid in sevii if fr.maps[mid]['map_type'] == 'MAP_TYPE_TOWN' or mid in FERRY_ONLY]
    reach = set(todo)
    while todo:
        a = todo.pop()
        for wp in fr.maps[a].get('warp_events', []):
            b = wp['dest_map']
            if b in fr.maps and b not in reach and not re.search(SKIP_MAPS, fr.maps[b]['name']) and b != 'MAP_DYNAMIC':
                reach.add(b)
                todo.append(b)
        for c in fr.maps[a].get('connections') or []:
            if c['map'] in fr.maps and c['map'] not in reach:
                reach.add(c['map'])
                todo.append(c['map'])
    reach = {m for m in reach if fr.maps[m]['name'].startswith(ISLANDS) or fr.maps[m]['name'].startswith('ThreeIsland')}
    outdoor = {m for m in reach if fr.kind(m) == 'out'}
    grp = groups(fr, outdoor)
    # a group joins the overworld when it holds an island town (towns + their routes); the rest are built as rooms
    squares = region_squares(fr_dir)
    over = {}
    for gp in grp:
        town = next((m for m in gp if fr.maps[m]['map_type'] == 'MAP_TYPE_TOWN'), None)
        if not town:
            continue
        sec = fr.maps[town]['region_map_section']
        page, c, r = squares[sec]
        px, pz = PAGES[page]
        tx, tz = gp[town]
        for m, (x, y) in gp.items():
            over[m] = (int(px + c * SQ - tx + x), int(pz + r * SQ - tz + y))
    print('overworld maps:', len(over), 'rooms / caves / others:', len(reach) - len(over))
    man = {hname(m): {'matrix': 0 if m in over else 1} for m in reach}
    # --- the overworld layout ---
    world = {}
    cells = {}

    def cell_of(x, z):
        key = (x // 32, z // 32)
        if key not in cells:
            cells[key] = {'col': key[0], 'row': key[1], 'map': None, 'land': None, 'alt': 0,
                          'tex_top': ['sea01'] * 1024, 'tex_floor': ['sea01'] * 1024, 'beh': ['OCEAN_WATER'] * 1024,
                          'block': [0] * 1024, 'h': [0.0] * 1024, 'slope': [[0.0, 0.0]] * 1024, 'buildings': [], '_n': {}}
        return cells[key]
    maps = {}
    for mid, (ox, oz) in over.items():
        m = fr.maps[mid]
        doors_in = [(wp['x'], wp['y'], wp['dest_map']) for wp in m.get('warp_events', [])
                    if wp['dest_map'] in reach and wp['dest_map'] not in over]
        w, h, top, floor, bh, block, hh, blds = classify(fr, mid, doors_in)
        for j in range(h):
            for k in range(w):
                c = cell_of(ox + k, oz + j)
                i = ((oz + j) % 32) * 32 + (ox + k) % 32
                c['tex_top'][i], c['tex_floor'][i], c['beh'][i] = top[j, k], floor[j, k], bh[j, k]
                c['block'][i], c['h'][i] = int(block[j, k]), float(hh[j, k])
                c['_n'][hname(mid)] = c['_n'].get(hname(mid), 0) + 1
        for b in blds:
            X, Z = ox + b['x'], oz + b['z']
            c = cell_of(int(X), int(Z))
            c['buildings'].append({'model': 0, 'name': b['name'], 'size': b['size'], 'x': X - c['col'] * 32,
                                   'z': Z - c['row'] * 32, 'y': 0.0, 'rot': 0.0})
        objs, bgs = people(fr, m, ox, oz, charas)
        warps = [{'x': ox + wp['x'], 'z': oz + wp['y'], 'header': hname(wp['dest_map']) if wp['dest_map'] in reach else None,
                  'anchor': int(wp['dest_warp_id']) if str(wp['dest_warp_id']).isdigit() else 0, 'y': 0} for wp in m.get('warp_events', [])]
        maps[hname(mid)] = {'code': '', 'id': mid, 'warps': warps, 'objects': objs, 'bgs': bgs, 'coords': [],
                            'wild': fr.wild.get(mid, {})}
        world[hname(mid)] = (ox, oz, w, h)
    rough_coasts(cells, world, maps)
    # open sea round each island (one cell) and lanes between them and Kanto's Route 21 sea (OURS)
    land = list(cells)
    for (c, r) in land:
        for dc in (-1, 0, 1):
            for dr in (-1, 0, 1):
                cell_of((c + dc) * 32, (r + dr) * 32)

    def mid_of(name):
        x, z, w, h = world[hname('MAP_' + name)]
        return x + w / 2, z + h / 2
    lanes = [KANTO_SEA, mid_of('ONE_ISLAND'), mid_of('TWO_ISLAND'), mid_of('THREE_ISLAND')]
    lanes2 = [mid_of('ONE_ISLAND'), mid_of('FOUR_ISLAND'), mid_of('FIVE_ISLAND'), mid_of('SIX_ISLAND'), mid_of('SEVEN_ISLAND')]
    lanes3 = [mid_of('SIX_ISLAND'), JOHTO_SEA]
    for path in (lanes, lanes2, lanes3):
        for (ax, az), (bx, bz) in zip(path, path[1:]):
            n = int(math.hypot(bx - ax, bz - az) / 16) + 1
            for t in range(n + 1):
                x, z = ax + (bx - ax) * t / n, az + (bz - az) * t / n
                for dx in (-16, 0, 16):
                    for dz in (-16, 0, 16):
                        cell_of(int(x + dx), int(z + dz))
    kanto = json.load(open(os.path.join(out, 'world/index.json')))
    kb = [c['bounds'] for c in kanto['chunks'].values() if c.get('area') != 'area_sevii']
    for key in list(cells):
        c = cells[key]
        x0, z0 = key[0] * 32, key[1] * 32
        if any(b[0] <= x0 and b[2] >= x0 + 32 and b[1] <= z0 and b[3] >= z0 + 32 for b in kb) and not c['_n']:
            del cells[key]                       # Kanto's own chunks already cover this water (a part-covered cell stays,
            #                                      so the sea joins up)
    for c in cells.values():
        n = c.pop('_n')
        c['map'] = max(n, key=n.get) if n else 'MAP_SEVII_SEA'
    maps['MAP_SEVII_SEA'] = {'code': '', 'id': 'MAP_SEVII_SEA', 'warps': [], 'objects': [], 'bgs': [], 'coords': [], 'wild': {}}
    first = min(cells.values(), key=lambda c: (c['row'], c['col']))
    L = {'tile_m': 1.0, 'cells': sorted(cells.values(), key=lambda c: (c['row'], c['col'])), 'maps': maps,
         'origin_map': first['map'], 'origin': [first['col'] * 32, first['row'] * 32]}
    # put the origin cell first so compose_region takes it
    L['cells'].remove(first)
    L['cells'].insert(0, first)
    lp = os.path.join(os.path.dirname(os.path.abspath(out)), 'sevii_layout.json')   # beside the assets, not in them
    # --- rooms, caves, mountains (hgss_rooms) ---
    shutil.rmtree(os.path.join(out, 'sevii'), ignore_errors=True)
    os.makedirs(os.path.join(out, 'sevii', 'rooms'), exist_ok=True)
    built = {}
    kit = json.load(open(os.path.join(kit_dir, 'kit', 'index.json')))
    kit['pieces'] = {p['id']: p for p in kit['pieces']}
    house_i = 0
    beh_names = {}
    codes = {hname(m): '' for m in reach}
    for mid in sorted(reach - set(over)):
        m = fr.maps[mid]
        w, h, top, floor, bh, block, hh, _ = classify(fr, mid, [])
        nm = hname(mid)
        cs = []
        for cr in range((h + 31) // 32):
            for cc in range((w + 31) // 32):
                c = {'col': cc, 'row': cr, 'map': nm, 'land': None, 'alt': 0, 'buildings': [],
                     'tex_top': [''] * 1024, 'tex_floor': [''] * 1024, 'beh': ['0'] * 1024, 'block': [1] * 1024,
                     'h': [0.0] * 1024, 'slope': [[0.0, 0.0]] * 1024}
                for j in range(32):
                    for k in range(32):
                        y, x = cr * 32 + j, cc * 32 + k
                        if y < h and x < w:
                            i = j * 32 + k
                            room = fr.kind(mid) == 'room'
                            c['tex_top'][i] = ('floor' if not block[y, x] else '') if room else top[y, x]
                            c['tex_floor'][i] = floor[y, x]
                            c['beh'][i] = bh[y, x]
                            c['block'][i] = int(block[y, x])
                            c['h'][i] = float(hh[y, x]) if not room else 0.0
                cs.append(c)
        objs, bgs = people(fr, m, 0, 0, charas)
        warps = [{'x': wp['x'], 'z': wp['y'], 'header': hname(wp['dest_map']) if wp['dest_map'] in reach else None,
                  'anchor': int(wp['dest_warp_id']) if str(wp['dest_warp_id']).isdigit() else 0, 'y': 0} for wp in m.get('warp_events', [])]
        HR.LAYOUTS[nm] = {'tile_m': 1.0, 'cells': cs, 'maps': {nm: {'code': '', 'id': mid, 'warps': warps, 'objects': objs,
                                                                     'bgs': bgs, 'coords': [], 'wild': fr.wild.get(mid, {})}}}
        k_ = fr.kind(mid)
        if k_ == 'room':
            tpl = next(t for pat, t in HR.TEMPLATE if re.search(pat, nm))
            if tpl == 'gate':
                tpl = 'r002g02'
            keep = tpl in ('t003pc01', 't003fs01', 'r002g02') or 'HARBOR' in nm
            if tpl == 't001r01':
                tpl = HR.HOUSE_SHELLS[house_i % len(HR.HOUSE_SHELLS)]
                house_i += 1
            r = HR.build_shell_room(None, hg, kit_dir, out, 'sevii', nm, man, beh_names, codes, {}, charas, kit, {}, tpl, keep)
        else:
            HR.STYLES[nm] = 'dark' if m.get('requires_flash') else 'cave' if k_ == 'cave' else \
                'forest' if re.search(r'(BERRY_FOREST|PATTERN_BUSH)', nm) else 'mountain'
            r = HR.build(None, hg, kit_dir, out, 'sevii', nm, man, beh_names, codes, fr.spec, {}, charas)
        if r:
            built[nm] = r
            print(nm, k_, r[1].get('template', r[1].get('style')), len(r[1]['people']), 'people')
    HR.finish(built, out, 'sevii')
    json.dump(L, open(lp, 'w'))
    # --- the islands (compose_region) ---
    subprocess.check_call([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'compose_region.py'),
                           lp, kit_dir, out, 'sevii'] + (['--preview=' + preview] if preview else []))
    merge(out, fr)


def merge(out, fr):
    """Sevii's chunks into Kanto's world: chunk folders under world/, index entries with area "area_sevii", rooms, songs;
    the Seagallop ferry on each harbour's sailor and on Vermilion's dock."""
    six = json.load(open(os.path.join(out, 'sevii', 'index.json')))
    wp = os.path.join(out, 'world', 'index.json')
    w = json.load(open(wp))
    w['chunks'] = {k: v for k, v in w['chunks'].items() if v.get('area') != 'area_sevii'}
    for cid, c in six['chunks'].items():
        src, dst = os.path.join(out, 'sevii', cid), os.path.join(out, 'world', cid)
        shutil.rmtree(dst, ignore_errors=True)
        shutil.move(src, dst)
        cp = os.path.join(dst, 'chunk.json')
        t = open(cp).read().replace('"sevii/%s/' % cid, '"world/%s/' % cid)
        open(cp, 'w').write(t)
        w['chunks'][cid] = dict(c, area='area_sevii')
    w.setdefault('offsets', {})['area_sevii'] = [0, 0]
    w['rooms'] = [r for r in w.get('rooms', []) if not str(r).startswith('sevii/')] + list(six.get('rooms', []))
    songs = w.setdefault('songs', {})
    for k in [k for k in songs if k.startswith('sevii/') or k in six['chunks']]:
        songs.pop(k)
    songs.update(six.get('songs', {}))
    # music (OURS: FireRed's own Sevii songs are GBA tracks our renderer can't play, so HeartGold's Kanto renditions stand
    # in, rendered by tools/kit/hgss_music.py <rom> <pokeheartgold> <assets> world): island towns and their houses =
    # Cinnabar's theme, the islands' routes = Route 12's, open sea = the surf theme; Centers / Marts / caves keep theirs
    lower = {m.lower().replace('map_', ''): m for m in fr.maps}
    for cid in six['chunks']:
        mid = lower.get(cid.rsplit('_', 2)[0])
        if cid.startswith('sevii_sea'):
            songs[cid] = SEVII_SONGS['sea']
        elif mid and fr.maps[mid].get('map_type') == 'MAP_TYPE_TOWN':
            songs[cid] = SEVII_SONGS['town']
        else:
            songs[cid] = SEVII_SONGS['route']
    for k, v in list(songs.items()):
        if k.startswith('sevii/rooms/') and v == 'lge_masara':
            songs[k] = SEVII_SONGS['town']
    json.dump(w, open(wp, 'w'), separators=(',', ':'))
    print('merged', len(six['chunks']), 'chunks,', len(six.get('rooms', [])), 'rooms into world/index.json')
    ferry(out, fr)


SEVII_SONGS = {'town': 'gs_t_guren', 'route': 'gs_r_12_03', 'sea': 'gs_naminori'}


VERMILION_DOCK = ('t006r0301', (246.0, 4.0))      # on the pier, 6 m south of the S.S. Anne's gangway (lge_field EXTRA_WORLD_DOORS; OURS)
ISLAND_NAMES = ['One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven']
HARBORS = [('sevii/rooms/%s_island_harbor' % n.lower(), '%s Island' % n) for n in ISLAND_NAMES] + [
    ('sevii/rooms/navel_rock_harbor', 'Navel Rock'), ('sevii/rooms/birth_island_harbor', 'Birth Island')]


def walkable_near(c, x, z):
    """The walkable walk-grid spot of a chunk / room nearest (x, z)."""
    import base64
    import zlib
    w = c['walk']
    g = np.frombuffer(zlib.decompress(base64.b64decode(w['walk'])), np.uint8).reshape(w['h'], w['w'])
    jj, kk = np.nonzero(g == 1)
    px, pz = w['origin'][0] + (kk + 0.5) * w['cell'], w['origin'][1] + (jj + 0.5) * w['cell']
    i = int(np.argmin((px - x) ** 2 + (pz - z) ** 2))
    return float(px[i]), float(pz[i])


def ferry(out, fr):
    """The Seagallop ferry (FireRed's): each island harbour's sailor and a sailor on Vermilion's dock take you to any of
    the others (pk_field action "train" with a `ferry` list). FireRed's words: the harbour sailors' own line, Vermilion's
    "Would you like to board a SEAGALLOP ferry?", leaving = "Okay, everything's in order. SEAGALLOP HI-SPEED 7 will be
    departing immediately." No passes (OURS, as the Magnet Train)."""
    depart = pages(fr.txt.get('VermilionCity_Text_Seagallop7Departing', ''))
    stops = []
    harbors = {}
    charas = sorted(f[:-4] for f in os.listdir(os.path.join(out, 'chara')) if f.startswith('npc_') and f.endswith('.glb'))
    sail = next(ch for ch in charas if 'sailor' in ch)
    for key, city in HARBORS:
        mp = os.path.join(out, key, 'map.json')
        if not os.path.isfile(mp):
            continue
        m = json.load(open(mp))
        sailor = next((p for p in m['people'] if p.get('role') == 'sailor'), None)
        if sailor is None:              # FireRed's sailor here only works the ticket script: ours, 2 m in from the door (OURS)
            d = m['doors'][0]['pos'] if m['doors'] else [6.0, 0.0, 8.0]
            sx_, sz_ = walkable_near(m, d[0], d[2] - 2.5)
            sailor = {'pos': [round(sx_, 2), 0.0, round(sz_, 2)], 'heading': 0.0, 'model': 'chara/%s.glb' % sail,
                      'role': 'sailor', 'lines': pages(fr.txt.get('Text_WhereDoYouWantToSail', '')),
                      'source': 'OURS: Seagallop sailor'}
            m['people'].append(sailor)
        ax, az = walkable_near(m, sailor['pos'][0], sailor['pos'][2] + 1.3)
        stops.append({'city': city, 'region': 'world', 'map': key, 'at': [round(ax, 2), round(az, 2)],
                      'heading': round(math.atan2(-(sailor['pos'][0] - ax), -(sailor['pos'][2] - az)), 3), 'depart': depart})
        harbors[key] = (m, sailor)
    cid, (vx, vz) = VERMILION_DOCK
    cp = os.path.join(out, 'world', cid, 'chunk.json')
    c = json.load(open(cp))
    sx, sz = walkable_near(c, vx, vz)
    ax, az = walkable_near(c, sx, sz + 1.3)
    stops.insert(0, {'city': 'Vermilion City', 'region': 'world', 'map': 'world', 'at': [round(ax, 2), round(az, 2)],
                     'heading': round(math.atan2(-(sx - ax), -(sz - az)), 3), 'depart': depart})
    for key, (m, sailor) in harbors.items():
        sailor['action'] = 'train'
        sailor['ferry'] = [s for s in stops if s['map'] != key]
        json.dump(m, open(os.path.join(out, key, 'map.json'), 'w'), separators=(',', ':'))
    c['people'] = [p for p in c.get('people', []) if p.get('source') != 'OURS: Seagallop sailor'] + [{
        'pos': [round(sx, 2), 0.0, round(sz, 2)], 'heading': 0.0, 'model': 'chara/%s.glb' % sail, 'role': 'sailor',
        'lines': pages(fr.txt.get('VermilionCity_Text_BoardSeagallopFerry', '')), 'action': 'train',
        'ferry': stops[1:], 'source': 'OURS: Seagallop sailor'}]
    json.dump(c, open(cp, 'w'), separators=(',', ':'))
    print('ferry:', len(stops), 'stops')


if __name__ == '__main__':
    main()
