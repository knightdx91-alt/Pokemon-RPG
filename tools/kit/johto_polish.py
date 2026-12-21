#!/usr/bin/env python3
"""Upgrade Johto outdoor chunks in-place to match HeartGold's maps and Let's Go, Eevee!'s visual style:
- Rebuilds ground.glb (and ground_r.glb where big rock/cliff masses appear) for all 10 Johto towns +
  routes affected by the fixed HeartGold tile_class() (Ecruteak, Goldenrod, Olivine, Violet, Blackthorn,
  Routes 29, 30, 32, 34, 35, 36, 47).
- Plants newly recognized HeartGold trees in Ecruteak (848+ autumn maple tiles) and Route 32 while
  preserving all existing buildings, doors, NPCs, signs, items, wild encounters, and music.
- Applies Let's Go ground materials across all Johto outdoor chunks:
    * Rural towns & routes: Pallet Town sunny sandy paths (soil05_com / soil11_com)
    * Ecruteak City: warm terracotta historic stone bricks (tile01_area06) + autumn maple tree tints
    * Goldenrod City: modern light ashlar city pavers (tile01_01_area03)
    * Violet City & Olivine City: warm golden limestone pavers (tile01_01_area09)
"""
import json
import os
import sys
import types
import numpy as np

# Allow importing compose_region without libooz.so (Glb writer doesn't use Romfs)
sys.modules['sv_trinity'] = types.SimpleNamespace(Romfs=None)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'kit'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import glb_read  # noqa: E402
import compose_region as CR  # noqa: E402

REBUILD_MAPS = {
    'MAP_NEW_BARK', 'MAP_CHERRYGROVE', 'MAP_ROUTE_29',
    'MAP_VIOLET', 'MAP_AZALEA', 'MAP_GOLDENROD', 'MAP_ECRUTEAK',
    'MAP_OLIVINE', 'MAP_CIANWOOD', 'MAP_MAHOGANY', 'MAP_BLACKTHORN',
    'MAP_ROUTE_30', 'MAP_ROUTE_32', 'MAP_ROUTE_34', 'MAP_ROUTE_35',
    'MAP_ROUTE_36', 'MAP_ROUTE_47',
}

REPLANT_TREE_MAPS = {'MAP_ECRUTEAK', 'MAP_ROUTE_32'}

# City-specific Let's Go ground paver textures (applied to grass01_com_soil01_com GroundTex01/02)
CITY_GROUND = {
    'ecruteak': ('tile01_area06', 'tile01_area06'),          # warm terracotta historic brick avenues
    'goldenrod': ('tile01_01_area03', 'tile01_01_area03'),   # modern light ashlar stone streets
    'violet': ('tile01_01_area09', 'tile01_01_area09'),      # warm limestone temple plaza pavers
    'olivine': ('tile01_01_area09', 'tile01_01_area09'),     # warm limestone harbor plaza pavers
}
RURAL_GROUND = ('soil05_com', 'soil11_com')                  # Pallet Town sunny sandy cream-beige path

# Ecruteak autumn maple / golden-ginkgo canopy tints (multiplied in lge_field.gdshader mode 3)
ECRUTEAK_TREE_COLORS = {
    'tree001_newsha1': [1.68, 0.56, 0.22, 1.0],   # vibrant autumn maple crimson-orange
    'tree004_sha':     [1.55, 0.94, 0.24, 1.0],   # warm golden-amber autumn foliage
    'tree005_sha':     [1.48, 0.48, 0.20, 1.0],   # deep burnt-sienna maple
}


