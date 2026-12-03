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
           'fly_03': ['20100_run01_loop', '20030_walk01_loop'],
           # battle (real-time battles, v0.4.78): physical / special attack, hit, faint, and a roar / cheer
           'attack_00': ['00400_attack01', '00410_attack02'], 'attack_01': ['00410_attack02', '00400_attack01'],
           'damage_00': ['00500_damage01', '00501_damage02'], 'down_00': ['00520_down01_start'],
           'roar_00': ['00300_roar01'], 'glad_00': ['00550_glad01']}
ONCE = {'attack_00', 'attack_01', 'damage_00', 'down_00', 'roar_00', 'glad_00'}   # played once, not looped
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


FOLDER = {}     # national dex -> model folder number, from the game's catalogue (catalog())


def catalog(rf):
    """The game's poke_resource_table: which pmNNNN folder holds each species' base form. The folders are NOT dex
    numbers from Gen 6 on (Scarlet's pm0761 is Hawlucha, 701; Bounsweet 761 is pm0753...), so a model is always looked up
    through this table (2 Dec 2026: the intro showed Hawlucha labelled Bounsweet). Entry: {0 info {0 species, 1 form,
    2 gender}, 1 .trmdl path relative to the data folder, ...}."""
    if FOLDER:
        return FOLDER
    import sv_fb
    root = PREFIX.rsplit('/', 1)[0]
    d = rf.file(root + '/catalog/catalog/poke_resource_table.trpmcatalog')
    for e in sv_fb.root(d).vec_table(1):
        t = e.table(0)
        n = t.vlen // 2 - 2
        vals = [t.scalar(i, 'H') for i in range(n)]
        sp = vals[0] if n > 0 else 0
        form = vals[1] if n > 1 else 0
        path = e.string(1) or ''
        if sp and form == 0 and sp not in FOLDER and path.startswith('pm'):
            FOLDER[sp] = int(path[2:6])
    return FOLDER


def base(dex):
    f = FOLDER.get(dex, dex)
    return PREFIX + '/pm%04d/pm%04d_00_00/pm%04d_00_00' % (f, f, f)


def species(rf):
    catalog(rf)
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
            side['motions'][ours] = {'frames': a['frames'], 'fps': float(a['fps']), 'loop': ours not in ONCE, 'uv': {}, 'vis': {}}
            break
    if 'field_00' not in anims:
        return False
    if os.environ.get('FLYERS_ONLY') and 'fly_00' not in anims:
        return False
    sv_model.MAX_TEX = MAX_TEX
    sv_model.POKEMON = True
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
