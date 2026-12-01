"""A piece of real Paldea, built the way Scarlet builds it: Cabo Poco and the start of Poco Path.

  python3 tools/sv_paldea.py <romfs> <game/assets/sv/paldea> [<models dir, default build/sv>]

Terrain tiles (field_graphic/terrain/terrain_XX_ZZ/ter_XX_ZZ.*):
  * a tile is 500 x 500 m: x from 500 XX, z from -500 (ZZ + 1) to -500 ZZ. Texel row 0 is the tile's NORTH (-z) edge
    (checked: neighbouring tiles' 513-wide heightmaps share their edge rows exactly; instance heights match).
  * _heightmap.bntx: 513 x 513 R16 unorm, height = value / 65535 * 1000 m.
  * _splat_alpha.bntx (texture "splatmap"): 512 x 512 RGBA: R, G = layers of field_graphic/terrain_splat_tex/
    global_color_layer_array (60 layers, 256 px, each repeating every 5 m: global_splatST_params row 0), B = weight of R,
    A = weight of G (B + A = 255).
  * .trtrr: 4 = trees [{0 model, 1 [instance files]}], 6 = ground plants [{0 model, ..., 8 params}], 8 = detail maps
    (_detailmap_N.trtbf: 1024 x 1024 x 4 bytes, one density channel per ground plant, 4 plants a map, row 0 north).
  * instance files (.trins "SrtInstanceBuffer"): 2 = count, 4 = {0 [count x 16 floats]} = 4x4 matrices (row-major basis
    rows, translation at [12..14]), world coordinates.
Cabo Poco's own dressing: world/scene/parts/field/unity_output/town_t01_field_streaming_s_/ins_root_<model>_<NNN>_X00_Z00.trins
(names found by hashing guesses). The houses' own placements aren't in these files (not found yet), so they're set on
their sites by hand (HOUSES).

Writes: heights.bin (float16, (H+1) x (W+1) corner samples at 1 m), splat.png, layers.png (60 colour layers stacked),
instances.bin + paldea.json, and the models into build/sv (uploaded to R2 with the rest).
"""
import zlib, struct
import sys, os, json, struct, re, random
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(__file__))
import sv_fb as fb, sv_bntx, sv_model
from sv_trinity import Romfs, fnv1a

X0, X1, Z0, Z1 = 2120, 2760, -1210, -570          # 640 x 640 m around Cabo Poco
SEA = 1.5                                          # sea surface (m), judged from the beach slope below Nemona's
TOWN = 'world/scene/parts/field/unity_output/town_t01_field_streaming_s_/'
MODELS = 'build/sv'
GRASS_CAP = {'default': 1.0}                       # max clumps per m2 for a ground plant (phone budget)


def tile_base(tx, tz):
    return 'field_graphic/terrain/terrain_%02d_%02d/ter_%02d_%02d' % (tx, tz, tx, tz)


