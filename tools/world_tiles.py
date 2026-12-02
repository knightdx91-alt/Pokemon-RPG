#!/usr/bin/env python3
"""Cut region grids into the world's 512 m tiles (WORLD_PLAN.md) and write game/data/world.json.

    python3 tools/world_tiles.py [build/world]          (reads <dir>/<region>.npz, writes <dir>/v<V>/<tx>_<tz>.wt)

Then upload: bash tools/r2_upload.sh build/world/v<V> world/v<V>

World coordinates: metres, x east in [-W/2, W/2) and wrapping, z south in [-H/2, H/2), sea level 0. A region's grid
(tools/lge_kanto.py and later exporters: h corners (n+1)^2, splat n^2 RGBA, water (n/2)^2 at 2 m, trees, tall / short grass at
0.5 m) is placed with its middle at the region's centre from REGIONS, snapped to the tile grid. A tile with no file is open
sea (floor SEA_FLOOR, water at 0).

Tile file (.wt): b"WRT1", u32 header length, header JSON, then the sections it names ({name: [offset, length]} after the
header): h (513 x 513 float16 corners, 1 m), lod1 (129 x 129, 4 m), lod2 (33 x 33, 16 m), water (256 x 256 float16, NaN =
none), splat (PNG, 512 x 512 RGBA), obj_<model> (n x 16 float32 column-major matrices, tile-local metres), plant_<model> (zlib
of 1024 x 1024 uint8 densities, 0.5 m).
"""
import hashlib, io, json, os, sys, zlib
import numpy as np
from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
VERSION = 1
TILE = 512
WIDTH, HEIGHT = 64000, 40000          # x wraps at WIDTH
SEA_FLOOR = -8.0
# id, name, centre (km, x east / z south), where its grid comes from
REGIONS = [
    {"id": "kanto", "name": "Kanto", "centre": [0.0, 0.0], "source": "Let's Go Eevee x3 (tools/lge_kanto.py)"},
]
PLANNED = [   # placed now so the map and future tools agree; no tiles yet
    {"id": "johto", "name": "Johto", "centre": [-2.6, 0.3]}, {"id": "hoenn", "name": "Hoenn", "centre": [-6.0, 4.0]},
    {"id": "sinnoh", "name": "Sinnoh", "centre": [1.5, -6.0]}, {"id": "alola", "name": "Alola", "centre": [12.0, 3.0]},
    {"id": "unova", "name": "Unova", "centre": [22.0, -2.0]}, {"id": "kalos", "name": "Kalos", "centre": [-22.0, -4.0]},
    {"id": "galar", "name": "Galar", "centre": [-22.5, -9.0]}, {"id": "paldea", "name": "Paldea", "centre": [-26.0, 0.5]},
]
TOWN_NAMES = {"town001": "Pallet Town", "town002": "Viridian City", "town003": "Pewter City", "town004": "Cerulean City",
              "town005": "Lavender Town", "town006": "Vermilion City", "town007": "Celadon City", "town008": "Fuchsia City",
              "town009": "Cinnabar Island", "town010": "Indigo Plateau", "town011": "Saffron City"}
PLANT_SPECS = {   # Scarlet's own settings for these two (tools/sv_paldea.py plant_fields), clumps per 0.5 m texel
    "plants_me_main_grass01": {"range": 64, "density": 30.0, "most": 2.0, "fewest": 1.0, "scale": [1.9, 2.1]},
    "plants_me_level_grass01": {"range": 48, "density": 39.0, "most": 2.0, "fewest": 1.0, "scale": [2.1, 2.5]},
}
PLANT_KEYS = {"tall": "plants_me_main_grass01", "short": "plants_me_level_grass01"}