def synth_kit(pk_dir, synth_dir):
    """Build a minimal kit/index.json from existing johto/kit/*.glb and johto/*/chunk.json materials."""
    kit_out = os.path.join(synth_dir, 'kit')
    os.makedirs(kit_out, exist_ok=True)
    johto_dir = os.path.join(pk_dir, 'johto')
    kit_src = os.path.join(johto_dir, 'kit')

    # Gather all materials across existing johto chunks
    mats = {}
    for entry in sorted(os.listdir(johto_dir)):
        cj = os.path.join(johto_dir, entry, 'chunk.json')
        if not os.path.isfile(cj):
            continue
        d = json.load(open(cj))
        for k, v in d.get('materials', {}).items():
            if k not in mats:
                mats[k] = v

    # Ensure sea_com_shore exists if sea_com exists
    if 'sea_com' in mats and 'sea_com_shore' not in mats:
        mats['sea_com_shore'] = dict(mats['sea_com'], shore=True)

    # Measure all ltree GLBs so plant_trees() gets exact widths & heights
    pieces = []
    for fn in sorted(os.listdir(kit_src)):
        if not fn.endswith('.glb'):
            continue
        pid = fn[:-4]
        src = os.path.join(kit_src, fn)
        dst = os.path.join(kit_out, fn)
        if not os.path.exists(dst):
            os.symlink(src, dst)
        if pid.startswith('ltree_'):
            prims = glb_read.load(src)
            pts = np.concatenate([pr['POSITION'] for pr in prims.values() if len(pr['POSITION'])], axis=0)
            sz = (pts.max(axis=0) - pts.min(axis=0)).tolist()
            pieces.append({'id': pid, 'kind': 'ltree', 'glb': 'kit/' + fn, 'size': [round(x, 3) for x in sz]})

    json.dump({'pieces': pieces, 'materials': mats}, open(os.path.join(kit_out, 'index.json'), 'w'))
    return mats


def chunk_prefix(cid):
    parts = cid.split('_')
    return '_'.join(parts[:-2]) if len(parts) >= 3 else cid


def apply_ground_style(cid, mats):
    """Apply city-specific pavers or Pallet-style sunny sandy paths to grass01_com_soil01_com."""
    changed = False
    if 'grass01_com_soil01_com' in mats:
        m = json.loads(json.dumps(mats['grass01_com_soil01_com']))
        pref = chunk_prefix(cid)
        t1, t2 = CITY_GROUND.get(pref, RURAL_GROUND)
        tex = m.setdefault('tex', {})
        if tex.get('GroundTex01') != t1 or tex.get('GroundTex02') != t2:
            tex['GroundTex01'] = t1
            tex['GroundTex02'] = t2
            mats['grass01_com_soil01_com'] = m
            changed = True
    # Ecruteak autumn maple tree tinting
    if chunk_prefix(cid) == 'ecruteak':
        for tmat, col in ECRUTEAK_TREE_COLORS.items():
            if tmat in mats:
                m = json.loads(json.dumps(mats[tmat]))
                cols = m.setdefault('colors', {})
                if cols.get('Color01') != col:
                    cols['Color01'] = col
                    mats[tmat] = m
                    changed = True
    return changed


def collect_keep_out(pk_dir, cids):
    """Build keep_out boxes [(x0, z0, x1, z1)] around existing buildings and doors."""
    johto_dir = os.path.join(pk_dir, 'johto')
    kit_src = os.path.join(johto_dir, 'kit')
    size_cache = {}

    def piece_size(rel):
        if rel not in size_cache:
            p = os.path.join(pk_dir, rel)
            if os.path.isfile(p):
                prims = glb_read.load(p)
                pts = np.concatenate([pr['POSITION'] for pr in prims.values() if len(pr['POSITION'])], axis=0)
                size_cache[rel] = (pts.max(axis=0) - pts.min(axis=0)).tolist()
            else:
                size_cache[rel] = [4.0, 4.0, 4.0]
        return size_cache[rel]

    boxes = []
    for cid in cids:
        cj = os.path.join(johto_dir, cid, 'chunk.json')
        if not os.path.isfile(cj):
            continue
        ch = json.load(open(cj))
        for d in ch.get('decor', []):
            mdl = d.get('model', '')
            if any(w in mdl for w in ('fence', 'signboard', 'bench', 'flower')):
                continue
            at = d.get('at')
            if not at:
                continue
            sz = piece_size(d['file'])
            sc = float(d.get('scale', 1.0))
            rot = float(d.get('rot', 0.0)) % 180.0
            hw = (sz[2] if rot == 90.0 else sz[0]) * sc * 0.5 + 0.8
            hd = (sz[0] if rot == 90.0 else sz[2]) * sc * 0.5 + 0.8
            boxes.append((at[0] - hw, at[2] - hd, at[0] + hw, at[2] + hd))
        for dr in ch.get('doors', []):
            pos = dr.get('pos')
            if pos:
                boxes.append((pos[0] - 2.0, pos[2] - 2.0, pos[0] + 2.0, pos[2] + 2.0))
    return boxes


