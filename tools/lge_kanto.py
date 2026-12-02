#!/usr/bin/env python3
"""Kanto as one open world in Scarlet's look, laid out from Let's Go's field models (never shown).

    python3 tools/lge_kanto.py <Let's Go romfs> [out.npz]        (default build/world/kanto.npz)

Writes one region grid for tools/world_tiles.py (WORLD_PLAN.md): 2048 x 2048 m at 1 m (exactly 4 x 4 world tiles), scaled
to Scarlet's feel (SCALE across, VSCALE up), sea all round its edge. In the .npz: h (heights at the 2049 x 2049 corners),
splat (2048 x 2048 RGBA: two of Scarlet's 60 ground layers + weights), water (1024 x 1024, 2 m, NaN = none), trees
(x, y, z, yaw, scale, model index) + tree_models, tall / short grass densities (0.5 m), and meta (JSON: pieces' bounds,
towns, spawn).

How: every piece of every Let's Go area (bin/archive/field/areaNN/*.gfpak + forest/) is placed at its area's offset from
game/data/kanto_layout.json (tools/lge_kanto_layout.py). Its meshes are sorted by shader:
  FieldGroundShader*  the walkable ground: heights, and the ground layer (grass, or the material's ground texture by the
                      vertex colour: bright = ground, dark = grass; soil -> dirt path, sand -> sand, asphalt / road tile /
                      tile -> paving)
  FieldCliffShader* / FieldRockShader / FieldDefaultShader on steep faces   heights (cliffs, rock), rock layer
  FieldWaterShader*   the sea and rivers: water surface heights
  FieldTreeShader*    tree canopies: a mask, filled with Scarlet trees about every 6 m
  FieldGrassShader*   tall grass: a mask, grown as Scarlet's tall grass (wild Pokemon live there)
Land outside every piece (the seams where Viridian Forest, Mt Moon and Rock Tunnel join areas, and the edges of the
world) rises into hills away from the nearest walkable ground, so the seams become passes and the world is ringed by
high ground. 1 unit = 1 m; sea level y = 0.
"""
import glob, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import la_gfpak, sv_fb
from lge_model import read_mesh, bone_world
from scipy import ndimage

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
N = 6144                       # region grid, metres (a multiple of the 512 m world tile)
# Let's Go's Kanto is ~545 m across. Owner, 2 Dec 2026: x3 first, then "bigger, like Sword and Shield": routes x9 and
# towns x6 (owner: "make the towns bigger too, add more buildings"), joined smoothly (warp()), so the walk between towns is two to three times longer while a town keeps its buildings together.
SCALE, TOWN_SCALE, VSCALE = 9.0, 9.0, 3.0   # one scale: towns smaller than routes pinched the land between routes (Fuchsia)
U0 = 341.33                    # Let's Go metres (from X0 / Z0) at the grid's middle
BLEND = 30.0                   # Let's Go metres over which a town's scale eases into the route scale
WARP_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build/world/kanto_warp.json')
_towns_m = None


def warp(x_cm, z_cm):
    """Let's Go cm (stitched layout) -> grid metres: routes at SCALE, each town's area at TOWN_SCALE around its middle.
    The radial derivative never drops below TOWN_SCALE, so nothing folds."""
    global _towns_m
    if _towns_m is None:
        _towns_m = json.load(open(WARP_FILE))['towns'] if os.path.exists(WARP_FILE) else []
    u = (np.asarray(x_cm, np.float64) - X0) / 100.0
    v = (np.asarray(z_cm, np.float64) - Z0) / 100.0
    gx = N / 2 + SCALE * (u - U0)
    gz = N / 2 + SCALE * (v - U0)
    for t in _towns_m:
        cx, cz, rx, rz = t if len(t) == 4 else (t[0], t[1], t[2], t[2])
        # 1 on the edge of the town's rounded rectangle (a power-6 superellipse: an oval missed the corners of wide
        # towns like Fuchsia, whose ends then stretched into a bow tie)
        e = ((np.abs(u - cx) / rx) ** 6 + (np.abs(v - cz) / rz) ** 6) ** (1.0 / 6.0)
        d = (e - 1.0) * min(rx, rz)                          # roughly metres past it
        w = np.where(d <= 0, 1.0, np.where(d >= BLEND, 0.0, 0.5 + 0.5 * np.cos(np.pi * d / BLEND)))
        gx = gx + w * (TOWN_SCALE - SCALE) * (u - cx)
        gz = gz + w * (TOWN_SCALE - SCALE) * (v - cz)
    return gx, gz
