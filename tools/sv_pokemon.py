"""Scarlet / Violet Pokémon -> <dex>_0[s].glb + .json, in the shape PokemonModel reads (like swsh_models.py).

  python3 tools/sv_pokemon.py <scarlet romfs> <out dir> [dex ...]

Each species is pokemon/data/pmNNNN/pmNNNN_00_00/: pmNNNN_00_00.trmdl on its own skeleton (.trskl), materials in
pmNNNN_00_00.trmtr (shiny: pmNNNN_00_00_rare.trmtr), motions beside it as pmNNNN_00_00_<number>_<name>.tranm (the
names are listed in the base pack's motion list: 00000_defaultwait01_loop, 00001_battlewait01_loop, 00030_walk01_loop,
00100_run01_loop ...). Scarlet's own animations, so no Sword / Shield (= Let's Go) motion is used for these species.
Assembled by sv_character.build (one part, its own skeleton); units are metres; the root motion track is dropped.
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
import sv_character, sv_model, sv_anim
from sv_trinity import Romfs, fnv1a

# our motion -> Scarlet's, first one the species has
MOTIONS = {'battle_00': ['00001_battlewait01_loop', '00000_defaultwait01_loop'],
           'field_00': ['00000_defaultwait01_loop', '00001_battlewait01_loop'],
           'field_02': ['00030_walk01_loop'], 'field_03': ['00100_run01_loop', '00030_walk01_loop'],
           # in the air (the 2xxxx set flyers have): hovering with wings beating, flying forward, flying fast. A ride uses these
           'fly_00': ['20000_defaultwait01_loop'], 'fly_02': ['20030_walk01_loop', '20000_defaultwait01_loop'],
           'fly_03': ['20100_run01_loop', '20030_walk01_loop']}
MAX_TEX = 1024


class Shiny:
    """The romfs with the model's material file swapped for its _rare one."""
    def __init__(self, rf, mtr):
        self.rf, self.mtr = rf, mtr

    def file(self, path):
        if path == self.mtr:
            return self.rf.file(path[:-6] + '_rare.trmtr') or self.rf.file(path)
        return self.rf.file(path)


PREFIX = os.environ.get('SV_PREFIX', 'pokemon/data')   # Legends Z-A: ik_pokemon/data (same layout and motion names)


def base(dex):
    return PREFIX + '/pm%04d/pm%04d_00_00/pm%04d_00_00' % (dex, dex, dex)


def species(rf):
    return [d for d in range(1, 1026) if fnv1a(base(d) + '.trmdl') in rf.file_index]


def convert(rf, dex, out_glb, shiny=False):
    b = base(dex)
    anims, side = {}, {'source': 'sv', 'motions': {}, 'motion_src': {}}
    for ours, choices in MOTIONS.items():
        for c in choices:
            d = rf.file(b + '_%s.tranm' % c)
            if d is None:
                continue
            a = sv_anim.read(d)
            anims[ours] = c
            side['motion_src'][ours] = c
            side['motions'][ours] = {'frames': a['frames'], 'fps': float(a['fps']), 'loop': True, 'uv': {}, 'vis': {}}
            break
    if 'field_00' not in anims:
        return False
    if os.environ.get('FLYERS_ONLY') and 'fly_00' not in anims:
        return False
    sv_model.MAX_TEX = MAX_TEX
    src = Shiny(rf, b + '.trmtr') if shiny else rf
    speeds = sv_character.build(src, out_glb, [b + '.trmdl'], anims, base_skel=b + '.trskl', motion=b + '_%s.tranm')
    side['speeds'] = speeds
    json.dump(side, open(out_glb[:-4] + '.json', 'w'), separators=(',', ':'))
    return True


def main():
    rf = Romfs(sys.argv[1])
    out = sys.argv[2]
    want = [int(x) for x in sys.argv[3:]]
    if os.environ.get('WANT_FILE'):
        want = json.load(open(os.environ['WANT_FILE']))
    skip = set(json.load(open(os.environ['SKIP_FILE']))) if os.environ.get('SKIP_FILE') else set()
    part = os.environ.get('PART')               # "k/n": every n-th species from k (parallel runs)
    os.makedirs(out, exist_ok=True)
    ok = []
    todo = [d for d in species(rf) if (not want or d in want) and d not in skip]
    if part:
        k, n = map(int, part.split('/'))
        todo = todo[k::n]
    for dex in todo:
        for shiny in (False, True):
            name = '%03d_0%s.glb' % (dex, 's' if shiny else '')
            try:
                if convert(rf, dex, os.path.join(out, name), shiny):
                    ok.append(dex)
            except Exception as e:
                print(dex, shiny, 'failed:', e, flush=True)
    done = sorted(set(ok))
    json.dump(done, open(os.path.join(out, 'sv_models%s.json' % ('_' + part.replace('/', '_') if part else '')), 'w'))
    print(len(done), 'species ->', out)


if __name__ == '__main__':
    main()
