#!/usr/bin/env python3
"""The village prop library (WORLD_DRESSING_PLAN.md step 1): Scarlet's own village furniture as instancable models.

    python3 tools/sv_village_props.py <Scarlet romfs> [<models dir, default build/sv>] [--list]

--list   also scans which terrain models each Scarlet town instances (unity_output/town_tNN_field_streaming_s_/
         ins_root_<model>_NNN_X00_Z00.trins) and writes build/sv_props/listing.json {town: {model: count}} (slow: ~15 min).

Every name in PROPS is a real model under field_graphic/terrain_model/ (picked from the listing; none is guessed).
Each is converted with sv_model at 512 px into <models dir>/<name>.glb (uploaded like every other Scarlet prop:
`bash tools/r2_upload.sh build/sv sv/v4`), and game/data/village_props.json gets per model:
  {cat, size [x, y, z], min, max, r (footprint radius), blocks, snap ("ground" | "wall"), bytes, len (run length for
  fence pieces: the model's long side), axis ("x" | "z": the long side's axis)}.
Scarlet draws many of its fences, walls, flower beds and boardwalks as ONE mesh per town (60-200 m across): those
can't be laid as pieces and are left out. What Scarlet lacks comes from Legends Arceus (LA_PROPS: Jubilife Village's
hand cart, firewood rack, hay, drying rack, a rowing boat, a wooden pier, a white birch rail fence); those models are
already published (tools/la_terrain.py's Hisui export, R2 sv/v4/la_<name>.glb) and are only measured here, from
<models dir>/../la/ or the public copy. Legends Z-A has nothing for a village (Lumiose iron fences, a city quay).
Categories no game has are listed in MISSING with the fallback used.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TM = 'field_graphic/terrain_model/%s/%s.trmdl'

# category -> [(model, blocks)]
PROPS = {
    'fence': [('objects_un_t01fence02', True), ('objects_un_woodenfence01_line02', True),
              ('objects_un_woodenfence02', True), ('objects_un_woodenfence03', True),
              ],
    'wall': [('objects_un_t07brickedge01', False)],
    'gate': [('objects_un_t04ranchegate01', True),
             ('objects_un_t01gatelamp01', True)],
    'bed': [('objects_un_t01house01_farm01', False), ('objects_un_t01house01_farm02', False),
            ('objects_un_t01house01_farm03', False), ],
    'crop': [('objects_un_carrot01', False), ('objects_un_cherrytomatoes01', False), ('plants_un_cabbage01', False),
             ('plants_un_pumpkin01', False)],
    'mailbox': [('objects_un_mailbox01', True), ('objects_un_postbox01', True), ('objects_un_post01', True)],
    'street_lamp': [('objects_un_t01lamp01', True), ('objects_un_streetlight01', True),
                    ('objects_un_streetlight02', True)],
    'bench': [('objects_un_bench01', True)],
    'table': [('objects_un_t01house01_tableset01', True), ('objects_un_t01house02_table01', True),
              ('objects_un_t02table01', True), ('objects_un_t03table01', True), ('objects_un_t05table01', True),
              ('objects_un_t06table01', True), ('objects_un_t01beachbed01', True), ('objects_un_t02beachbed01', True)],
    'barrel': [('objects_un_barrel01', True), ('objects_un_barrel02', True)],
    'crate': [('objects_un_woodbox01', True), ('objects_un_woodbox02', True), ('objects_un_t03woodenbox01', True),
              ('objects_un_t03woodenbox02', True), ('objects_un_t03gunnysack01', True),
              ('objects_un_t03gunnysack02', True), ('objects_un_t03basket01', False)],
    'tools': [('objects_un_t03farmtools01', False), ('objects_un_t03farmtools02', False),
              ('objects_un_t03farmtools03', False), ('objects_un_t01shovel01', False),
              ('objects_un_t01bucket01', False), ('objects_un_t01bucket01_metal', False),
              ('objects_un_t01bucket01_white', False), ('objects_un_wheel01', False),
              ('objects_un_t03ladder01', False), ('objects_un_t03woodshelf01', True),
              ('objects_un_t03wooddesk01', True)],
    'well': [('objects_un_pobjdrinkingfountain01', True)],
    'board': [('objects_un_noticeboard01', True), ('objects_un_guideboard01', True), ('objects_un_roadboard01', True),
              ('objects_un_tipsboard01', True), ('objects_un_scenicboard01', True)],
    'laundry': [('objects_un_t01house01_laundry01', True), ],
    'pot': [('objects_un_pot01', False), ('objects_un_pot02', False), ('objects_un_pot03', False),
            ('objects_un_pot04', False), ('objects_un_pot05', False), ('objects_un_pot06', False),
            ('objects_un_pot_geranium01', False), ('objects_un_pot_geranium02', False),
            ('objects_un_pot_geranium06', False), ('objects_un_pot_mix01', False), ('objects_un_pot_olive01', False),
            ('objects_un_pot_bougainvillea01', False), ('objects_un_unglazed_bowl01', False),
            ('objects_un_t04pottery02', False)],
    'boat': [('objects_un_t05motorboat01', True), ],
    'jetty': [('objects_un_t05bollard01', True),
              ],
    'stones': [('objects_un_steppingstone01', False), ('objects_me_pebble01', False), ('objects_me_pebble02', False), ('objects_me_pebble03', False),
               ('objects_me_twig01', False)],
    'rock': [('plants_un_a_w13rock01', True), ('plants_un_a_w13rock03', True)],
    'hedge': [('plants_un_hedge01_straight', True), ('plants_un_hedge01_corner', True), ('plants_un_hedge01_end', True),
              ('plants_un_hedge01_pot', True), ('plants_un_hedge02_straight', True), ('plants_un_hedge02_corner', True),
              ('plants_un_hedge02_end', True), ('objects_un_t01hedge01', True)],
    'garden': [('plants_un_plant01', False), ('plants_un_plant02', False), ('plants_un_plant02_green', False),
               ('plants_un_plant03_green', False), ('plants_un_plant04_green', False),
               ('plants_un_plant04_purple', False), ('plants_un_shrub01', False), ('plants_un_shrub01_yellow', False),
               ('plants_un_shrub02_pink', False), ('plants_un_shrub02_yellow', False),
               ('plants_un_bougainvillea01_pink', False), ('plants_un_bougainvillea01_white', False),
               ('plants_un_geranium02_red', False), ('plants_un_geranium02_white', False),
               ('plants_un_garden_tulip01_yellow', False), ('plants_un_garden_tulip01_pink', False),
               ('plants_un_garden_cosmos02_orange', False), ('plants_un_garden_amapola03_pink', False),
               ('plants_un_garden_nasturtium02', False), ('plants_un_lavender01_violet', False),
               ('plants_un_olive01_white', False), ('plants_un_cliffgrass01', False),
               ('plants_un_mushroom01', False), ('plants_un_fallenbranch01_oak01', False),
               ],
}
# Legends Arceus pieces (bin/field/model: objects_area00_* are Jubilife Village's numbered props; looked at one by one)
LA_PROPS = {
    'cart': [('la_objects_area00_obj19', True)],
    'woodpile': [('la_objects_area00_obj21', True)],
    'hay': [('la_objects_area00_obj15', True), ('la_objects_area00_obj22', True)],
    'boat': [('la_objects_area03_ship01', True)],
    'jetty': [('la_objects_area00_seaside01', False)],
    'fence': [('la_objects_area00_obj11', True)],
}
# What the plan asks for and no game on hand has a model of (looked for by name in all 1,574 terrain models)
MISSING = {
    'picket fence (white)': "Scarlet's wooden picket objects_un_t01fence02 (brown); Legends Arceus has a white birch RAIL "
                            "fence (la_objects_area00_obj11), no white picket anywhere",
    'well': "Scarlet's stone fountain objects_un_pobjdrinkingfountain01",
    'flower box (window)': 'potted geraniums / raised beds',
    'door lamp (as a separate piece)': "Scarlet's house models carry their own door lamps; the wooden lamp post "
                                       "objects_un_t01lamp01 stands by the gate",
    'rope post': "Scarlet's harbour bollard objects_un_t05bollard01",
}


def listing(rf, out):
    import sv_paldea
    M = 0xFFFFFFFFFFFFFFFF

    def cont(h, s):
        for c in s.encode():
            h = ((h ^ c) * 0x100000001b3) & M
        return h
    names = set()
    for n in rf.names:
        m = re.match(r'arc/field_graphicterrain_model((?:plants|objects)_[a-z0-9_]+?)\1', n)
        if m:
            names.add(m.group(1))
    names = sorted(names)
    hs = set(rf.file_index)
    tails = ['%03d_X00_Z00.trins' % k for k in range(200)]
    res = {'_all_models': names}
    for t in ['town_t%02d' % k for k in range(1, 10)] + ['town_c02']:
        pre = 'world/scene/parts/field/unity_output/%s_field_streaming_s_/ins_root_' % t
        h0 = cont(0xCBF29CE484222645, pre)
        c = {}
        for o in names:
            h1 = cont(h0, o + '_')
            for k in range(200):
                if cont(h1, tails[k]) in hs:
                    c[o] = c.get(o, 0) + len(sv_paldea.instances(rf.file(pre + o + '_' + tails[k])))
        res[t] = c
        print(t, len(c), 'models', sum(c.values()), 'instances', flush=True)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(res, open(out, 'w'), indent=0)


def main():
    import sv_model
    import sv_town
    from sv_trinity import Romfs
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    rf = Romfs(args[0])
    models = args[1] if len(args) > 1 else os.path.join(ROOT, 'build/sv')
    os.makedirs(models, exist_ok=True)
    if '--list' in sys.argv:
        listing(rf, os.path.join(ROOT, 'build/sv_props/listing.json'))
    out = {}
    for cat, items in PROPS.items():
        for name, blocks in items:
            try:
                b = sv_town.convert(rf, name, models, 512)
            except Exception as e:                      # a model the converter can't read: reported, not guessed around
                print('FAILED', name, repr(e)[:120])
                continue
            if not b:
                continue
            mn, mx = [float(v) for v in b['min']], [float(v) for v in b['max']]
            size = [round(mx[i] - mn[i], 3) for i in range(3)]
            axis = 'x' if size[0] >= size[2] else 'z'
            out[name] = {'cat': cat, 'size': size, 'min': [round(v, 3) for v in mn], 'max': [round(v, 3) for v in mx],
                         'r': round(max(size[0], size[2]) / 2, 3), 'blocks': blocks,
                         'snap': 'wall' if cat == 'door_lamp' else 'ground',
                         'len': round(max(size[0], size[2]), 3), 'axis': axis,
                         'bytes': os.path.getsize(os.path.join(models, name + '.glb'))}
            print('%-12s %-44s %5.2f x %5.2f x %5.2f  %6.1f KB' % ((cat, name) + tuple(size) + (out[name]['bytes'] / 1024,)))
    import la_terrain
    import subprocess
    la_dir = os.path.join(os.path.dirname(models.rstrip('/')), 'la')
    os.makedirs(la_dir, exist_ok=True)
    for cat, items in LA_PROPS.items():
        for name, blocks in items:
            f = os.path.join(la_dir, name + '.glb')
            if not os.path.exists(f):
                subprocess.run(['curl', '-sfL', '-o', f, 'https://pub-dfcaaedee0214c4c9d3110a38de815f8.r2.dev/sv/v4/%s.glb' % name], check=True)
            lo, hi = la_terrain.glb_bounds(f)
            mn, mx = [float(v) for v in lo], [float(v) for v in hi]
            size = [round(mx[i] - mn[i], 3) for i in range(3)]
            out[name] = {'cat': cat, 'size': size, 'min': [round(v, 3) for v in mn], 'max': [round(v, 3) for v in mx],
                         'r': round(max(size[0], size[2]) / 2, 3), 'blocks': blocks, 'snap': 'ground',
                         'len': round(max(size[0], size[2]), 3), 'axis': 'x' if size[0] >= size[2] else 'z',
                         'bytes': os.path.getsize(f), 'source': 'la', 'published': True}
            print('%-12s %-44s %5.2f x %5.2f x %5.2f  %6.1f KB' % ((cat, name) + tuple(size) + (out[name]['bytes'] / 1024,)))
    json.dump({'props': out, 'missing': MISSING}, open(os.path.join(ROOT, 'game/data/village_props.json'), 'w'), indent=1)
    print(len(out), 'props,', round(sum(v['bytes'] for v in out.values()) / 1e6, 1), 'MB')


if __name__ == '__main__':
    main()