def rebuild_walk_grid(R, cell, ch, pk_dir, size_cache):
    """Rebuild a chunk's walk grid from actual terrain + actual placed decor (no phantom HGSS invisible walls)."""
    import base64
    import math
    import zlib
    gx0, gz0 = (cell['col'] - R.c0) * CR.CELL, (cell['row'] - R.r0) * CR.CELL
    ox_, oz_ = R.tpos(gx0, gz0)
    n = int(CR.CELL / CR.WALK_CELL)
    sub = int(1 / CR.WALK_CELL)
    walk = np.zeros((n, n), np.uint8)
    hgt = np.zeros((n, n), np.float16)

    for j in range(CR.CELL):
        for k in range(CR.CELL):
            J, K = gz0 + j, gx0 + k
            if np.isnan(R.h[J, K]):
                continue
            b, cl = R.beh[J, K], R.cls[J, K]
            v = 1
            if 'SHALLOW' in b:
                v = 1
            elif cl == 'water' or 'WATER' in b or 'SEA' in b or 'POND' in b:
                v = 3
            elif b in CR.LEDGE_DIR:
                v = CR.LEDGE_DIR[b]
            elif 'ROCK_CLIMB' in b:
                v = 10
            elif 'JUMP' in b:
                v = 2
            elif cl == 'tree' or cl == 'cliff':
                v = 0
            elif R.block[J, K] and cl not in ('path', 'grass', 'sand'):
                v = 0
            walk[j * sub:(j + 1) * sub, k * sub:(k + 1) * sub] = v
            x0, z0 = R.tpos(K, J)
            for a2 in range(sub):
                for b2 in range(sub):
                    px_, pz_ = x0 + (b2 + 0.5) * CR.WALK_CELL, z0 + (a2 + 0.5) * CR.WALK_CELL
                    hgt[j * sub + a2, k * sub + b2] = R.height(px_, pz_)
                    if v == 1 and R.band[J, K] and R.under_water(px_, pz_):
                        walk[j * sub + a2, k * sub + b2] = 3

    # Block actual placed solid decor (buildings, fences, benches, yachts) using their real GLB footprints
    def piece_size(rel):
        if rel not in size_cache:
            p = os.path.join(pk_dir, rel)
            if os.path.isfile(p):
                prims = glb_read.load(p)
                pts = np.concatenate([pr['POSITION'] for pr in prims.values() if len(pr['POSITION'])], axis=0)
                size_cache[rel] = (pts.max(axis=0) - pts.min(axis=0)).tolist()
            else:
                size_cache[rel] = [1.0, 1.0, 1.0]
        return size_cache[rel]

    for d in ch.get('decor', []):
        at = d.get('at')
        if not at:
            continue
        mdl = d.get('model', '')
        if 'flower' in mdl or mdl.startswith('door_'):
            continue
        sz = piece_size(d['file'])
        sc = float(d.get('scale', 1.0))
        # Slight inset (-0.15 m) on buildings so narrow walkways beside eaves stay passable
        pad = -0.15 if max(sz[0], sz[2]) * sc >= 2.5 else -0.05
        hx = max(0.25, sz[0] * sc * 0.5 + pad)
        hz = max(0.25, sz[2] * sc * 0.5 + pad)
        a = math.radians(float(d.get('rot', 0.0)))
        ca, sa = math.cos(a), math.sin(a)
        bx, bz = float(at[0]), float(at[2])
        rad = math.hypot(hx, hz) + 0.25
        i0 = max(0, int((bx - rad - ox_) / CR.WALK_CELL))
        i1 = min(n, int((bx + rad - ox_) / CR.WALK_CELL) + 1)
        j0 = max(0, int((bz - rad - oz_) / CR.WALK_CELL))
        j1 = min(n, int((bz + rad - oz_) / CR.WALK_CELL) + 1)
        for j2 in range(j0, j1):
            z = oz_ + (j2 + 0.5) * CR.WALK_CELL - bz
            for i2 in range(i0, i1):
                if walk[j2, i2] != 1:
                    continue
                x = ox_ + (i2 + 0.5) * CR.WALK_CELL - bx
                lx, lz = x * ca - z * sa, x * sa + z * ca
                if abs(lx) <= hx and abs(lz) <= hz:
                    walk[j2, i2] = 0

    # Always keep the approach tile directly in front of every door walkable
    for dr in ch.get('doors', []):
        pos = dr.get('pos')
        if not pos:
            continue
        dx, dz = float(pos[0]), float(pos[2])
        for oxi in (-0.35, 0.0, 0.35):
            for ozi in (-0.35, 0.0, 0.35):
                i2 = int((dx + oxi - ox_) / CR.WALK_CELL)
                j2 = int((dz + ozi - oz_) / CR.WALK_CELL)
                if 0 <= i2 < n and 0 <= j2 < n and walk[j2, i2] == 0:
                    walk[j2, i2] = 1

    b64z = lambda arr: base64.b64encode(zlib.compress(arr.tobytes(), 9)).decode('ascii')
    return {'origin': [ox_, oz_], 'cell': CR.WALK_CELL, 'w': n, 'h': n, 'walk': b64z(walk), 'height': b64z(hgt)}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    trees_only = '--trees-only' in sys.argv[1:]
    mountains_only = '--mountains-only' in sys.argv[1:]
    walk_only = '--walk-only' in sys.argv[1:]
    layout_path = args[0] if len(args) > 0 else '/tmp/johto_layout_full.json'
    pk_dir = args[1] if len(args) > 1 else os.path.expanduser(
        "~/.local/share/godot/app_userdata/The Wayfarer's Road/pk/v1"
    )
    synth_dir = '/tmp/johto_kit_synth'

    all_mats = synth_kit(pk_dir, synth_dir)
    R = CR.Region(layout_path, synth_dir, pk_dir, 'johto')

    johto_dir = os.path.join(pk_dir, 'johto')
    idx = json.load(open(os.path.join(johto_dir, 'index.json')))
    existing_cids = set(idx['chunks'].keys())

    # Map (col, row) -> cid from layout cells matching existing chunks
    cell_to_cid = {}
    for cell in R.L['cells']:
        mname = cell['map']
        base = 'edge' if mname == 'MAP_EVERYWHERE' else mname[4:].lower()
        cid = '%s_%d_%d' % (base, cell['col'], cell['row'])
        if cid in existing_cids:
            cell_to_cid[(cell['col'], cell['row'])] = (cid, cell)

    trees_by_cell = {}
    if not mountains_only and not walk_only:
        all_cids = [cid for (_, _), (cid, _) in cell_to_cid.items()]
        keep_out = collect_keep_out(pk_dir, all_cids)
        all_trees = R.plant_trees(keep_out)
        print(f'Planted {len(all_trees)} region-wide trees (keep_out boxes: {len(keep_out)})')
        for pid, x, z, yaw, sc in all_trees:
            gx, gz = x + R.ox, z + R.oz
            col = int(np.floor(gx / CR.CELL)) + R.c0
            row = int(np.floor(gz / CR.CELL)) + R.r0
            trees_by_cell.setdefault((col, row), []).append((pid, x, z, yaw, sc))
    elif mountains_only:
        import scipy.ndimage as nd
        lab, nl = nd.label(R.cls == 'cliff')
        size = np.bincount(lab.ravel(), minlength=nl + 1)
        size[0] = 0
        R._mtn_only = (size[lab] >= R.BIG_ROCK) & ~np.isnan(R.h)

    # Gather ltree material templates
    tree_mat_names = ('tree001_newsha1', 'tree004_sha', 'tree005_sha', 'tree_miki', 'area02_tree2_tree_miki')
    tree_mats = {k: all_mats[k] for k in tree_mat_names if k in all_mats}

    changed_files = []
    rebuilt_count = 0
    replanted_chunks = 0
    replanted_trees = 0
    walk_rebuilt = 0
    size_cache = {}

    for (col, row), (cid, cell) in sorted(cell_to_cid.items()):
        cdir = os.path.join(johto_dir, cid)
        cj = os.path.join(cdir, 'chunk.json')
        if not os.path.isfile(cj):
            continue
        if mountains_only:
            gx0_, gz0_ = (cell['col'] - R.c0) * CR.CELL, (cell['row'] - R.r0) * CR.CELL
            if not R._mtn_only[gz0_:gz0_ + CR.CELL, gx0_:gx0_ + CR.CELL].any():
                continue
        ch = json.load(open(cj))
        mats = ch.setdefault('materials', {})
        dirty = False

        if walk_only:
            new_walk = rebuild_walk_grid(R, cell, ch, pk_dir, size_cache)
            if new_walk.get('walk') != ch.get('walk', {}).get('walk'):
                ch['walk'] = new_walk
                walk_rebuilt += 1
                dirty = True

        if not walk_only and (mountains_only or (not trees_only and cell['map'] in REBUILD_MAPS)):
            gpath = os.path.join(cdir, 'ground.glb')
            rpath = os.path.join(cdir, 'ground_r.glb')
            if os.path.isfile(rpath):
                os.remove(rpath)

            used_mats = R.ground(cell, gpath)
            changed_files.append(f'johto/{cid}/ground.glb')

            pieces = [{'file': f'johto/{cid}/ground.glb'}]
            if os.path.isfile(rpath):
                pieces.append({'file': f'johto/{cid}/ground_r.glb'})
                changed_files.append(f'johto/{cid}/ground_r.glb')
            ch['pieces'] = pieces

            for m in used_mats:
                if m not in mats and m in R.kit['materials']:
                    mats[m] = json.loads(json.dumps(R.kit['materials'][m]))
            rebuilt_count += 1
            dirty = True

        # Replant trees for ALL chunks in --trees-only mode, or target maps in full mode
        if not mountains_only and not walk_only and (trees_only or cell['map'] in REPLANT_TREE_MAPS):
            inst = ch.setdefault('instances', {})
            old_tree_inst = {k: v for k, v in inst.items() if 'ltree_' in k}
            new_inst = {k: v for k, v in inst.items() if 'ltree_' not in k}
            added = 0
            for pid, x, z, yaw, sc in trees_by_cell.get((col, row), []):
                rel = f'johto/kit/{pid}.glb'
                new_inst.setdefault(rel, []).append(
                    [round(x, 2), round(R.height(x, z) - 0.05, 2), round(z, 2), round(yaw, 1), round(sc, 3)]
                )
                added += 1
            new_tree_inst = {k: v for k, v in new_inst.items() if 'ltree_' in k}
            if new_tree_inst != old_tree_inst:
                ch['instances'] = new_inst
                if added > 0:
                    for tm_k, tm_v in tree_mats.items():
                        if tm_k not in mats:
                            mats[tm_k] = json.loads(json.dumps(tm_v))
                replanted_chunks += 1
                replanted_trees += added
                dirty = True

        if apply_ground_style(cid, mats):
            dirty = True

        if dirty:
            json.dump(ch, open(cj, 'w'), separators=(',', ':'))
            changed_files.append(f'johto/{cid}/chunk.json')

    # Save list of changed files for R2 staging/upload
    json.dump(sorted(set(changed_files)), open('/tmp/johto_changed_files.json', 'w'), indent=2)
    print(f'DONE: rebuilt {rebuilt_count} ground chunks, replanted {replanted_chunks} chunks ({replanted_trees} trees), total {len(set(changed_files))} changed files -> /tmp/johto_changed_files.json')


if __name__ == '__main__':
    main()
