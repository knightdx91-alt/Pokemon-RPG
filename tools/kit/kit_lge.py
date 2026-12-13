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
                c = np.array([(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2])
                glb = 'kit/%s.glb' % pid
                W.mats = {}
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


if __name__ == '__main__':
    if '--doors' in sys.argv:
        doors(*[a for a in sys.argv[1:] if not a.startswith('--')][:2])
    else:
        main()