SEA_CM = -22.0                 # Let's Go's sea surface
X0, Z0 = -18133.0, -44133.0    # Let's Go cm (in the stitched layout) at grid (0, 0): Kanto in the middle
EDGE = 220.0                   # the last metres before the grid's edge slope down into the open sea
# Scarlet layer numbers (assets/sv/paldea/layers.png)
L_GRASS, L_GRASS2, L_DARK, L_PATH, L_SOIL, L_SAND, L_ROCK, L_PAVE = 0, 1, 3, 20, 14, 16, 42, 52
L_MEADOW, L_LUSH, L_WORN, L_ROCK2 = 5, 11, 21, 43
TREES = ['plants_me_tree_oak02', 'plants_me_tree_beech04', 'plants_me_tree_oak03', 'plants_me_tree_beech10_cv00',
         'plants_me_tree_oak06', 'plants_me_tree_cypress01']
SEASIDE_TREES = ['plants_me_tree_palm01', 'plants_me_tree_palm02']
BUSHES = ['plants_me_bush01', 'plants_me_bush01_02', 'plants_me_bush03_02']


def blur(a, sigma):
    """gaussian_filter for big sigmas on big grids: blurred at 1/f size, then scaled back up (same result to the eye)."""
    f = int(max(1, sigma // 4))
    if f == 1:
        return ndimage.gaussian_filter(a, sigma)
    small = ndimage.gaussian_filter(a[::f, ::f].astype(np.float32), sigma / f)
    big = ndimage.zoom(small, f, order=1)
    out = np.empty(a.shape, np.float32)
    big = big[:a.shape[0], :a.shape[1]]
    out[:big.shape[0], :big.shape[1]] = big
    if big.shape[0] < a.shape[0]:
        out[big.shape[0]:, :] = out[big.shape[0] - 1:big.shape[0], :]
    if big.shape[1] < a.shape[1]:
        out[:, big.shape[1]:] = out[:, big.shape[1] - 1:big.shape[1]]
    return out


def ground_layer(name):
    n = name.lower()
    if 'sand' in n:
        return L_SAND
    if any(w in n for w in ('asphalt', 'roadtile', 'tile')):
        return L_PAVE
    return L_PATH


def raster(tris, grid, vals=None, out_vals=None, cell=1.0):
    """Rasterise world-space triangles (metres, grid units) into grid corners: keep the highest surface; carry a per-vertex
    value (vals, n x 3) into out_vals where the triangle wins."""
    H, W = grid.shape
    for k, t in enumerate(tris):
        x, y, z = t[:, 0] / cell, t[:, 1], t[:, 2] / cell
        x0, x1 = max(int(np.ceil(x.min())), 0), min(int(np.floor(x.max())), W - 1)
        z0, z1 = max(int(np.ceil(z.min())), 0), min(int(np.floor(z.max())), H - 1)
        if x0 > x1 or z0 > z1:
            continue
        gx, gz = np.meshgrid(np.arange(x0, x1 + 1), np.arange(z0, z1 + 1))
        d = (z[1] - z[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (z[0] - z[2])
        if abs(d) < 1e-9:
            continue
        l1 = ((z[1] - z[2]) * (gx - x[2]) + (x[2] - x[1]) * (gz - z[2])) / d
        l2 = ((z[2] - z[0]) * (gx - x[2]) + (x[0] - x[2]) * (gz - z[2])) / d
        l3 = 1 - l1 - l2
        inside = (l1 >= -1e-3) & (l2 >= -1e-3) & (l3 >= -1e-3)
        if not inside.any():
            continue
        hy = l1 * y[0] + l2 * y[1] + l3 * y[2]
        sub = grid[z0:z1 + 1, x0:x1 + 1]
        upd = inside & (hy > sub)
        sub[upd] = hy[upd]
        if vals is not None:
            v = l1[..., None] * vals[k, 0] + l2[..., None] * vals[k, 1] + l3[..., None] * vals[k, 2]
            out_vals[z0:z1 + 1, x0:x1 + 1][upd] = v[upd]


def pieces(romfs, layout):
    R = os.path.join(romfs, 'bin/archive/field')
    for area, (ox, oz) in layout.items():
        for pk in sorted(glob.glob(os.path.join(R, area, '*.gfpak'))):
            yield area, ox, oz, pk


def walk_piece(pk, ox, oz, raw=False):
    """Every drawn triangle of a piece, in grid metres: yields (shader, material name, tris n x 3 x 3, vertex colours)."""
    p = la_gfpak.Pack(pk)
    for i in range(len(p.entries)):
        try:
            r = sv_fb.root(p.data(i))
            meshes, groups, mats = r.vec_table(8), r.vec_table(7), r.vec_table(6)
            world = bone_world(r.vec_table(9))
        except Exception:
            continue
        if not meshes:
            continue
        for g in groups:
            bi, mi = g.scalar(0, 'I'), g.scalar(1, 'I')
            if mi >= len(meshes):
                continue
            try:
                v, polys = read_mesh(meshes[mi])
            except Exception:
                continue
            if 0 not in v:
                continue
            m = world[bi] if bi < len(world) else np.eye(4)
            w = v[0][:, :3] @ m[:3, :3].T + m[:3, 3]
            if raw:          # Let's Go metres from X0 / Z0
                w = np.stack([(w[:, 0] + ox - X0) / 100.0, w[:, 1] / 100.0, (w[:, 2] + oz - Z0) / 100.0], 1)
            else:
                gx, gz = warp(w[:, 0] + ox, w[:, 2] + oz)
                w = np.stack([gx, (w[:, 1] - SEA_CM) / 100.0 * VSCALE, gz], 1)
            col = v[7][:, :3] if 7 in v else np.ones((len(w), 3), np.float32)
            for mat, f in polys:
                if mat >= len(mats) or not len(f):
                    continue
                f = f.reshape(-1, 3)
                yield mats[mat].string(1) or '', mats[mat].string(0) or '', w[f], col[f]


def main():
    romfs = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'build/world/kanto.npz')
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    layout = json.load(open(os.path.join(ROOT, 'game/data/kanto_layout.json')))['areas']
    # each town's middle and radius (Let's Go metres), for warp(); kept for tools/lge_kanto_towns.py
    global _towns_m
    tm = {}
    for area, ox, oz, pk in pieces(romfs, layout):
        piece = os.path.basename(pk)[:-6]
        if not piece.startswith('town'):
            continue
        for shader, mname, tris, cols in walk_piece(pk, ox, oz, raw=True):
            if 'Ground' not in shader:
                continue
            q = tris.reshape(-1, 3)
            lo, hi = tm.get(piece[:7], (np.full(3, 1e9), np.full(3, -1e9)))
            tm[piece[:7]] = (np.minimum(lo, q.min(0)), np.maximum(hi, q.max(0)))
    _towns_m = [[round(float(lo[0] + hi[0]) / 2, 2), round(float(lo[2] + hi[2]) / 2, 2),
                 round(float(hi[0] - lo[0]) / 2, 2), round(float(hi[2] - lo[2]) / 2, 2)] for lo, hi in tm.values()]
    os.makedirs(os.path.dirname(WARP_FILE), exist_ok=True)
    json.dump({"towns": _towns_m, "names": list(tm)}, open(WARP_FILE, 'w'), indent=1)
    print('towns (Let\'s Go m: x, z, rx, rz):', dict(zip(tm, _towns_m)), flush=True)
    NEG = -1e9
    height = np.full((N + 1, N + 1), NEG, np.float32)           # walkable ground + cliffs (corners)
    mix = np.zeros((N + 1, N + 1, 2), np.float32)                # [ground share, ground layer]
    ground_h = np.full((N + 1, N + 1), NEG, np.float32)          # ground only (for the mix)
    rock = np.full((N + 1, N + 1), NEG, np.float32)
    trees = np.full((N + 1, N + 1), NEG, np.float32)
    grass = np.full((N * 2, N * 2), NEG, np.float32)             # tall grass, 0.5 m
    water_tris = []
    names = {}
    for area, ox, oz, pk in pieces(romfs, layout):
        piece = os.path.basename(pk)[:-6]
        lo, hi = np.full(3, 1e9), np.full(3, -1e9)
        for shader, mname, tris, cols in walk_piece(pk, ox, oz):
            if 'Water' in shader:
                water_tris.extend(tris)
                continue
            edge = np.linalg.norm(tris - np.roll(tris, 1, axis=1), axis=2).max(1)
            tris, cols = tris[edge < 60 * SCALE], cols[edge < 60 * SCALE]       # far-off backdrop mountains (Indigo Plateau's) aren't ground
            if not len(tris):
                continue
            if 'Ground' in shader:
                layer = ground_layer(mname.split('_com_', 1)[-1] if '_com_' in mname else mname)
                share = np.clip((cols.mean(2) - 0.3) / 0.5, 0, 1)
                vals = np.stack([share, np.full_like(share, layer)], 2)
                raster(tris, ground_h, vals, mix)
                raster(tris, height)
            elif 'Cliff' in shader or 'Rock' in shader:
                raster(tris, height)
                raster(tris, rock)
            elif 'Tree' in shader:
                raster(tris, trees)
            elif 'Grass' in shader:
                raster(tris, grass, cell=0.5)
            else:
                continue
            lo = np.minimum(lo, tris.reshape(-1, 3).min(0)); hi = np.maximum(hi, tris.reshape(-1, 3).max(0))
        if hi[0] > lo[0]:
            names[piece] = [round(float(lo[0]), 1), round(float(lo[2]), 1), round(float(hi[0]), 1), round(float(hi[2]), 1)]
        print(area, piece, flush=True)
    # water surface (2 m cells) and the seabed under it
    WN = N // 2
    W = np.full((WN, WN), np.nan, np.float32)
    for t in water_tris:
        x, y, z = t[:, 0] / 2, t[:, 1], t[:, 2] / 2
        x0, x1 = max(int(np.floor(x.min())), 0), min(int(np.ceil(x.max())), WN - 1)
        z0, z1 = max(int(np.floor(z.min())), 0), min(int(np.ceil(z.max())), WN - 1)
        if x0 > x1 or z0 > z1:
            continue
        gx, gz = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(z0, z1 + 1) + 0.5)
        d = (z[1] - z[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (z[0] - z[2])
        if abs(d) < 1e-9:
            continue
        l1 = ((z[1] - z[2]) * (gx - x[2]) + (x[2] - x[1]) * (gz - z[2])) / d
        l2 = ((z[2] - z[0]) * (gx - x[2]) + (x[0] - x[2]) * (gz - z[2])) / d
        inside = (l1 >= -0.01) & (l2 >= -0.01) & (1 - l1 - l2 >= -0.01)
        hy = l1 * y[0] + l2 * y[1] + (1 - l1 - l2) * y[2]
        sub = W[z0:z1 + 1, x0:x1 + 1]
        upd = inside & (np.isnan(sub) | (hy > sub))
        sub[upd] = hy[upd]
    wet = np.kron(~np.isnan(W), np.ones((2, 2), bool))
    wet = np.pad(wet, ((0, 1), (0, 1)), mode='edge')
    known = height > NEG / 2
    # a dry cell under a water sheet with no land drawn: the seabed, deeper away from the shore
    sea_only = wet & ~known
    if sea_only.any():
        dist = ndimage.distance_transform_edt(sea_only)
        height[sea_only] = -0.6 - np.minimum(dist * 0.25, 6.0)[sea_only]
        known = height > NEG / 2
    # hills: outside every piece the land rises with the distance to the nearest known ground, from that ground's height
    dist, (iz, ix) = ndimage.distance_transform_edt(~known, return_indices=True)
    base = height[iz, ix]
    rng = np.random.default_rng(7)
    k = SCALE / 3.0                  # the made-up land's distances were tuned at x3: keep its look at any scale
    dist = dist / k
    noise = blur(rng.standard_normal((N + 1, N + 1)).astype(np.float32), 24 * k)
    noise = noise / max(float(noise.std()), 1e-6) * 0.705          # the std a full-size sigma-24 blur of white noise x 60 has
    rise = np.minimum(dist * 0.22, 6.0) + np.minimum(np.maximum(dist - 25, 0) * 0.3, 45.0) \
        + np.maximum(noise, -2) * np.minimum(dist / 40, 1)
    hill = base + rise
    # past a coast the sea goes on: a made-up cell is ocean when most of the real ground within ~120 m is under water
    kf = blur(known.astype(np.float32), 120 * k)
    wf = blur((known & wet).astype(np.float32), 120 * k)
    sea_share = np.where(kf > 1e-4, wf / np.maximum(kf, 1e-4), 0)
    ocean = ~known & (sea_share > 0.3)
    ocean = ndimage.binary_opening(ocean, iterations=4)
    depth = -1.0 - np.minimum(ndimage.distance_transform_edt(ocean) * 0.15, 8.0)
    hill = np.where(ocean, depth, hill)
    W[np.isnan(W) & ocean[:N:2, :N:2]] = 0.0
    wet = wet | ocean
    h = np.where(known, height, hill)
    # smooth the made-up land, more the further it is from real ground (no ridges, no steps at the shore)
    soft = [blur(h, s_ * k) for s_ in (4, 12, 30)]
    t = np.clip(dist / 120, 0, 1)
    made = np.where(t < 0.5, soft[0] * (1 - 2 * t) + soft[1] * 2 * t, soft[1] * (2 - 2 * t) + soft[2] * (2 * t - 1))
    h = np.where(known, h, made)
    h = np.where(known | ocean, h, np.maximum(h, 0.4))         # made-up hills never sink under the sea
    # the grid's edge: everything slopes down into the open sea (the world's ocean tiles are 8 m deep)
    yy, xx = np.mgrid[0:N + 1, 0:N + 1]
    e = np.minimum(np.minimum(xx, N - xx), np.minimum(yy, N - yy)).astype(np.float32)
    f = np.clip(e / EDGE, 0, 1) ** 1.5
    h = np.where(known, h, h * f + (-8.0) * (1 - f))
    coast = ~known & (h < -0.3)
    W[np.isnan(W) & coast[:N:2, :N:2]] = 0.0
    wet = wet | coast
    # --- livelier real ground: Let's Go's routes are flat terraces with knife-edged steps (x3 tall here) ---
    share = mix[..., 0]
    gl = mix[..., 1].astype(np.int32)
    grd = ground_h > NEG / 2

    def fbm(sigma, seed):
        n_ = blur(np.random.default_rng(seed).standard_normal((N + 1, N + 1)).astype(np.float32), sigma)
        return n_ / max(float(n_.std()), 1e-6)
    town = np.zeros((N + 1, N + 1), bool)            # towns stay level (buildings, streets)
    for piece, (ax, az, bx, bz) in names.items():
        if piece.startswith('town'):
            town[max(int(az) - 15, 0):int(bz) + 16, max(int(ax) - 15, 0):int(bx) + 16] = True
    tsoft = blur(town.astype(np.float32), 20)
    dwet = ndimage.distance_transform_edt(~wet)
    amp = np.clip((dwet - 6) / 30, 0, 1) * np.clip(1 - tsoft * 1.5, 0, 1)
    roll = (fbm(40, 21) * 0.75 + fbm(12, 22) * 0.3) * amp       # gentle rises and dips, ~1 m, long and soft
    h = np.where(known & ~ocean, h + roll, h)
    h = np.where(known & (dwet > 2), blur(h, 1.3), h)            # rounded ledge edges instead of hard steps
    # Let's Go's dirt paths grew with the map (x9): a 3 m path is a 27 m field. Outside towns keep dirt only along the
    # middle of a wide path (a track 5-9 m wide with ragged edges); the rest goes back to grass
    pth = grd & (share > 0.5)          # towns too: streets instead of one big dirt yard
    d_in = ndimage.distance_transform_edt(pth)
    dmax = blur(ndimage.maximum_filter(d_in, size=41), 10)        # the path's half width nearby, smooth (no boxy ends)
    half = np.where(town, 4.5, 3.2) + 1.4 * fbm(18, 28) + 0.8 * fbm(5, 29)
    keep = np.clip(1.0 - (dmax - d_in - half) / 2.5, 0, 1)
    share = np.where(pth, share * keep, np.where(grd, share * np.clip(1.0 - (dmax - half) / 2.5, 0, 1)
                                                 * (share <= 0.5), share))
    # ground layers (per metre: two layers + weights)
    gy, gx = np.gradient(h)
    steep = np.hypot(gx, gy) > 0.9
    l0 = np.where(grd, L_LUSH, L_GRASS2)                                    # Scarlet's deeper field green (one base: no seams)
    l0 = np.where(known & ~grd, L_ROCK, l0)                                 # cliffs and rocks
    l1 = np.where(grd, np.where(gl > 0, gl, L_PATH), L_DARK)
    l1 = np.where(grd & town & (gl != L_SAND), L_PAVE, l1)                   # town streets: pale paving, lawns between
    w1 = np.where(grd, share, 0.0)
    # open grass: patches of meadow, lush and worn grass (the second layer where no path is), faded to nothing at a
    # patch's border and near paths, so the layer number changes only where its weight is zero
    road = ndimage.binary_dilation(grd & (share > 0.02), iterations=3)
    droad = np.clip(ndimage.distance_transform_edt(~road) / 5.0, 0, 1)
    pick = fbm(30, 23)
    kind = np.where(pick > 0.45, L_MEADOW, np.where(pick < -0.45, L_WORN, L_GRASS))
    edge = np.clip((np.abs(np.abs(pick) - 0.45)) * 5, 0, 1)
    pw = np.clip(fbm(9, 24) * 0.3 + 0.3, 0, 0.7) * edge * droad
    pat = grd & ~road
    l1 = np.where(pat, kind, l1); w1 = np.where(pat, pw, w1)
    w1 = np.where(~known, np.clip((dist - 30) / 60, 0, 0.7), w1)            # hills darken toward the tops
    l0 = np.where(steep, L_ROCK, l0)
    l1 = np.where(steep, L_ROCK2, l1)
    w1 = np.where(steep, np.clip(fbm(6, 25) * 0.4 + 0.3, 0, 0.7), w1)      # two rocks mixed on cliff faces
    l0 = np.where(wet & known & (h < 0.6), L_SAND, l0)                       # shores
    sp = np.stack([l0, l1, (1 - w1) * 255, w1 * 255], 2)[:N, :N].astype(np.uint8)
    # trees: Let's Go's canopies, refilled with Scarlet trees about 6 m apart (jittered), on dry ground
    can = (trees > NEG / 2)[:N, :N]
    can = ndimage.binary_opening(can, iterations=1)
    pts = []
    for z in range(0, N, 6):
        for x in range(0, N, 6):
            jx, jz = min(x + rng.uniform(0, 5), N - 1), min(z + rng.uniform(0, 5), N - 1)
            if can[int(jz), int(jx)] and not wet[int(jz), int(jx)] and h[int(jz), int(jx)] > 0.6:
                pts.append((jx, jz))
    # the made-up hills get woods too, thinner, so the land beyond the paths isn't bare
    for z in range(0, N, 9):
        for x in range(0, N, 9):
            jx, jz = min(x + rng.uniform(0, 8), N - 1), min(z + rng.uniform(0, 8), N - 1)
            if not known[int(jz), int(jx)] and dist[int(jz), int(jx)] > 6 and rng.random() < 0.35 \
                    and not steep[int(jz), int(jx)] and h[int(jz), int(jx)] > 0.6 and not wet[int(jz), int(jx)]:
                pts.append((jx, jz))
    # groves and bushes on the routes' open grass, near the walkable area's edges (the middles and paths stay open)
    rim = steep | ~known | wet
    drim = ndimage.distance_transform_edt(~rim)
    grove = fbm(25, 26)
    bush_pts = []
    for z in range(0, N, 4):
        for x in range(0, N, 4):
            jx, jz = min(x + rng.uniform(0, 3.5), N - 1), min(z + rng.uniform(0, 3.5), N - 1)
            iz_, ix_ = int(jz), int(jx)
            if not (grd[iz_, ix_] and not road[iz_, ix_] and not town[iz_, ix_] and not steep[iz_, ix_]
                    and 3 < drim[iz_, ix_] < 16 and droad[iz_, ix_] >= 1 and grass[min(iz_ * 2, N * 2 - 1), min(ix_ * 2, N * 2 - 1)] <= NEG / 2):
                continue
            g_ = grove[iz_, ix_]
            if g_ > 1.0 and rng.random() < 0.45:
                pts.append((jx, jz))
            elif g_ > 0.2 and rng.random() < 0.15:
                bush_pts.append((jx, jz))
    # the open middles too: groves where the grove noise is high, lone trees and bushes everywhere else (not on paths)
    for z in range(0, N, 4):
        for x in range(0, N, 4):
            jx, jz = min(x + rng.uniform(0, 3.5), N - 1), min(z + rng.uniform(0, 3.5), N - 1)
            iz_, ix_ = int(jz), int(jx)
            if not (grd[iz_, ix_] and not road[iz_, ix_] and not steep[iz_, ix_] and drim[iz_, ix_] >= 16
                    and droad[iz_, ix_] >= 1 and grass[min(iz_ * 2, N * 2 - 1), min(ix_ * 2, N * 2 - 1)] <= NEG / 2):
                continue
            g_ = grove[iz_, ix_]
            if town[iz_, ix_]:
                if rng.random() < 0.012:
                    pts.append((jx, jz))
                elif rng.random() < 0.03:
                    bush_pts.append((jx, jz))
            elif g_ > 1.3 and rng.random() < 0.5:
                pts.append((jx, jz))
            elif rng.random() < 0.006:
                pts.append((jx, jz))
            elif rng.random() < 0.02:
                bush_pts.append((jx, jz))
    # flower patches: on the meadow patches and town lawns (tools/lge_kanto_towns.py turns them into Scarlet flowers)
    flowers = []
    for z in range(0, N, 5):
        for x in range(0, N, 5):
            jx, jz = min(x + rng.uniform(0, 4.5), N - 1), min(z + rng.uniform(0, 4.5), N - 1)
            iz_, ix_ = int(jz), int(jx)
            if not grd[iz_, ix_] or road[iz_, ix_] or steep[iz_, ix_] or wet[iz_, ix_]:
                continue
            if (town[iz_, ix_] and rng.random() < 0.12) or \
                    (not town[iz_, ix_] and kind[iz_, ix_] == L_MEADOW and pw[iz_, ix_] > 0.25 and rng.random() < 0.18):
                flowers.append((round(jx, 1), round(float(h[iz_, ix_]), 2), round(jz, 1)))
    names_t = sorted(set(TREES + SEASIDE_TREES + BUSHES))
    tree_rows = []
    for (x, z) in pts:
        sea_near = wet[max(int(z) - 12, 0):int(z) + 12, max(int(x) - 12, 0):int(x) + 12].any()
        pool = SEASIDE_TREES if sea_near and rng.random() < 0.5 else TREES
        name = pool[int(rng.integers(len(pool)))]
        tree_rows.append([x, float(h[int(z), int(x)]) - 0.15, z, float(rng.uniform(0, 6.283)),
                          float(rng.uniform(0.85, 1.2)), names_t.index(name)])
    for (x, z) in bush_pts:
        tree_rows.append([x, float(h[int(z), int(x)]) - 0.05, z, float(rng.uniform(0, 6.283)),
                          float(rng.uniform(0.8, 1.3)), names_t.index(BUSHES[int(rng.integers(len(BUSHES)))])])
    # tall grass: Let's Go's encounter grass at 0.5 m, plus short grass over the open grass ground
    tall = (grass > NEG / 2).astype(np.uint8) * 255
    tall = ndimage.binary_dilation(tall > 0, iterations=1).astype(np.uint8) * 230
    dens = np.clip(70 + fbm(14, 27) * 55, 15, 170) * ((ground_h > NEG / 2) & (share < 0.35) & ~town)
    short = np.kron(dens[:N, :N], np.ones((2, 2), np.float32)).astype(np.uint8)
    # spawn: Pallet Town, on flat dry ground near its middle
    px0, pz0, px1, pz1 = names.get('town001_00', [400, 800, 450, 840])
    cx, cz = (px0 + px1) / 2, (pz0 + pz1) / 2
    ok = known & (np.hypot(gx, gy) < 0.1) & ~wet & ~(trees > NEG / 2)
    zz, xx = np.nonzero(ok[:N, :N])
    k = int(np.argmin((xx - cx) ** 2 + (zz - cz) ** 2))
    spawn = [float(xx[k]), float(h[zz[k], xx[k]]), float(zz[k])]
    towns = {k: [(v[0] + v[2]) / 2, (v[1] + v[3]) / 2] for k, v in names.items() if k.startswith('town')}
    meta = {"name": "Kanto", "scale": [SCALE, VSCALE], "town_scale": TOWN_SCALE, "warp_towns": _towns_m, "pieces": names, "towns": towns, "spawn": spawn,
            "source_origin_cm": [X0, Z0]}
    np.savez_compressed(out, h=h.astype(np.float32), splat=sp, water=W.astype(np.float32),
                        trees=np.asarray(tree_rows, np.float32), tree_models=np.array(names_t),
                        tall=tall, short=short, flowers=np.asarray(flowers, np.float32).reshape(-1, 3),
                        meta=np.array(json.dumps(meta)))
    print('trees %d, tall grass %d m2, water cells %d, spawn %s' % (len(pts), int((tall > 0).sum() / 4),
                                                                    int((~np.isnan(W)).sum()), spawn), '->', out)


if __name__ == '__main__':
    main()