def tiles():
    for tx in range(X0 // 500, (X1 - 1) // 500 + 1):
        for tz in range(int(np.floor(-Z1 / 500)), int(np.floor(-Z0 / 500)) + 1):
            yield tx, tz


def instances(d):
    r = fb.root(d)
    t = r.table(4)
    if t is None:
        return np.zeros((0, 16), np.float32)
    p, n = t.vec_raw(0)
    return np.frombuffer(d[p:p + n // 64 * 64], '<f4').reshape(-1, 16)


def terrain(rf):
    W, H = X1 - X0, Z1 - Z0
    hc = np.zeros((H + 1, W + 1), np.float32)       # corner heights
    sp = np.zeros((H, W, 4), np.uint8)
    for tx, tz in tiles():
        base = tile_base(tx, tz)
        d = rf.file(base + '_heightmap.bntx')
        if d is None:
            continue
        a = sv_bntx.read(d)[2]['array'].astype(np.float32) / 65535 * 1000
        s = np.asarray(sv_bntx.read(rf.file(base + '_splat_alpha.bntx'))[1])
        # corners: world x = X0 + i, z = Z0 + j
        xs = np.arange(W + 1) + X0; zs = np.arange(H + 1) + Z0
        mx = (xs >= tx * 500) & (xs <= tx * 500 + 500); mz = (zs >= -(tz + 1) * 500) & (zs <= -tz * 500)
        fj = (xs[mx] - tx * 500) * 512 / 500; fi = (zs[mz] + (tz + 1) * 500) * 512 / 500
        j0 = np.minimum(np.floor(fj).astype(int), 511); i0 = np.minimum(np.floor(fi).astype(int), 511)
        u = fj - j0; v = fi - i0
        hc[np.ix_(mz, mx)] = (a[np.ix_(i0, j0)] * (1 - u) + a[np.ix_(i0, j0 + 1)] * u) * (1 - v)[:, None] + \
                             (a[np.ix_(i0 + 1, j0)] * (1 - u) + a[np.ix_(i0 + 1, j0 + 1)] * u) * v[:, None]
        # splat texel centres
        xc = np.arange(W) + X0 + 0.5; zc = np.arange(H) + Z0 + 0.5
        mx = (xc >= tx * 500) & (xc < tx * 500 + 500); mz = (zc >= -(tz + 1) * 500) & (zc < -tz * 500)
        jj = np.minimum(((xc[mx] - tx * 500) * 512 / 500).astype(int), 511)
        ii = np.minimum(((zc[mz] + (tz + 1) * 500) * 512 / 500).astype(int), 511)
        sp[np.ix_(mz, mx)] = s[np.ix_(ii, jj)]
    return hc, sp


def trees_and_plants(rf, rnd):
    """Trees from each tile's instance files; ground plants scattered from the detail maps."""
    placed = {}                 # model path -> list of 4x4 matrices (rows) or (x, y, z, yaw, scale)
    scatter = {}
    for tx, tz in tiles():
        base = tile_base(tx, tz)
        folder = base.rsplit('/', 1)[0] + '/'
        d = rf.file(base + '.trtrr')
        if d is None:
            continue
        r = fb.root(d)
        for t in r.vec_table(4):
            model = os.path.normpath(folder + t.string(0)).replace('\\', '/')
            for f in t.vec_string(1):
                di = rf.file(folder + f)
                if di is None:
                    continue
                m = instances(di)
                keep = (m[:, 12] >= X0) & (m[:, 12] < X1) & (m[:, 14] >= Z0) & (m[:, 14] < Z1)
                placed.setdefault(model, []).extend(m[keep].tolist())
        plants = r.vec_table(6)
        maps = r.vec_string(8)
        for mi, mname in enumerate(maps):
            dm = rf.file(folder + mname)
            if dm is None:
                continue
            p, n = fb.root(dm).vec_raw(1)          # 0 = {1, 1024, 1024, ...}, 1 = the bytes
            dens = np.frombuffer(dm[p:p + n], np.uint8).reshape(1024, 1024, 4)
            for ch in range(4):
                k = mi * 4 + ch
                if k >= len(plants):
                    continue
                pl = plants[k]
                model = os.path.normpath(folder + pl.string(0)).replace('\\', '/')
                prm = pl.vec_scalar(8, 'f') if pl.off(8) else [10, 1, 1]
                # params: [0] density, [3..5] a colour (0..255, the editor's), [6] [7] the clumps' scale range
                # (tall grass 1.9-2.1, lawn grass 2.1-2.5, flowers 0.9-1.1); before 0.4.42 [1] [2] were read here and
                # failed the check, so every plant came out near 1x: Poco Path's grass at half Scarlet's size
                smin, smax = (prm[6], prm[7]) if len(prm) > 7 and 0.2 < prm[6] <= prm[7] < 8 else (0.9, 1.1)
                per_m2 = min(float(prm[0]) / 30.0, GRASS_CAP['default'])   # params[0] ~ density (15..43)
                dch = dens[..., ch].astype(np.float32) / 255
                # sample on a 1 m grid inside the region
                xs = np.arange(max(X0, tx * 500), min(X1, tx * 500 + 500)) + 0.5
                zs = np.arange(max(Z0, -(tz + 1) * 500), min(Z1, -tz * 500)) + 0.5
                if len(xs) == 0 or len(zs) == 0:
                    continue
                jj = np.minimum(((xs - tx * 500) * 1024 / 500).astype(int), 1023)
                ii = np.minimum(((zs + (tz + 1) * 500) * 1024 / 500).astype(int), 1023)
                sub = dch[np.ix_(ii, jj)] * per_m2
                cnt = np.floor(sub + np.random.default_rng(k + tx * 31 + tz * 977).random(sub.shape)).astype(int)
                zi, xi = np.nonzero(cnt)
                out = scatter.setdefault(model, [])
                for a, b in zip(zi, xi):
                    for _ in range(cnt[a, b]):
                        out.append([xs[b] + rnd.uniform(-0.5, 0.5), zs[a] + rnd.uniform(-0.5, 0.5),
                                    rnd.uniform(0, 6.2832), rnd.uniform(smin, smax)])
    return placed, scatter


TEXEL = 500.0 / 1024.0          # a detail-map texel, metres


def plant_fields(d, pl):
    """A ground plant's settings in the .trtrr (vtable fields; float unless noted). 0 model path, 7 a colour (vec4),
    8 / 9 ints (9 = draw distance, m: grass 64, bushes 50-60, flowers 32), 10 density, 11 / 12 the most / fewest
    clumps per detail-map texel at full density (main_grass01 2 / 1, main_grass02 4 / 4, flowers 3 / 1), 13-15 an editor
    colour (0..255), 16 / 17 the clumps' scale range, 18 a spacing (m). Checked against an in-game Poco Path screenshot:
    reading 11 / 12 as clumps per texel gives the wall of blades the game shows."""
    vt = pl.pos - struct.unpack_from('<i', d, pl.pos)[0]
    n = (struct.unpack_from('<H', d, vt)[0] - 4) // 2
    offs = [struct.unpack_from('<H', d, vt + 4 + 2 * i)[0] for i in range(n)]
    def f(i, fmt='<f', default=0.0):
        return struct.unpack_from(fmt, d, pl.pos + offs[i])[0] if i < n and offs[i] else default
    return {'range': int(f(9, '<i', 64)), 'density': f(10), 'most': f(11, default=1.0), 'fewest': f(12, default=1.0),
            'scale': [f(16, default=0.9), f(17, default=1.1)]}


def plant_grids(rf):
    """Every ground plant's density over the region at the detail maps' own resolution (one byte a texel), for the game
    to grow the plants around the player the way Scarlet does, instead of a fixed list."""
    gx = int(round((X1 - X0) / TEXEL)); gz = int(round((Z1 - Z0) / TEXEL))
    grids, info = {}, {}
    for tx, tz in tiles():
        base = tile_base(tx, tz)
        folder = base.rsplit('/', 1)[0] + '/'
        d = rf.file(base + '.trtrr')
        if d is None:
            continue
        r = fb.root(d)
        plants = r.vec_table(6)
        for mi, mname in enumerate(r.vec_string(8)):
            dm = rf.file(folder + mname)
            if dm is None:
                continue
            p, n = fb.root(dm).vec_raw(1)
            dens = np.frombuffer(dm[p:p + n], np.uint8).reshape(1024, 1024, 4)
            for ch in range(4):
                k = mi * 4 + ch
                if k >= len(plants):
                    continue
                pl = plants[k]
                model = os.path.normpath(folder + pl.string(0)).replace('\\', '/')
                name = model_name(model)
                info.setdefault(name, dict(plant_fields(d, pl), path=model))
                g = grids.setdefault(name, np.zeros((gz, gx), np.uint8))
                # region texel (i, j) -> this tile's texel
                xs = X0 + (np.arange(gx) + 0.5) * TEXEL
                zs = Z0 + (np.arange(gz) + 0.5) * TEXEL
                jj = ((xs - tx * 500) / TEXEL).astype(int)
                ii = ((zs + (tz + 1) * 500) / TEXEL).astype(int)
                cx = (jj >= 0) & (jj < 1024); cz = (ii >= 0) & (ii < 1024)
                if not cx.any() or not cz.any():
                    continue
                sub = dens[np.ix_(ii[cz], jj[cx], [ch])][..., 0]
                g[np.ix_(cz, cx)] = np.maximum(g[np.ix_(cz, cx)], sub)
    return grids, info, (gx, gz)


def town_dressing(rf):
    """Cabo Poco's plants and props, by guessing their instance files' names from every known model."""
    hs = set(rf.file_index)
    names = set()
    for n in rf.names:
        m = re.match(r'arc/field_graphicterrain_model((?:plants|objects)_[a-z0-9_]+?)\1', n)
        if m:
            names.add(m.group(1))
    placed = {}
    for o in sorted(names):
        for k in range(0, 120):
            p = '%sins_root_%s_%03d_X00_Z00.trins' % (TOWN, o, k)
            if fnv1a(p) in hs:
                m = instances(rf.file(p))
                placed.setdefault('field_graphic/terrain_model/%s/%s.trmdl' % (o, o), []).extend(m.tolist())
    return placed


def layer_textures(rf, out_dir):
    i = [k for k, n in enumerate(rf.names)
         if n.endswith('terrain_splat_texglobal_color_layer_arrayglobal_color_layer_array.bntx.trpak')][0]
    arr = [d for d in rf.pack(i).values() if d[:4] == b'BNTX'][0]
    strip = Image.new('RGB', (256, 256 * 60))
    for k in range(60):
        strip.paste(sv_bntx.read(arr, k)[1].convert('RGB'), (0, 256 * k))
    strip.save(os.path.join(out_dir, 'layers.png'))


def model_name(path):
    return path.rsplit('/', 1)[-1].replace('.trmdl', '')


def main(romfs, out_dir):
    rf = Romfs(romfs)
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(MODELS, exist_ok=True)
    rnd = random.Random(1)
    hc, sp = terrain(rf)
    np.asarray(hc, np.float16).tofile(os.path.join(out_dir, 'heights.bin'))
    Image.fromarray(sp).save(os.path.join(out_dir, 'splat.png'))
    layer_textures(rf, out_dir)
    placed, _ = trees_and_plants(rf, rnd)
    scatter = {}                 # ground plants are grown in the game from plants.bin (plant_grids)
    for k, v in town_dressing(rf).items():
        placed.setdefault(k, []).extend(v)
    # convert every model used
    blob = bytearray()
    index = {'placed': {}, 'scatter': {}}
    sizes = {}
    for path, mats in placed.items():
        name = model_name(path)
        dst = os.path.join(MODELS, name + '.glb')
        if not os.path.exists(dst):
            try:
                sv_model.MAX_TEX = 512 if 'tree' in name else 256
                sv_model.convert(rf, path, dst)
            except Exception as e:
                print('skip', name, e)
                continue
        a = np.asarray(mats, np.float32).reshape(-1, 16)
        index['placed'][name] = [len(blob), len(a)]
        blob += a.tobytes()
    for path, pts in scatter.items():
        name = model_name(path)
        dst = os.path.join(MODELS, name + '.glb')
        if not os.path.exists(dst):
            try:
                sv_model.MAX_TEX = 256
                sv_model.convert(rf, path, dst)
            except Exception as e:
                print('skip', name, e)
                continue
        a = np.asarray(pts, np.float32).reshape(-1, 4)
        # height at each point (bilinear on the corner grid)
        fx = a[:, 0] - X0; fz = a[:, 1] - Z0
        i0 = np.clip(np.floor(fx).astype(int), 0, hc.shape[1] - 2); j0 = np.clip(np.floor(fz).astype(int), 0, hc.shape[0] - 2)
        u = fx - i0; v = fz - j0
        y = (hc[j0, i0] * (1 - u) + hc[j0, i0 + 1] * u) * (1 - v) + (hc[j0 + 1, i0] * (1 - u) + hc[j0 + 1, i0 + 1] * u) * v
        keep = y > SEA + 0.2
        b = np.stack([a[:, 0], y, a[:, 1], a[:, 2], a[:, 3]], 1)[keep].astype(np.float32)
        index['scatter'][name] = [len(blob), len(b)]
        blob += b.tobytes()
    open(os.path.join(out_dir, 'instances.bin'), 'wb').write(bytes(blob))
    # ground plants as density grids (zlib per plant in plants.bin), grown around the player in the game
    grids, info, (gx, gz) = plant_grids(rf)
    pblob = bytearray()
    plants = {}
    for name, g in grids.items():
        if not os.path.exists(os.path.join(MODELS, name + '.glb')):
            try:
                sv_model.MAX_TEX = 256
                sv_model.convert(rf, info[name]['path'], os.path.join(MODELS, name + '.glb'))
            except Exception as e:
                print('skip', name, e)
                continue
        z = zlib.compress(g.tobytes(), 9)
        plants[name] = {k: v for k, v in info[name].items() if k != 'path'}
        plants[name]['data'] = [len(pblob), len(z)]
        pblob += z
    open(os.path.join(out_dir, 'plants.bin'), 'wb').write(bytes(pblob))
    meta = {'region': [X0, X1, Z0, Z1], 'sea': SEA, 'layer_repeat': 5.0, 'instances': index,
            'plants': {'texel': TEXEL, 'size': [gx, gz], 'list': plants}}
    json.dump(meta, open(os.path.join(out_dir, 'paldea.json'), 'w'), indent=0)
    print('placed', {k: v[1] for k, v in index['placed'].items()})
    print('scatter', {k: v[1] for k, v in index['scatter'].items()})





# --- Twinleaf on Cabo Poco ------------------------------------------------------------------------------------------
# Your house and Barry's stand where Cabo Poco's two houses are (their gardens / courtyard placements show the sites;
# the houses' own placement files weren't found). Twinleaf's other two houses go on the flattest free ground nearby.
SITES = {'player': (2293.0, -763.0), 'rival': (2466.0, -762.0)}
HOUSE_MODELS = {'rival': 'objects_un_t01house02'}     # Barry's house = Nemona's real house on its own site
MPT = 3.0                     # metres per Platinum tile when keeping people at their offsets from a house door


def layout(out_dir, town_json):
    T = json.load(open(town_json))
    M = json.load(open(os.path.join(out_dir, 'paldea.json')))
    X0_, X1_, Z0_, Z1_ = M['region']
    hc = np.fromfile(os.path.join(out_dir, 'heights.bin'), np.float16).astype(np.float32).reshape(Z1_ - Z0_ + 1, X1_ - X0_ + 1)
    blob = open(os.path.join(out_dir, 'instances.bin'), 'rb').read()
    def H(x, z):
        fx, fz = x - X0_, z - Z0_
        i, j = int(np.clip(fx, 0, hc.shape[1] - 2)), int(np.clip(fz, 0, hc.shape[0] - 2))
        u, v = fx - i, fz - j
        return float((hc[j, i] * (1 - u) + hc[j, i + 1] * u) * (1 - v) + (hc[j + 1, i] * (1 - u) + hc[j + 1, i + 1] * u) * v)
    taken = []
    for name, (off, cnt) in M['instances']['placed'].items():
        a = np.frombuffer(blob[off:off + cnt * 64], '<f4').reshape(-1, 16)
        taken += [(float(m[12]), float(m[14])) for m in a]
    houses, old = [], {h['key']: h for h in T['houses']}
    import sv_town
    rf = Romfs(ROMFS)
    for key, name in HOUSE_MODELS.items():
        if name not in T['models']:
            sv_model.MAX_TEX = 1024
            T['models'][name] = sv_town.convert(rf, name, MODELS, 1024)
    def place(key, x, z):
        mname = HOUSE_MODELS.get(key, old[key]['model'])
        m = T['models'][mname]
        door = [x, z + m['max'][2] + 0.8]
        y = min(H(x + dx, z + dz) for dx in (m['min'][0], 0, m['max'][0]) for dz in (m['min'][2], 0, m['max'][2]))
        houses.append({'key': key, 'model': mname, 'pos': [x, y, z], 'door': door})
    for k, (x, z) in SITES.items():
        place(k, x, z)
    # Twinleaf's other two houses: flat, open pads (16 x 12 m) you can walk to from your house, near the path
    G = 2                                                     # walk grid, metres
    gw, gh = (X1_ - X0_) // G, (Z1_ - Z0_) // G
    hg = np.array([[H(X0_ + i * G, Z0_ + j * G) for i in range(gw)] for j in range(gh)])
    ok = hg > M['sea'] + 0.5
    reach = np.zeros_like(ok)
    sx, sz = int((houses[0]['door'][0] - X0_) / G), int((houses[0]['door'][1] + 4 - Z0_) / G)
    from collections import deque
    q = deque([(sz, sx)]); reach[sz, sx] = True
    while q:
        j, i = q.popleft()
        for dj, di in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a, b = j + dj, i + di
            if 0 <= a < gh and 0 <= b < gw and ok[a, b] and not reach[a, b] and abs(hg[a, b] - hg[j, i]) <= 1.1 * G:
                reach[a, b] = True; q.append((a, b))
    best = []
    for j in range(8, gh - 8, 2):
        for i in range(8, gw - 8, 2):
            if not reach[j, i]:
                continue
            x, z = X0_ + i * G, Z0_ + j * G
            pad = hg[j - 3:j + 4, i - 4:i + 5]
            spread = pad.max() - pad.min()
            around = hg[max(0, j - 12):j + 13, max(0, i - 12):i + 13]
            wall = around.max() - hg[j, i]                    # high ground right next to it = a ravine
            near = min([abs(x - a) + abs(z - b) for a, b in taken] + [99])
            far = min(abs(x - h['pos'][0]) + abs(z - h['pos'][2]) for h in houses)
            if spread < 1.2 and wall < 6 and near > 15 and 50 < far < 200 and reach[j - 3:j + 4, i - 4:i + 5].all():
                best.append((spread + wall * 0.2 + far * 0.01, x, z))
    best.sort()
    print('reachable m2', int(reach.sum()) * G * G, 'candidate pads', len(best))
    for key in ('northeast', 'southwest'):
        for _, x, z in best:
            if all(abs(x - h['pos'][0]) + abs(z - h['pos'][2]) > 50 for h in houses):
                place(key, float(x), float(z))
                break
    # people / signs: same offset (in Platinum tiles, MPT m each) from their nearest Twinleaf house door
    by_key = {h['key']: h for h in houses}
    def moved(p):
        key = min(old, key=lambda k: (old[k]['door'][0] - p[0]) ** 2 + (old[k]['door'][1] - p[2]) ** 2)
        dx = (p[0] - old[key]['door'][0]) / T['tile'] * MPT
        dz = (p[2] - old[key]['door'][1]) / T['tile'] * MPT
        d = by_key[key]['door']
        x, z = d[0] + dx, d[1] + dz
        return [x, H(x, z), z]
    people = [dict(p, pos=moved(p['pos'])) for p in T.get('people', [])]
    signs = [dict(s, pos=moved(s['pos'])) for s in T.get('signs', [])]
    sp = by_key['player']['door']
    out = dict(T)
    out.update({'houses': houses, 'people': people, 'signs': signs, 'spawn': [sp[0], H(sp[0], sp[1] + 2.5), sp[1] + 2.5],
                'paldea': True})
    for k in ('grid', 'heights', 'grass_tiles', 'flower_tiles', 'water_tiles', 'walk_tiles', 'trees'):
        out.pop(k, None)
    json.dump(out, open(os.path.join(out_dir, 'cabo.json'), 'w'))
    print('houses', [(h['key'], [round(c, 1) for c in h['pos']]) for h in houses])


ROMFS = '/tmp/sv/romfs'

if __name__ == '__main__':
    if sys.argv[1] != '--layout':
        ROMFS = sys.argv[1]
    if len(sys.argv) > 3:
        MODELS = sys.argv[3]
    if sys.argv[1] != '--layout':
        main(sys.argv[1], sys.argv[2])
    layout(sys.argv[2], os.path.join(os.path.dirname(sys.argv[2].rstrip('/')), 'twinleaf.json'))
