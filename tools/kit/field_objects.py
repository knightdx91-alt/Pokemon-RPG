"""Johto part 2: HGSS's field objects in the Pokémon app's region data (compose_region.py outdoors, hgss_rooms.py in
dungeons). From pokeheartgold's own events:

  item balls      objects SPRITE_MONSTARBALL, item = the script name std_itemball_<map>_<item>, flag = its eventFlag
  hidden items    bg events of type 2, std_hiddenitem_<map>_<item>[_N] (flag = the script name: HGSS keeps them per item)
  Cut trees       objects SPRITE_TREE (std_field_cut)                -> Let's Go's small cut tree (Chop Down)
  Strength rocks  objects SPRITE_ROCK (std_field_strength)           -> Let's Go's kairiki boulder (Strong Push)
  Rock Smash      objects SPRITE_BREAKROCK (std_field_rock_smash)    -> Scarlet's loose round boulder (borrowed:
                                                                        objects_un_plan_rolling_rock01, kit_borrow.py;
                                                                        Let's Go has no breakable rock), 0.9 m (OURS)

Item names are matched to game/data/sv/items.json by their letters (ALIAS for old spellings); TMs and items the game
doesn't have are left out and listed (`skipped`). Each chunk / room gets `items` [{id, pos, item, hidden}], decor entries
for the cut trees (a shared copy of Kanto's road002_1 cut tree, placed by `at`, `model` iaigiri_tree01, `pos`), `rocks`
[{pos, model}] and `smash` [{pos, model, scale}]. Models + their Let's Go materials: `shared(assets, region)`.
"""
import json
import os
import re
import shutil
import struct

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ALIAS = {'parlyzheal': 'paralyzeheal', 'tinymushroom': 'tinymushroom', 'bigmushroom': 'bigmushroom'}
TREE_SRC = ('world/road002_1/decor_0.glb', [24.03, 4.0, -92.03], 'world/road002_1/chunk.json')
ROCK_SRC = ('r020d01/kairiki_rock.glb', 'r020d01/map.json')
BALL_SRC = 'item_ball.glb'          # Let's Go's own ball object (chara/data/ob/ob0204_00_monsterball), tools: see main()

_items = None


def item_ids():
    global _items
    if _items is None:
        _items = {}
        for k, v in json.load(open(os.path.join(ROOT, 'game/data/sv/items.json'))).items():
            _items.setdefault(re.sub(r'[^a-z0-9]', '', v['name'].lower().replace('é', 'e')), int(k))
    return _items


def resolve(script):
    """std_itemball_r29_potion -> (17, 'potion'); None when the game has no such item (TMs, Repel...)."""
    s = re.sub(r'^std_(itemball|hiddenitem)_', '', str(script))
    s = re.sub(r'_\d+$', '', s)
    t = s.split('_')
    ids = item_ids()
    for i in range(len(t)):
        key = ''.join(t[i:])
        key = ALIAS.get(key, key)
        if key in ids:
            return ids[key], key
    return None, s


def _glb_materials(path):
    b = open(path, 'rb').read()
    n = struct.unpack_from('<I', b, 12)[0]
    return [m.get('name', '') for m in json.loads(b[20:20 + n]).get('materials', [])]


BALL_SCALE, BALL_LIFT = 4.0, 0.17      # Let's Go's ball object is a real 8.5 cm ball centred on the ground: 34 cm (OURS)
SMASH_SCALE, SMASH_LIFT = 0.45, 0.38   # the 2 m boulder -> 0.9 m, a little sunk into the ground (OURS)


