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


def main():
    layout_path = sys.argv[1] if len(sys.argv) > 1 else '/tmp/johto_layout_full.json'
    pk_dir = sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser(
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

    # Plant region-wide trees using fixed tile_class() & building/door keep_out boxes
    replant_cids = [cid for (_, _), (cid, c) in cell_to_cid.items() if c['map'] in REPLANT_TREE_MAPS]
    keep_out = collect_keep_out(pk_dir, replant_cids)
    all_trees = R.plant_trees(keep_out)
    print(f'Planted {len(all_trees)} region-wide trees (keep_out boxes: {len(keep_out)})')

    # Gather ltree material templates
    tree_mat_names = ('tree001_newsha1', 'tree004_sha', 'tree005_sha', 'tree_miki', 'area02_tree2_tree_miki')
    tree_mats = {k: all_mats[k] for k in tree_mat_names if k in all_mats}

    changed_files = []
    rebuilt_count = 0
    replanted_trees = 0

    for (col, row), (cid, cell) in sorted(cell_to_cid.items()):
        if cell['map'] not in REBUILD_MAPS:
            continue
        cdir = os.path.join(johto_dir, cid)
        cj = os.path.join(cdir, 'chunk.json')
        if not os.path.isfile(cj):
            continue
        ch = json.load(open(cj))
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

        # Ensure all ground materials used by ground.glb / ground_r.glb exist in chunk.json
        mats = ch.setdefault('materials', {})
        for m in used_mats:
            if m not in mats and m in R.kit['materials']:
                mats[m] = json.loads(json.dumps(R.kit['materials'][m]))

        # Replant trees for Ecruteak & Route 32
        if cell['map'] in REPLANT_TREE_MAPS:
            gx0, gz0 = (cell['col'] - R.c0) * CR.CELL, (cell['row'] - R.r0) * CR.CELL
            ox0, oz0 = R.tpos(gx0, gz0)
            inst = ch.setdefault('instances', {})
            # Keep non-tree instances (like flowers01.glb)
            new_inst = {k: v for k, v in inst.items() if 'ltree_' not in k}
            added = 0
            for pid, x, z, yaw, sc in all_trees:
                if ox0 <= x < ox0 + CR.CELL and oz0 <= z < oz0 + CR.CELL:
                    rel = f'johto/kit/{pid}.glb'
                    new_inst.setdefault(rel, []).append(
                        [round(x, 2), round(R.height(x, z) - 0.05, 2), round(z, 2), round(yaw, 1), round(sc, 3)]
                    )
                    added += 1
            ch['instances'] = new_inst
            for tm_k, tm_v in tree_mats.items():
                if tm_k not in mats:
                    mats[tm_k] = json.loads(json.dumps(tm_v))
            replanted_trees += added
            print(f'  Replanted {cid}: {added} trees')

        apply_ground_style(cid, mats)
        json.dump(ch, open(cj, 'w'), separators=(',', ':'))
        changed_files.append(f'johto/{cid}/chunk.json')
        rebuilt_count += 1

    # Now apply sunny Pallet-style ground paths (soil05_com / soil11_com) to all other Johto outdoor chunk.jsons
    styled_only = 0
    for entry in sorted(os.listdir(johto_dir)):
        cj = os.path.join(johto_dir, entry, 'chunk.json')
        if not os.path.isfile(cj):
            continue
        rel = f'johto/{entry}/chunk.json'
        if rel in changed_files:
            continue
        ch = json.load(open(cj))
        mats = ch.get('materials', {})
        if apply_ground_style(entry, mats):
            json.dump(ch, open(cj, 'w'), separators=(',', ':'))
            changed_files.append(rel)
            styled_only += 1

    # Save list of changed files for R2 staging/upload
    json.dump(sorted(set(changed_files)), open('/tmp/johto_changed_files.json', 'w'), indent=2)
    print(f'DONE: rebuilt {rebuilt_count} chunks ({replanted_trees} replanted trees), styled {styled_only} additional chunks, total {len(set(changed_files))} changed files -> /tmp/johto_changed_files.json')


if __name__ == '__main__':
    main()