def tile_key(tx, tz):
    return "%d_%d" % (tx % (WIDTH // TILE), tz)


def write_tile(path, sections, header):
    body, offs = bytearray(), {}
    for k, v in sections.items():
        offs[k] = [len(body), len(v)]
        body += v
    header = dict(header, sections=offs)
    hb = json.dumps(header, separators=(',', ':')).encode()
    data = b'WRT1' + len(hb).to_bytes(4, 'little') + hb + bytes(body)
    open(path, 'wb').write(data)
    return hashlib.sha1(data).hexdigest()[:12]


def cut_region(reg, npz, outdir, index, fly):
    g = np.load(npz, allow_pickle=False)
    h, splat, water, trees = g['h'], g['splat'], g['water'], g['trees']
    models = [str(m) for m in g['tree_models']]
    meta = json.loads(str(g['meta']))
    n = splat.shape[0]
    assert n % TILE == 0, 'region grids are whole tiles'
    ox = int(round((reg['centre'][0] * 1000 - n / 2) / TILE)) * TILE        # world metres at grid (0, 0)
    oz = int(round((reg['centre'][1] * 1000 - n / 2) / TILE)) * TILE
    plants = {k: g[k] for k in PLANT_KEYS}
    tcount = n // TILE
    for j in range(tcount):
        for i in range(tcount):
            x0, z0 = i * TILE, j * TILE
            hh = h[z0:z0 + TILE + 1, x0:x0 + TILE + 1].astype(np.float32)
            sec = {"h": hh.astype(np.float16).tobytes(),
                   "lod1": hh[::4, ::4].astype(np.float16).tobytes(),
                   "lod2": hh[::16, ::16].astype(np.float16).tobytes(),
                   "water": water[z0 // 2:(z0 + TILE) // 2, x0 // 2:(x0 + TILE) // 2].astype(np.float16).tobytes()}
            b = io.BytesIO()
            Image.fromarray(splat[z0:z0 + TILE, x0:x0 + TILE], 'RGBA').save(b, 'PNG', optimize=True)
            sec["splat"] = b.getvalue()
            inside = (trees[:, 0] >= x0) & (trees[:, 0] < x0 + TILE) & (trees[:, 2] >= z0) & (trees[:, 2] < z0 + TILE)
            objs = {}
            for t in trees[inside]:
                x, y, z, a, s, mi = t
                m = np.array([[np.cos(a) * s, 0, -np.sin(a) * s, 0], [0, s, 0, 0], [np.sin(a) * s, 0, np.cos(a) * s, 0],
                              [x - x0, y, z - z0, 1]], np.float32)
                objs.setdefault(models[int(mi)], []).append(m.reshape(-1))
            for name, ms in objs.items():
                sec["obj_" + name] = np.asarray(ms, np.float32).tobytes()
            for k, name in PLANT_KEYS.items():
                p = plants[k][z0 * 2:(z0 + TILE) * 2, x0 * 2:(x0 + TILE) * 2]
                if p.any():
                    sec["plant_" + name] = zlib.compress(np.ascontiguousarray(p).tobytes(), 9)
            tx, tz = (ox + x0) // TILE, (oz + z0) // TILE
            key = tile_key(tx, tz)
            index[key] = write_tile(os.path.join(outdir, key + '.wt'), sec,
                                    {"tile": [tx % (WIDTH // TILE), tz], "region": reg['id']})
    for k, (x, z) in meta.get('towns', {}).items():
        town = k.split('_')[0]
        xi, zi = int(min(max(x, 0), n - 1)), int(min(max(z, 0), n - 1))
        fly.append({"id": town, "name": TOWN_NAMES.get(town, town), "region": reg['id'],
                    "pos": [round(ox + x, 1), round(float(h[zi, xi]), 2), round(oz + z, 1)]})
    sx, sy, sz = meta['spawn']
    return [round(ox + sx, 1), round(sy, 2), round(oz + sz, 1)], (ox, oz, n)


def main():
    d = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'build/world')
    outdir = os.path.join(d, 'v%d' % VERSION)
    os.makedirs(outdir, exist_ok=True)
    index, fly, regions, spawn = {}, [], [], None
    for reg in REGIONS:
        npz = os.path.join(d, reg['id'] + '.npz')
        if not os.path.exists(npz):
            print('skipping', reg['id'], '(no', npz + ')')
            continue
        sp, (ox, oz, n) = cut_region(reg, npz, outdir, index, fly)
        spawn = spawn or sp
        regions.append(dict(reg, origin=[ox, oz], size=n))
        print(reg['id'], 'tiles', (n // TILE) ** 2, 'origin', ox, oz)
    world = {"version": VERSION, "width": WIDTH, "height": HEIGHT, "tile": TILE, "sea_floor": SEA_FLOOR,
             "regions": regions, "planned": PLANNED, "tiles": index, "plants": PLANT_SPECS, "fly_points": fly,
             "spawn": spawn, "layers": 60}
    json.dump(world, open(os.path.join(ROOT, 'game/data/world.json'), 'w'), indent=1)
    # the layout scripts/sv_world.gd's base scene reads (spawn, walking speeds, towns)
    lp = os.path.join(ROOT, 'game/assets/sv/world_layout.json')
    keep = {}
    if os.path.exists(lp):        # towns, people and signs come from tools/lge_kanto_towns.py: keep them
        old = json.load(open(lp))
        # everything tools/lge_kanto_towns.py wrote (houses, people, signs, rooms, routes, decor, the doorstep spawn...)
        keep = {k: v for k, v in old.items() if k not in ('tile', 'size', 'origin_tiles', 'pad', 'player_speeds', 'paldea')}
    json.dump(dict({"tile": 4.0, "size": [float(WIDTH), float(HEIGHT)], "origin_tiles": [0, 0], "pad": 0, "people": [],
               "signs": [], "people_models": [], "models": {}, "houses": [], "player_speeds": {"walk": 1.9, "run": 6.0},
               "spawn": spawn, "paldea": True}, **keep), open(lp, 'w'), indent=1)
    print(len(index), 'tiles ->', outdir, '; world.json written; fly points', [f['name'] for f in fly])


if __name__ == '__main__':
    main()
