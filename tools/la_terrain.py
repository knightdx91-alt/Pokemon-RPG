#!/usr/bin/env python3
"""Legends Arceus terrain (Hisui = old Sinnoh) -> heights, ground layers and pictures, for building Sinnoh in Scarlet's style.

    python3 tools/la_terrain.py <la romfs> <out dir> [area ...]        (areas: area00 .. area05; default all)
    python3 tools/la_terrain.py --game <la romfs> <area> <game/assets/sv/hisui_<area>>   (one area for the game)

Each area is one pack, bin/archive/field/terrain/ha_<area>.gfpak (tools/la_gfpak.py), holding:
  * <area>_0_0.trtrr: 0 = {1..3: three floats}, 1 = {0 width, 1 depth (world units, 1025), 2 height scale, 3 ..., 4 2048},
    2 = {0, 1 = 1024 (splat size), 2 = 1025 (heightmap size)}, 4 = trees [9], 6 = ground plants [20], ... detail maps.
  * <area>_0_0_heightmap.bntx: 1025 x 1025 R32 float (format 0x1405) or R16 float (0xa05: area00, area05; the Icelands at 2049 x 2049 =
    two texels a unit), 0..1; height = value * trtrr 1.2.
    Row = z, column = x, one texel per world unit, world 0..1024 (checked: SrtInstanceBuffer tree positions sit on it).
  * <area>_0_0_splat_alpha.bntx: a 2-layer array of 1024 x 1024 BC7: 8 weights (layer 0 RGBA = materials 0-3, layer 1
    RGBA = 4-7), for the Terrain material <area>_0_0.trmtr: SplatColor0..7 (cliff, grass, soil, gravel ... albedos),
    SplatST<k> = repeats per ... (5 / 2.5 / 1 units), TriplanarLayerCount 2 (the first two, the cliffs, are projected
    from the sides on steep ground).
Writes per area: <area>.npz (height in units, weights 8 x 1024 x 1024 uint8), <area>_top.png (top-down picture: each
texel = its layers' average colours by weight, hill-shaded), and a contact sheet of all areas.
"""
import glob
import json
import os
import struct
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import la_gfpak  # noqa: E402
import sv_bntx  # noqa: E402
import sv_fb as fb  # noqa: E402
import sv_model  # noqa: E402
from sv_trinity import fnv1a  # noqa: E402

AREAS = {"area00": "Jubilife Village", "area01": "Obsidian Fieldlands", "area02": "Crimson Mirelands",
         "area03": "Cobalt Coastlands", "area04": "Coronet Highlands", "area05": "Alabaster Icelands"}


def by_name(pk, name):
    i = pk.name_hash.get(fnv1a(name))
    return None if i is None else pk.data(i)


class _One:
    def __init__(self, pk):
        self.pk = pk

    def file(self, p):
        return by_name(self.pk, p.rsplit("/", 1)[-1])


def area(romfs, a):
    pk = la_gfpak.Pack(os.path.join(romfs, "bin/archive/field/terrain/ha_%s.gfpak" % a))
    t = fb.root(by_name(pk, a + "_0_0.trtrr"))
    dims = t.table(1)
    w = dims.scalar(0, "f")
    hscale = dims.scalar(2, "f")
    arr = sv_bntx.read(by_name(pk, a + "_0_0_heightmap.bntx"))[2]["array"]
    # R32 float (0x1405) in most areas, R16 float (0xa05) in Jubilife and the Icelands; the Icelands' map is 2049 wide
    raw = (arr.view(np.float16) if arr.dtype == np.uint16 else arr).astype(np.float32)   # 0xa05 = R16 FLOAT
    step = (raw.shape[0] - 1) // 1024
    raw = raw[::step, ::step]
    hole = raw > 1.5                       # a few texels carry huge values: holes (cave mouths) in the terrain
    raw[hole] = 0.0
    h = raw * hscale
    sb = by_name(pk, a + "_0_0_splat_alpha.bntx")
    wts = np.concatenate([np.asarray(sv_bntx.read(sb, layer=k)[1].convert("RGBA")) for k in range(2)], axis=2)
    mat = sv_model.material_table(_One(pk), "", [a + "_0_0.trmtr"])["TerrainMaterial"]
    cols, names = [], []
    for k in range(8):
        tn = mat["textures"].get("SplatColor%d" % k)
        d = by_name(pk, tn) if tn else None
        img = sv_bntx.read(d)[1].convert("RGB") if d else None
        names.append(tn)
        cols.append(np.asarray(img, np.float32).reshape(-1, 3).mean(0) if img is not None else np.array([128.0] * 3))
    return {"height": h, "hole": hole, "weights": wts, "size": w, "hscale": hscale, "colors": np.array(cols), "layers": names}


