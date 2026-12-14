#!/usr/bin/env python3
"""Region kit, part 1: the Let's Go Eevee kit library. Cuts the reusable pieces out of Let's Go's own town and route
models once and lists them in one index, so a region from another game's layout (tools/kit/compose_region.py) is built
from Let's Go's art.

    python3 tools/kit/kit_lge.py <Let's Go romfs> <assets out (pokemon/assets/v1)>
      -> <out>/kit/<id>.glb (each piece moved to its own origin: footprint centre, ground level) + <out>/kit/index.json

How the pieces are found (all from the files, nothing drawn by us): a Let's Go piece model (bin/archive/field/<area>/
<piece>.gfpak, member 0, GFBMDL) names its parts as bone subtrees: `<piece>_obj` holds the buildings (bldg_pc, bldg_shop,
bldg_gym, bldg_minka*, house, Pallet's masaratown_house_*, gates combldg_gate*; a 'house' wider than 9 m is a
whole street baked into one subtree and is skipped), lamps, benches, fences, flower beds;
`<piece>_haichi` holds the trees (tree001...), grass tufts and signs. A subtree = the bone and everything under it; its
groups (meshes) are written with lge_field.Writer.model(bones=...). Kinds by name (KINDS below). A building's door spot
is the door placement (placement.gfpak zone section 4) inside its footprint, relative to the piece's origin.

index.json = {pieces: [{id, kind, src, glb, size [w, h, d] m, door [x, z] | null, door_model}], materials: {name: the
material record pk_field reads (Writer.mats)}}. Ground materials (FieldGround / Cliff / Water shaders, by name) are listed
in `ground` for the composer.
"""
import json
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import la_gfpak            # noqa: E402
import sv_fb               # noqa: E402
import lge_field as F      # noqa: E402
import lge_kanto_towns as T    # noqa: E402

# kind by subtree name (first match wins); only named (not hashed) bones are considered
KINDS = [
    ('pc', r'^(bldg_pc|road\d+.*bldg_pc)'),
    ('mart', r'^bldg_shop'),
    ('gym', r'^bldg_gym'),
    ('lab', r'house_labo$'),
    ('house', r'^(bldg_minka|bldg_nibi_minka|masaratown_house_house\d|house$)'),
    ('gate', r'(combldg_gate0\d$|_build0\d$|combldg_cave_gate0\d$)'),
    ('tree', r'^tree0*\d+$'),
    ('lamp', r'^(lamp\d*|light0\d+_\d+|streetlight\d*)$'),
    ('bench', r'^(bench0?1|benchi(_1)?|bench005_00)$'),
    ('sign', r'^signboard0\d$|^signboard_town$'),
    ('fence', r'^fence0\d+$'),
    ('flowers', r'^(kadan\d*|flower_bed|kadan005_00)$'),
]
BUILDINGS = ('pc', 'mart', 'gym', 'lab', 'house', 'gate')


HEX = re.compile(r'^[0-9a-f]{16,}$')
GROUND_SHADERS = ('FieldGround', 'Cliff', 'Rock', 'Water', 'Sea')


def subtree(par, root):
    kids = {}
    for i, p in enumerate(par):
        kids.setdefault(p, []).append(i)
    out, todo = set(), [root]
    while todo:
        i = todo.pop()
        if i in out:
            continue
        out.add(i)
        todo += kids.get(i, [])
    return out


