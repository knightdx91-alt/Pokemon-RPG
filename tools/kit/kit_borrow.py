#!/usr/bin/env python3
"""Region kit: pieces Let's Go doesn't have, converted from another Switch game in the PRIVATE bucket (listed in
tools/pokemon/borrowed.md).

    python3 tools/kit/kit_borrow.py <Scarlet data.trpfd (local)> <kit dir>   -> <kit>/kit/borrowed/<name>.glb + borrowed.json

Scarlet's packs are read with ranged requests out of the private bucket (tools/kit/sv_ranged.py): no 8 GB download.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# name -> (game, model path, decor settings the composer copies: scale, spin {surface, pivot (model metres), axis, speed})
BORROWED = {
    # Paldea's modern wind turbine (51 m); HGSS's New Bark turbine (wk_sp1) is 5.5 m: scaled to 6.7 m. The blades are the
    # model's first surface, turning about the hub (0, 37.54, 2.05) (the circle through the three blade tips) on z.
    'sv_windmill04': ('scarlet', 'field_graphic/terrain_model/objects_un_a_w09_windmill04/objects_un_a_w09_windmill04.trmdl',
                      {'scale': 0.13, 'spin': {'surface': 0, 'pivot': [0.0, 37.54, 2.05], 'axis': [0, 0, 1], 'speed': 50.0}}),
    # Johto's Rock Smash rocks (HGSS breakrock): Let's Go has no breakable rock; a loose round boulder from Paldea (scale set
    # by field_objects.py so it stands ~0.9 m)
    'sv_rolling_rock01': ('scarlet', 'field_graphic/terrain_model/objects_un_plan_rolling_rock01/'
                                     'objects_un_plan_rolling_rock01.trmdl', {}),
    # Johto part 7, town decor Let's Go has no single piece for (its lamps are one mesh per town); each is fitted to the HGSS
    # model's own height by the composer ('fit'), compose_region BORROW_RULES says which HGSS model takes which
    'sv_lamp01': ('scarlet', 'field_graphic/terrain_model/objects_un_t01lamp01/objects_un_t01lamp01.trmdl', {'fit': True}),
    'sv_stonelantern01': ('scarlet', 'field_graphic/terrain_model/objects_un_dlc1_sllantern01/'
                                     'objects_un_dlc1_sllantern01.trmdl', {'fit': True}),
    'sv_flag01': ('scarlet', 'field_graphic/terrain_model/objects_un_base_flag01/objects_un_base_flag01.trmdl', {'fit': True}),
    'sv_bunting01': ('scarlet', 'field_graphic/terrain_model/objects_a_w09_colorfulflag01/'
                                'objects_a_w09_colorfulflag01.trmdl', {'fit': True}),
    'sv_firewood01': ('scarlet', 'field_graphic/terrain_model/objects_un_dlc1_t10firewoodset01/'
                                 'objects_un_dlc1_t10firewoodset01.trmdl', {'fit': True}),
    'sv_yacht01': ('scarlet', 'field_graphic/terrain_model/objects_un_far_yacht01/objects_un_far_yacht01.trmdl', {'fit': True}),
}


def glb_size(path):
    """The model's bounding box size (x, y, z) in metres, from its meshes' positions."""
    import numpy as np
    import glb_read
    pts = [pr['POSITION'] for pr in glb_read.load(path).values() if 'POSITION' in pr]
    if not pts:
        return None
    a = np.concatenate(pts)
    return [round(float(v), 3) for v in (a.max(0) - a.min(0))]


def main():
    trpfd, kit = sys.argv[1:3]
    import sv_ranged
    import sv_model
    rf = sv_ranged.RangedRomfs(trpfd)
    od = os.path.join(kit, 'kit', 'borrowed')
    os.makedirs(od, exist_ok=True)
    out = {}
    for name, (game, path, opts) in BORROWED.items():
        dst = os.path.join(od, name + '.glb')
        if not os.path.isfile(dst):
            sv_model.convert(rf, path, dst)
        out[name] = dict(opts, glb='kit/borrowed/%s.glb' % name, game=game, src=path, size=glb_size(dst))
        print(name, os.path.getsize(dst) >> 10, 'KB')
    json.dump(out, open(os.path.join(kit, 'kit', 'borrowed.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