def shared(assets, region, ball_glb=None, rock_glb=None):
    """Copy the three models into <region>/shared/ and return the materials they need (for a chunk's / room's own table)."""
    sd = os.path.join(assets, region, 'shared')
    os.makedirs(sd, exist_ok=True)
    mats = {}
    for src, js in ((TREE_SRC[0], TREE_SRC[2]), ROCK_SRC):
        p = os.path.join(assets, src)
        shutil.copy(p, os.path.join(sd, os.path.basename(src) if 'kairiki' in src else 'cut_tree.glb'))
        table = json.load(open(os.path.join(assets, js))).get('materials', {})
        for nm in _glb_materials(p):
            if nm in table:
                mats[nm] = table[nm]
    if ball_glb and os.path.exists(ball_glb):
        shutil.copy(ball_glb, os.path.join(sd, 'item_ball.glb'))
    if rock_glb is None and ball_glb:
        rock_glb = os.path.join(os.path.dirname(ball_glb), 'borrowed', 'sv_rolling_rock01.glb')
    if rock_glb and os.path.exists(rock_glb):
        shutil.copy(rock_glb, os.path.join(sd, 'smash_rock.glb'))
    return mats


def place(objects, bgs, tile_ok, tpos, height, region, out, skipped):
    """Put a map's field objects into `out` (a chunk / room dict). tile_ok(gx, gz) -> (gx, gz) or None (outside);
    tpos(gx + .5, gz + .5) -> x, z; height(x, z). Returns how many were placed."""
    n = 0

    def at(o):
        t = tile_ok(o['x'], o['z'])
        if t is None:
            return None
        x, z = tpos(t[0] + 0.5, t[1] + 0.5)
        return [round(x, 2), round(height(x, z), 2), round(z, 2)]

    for o in objects:
        sp = o.get('spriteId', '')
        if sp not in ('SPRITE_MONSTARBALL', 'SPRITE_TREE', 'SPRITE_ROCK', 'SPRITE_BREAKROCK'):
            continue
        p = at(o)
        if p is None:
            continue
        if sp == 'SPRITE_MONSTARBALL':
            iid, nm = resolve(o.get('scriptId'))
            if iid is None:
                skipped.append(nm)
                continue
            out.setdefault('items', []).append({'id': '%s:%s' % (region, o.get('eventFlag') or o.get('scriptId')), 'pos': p,
                                                'item': iid, 'hidden': False, 'model': '%s/shared/item_ball.glb' % region,
                                                'scale': BALL_SCALE, 'lift': BALL_LIFT})
        elif sp == 'SPRITE_TREE':
            ox, oy, oz = TREE_SRC[1]
            out.setdefault('decor', []).append({'file': '%s/shared/cut_tree.glb' % region, 'model': 'iaigiri_tree01', 'pos': p,
                                                'at': [round(p[0] - ox, 2), round(p[1] - oy, 2), round(p[2] - oz, 2)]})
        elif sp == 'SPRITE_ROCK':
            out.setdefault('rocks', []).append({'pos': p, 'rot': 0.0, 'model': '%s/shared/kairiki_rock.glb' % region})
        else:
            out.setdefault('smash', []).append({'pos': p, 'model': '%s/shared/smash_rock.glb' % region, 'own': True,
                                                'scale': SMASH_SCALE, 'lift': SMASH_LIFT})
        n += 1
    for b in bgs:
        if b.get('type') != 2:
            continue
        p = at(b)
        if p is None:
            continue
        iid, nm = resolve(b.get('scriptId'))
        if iid is None:
            skipped.append(nm)
            continue
        out.setdefault('items', []).append({'id': '%s:%s' % (region, b.get('scriptId')), 'pos': p, 'item': iid, 'hidden': True})
        n += 1
    return n


def main():
    """python3 tools/kit/field_objects.py <Let's Go romfs> <out glb>: convert Let's Go's ball object for item balls."""
    import sys
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import la_gfpak
    import swsh_models
    romfs, out = sys.argv[1], sys.argv[2]
    swsh_models.MAX_TEX = 0
    p = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/chara/data/ob/ob0204_00_monsterball.gfpak'))
    print('ok' if swsh_models.convert(None, out, pack=p, stem='ob0204_00', motions={}, bake_uv=True) else 'FAILED')


if __name__ == '__main__':
    main()
