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
    # spawn: the driest, flattest point nearest the middle
    gy, gx = np.gradient(h[:1024, :1024])
    ok = (np.hypot(gx, gy) < 0.15) & (h[:1024, :1024] > sea + 3)
    zz, xx = np.nonzero(ok)
    k = int(np.argmin((xx - 512.0) ** 2 + (zz - 512.0) ** 2))
    spawn = [float(xx[k]), float(h[zz[k], xx[k]]), float(zz[k])]
    json.dump({"region": [0, 1024, 0, 1024], "sea": sea, "water_top": hi, "layer_repeat": 5.0, "layer_repeats": reps,
               "layers": 8, "instances": {"placed": {}, "scatter": {}}, "area": a, "name": AREAS.get(a, a)},
              open(os.path.join(out, "paldea.json"), "w"), indent=0)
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
