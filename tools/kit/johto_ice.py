"""Johto part 4 as a patch on a built Johto: HGSS's ice tiles (TILE_BEHAVIOR_ICE -> walk value 9: pk_field.gd slides you
over them) and Rock Climb walls (ROCK_CLIMB_* -> walk value 10: walked while a party Pokémon can climb) written into the
walk grids of the built dungeon floors and outdoor chunks (hgss_rooms.py / compose_region.py write the same on a rebuild).

  python3 tools/kit/johto_ice.py <pk/v1> <HGSS johto extraction> <pokeheartgold> <kit dir> [<layout.json>]

Ice: Ice Path 1F / B1F / B2F. Rock Climb: Mt. Silver's cave and Routes 38 / 39 / 42 / 46 / 47, Olivine, Cherrygrove (the
outdoor ones need the layout). Writes only files it changes. Safe to run again.
"""
import base64
import json
import os
import sys
import tempfile
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import compose_region as C  # noqa: E402
import hgss_layout as H  # noqa: E402
import hgss_rooms as HR  # noqa: E402


def main():
    assets, ext, hg, kit_dir = sys.argv[1:5]
    man = json.load(open(os.path.join(ext, 'MANIFEST.json')))['maps']
    beh = H.behaviours(hg)
    codes = {n: c for n, c in H.map_names(hg).values()}
    built = json.load(open(os.path.join(assets, 'johto', 'rooms', 'built.json')))
    changed = 0
    for mname, b in sorted(built.items()):
        if mname not in man or not HR.style_of(mname):
            continue
        L = HR.map_layout(ext, hg, mname, man, beh, codes[mname])
        if not any(x == 'ICE' or 'ROCK_CLIMB' in x for cell in L['cells'] for x in cell['beh']):
            continue
        HR.restyle(L, HR.style_of(mname))
        tmp = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False)
        json.dump(L, tmp)
        tmp.close()
        R = C.Region(tmp.name, kit_dir, assets, b['key'])
        os.remove(tmp.name)
        if HR.style_of(mname) in ('cave', 'dark', 'tower'):
            # as hgss_rooms.build: solid rock more than 2 tiles from open ground isn't drawn, so nothing to climb there
            import scipy.ndimage as nd
            climb_ = np.vectorize(lambda b: 'ROCK_CLIMB' in b)(R.beh)
            open_ = ((R.cls != 'cliff') | climb_) & ~np.isnan(R.h)
            far = nd.distance_transform_edt(~open_) > 2.0
            R.h[far & (R.cls == 'cliff')] = np.nan
        p = os.path.join(assets, b['key'], 'map.json')
        rm = json.load(open(p))
        w = rm['walk']
        S = int(round(1 / w['cell']))
        x0, z0 = R.tpos(0, 0)
        if abs(x0 - w['origin'][0]) > 0.01 or abs(z0 - w['origin'][1]) > 0.01 or w['w'] != R.W * S or w['h'] != R.H * S:
            print('  %s: grid does not match the build, skipped' % mname)
            continue
        walk = np.frombuffer(zlib.decompress(base64.b64decode(w['walk'])), np.uint8).reshape(w['h'], w['w']).copy()
        n = 0
        for J in range(R.H):
            for K in range(R.W):
                blk = walk[J * S:(J + 1) * S, K * S:(K + 1) * S]
                if 'ROCK_CLIMB' in R.beh[J, K] and np.isnan(R.h[J, K]):
                    blk[blk == HR.CLIMB] = 0         # not drawn: no wall to climb
                    continue
                if 'ROCK_CLIMB' in R.beh[J, K]:
                    blk[blk != 3] = HR.CLIMB
                    n += 1
                    continue
                if R.beh[J, K] != 'ICE' or R.block[J, K]:
                    continue
                m = blk == 1
                if m.any():
                    blk[m] = HR.ICE
                    n += 1
        for lst in rm.get('instances', {}).values():   # tree trunks block, as hgss_rooms.build does after the tiles
            for x, _y, z, _yaw, _sc in lst:
                j, k = int((z - w['origin'][1]) * S), int((x - w['origin'][0]) * S)
                tb = walk[max(0, j - 2):j + 3, max(0, k - 2):k + 3]
                tb[tb == HR.CLIMB] = 0
        new = C.b64z(walk)
        if new != w['walk']:
            w['walk'] = new
            json.dump(rm, open(p, 'w'), separators=(',', ':'))
            changed += 1
        print('%s: %d ice / climb tiles' % (mname, n))
    if len(sys.argv) > 5:                        # outdoor Rock Climb walls, chunk by chunk (one chunk = one HGSS cell)
        L = json.load(open(sys.argv[5]))
        for cell in L['cells']:
            if not any('ROCK_CLIMB' in b for b in cell['beh']):
                continue
            cid = '%s_%d_%d' % (cell['map'].lower().replace('map_', '').replace('everywhere', 'edge'), cell['col'], cell['row'])
            p = os.path.join(assets, 'johto', cid, 'chunk.json')
            if not os.path.isfile(p):
                continue
            ch = json.load(open(p))
            w = ch['walk']
            S = int(round(1 / w['cell']))
            if w['w'] != 32 * S or w['h'] != 32 * S:
                print('  %s: grid is not one cell, skipped' % cid)
                continue
            walk = np.frombuffer(zlib.decompress(base64.b64decode(w['walk'])), np.uint8).reshape(w['h'], w['w']).copy()
            n = 0
            for i, b in enumerate(cell['beh']):
                if 'ROCK_CLIMB' in b:
                    blk = walk[(i // 32) * S:(i // 32 + 1) * S, (i % 32) * S:(i % 32 + 1) * S]
                    blk[blk != 3] = HR.CLIMB
                    n += 1
            new = C.b64z(walk)
            if new != w['walk']:
                w['walk'] = new
                json.dump(ch, open(p, 'w'), separators=(',', ':'))
                changed += 1
            print('%s: %d climb tiles' % (cid, n))
    print('ice / climb: %d files changed' % changed)


if __name__ == '__main__':
    main()