def main():
    romfs, out = sys.argv[1], sys.argv[2]
    kd = os.path.join(out, 'kit')
    os.makedirs(kd, exist_ok=True)
    W = F.Writer(out)
    zt = F.zone_table(romfs)
    pieces, materials, ground = [], {}, {}
    seen_ids = set()
    base = os.path.join(romfs, 'bin/archive/field')
    bm = la_gfpak.Pack(os.path.join(base, 'buildmodel.gfpak'))
    for area in sorted(d for d in os.listdir(base) if re.match(r'area\d\d$', d)):
        area_tex = F.textures_from(la_gfpak.Pack(os.path.join(base, area + '.gfpak')))
        for fn in sorted(os.listdir(os.path.join(base, area))):
            if not fn.endswith('.gfpak'):
                continue
            piece = fn[:-6]
            if os.environ.get('KIT_ONLY') and not re.search(os.environ['KIT_ONLY'], piece):
                continue
            pk = la_gfpak.Pack(os.path.join(base, area, fn))
            texs = dict(area_tex)
            texs.update(F.textures_from(pk))
            r = sv_fb.root(pk.data(0))
            bones = r.vec_table(9)
            names = [b.string(0) or '' for b in bones]
            par = [b.scalar(2, 'i', -1) for b in bones]
            z = zt.get('bin/field/model/%s/%s_zone.gfbcol' % (area, piece))
            doors = []
            if z is not None:
                for e in T.vec(z, 4):
                    pos, rot = T.transform(e)
                    ss = T.find_strings(e)
                    doors.append(([pos[0] * F.CM, pos[2] * F.CM], next((s for s in ss if s.endswith('.gfbmdl')), None)))
            # every ground-ish material of the piece, for the composer's ground
            W.mats = {}
            tmp = os.path.join(kd, '_probe.glb')
            W.model(pk.data(0), texs, tmp)
            for n, m in W.mats.items():
                materials.setdefault(n, m)
                if any(m['shader'].startswith(g) for g in GROUND_SHADERS):
                    ground.setdefault(n, {'shader': m['shader'], 'src': piece})
            taken = set()
            gb = F.group_bounds(pk.data(0))
            ground_groups = F.ground_groups(pk.data(0), GROUND_SHADERS)
            # bones that belong to some kind's subtree (a tree, a lamp, another building): never pulled into a building
            claimed, claimed_small = set(), set()
            for i, n in enumerate(names):
                k_ = next((k for k, rx in KINDS if re.search(rx, n)), None) if not HEX.match(n) else None
                if k_:
                    claimed |= subtree(par, i)
                    if k_ not in BUILDINGS:
                        claimed_small |= subtree(par, i)
            for i, n in enumerate(names):
                if HEX.match(n) or i in taken:
                    continue
                kind = next((k for k, rx in KINDS if re.search(rx, n)), None)
                if not kind:
                    continue
                sub = subtree(par, i)
                if sub & taken:
                    continue
                pid = '%s_%s' % (piece.replace('_00', ''), n)
                if pid in seen_ids:
                    continue
                W.mats = {}
                if not W.model(pk.data(0), texs, tmp, bones=sub):
                    continue
                lo, hi = F.model_bounds(tmp)
                if kind == 'house' and max(hi[0] - lo[0], hi[2] - lo[2]) > 9.0:
                    continue        # a whole street in one subtree: its named children (if any) are taken instead
                gsel = None
                if kind in BUILDINGS:
                    # the WHOLE building: its subtree's groups + every other group standing inside its footprint (Let's
                    # Go hangs upper floors / roofs / signs of one house on other bones: cut by bone alone they were left
                    # out or came from elsewhere, owner's shots of 0.1.15)
                    gsel = set()
                    for gi, bi, glo, ghi in gb:
                        mid = (glo + ghi) / 2
                        inside = (lo[0] - 0.3 <= mid[0] <= hi[0] + 0.3 and lo[2] - 0.3 <= mid[2] <= hi[2] + 0.3 and
                                  ghi[0] - glo[0] <= hi[0] - lo[0] + 0.6 and ghi[2] - glo[2] <= hi[2] - lo[2] + 0.6 and
                                  glo[1] >= lo[1] - 0.5 and glo[1] <= hi[1] + 3.0)
                        # a group wholly inside this footprint belongs to it even when another building's bones carry
                        # it (Pallet's two-storey house: its middle band hangs on a neighbour's bone)
                        whole = (glo[0] >= lo[0] - 0.3 and ghi[0] <= hi[0] + 0.3 and glo[2] >= lo[2] - 0.3
                                 and ghi[2] <= hi[2] + 0.3 and glo[1] >= lo[1] - 0.5)
                        if bi in sub or (inside and bi not in claimed) or (whole and bi not in claimed_small
                                                                             and gi not in ground_groups):
                            gsel.add(gi)
                    # groups spanning several buildings (a street's trims and roof bands in one mesh: the two-storey
                    # house's middle band, owner's 0.1.15 shots) are cut to this footprint, above its base
                    big = set()
                    for gi, bi, glo, ghi in gb:
                        if gi in gsel or bi in claimed or gi in ground_groups:
                            continue
                        if (glo[0] < hi[0] and ghi[0] > lo[0] and glo[2] < hi[2] and ghi[2] > lo[2]
                                and ghi[1] > lo[1] + 0.3 and glo[1] < hi[1]):
                            big.add(gi)
                    clip = (lo[0] - 0.05, lo[2] - 0.05, hi[0] + 0.05, hi[2] + 0.05, lo[1] + 0.15)
                    gsel |= big
                    W.mats = {}
                    W.model(pk.data(0), texs, tmp, groups=gsel, clip=clip, clip_groups=big)
                    lo, hi = F.model_bounds(tmp)
                c = np.array([(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2])
                glb = 'kit/%s.glb' % pid
                W.mats = {}
                if gsel is not None:
                    W.model(pk.data(0), texs, os.path.join(out, glb), groups=gsel, shift=-c, clip=clip, clip_groups=big)
                else:
                    W.model(pk.data(0), texs, os.path.join(out, glb), bones=sub, shift=-c)
                for mn, m in W.mats.items():
                    materials.setdefault(mn, m)
                size = [round(float(x), 2) for x in (hi - lo)]
                door, door_model = None, None
                if kind in ('pc', 'mart', 'gym', 'lab', 'house', 'gate'):
                    for (dx, dz), dm in doors:
                        if lo[0] - 0.6 <= dx <= hi[0] + 0.6 and lo[2] - 0.6 <= dz <= hi[2] + 1.2:
                            door, door_model = [round(dx - c[0], 2), round(dz - c[2], 2)], dm
                            break
                pieces.append({'id': pid, 'kind': kind, 'src': '%s/%s' % (area, piece), 'bone': n, 'glb': glb,
                               'size': size, 'door': door, 'door_model': door_model})
                seen_ids.add(pid)
                taken |= sub
            print(piece, sum(1 for p in pieces if p['src'].endswith(piece)), 'pieces')
    if os.path.exists(os.path.join(kd, '_probe.glb')):
        os.remove(os.path.join(kd, '_probe.glb'))
    json.dump({'pieces': pieces, 'materials': materials, 'ground': ground}, open(os.path.join(kd, 'index.json'), 'w'),
              indent=0, separators=(',', ':'))
    from collections import Counter
    print(len(pieces), 'pieces', dict(Counter(p['kind'] for p in pieces)), len(ground), 'ground materials')


def doors(romfs, out):
    """--doors: each building's Let's Go door model (placement section 4) as its own kit piece at its own origin
    (kit/door_<name>.glb); index pieces get `door_glb`. The composer places it at the building's door spot."""
    W = F.Writer(out)
    bm = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/field/buildmodel.gfpak'))
    bm_tex = F.textures_from(bm)
    ip = os.path.join(out, 'kit', 'index.json')
    idx = json.load(open(ip))
    done = {}
    for p in idx['pieces']:
        dm = p.get('door_model')
        if not dm:
            continue
        if dm not in done:
            glb = 'kit/door_%s.glb' % os.path.basename(dm)[:-7]
            W.mats = {}
            done[dm] = glb if W.model(bm.file(dm), bm_tex, os.path.join(out, glb)) else None
            for mn, m in W.mats.items():
                idx['materials'].setdefault(mn, m)
        p['door_glb'] = done[dm]
    json.dump(idx, open(ip, 'w'), indent=0, separators=(',', ':'))
    print(len(done), 'door models')


TREE_MATS = ('tree001_newsha', 'tree002_newsha', 'tree006_sha', 'tree004_sha', 'tree005_sha')


def not_tree(name, shader):
    """Materials a single-tree piece leaves out: everything but the canopy and the trunk (the cut box
    also catches the map's ground, cliffs, fences and grass cards around the tree)."""
    return not ('Tree' in shader or name.endswith('miki'))


def single_trees(romfs, out, pieces=('area02/town001_00', 'area02/road001_00', 'area02/road002_1_00', 'area03/road002_2_00')):
    """--trees: Let's Go's trees one by one (its towns and routes draw them as rows in one mesh): the canopy triangles of
    each tree material clustered by position (linked within 1.0 m), the isolated ones (no other canopy within 1.5 m of
    the box) cut out with everything standing in that box (trunk, canopy, drop shadow), at their own size -> kit/
    ltree_<mat>_<k>.glb + index pieces kind 'ltree' with size."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import glb_read
    W = F.Writer(out)
    ip = os.path.join(out, 'kit', 'index.json')
    idx = json.load(open(ip))
    idx['pieces'] = [p for p in idx['pieces'] if p['kind'] != 'ltree']
    base = os.path.join(romfs, 'bin/archive/field')
    tmp = os.path.join(out, 'kit', '_whole.glb')
    count = {}
    for pc in pieces:
        area, piece = pc.split('/')
        pk = la_gfpak.Pack(os.path.join(base, area, piece + '.gfpak'))
        texs = F.textures_from(la_gfpak.Pack(os.path.join(base, area + '.gfpak')))
        texs.update(F.textures_from(pk))
        W.mats = {}
        W.model(pk.data(0), texs, tmp)
        for mn, m in W.mats.items():
            idx['materials'].setdefault(mn, m)
        prims = glb_read.load(tmp)
        canopy = []          # (material, centroid xz, y top)
        for pr in prims.values():
            mat = pr['mat'] or ''
            if not mat.startswith(TREE_MATS):
                continue
            P = pr['POSITION']
            T = pr['IDX'].reshape(-1, 3)
            for c, top in zip(P[T].mean(1), P[T][:, :, 1].max(1)):
                canopy.append((mat, c[0], c[2], top))
        if not canopy:
            continue
        # trees in fused rows: one per trunk (area02_tree2_tree_miki pieces), cut to the box halfway to the next trunk
        trunks = []
        for pr in prims.values():
            if (pr['mat'] or '').endswith('tree_miki'):
                P = pr['POSITION']
                T = pr['IDX'].reshape(-1, 3)
                trunks.append(P[T].mean(1)[:, [0, 2]])
        tr = np.concatenate(trunks) if trunks else np.zeros((0, 2))
        cent = []
        used = np.zeros(len(tr), bool)
        for i in range(len(tr)):
            if used[i]:
                continue
            m = np.linalg.norm(tr - tr[i], axis=1) < 0.6
            used |= m
            cent.append(tr[m].mean(0))
        cent = np.array(cent) if cent else np.zeros((0, 2))
        cpts = np.array([[c[1], c[2]] for c in canopy])
        cmat = np.array([c[0] for c in canopy])
        for ci, c in enumerate(cent):
            d = np.linalg.norm(cent - c, axis=1)
            d[ci] = 1e9
            r = min(3.0, 0.5 * d.min())
            if r < 1.6:
                continue
            near = np.linalg.norm(cpts - c, axis=1) < r
            if near.sum() < 50:
                continue
            ms = list(cmat[near])
            mat = max(set(ms), key=ms.count)
            key = mat.split('_')[0]
            n = count.get(key, 0)
            if n >= 3:
                continue
            count[key] = n + 1
            box = (c[0] - r, c[1] - r, c[0] + r, c[1] + r)
            W.mats = {}
            W.model(pk.data(0), texs, tmp, clip=box, skip_shaders=not_tree)
            lo, hi = F.model_bounds(tmp)
            pid = 'ltree_%s_%d' % (key, n)
            glb = 'kit/%s.glb' % pid
            W.mats = {}
            W.model(pk.data(0), texs, os.path.join(out, glb), clip=box, shift=[-c[0], -lo[1], -c[1]],
                    skip_shaders=lambda nm, sh, mat=mat: not (nm == mat or nm.endswith('miki')))
            for mn, m_ in W.mats.items():
                idx['materials'].setdefault(mn, m_)
            idx['pieces'].append({'id': pid, 'kind': 'ltree', 'src': pc, 'bone': None, 'glb': glb, 'r': round(float(r), 2),
                                  'size': [round(float(x), 2) for x in (hi - lo)], 'door': None, 'door_model': None})
            print(pid, pc, 'trunk', [round(float(x), 2) for x in (hi - lo)])
        pts = np.array([[c[1], c[2]] for c in canopy])
        # link clustering on a 0.5 m grid
        lab = -np.ones(len(pts), int)
        cell = {}
        for i, (x, z) in enumerate(pts):
            cell.setdefault((int(x // 1.0), int(z // 1.0)), []).append(i)
        k = 0
        for i in range(len(pts)):
            if lab[i] >= 0:
                continue
            lab[i] = k
            stack = [i]
            while stack:
                j = stack.pop()
                cx, cz = int(pts[j][0] // 1.0), int(pts[j][1] // 1.0)
                for dx in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        for q in cell.get((cx + dx, cz + dz), []):
                            if lab[q] < 0 and abs(pts[q][0] - pts[j][0]) < 1.0 and abs(pts[q][1] - pts[j][1]) < 1.0:
                                lab[q] = k
                                stack.append(q)
            k += 1
        boxes = []
        for c in range(k):
            sel = pts[lab == c]
            if len(sel) < 30:
                continue
            mats = [canopy[i][0] for i in np.nonzero(lab == c)[0]]
            boxes.append((sel.min(0), sel.max(0), max(set(mats), key=mats.count)))
        for b0, b1, mat in boxes:
            w = b1 - b0
            if w.max() > 7.0 or w.min() < 1.0:
                continue                  # a fused row, or a sliver
            near = any(not (o0 is b0) and o1[0] > b0[0] - 1.5 and o0[0] < b1[0] + 1.5 and o1[1] > b0[1] - 1.5 and o0[1] < b1[1] + 1.5
                       for o0, o1, _ in boxes if o0 is not b0)
            if near:
                continue
            key = mat.split('_')[0]
            n = count.get(key, 0)
            if n >= 3:
                continue
            count[key] = n + 1
            cx, cz = (b0 + b1) / 2
            box = (b0[0] - 0.3, b0[1] - 0.3, b1[0] + 0.3, b1[1] + 0.3)
            W.mats = {}
            W.model(pk.data(0), texs, tmp, clip=box, skip_shaders=not_tree)
            lo, hi = F.model_bounds(tmp)
            pid = 'ltree_%s_%d' % (key, n)
            glb = 'kit/%s.glb' % pid
            W.mats = {}
            W.model(pk.data(0), texs, os.path.join(out, glb), clip=box, shift=[-cx, -lo[1], -cz],
                    skip_shaders=lambda nm, sh, mat=mat: not (nm == mat or nm.endswith('miki')))
            for mn, m in W.mats.items():
                idx['materials'].setdefault(mn, m)
            idx['pieces'].append({'id': pid, 'kind': 'ltree', 'src': pc, 'bone': None, 'glb': glb,
                                  'size': [round(float(x), 2) for x in (hi - lo)], 'door': None, 'door_model': None})
            print(pid, pc, [round(float(x), 2) for x in (hi - lo)])
    if os.path.exists(tmp):
        os.remove(tmp)
    json.dump(idx, open(ip, 'w'), indent=0, separators=(',', ':'))


def furniture(romfs, out):
    """Let's Go's room furniture as kit pieces (kind 'furniture'): every bone named bm_<thing>_<n> in every Let's Go room
    model (bin/field/model/<room>/<room>*_00.gfbmdl, textures from bin/archive/field/<room>.gfpak) cut with its subtree, the
    first of each thing kept, moved to its own origin (bottom middle). Appended to kit/index.json."""
    import glob
    kd = os.path.join(out, 'kit')
    idx = json.load(open(os.path.join(kd, 'index.json')))
    have = {p['id'] for p in idx['pieces']}
    W = F.Writer(out)
    n_new = 0
    for path in sorted(glob.glob(os.path.join(romfs, 'bin/field/model', '[tr]*', '*_00.gfbmdl'))):
        room = os.path.basename(os.path.dirname(path))
        pk_path = os.path.join(romfs, 'bin/archive/field', room + '.gfpak')
        if not os.path.isfile(pk_path):
            continue
        texs = F.textures_from(la_gfpak.Pack(pk_path))
        data = open(path, 'rb').read()
        r = sv_fb.root(data)
        bones = r.vec_table(9)
        names = [b.string(0) or '' for b in bones]
        par = [b.scalar(2, 'i', -1) for b in bones]
        tmp = os.path.join(kd, '_probe.glb')
        for i, nm in enumerate(names):
            mm = re.match(r'^(bm_[a-z]+\d*)(_\d+)?$', nm)
            if not mm:
                continue
            pid = 'furn_' + mm.group(1)[3:]
            if pid in have:
                continue
            sub = subtree(par, i)
            W.mats = {}
            if not W.model(data, texs, tmp, bones=sub):
                continue
            lo, hi = F.model_bounds(tmp)
            if max(hi[0] - lo[0], hi[2] - lo[2]) > 6.0 or (hi - lo).max() < 0.05:
                continue                    # a whole wall / backdrop, or nothing
            c = np.array([(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2])
            glb = 'kit/%s.glb' % pid
            W.mats = {}
            W.model(data, texs, os.path.join(out, glb), bones=sub, shift=-c)
            for mn, m_ in W.mats.items():
                idx['materials'].setdefault(mn, m_)
            idx['pieces'].append({'id': pid, 'kind': 'furniture', 'src': room, 'bone': nm, 'glb': glb,
                                  'size': [round(float(x), 2) for x in (hi - lo)], 'door': None, 'door_model': None})
            have.add(pid)
            n_new += 1
    if os.path.exists(os.path.join(kd, '_probe.glb')):
        os.remove(os.path.join(kd, '_probe.glb'))
    json.dump(idx, open(os.path.join(kd, 'index.json'), 'w'), indent=0, separators=(',', ':'))
    print(n_new, 'furniture pieces')


if __name__ == '__main__':
    if '--furniture' in sys.argv:
        furniture(*[a for a in sys.argv[1:] if not a.startswith('--')][:2])
    elif '--trees' in sys.argv:
        single_trees(*[a for a in sys.argv[1:] if not a.startswith('--')][:2])
    elif '--doors' in sys.argv:
        doors(*[a for a in sys.argv[1:] if not a.startswith('--')][:2])
    else:
        main()