def top_picture(A):
    h = A["height"][:1024, :1024]
    wt = A["weights"].astype(np.float32)
    s = wt.sum(2, keepdims=True)
    rgb = (wt @ A["colors"]) / np.maximum(s, 1)
    gy, gx = np.gradient(h)
    shade = np.clip(0.75 + (-gx * 0.7 - gy * 0.7) * 0.25, 0.35, 1.25)
    return Image.fromarray(np.clip(rgb * shade[..., None], 0, 255).astype(np.uint8))


def water_level(romfs, a):
    """Lowest and highest y of the area's water mesh (bin/archive/field/model/pack/ha_<area>.gfpak, ground_<area>_water01)."""
    pk = la_gfpak.Pack(os.path.join(romfs, "bin/archive/field/model/pack/ha_%s.gfpak" % a))
    d = by_name(pk, "ground_%s_water01.trmdl" % a)
    if d is None:
        return None, None
    import sv_fb as _fb
    r = _fb.root(d)
    msh = _fb.root(by_name(pk, r.vec_table(1)[0].string(0)))
    buf = _fb.root(by_name(pk, msh.string(2)))
    ys = []
    for me, bb in zip(msh.vec_table(1), buf.vec_table(1)):
        v = sv_model.read_vertices(bb.vec_table(1)[0].vec_bytes(0), me.vec_table(3)[0])
        ys.append(v["pos"][:, 1])
    y = np.concatenate(ys)
    return float(y.min()), float(y.max())


# Placements of the area's objects (rocks, cliffs, buildings, camps ...) live in bin/archive/field/resident_release.gfpak:
# member 81 = the object catalogue (658 entries: 0 = u64 id = FNV-1a 64 of the model's base name, then the model / collision
# paths), and per area one list of objects plus one list of resource objects (ore crystals, shakeable trees). Entry: 0 name,
# 2 = catalogue id, 4 (objects) or 3 (resource objects) = [transform]: 7 position xyz, 8 rotation xyz (degrees), 9 scale xyz.
# Which member is which area was found by decoding them all (positions inside 0..1024 and area names in the models).
RESIDENT = "bin/archive/field/resident_release.gfpak"
PLACEMENTS = {"area00": [95], "area01": [1087, 1093], "area02": [1149, 1155], "area03": [1366, 1372],
              "area04": [1521, 1527], "area05": [1676, 1682]}
WALK_ON = ("paving", "stairs", "bridge", "floor", "road", "step", "carpet", "mat", "water", "puddle", "flower", "grass")


def catalogue(rp):
    out = {}
    for e in fb.root(rp.data(81)).vec_table(0):
        paths = []
        for k in range(1, 16):
            try:
                s = e.string(k)
            except Exception:
                continue
            if s and s.startswith("bin/"):
                paths.append(s)
        out[e.scalar(0, "Q")] = paths
    return out


def euler_matrix(rx, ry, rz, s):
    """Columns x, y, z of Rz * Ry * Rx * S (degrees), as the 16 floats the scene reads (axis columns, translation last)."""
    a, b, c = np.radians([rx, ry, rz])
    Rx = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    Ry = np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]])
    Rz = np.array([[np.cos(c), -np.sin(c), 0], [np.sin(c), np.cos(c), 0], [0, 0, 1]])
    return (Rz @ Ry @ Rx) * np.array(s)[None, :]


