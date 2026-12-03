"""Each species' individual size range from its .trpokecfg (Scarlet, then Legends Z-A for the rest) ->
game/data/poke_scale.json {dex: [min, max]}. Fields 1 / 2 of the config's root table hold the range (e.g. Pikachu
0.96-1.44, Charizard 0.88-1.32); species with neither (Snorlax, Gyarados ...) are left out = always 1.0. The models
themselves are authored at the official height (188 Scarlet species: model height / official height median 1.02), so
the game draws a Pokémon at its model's own size x this individual scale.
Usage: python3 tools/sv_poke_scale.py <scarlet romfs> <z-a romfs> game/data/poke_scale.json"""
import sys, os, json, struct, importlib
sys.path.insert(0, os.path.dirname(__file__))
from sv_trinity import Romfs


def fields(d):
    root = struct.unpack_from('<I', d, 0)[0]
    vt = root - struct.unpack_from('<i', d, root)[0]
    vsz = struct.unpack_from('<H', d, vt)[0]
    out = []
    for i in range((vsz - 4) // 2):
        o = struct.unpack_from('<H', d, vt + 4 + 2 * i)[0]
        out.append(None if o == 0 else root + o)
    return out


def table(romfs, prefix):
    os.environ['SV_PREFIX'] = prefix
    import sv_pokemon
    importlib.reload(sv_pokemon)
    rf = Romfs(romfs)
    sv_pokemon.catalog(rf)
    out = {}
    for dex in range(1, 1026):
        if dex not in sv_pokemon.FOLDER:
            continue
        d = rf.file(sv_pokemon.base(dex) + '.trpokecfg')
        if d is None:
            continue
        f = fields(d)
        if len(f) > 2 and f[1] is not None and f[2] is not None:
            lo, hi = struct.unpack_from('<f', d, f[1])[0], struct.unpack_from('<f', d, f[2])[0]
            if 0.1 < lo <= hi < 5:
                out[dex] = [round(lo, 3), round(hi, 3)]
        else:
            out[dex] = None
    return out


if __name__ == '__main__':
    sv = table(sys.argv[1], 'pokemon/data')
    za = table(sys.argv[2], 'ik_pokemon/data')
    res = {}
    for dex in range(1, 1026):
        r = sv[dex] if dex in sv else za.get(dex, 'missing')
        if r not in (None, 'missing'):
            res[str(dex)] = r
    json.dump(res, open(sys.argv[3], 'w'), separators=(',', ':'))
    print('species with a range:', len(res), ' scarlet configs:', len(sv), ' z-a configs:', len(za))