def placements(romfs, a):
    """[(model base name, 16-float matrix)] for the area's objects and resource objects."""
    rp = la_gfpak.Pack(os.path.join(romfs, RESIDENT))
    cat = catalogue(rp)
    out = []
    for idx in PLACEMENTS.get(a, []):
        for e in fb.root(rp.data(idx)).vec_table(0):
            paths = cat.get(e.scalar(2, "Q"))
            if not paths:
                continue
            mdl = [p for p in paths if p.endswith(".trmdl")][0].rsplit("/", 1)[1][:-6]
            xf = None
            for f in (4, 3):
                try:
                    v = e.vec_table(f)
                    if v and v[0].off(7):
                        xf = v[0]
                        break
                except Exception:
                    pass
            if xf is None:
                continue
            pos = [xf.table(7).scalar(k, "f") for k in range(3)] if xf.off(7) else [0, 0, 0]
            rot = [xf.table(8).scalar(k, "f") for k in range(3)] if xf.off(8) else [0, 0, 0]
            scl = [xf.table(9).scalar(k, "f", 1.0) for k in range(3)] if xf.off(9) else [1, 1, 1]
            R = euler_matrix(rot[0], rot[1], rot[2], scl)
            m = np.zeros(16, np.float32)
            m[0:3], m[4:7], m[8:11] = R[:, 0], R[:, 1], R[:, 2]
            m[12:15] = pos
            m[15] = 1
            out.append((mdl, m))
    return out


def trees(pk, a):
    """[(model, 16-float matrix)] from the trtrr's tree list (field 4: {0 model, 1 [SrtInstanceBuffer files]})."""
    r = fb.root(by_name(pk, a + "_0_0.trtrr"))
    out = []
    for t in r.vec_table(4):
        mdl = t.string(0)[:-6]
        for f in t.vec_string(1):
            d = by_name(pk, f)
            if d is None:
                continue
            tb = fb.root(d).table(4)
            if tb is None:
                continue
            q, n = tb.vec_raw(0)
            for m in np.frombuffer(d[q:q + n // 64 * 64], "<f4").reshape(-1, 16):
                out.append((mdl, m.copy()))
    return out


def plants(pk, a):
    """Ground plants: {model: settings} and their density grids (2048 x 2048, one byte a texel = 0.5 unit), from the trtrr's
    field 6 (same fields as Scarlet's, tools/sv_paldea.plant_fields) and the 5 detail maps (4 plants each)."""
    import sv_paldea
    d = by_name(pk, a + "_0_0.trtrr")
    r = fb.root(d)
    pl = r.vec_table(6)
    info, grids = {}, {}
    for mi in range(5):
        dm = by_name(pk, "%s_0_0_detailmap_%d.trtbf" % (a, mi))
        if dm is None:
            continue
        q, n = fb.root(dm).vec_raw(1)
        side = int(round((n // 4) ** 0.5))
        dens = np.frombuffer(dm[q:q + side * side * 4], np.uint8).reshape(side, side, 4)
        for ch in range(4):
            k = mi * 4 + ch
            if k >= len(pl):
                continue
            name = pl[k].string(0)[:-6]
            g = dens[..., ch]
            if not g.any():
                continue
            info[name] = sv_paldea.plant_fields(d, pl[k])
            grids[name] = np.maximum(grids.get(name, np.zeros_like(g)), g)
    return info, grids, side


class Models:
    """Find a model's files: the area's terrain pack, its model pack, the loose bin/field/model/pack, then every other
    area's model pack (resident_bg_parts_model holds the ore crystals and shakeable trees)."""
    def __init__(self, romfs, a):
        base = os.path.join(romfs, "bin/archive/field")
        self.packs = [la_gfpak.Pack(os.path.join(base, "terrain/ha_%s.gfpak" % a)),
                      la_gfpak.Pack(os.path.join(base, "model/pack/ha_%s.gfpak" % a)),
                      la_gfpak.Pack(os.path.join(base, "model/pack/resident_bg_parts_model.gfpak"))]   # resource objects
        self.loose = os.path.join(romfs, "bin/field/model/pack")
        self.more = sorted(glob.glob(os.path.join(base, "model/pack/ha_area0?.gfpak")))
        self.current = None

    def file(self, p):
        name = p.rsplit("/", 1)[-1]
        for pk in self.packs:
            d = by_name(pk, name)
            if d is not None:
                return d
        f = os.path.join(self.loose, name)
        if os.path.isfile(f):
            return open(f, "rb").read()
        while self.more:
            pk = la_gfpak.Pack(self.more.pop(0))
            self.packs.append(pk)
            d = by_name(pk, name)
            if d is not None:
                return d
        raise KeyError(p)


def glb_bounds(path):
    b = open(path, "rb").read()
    n = struct.unpack_from("<I", b, 12)[0]
    j = json.loads(b[20:20 + n])
    lo, hi = np.full(3, 1e9), np.full(3, -1e9)
    for m in j.get("meshes", []):
        for pr in m["primitives"]:
            acc = j["accessors"][pr["attributes"]["POSITION"]]
            lo = np.minimum(lo, acc["min"]); hi = np.maximum(hi, acc["max"])
    return lo, hi


def glb_tris(path):
    """All triangles of a glb (n x 3 x 3, model space)."""
    b = open(path, "rb").read()
    n = struct.unpack_from("<I", b, 12)[0]
    j = json.loads(b[20:20 + n])
    binoff = 20 + n + 8
    def acc(i):
        a = j["accessors"][i]; v = j["bufferViews"][a["bufferView"]]
        comp = {5126: "<f4", 5125: "<u4", 5123: "<u2", 5121: "u1"}[a["componentType"]]
        k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        o = binoff + v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(b, comp, a["count"] * k, o).reshape(a["count"], k)
    out = []
    for m in j["meshes"]:
        for pr in m["primitives"]:
            P = acc(pr["attributes"]["POSITION"]).astype(np.float64)
            I = acc(pr["indices"]).reshape(-1, 3).astype(np.int64)
            out.append(P[I])
    return np.concatenate(out) if out else np.zeros((0, 3, 3))


def water_grid(out, tris, size=512):
    """Water surface height per 2-unit cell (NaN = no water), rasterised from the water triangles (world space)."""
    W = np.full((size, size), np.nan, np.float32)
    cell = 1024.0 / size
    if True:
        if True:
            for tri in tris:
                x, y, z = tri[:, 0] / cell, tri[:, 1], tri[:, 2] / cell
                x0, x1 = max(int(np.floor(x.min())), 0), min(int(np.ceil(x.max())), size - 1)
                z0, z1 = max(int(np.floor(z.min())), 0), min(int(np.ceil(z.max())), size - 1)
                if x0 > x1 or z0 > z1:
                    continue
                gx, gz = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(z0, z1 + 1) + 0.5)
                d = (z[1] - z[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (z[0] - z[2])
                if abs(d) < 1e-9:
                    continue
                l1 = ((z[1] - z[2]) * (gx - x[2]) + (x[2] - x[1]) * (gz - z[2])) / d
                l2 = ((z[2] - z[0]) * (gx - x[2]) + (x[0] - x[2]) * (gz - z[2])) / d
                l3 = 1 - l1 - l2
                inside = (l1 >= -0.01) & (l2 >= -0.01) & (l3 >= -0.01)
                hy = l1 * y[0] + l2 * y[1] + l3 * y[2]
                sub = W[z0:z1 + 1, x0:x1 + 1]
                upd = inside & (np.isnan(sub) | (hy > sub))
                sub[upd] = hy[upd]
    np.asarray(W, np.float16).tofile(os.path.join(out, "water.bin"))
    return int((~np.isnan(W)).sum())


def export_game(romfs, a, out, models_out=None):
    """One area for the game's Scarlet-land scene (scripts/la_hisui.gd, same formats as tools/sv_paldea.py): heights.bin
    (float16 1025 x 1025 corners, 1 unit apart), splat.png (R, G = the two strongest of the 8 layers, B, A = their
    weights), layers.png (the 8 layer albedos, 256 px, stacked), paldea.json (region 0..1024, sea = the water mesh's
    lowest y, per-layer repeat from SplatST), layout.json (spawn on dry flat ground near the middle), water.glb."""
    os.makedirs(out, exist_ok=True)
    A = area(romfs, a)
    h = A["height"]
    np.asarray(h, np.float16).tofile(os.path.join(out, "heights.bin"))
    w = A["weights"].astype(np.int32)
    order = np.argsort(-w, axis=2)
    i0, i1 = order[..., 0], order[..., 1]
    w0 = np.take_along_axis(w, i0[..., None], 2)[..., 0]
    w1 = np.take_along_axis(w, i1[..., None], 2)[..., 0]
    s = np.maximum(w0 + w1, 1)
    sp = np.stack([i0, i1, w0 * 255 // s, w1 * 255 // s], 2).astype(np.uint8)
    Image.fromarray(sp, "RGBA").save(os.path.join(out, "splat.png"))
    pk = la_gfpak.Pack(os.path.join(romfs, "bin/archive/field/terrain/ha_%s.gfpak" % a))
    mat = sv_model.material_table(_One(pk), "", [a + "_0_0.trmtr"])["TerrainMaterial"]
    strip = Image.new("RGB", (256, 256 * 8), (128, 128, 128))
    reps = []
    for k in range(8):
        tn = mat["textures"].get("SplatColor%d" % k)
        d = by_name(pk, tn) if tn else None
        if d is not None:
            strip.paste(sv_bntx.read(d)[1].convert("RGB").resize((256, 256)), (0, 256 * k))
        reps.append(float((mat["vec4"].get("SplatST%d" % k) or [5.0])[0]))
    strip.save(os.path.join(out, "layers.png"))
    lo, hi = water_level(romfs, a)
    sea = lo if lo is not None else -1.0
    if lo is not None:                   # the water surfaces themselves (lakes and rivers sit at several heights)
        mp = la_gfpak.Pack(os.path.join(romfs, "bin/archive/field/model/pack/ha_%s.gfpak" % a))
        sv_model.MAX_TEX = 256
        sv_model.convert(_One(mp), "ground_%s_water01.trmdl" % a, os.path.join(out, "water.glb"))
    water_tris = [glb_tris(os.path.join(out, "water.glb"))] if lo is not None else []
    # objects, resource objects and trees -> models (build/la/la_<name>.glb, uploaded to R2 sv/v<N>) + instances.bin
    models_out = models_out or "build/la"
    os.makedirs(models_out, exist_ok=True)
    finder = Models(romfs, a)
    items = placements(romfs, a) + trees(pk, a)
    groups = {}
    for name, m in items:
        groups.setdefault(name, []).append(m)
    blob, placed, blockers, missing = bytearray(), {}, [], []
    def convert(name, tex):
        dst = os.path.join(models_out, "la_%s.glb" % name)
        if not os.path.exists(dst):
            try:
                sv_model.MAX_TEX = tex
                sv_model.convert(finder, name + ".trmdl", dst)
            except Exception as ex:
                missing.append("%s (%s)" % (name, str(ex)[:60]))
                return None
        if not os.path.exists(dst):
            missing.append(name + " (nothing drawable)")
            return None
        return dst
    for name, ms in sorted(groups.items()):
        dst = convert(name, 512 if ("tree" in name or "cliff" in name) else 256)
        if dst is None:
            continue
        lo3, hi3 = glb_bounds(dst)
        size = float(np.max(hi3 - lo3))
        a16 = np.asarray(ms, np.float32).reshape(-1, 16)
        rng = max(120.0, size * 12.0, 380.0 if "tree" in name else 0.0)
        placed["la_" + name] = [len(blob), len(a16), float(min(900.0, rng))]
        blob += a16.tobytes()
        # no box for huge landforms (a box around a curved cliff ring would wall off its inside; slopes stop you there)
        solid = not any(w in name for w in WALK_ON) and (hi3[1] - lo3[1]) > 0.6 and not name.startswith("plants_") \
            and max(hi3[0] - lo3[0], hi3[2] - lo3[2]) < 40.0
        if solid:
            for m in a16:                    # an oriented box per object: centre x, z, axis (cos, sin) and half sizes
                c = (lo3 + hi3) / 2
                X, Z = m[0:3], m[8:11]
                sx, sz = float(np.linalg.norm(X)), float(np.linalg.norm(Z))
                wx = m[12] + X[0] * c[0] + Z[0] * c[2]
                wz = m[14] + X[2] * c[0] + Z[2] * c[2]
                ang = float(np.arctan2(X[2], X[0]))
                blockers.append([round(float(wx), 2), round(float(wz), 2), round(ang, 4),
                                 round((hi3[0] - lo3[0]) / 2 * sx * 0.85, 2), round((hi3[2] - lo3[2]) / 2 * sz * 0.85, 2)])
        if "_water0" in name:                # placed river / pond surfaces: part of the water map too
            local = glb_tris(dst)
            for m in a16:
                R = np.stack([m[0:3], m[4:7], m[8:11]], 1).astype(np.float64)
                water_tris.append(local @ R.T + m[12:15])
    open(os.path.join(out, "instances.bin"), "wb").write(bytes(blob))
    wcells = water_grid(out, np.concatenate(water_tris)) if water_tris else 0
    # spawn: the driest, flattest point nearest the middle, clear of every object (trees, rocks, buildings)
    gy, gx = np.gradient(h[:1024, :1024])
    ok = (np.hypot(gx, gy) < 0.15) & (h[:1024, :1024] > sea + 3)
    W = np.fromfile(os.path.join(out, "water.bin"), np.float16).astype(np.float32).reshape(512, 512) if wcells else None
    if W is not None:
        ok &= ~(np.repeat(np.repeat(W, 2, 0), 2, 1) > h[:1024, :1024] - 0.3)
    for name, ms in groups.items():
        dst = os.path.join(models_out, "la_%s.glb" % name)
        if not os.path.exists(dst):
            continue
        lo3, hi3 = glb_bounds(dst)
        for m in ms:
            r = int(min(12.0, max(2.0, float(np.max(hi3 - lo3)) * 0.6 * float(np.linalg.norm(m[0:3]))))) + 2
            x, z = int(m[12]), int(m[14])
            ok[max(z - r, 0):max(z + r, 0), max(x - r, 0):max(x + r, 0)] = False
    zz, xx = np.nonzero(ok)
    k = int(np.argmin((xx - 512.0) ** 2 + (zz - 512.0) ** 2))
    spawn = [float(xx[k]), float(h[zz[k], xx[k]]), float(zz[k])]
    # ground plants (density grids, grown around the player like Scarlet's)
    import zlib
    pinfo, pgrids, side = plants(pk, a)
    pblob, plist = bytearray(), {}
    for name, g in pgrids.items():
        if convert(name, 256) is None:
            continue
        z = zlib.compress(g.tobytes(), 9)
        plist["la_" + name] = dict(pinfo[name], data=[len(pblob), len(z)])
        pblob += z
    open(os.path.join(out, "plants.bin"), "wb").write(bytes(pblob))
    json.dump({"region": [0, 1024, 0, 1024], "sea": sea, "water_top": hi, "layer_repeat": 5.0, "layer_repeats": reps,
               "layers": 8, "instances": {"placed": placed, "scatter": {}}, "area": a, "name": AREAS.get(a, a),
               "plants": {"texel": 1024.0 / side, "size": [side, side], "list": plist},
               "water_grid": [512, 2.0] if wcells else None, "blockers": blockers},
              open(os.path.join(out, "paldea.json"), "w"), indent=0)
    print(a, "%d objects / trees in %d models, %d ground plants, %d blockers, %d water cells; missing %s" % (
        len(items), len(placed), len(plist), len(blockers), wcells, missing[:8]))
    json.dump({"tile": 4.0, "size": [1024.0, 1024.0], "origin_tiles": [0, 0], "pad": 0, "people": [], "signs": [],
               "people_models": [], "models": {}, "houses": [], "player_speeds": {"walk": 1.9, "run": 6.0},
               "spawn": spawn, "paldea": True}, open(os.path.join(out, "layout.json"), "w"), indent=0)
    print(a, "sea %.2f..%s, spawn %s, layer repeats %s" % (sea, hi, [round(v) for v in spawn], reps))


def main():
    if sys.argv[1] == "--game":
        export_game(sys.argv[2], sys.argv[3], sys.argv[4])
        return
    romfs, out = sys.argv[1], sys.argv[2]
    names = sys.argv[3:] or list(AREAS)
    os.makedirs(out, exist_ok=True)
    tiles = []
    for a in names:
        A = area(romfs, a)
        np.savez_compressed(os.path.join(out, a + ".npz"), height=A["height"].astype(np.float32), hole=A["hole"], weights=A["weights"],
                            hscale=A["hscale"], layers=np.array(A["layers"]))
        img = top_picture(A)
        img.save(os.path.join(out, a + "_top.png"))
        tiles.append((a, img))
        print("%s %-20s %d units, height 0..%.1f (max %.1f), %d hole texels, layers %s" % (
            a, AREAS.get(a, ""), A["size"], A["hscale"], float(A["height"].max()), int(A["hole"].sum()),
            [n.replace("ha_%s_" % a, "").replace("_alb.bntx", "") if n else None for n in A["layers"]]))
    sheet = Image.new("RGB", (512 * 3, 512 * ((len(tiles) + 2) // 3)), (20, 20, 20))
    for k, (a, img) in enumerate(tiles):
        sheet.paste(img.resize((512, 512)), (512 * (k % 3), 512 * (k // 3)))
    sheet.save(os.path.join(out, "hisui_sheet.png"))


if __name__ == "__main__":
    main()
