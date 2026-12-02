#!/usr/bin/env python3
"""Pallet Town in Scarlet's style (owner, 1 Dec 2026: the first test town of the new look; start from Kanto and go up).

    python3 tools/sv_pallet.py <game dir> [<scarlet romfs> for models not converted yet]

Layout from HeartGold's Pallet Town (game/assets/field/pallet_town/map.json: one 32 x 32-tile cell, its warps = the three
doors, its people and signs; text from pokeheartgold msg_0446_T01), every tile TILE metres. The land around it is made
here the way Scarlet's land works (tools/sv_paldea.py formats, read by scripts/sv_land.gd): a flat town plateau, the
forest border rising into wooded hills, the water channel running south to a beach and the sea, and Route 1 leaving
north between the trees with tall grass on both sides. Ground = Scarlet's 60-layer splat array (assets/sv/paldea/
layers.png), trees / hedges / lawn / flowers / tall grass = Scarlet models already on R2 (sv/v4), houses = Cabo Poco's.

Coordinates: metres, +x east, +z south, the town's north-west corner at (0, 0). Writes game/assets/sv/pallet/:
heights.bin (float16 corners at 1 m), splat.png, layers.png, instances.bin, plants.bin, paldea.json, pallet.json.
"""
import json
import os
import random
import shutil
import struct
import sys
import zlib

import numpy as np
from PIL import Image

TILE = 4.0
X0, X1, Z0, Z1 = -160, 288, -260, 320       # region (metres): the town is 0..128 in both
SEA = 0.0
TOWN_Y = 3.0
TEXEL = 0.5                                 # ground-plant density grid
CELL = (32, 11)                             # Pallet's cell in HeartGold's world (tile = cell * 32 + local)
# Scarlet ground layers (assets/sv/paldea/layers.png): picked by eye from the 60
L_GRASS, L_GRASS2, L_PATH, L_SAND, L_ROCK, L_FOREST, L_SEABED = 5, 1, 20, 16, 42, 3, 7
HOUSE_MODELS = {"player": "objects_un_t01house01", "rival": "objects_un_t02house01", "lab": "objects_un_t01house02"}
DOORS = {"WARP_MAP_PALLET_TOWN_REDS_HOUSE_1F": "player", "WARP_MAP_PALLET_TOWN_BLUES_HOUSE_1F": "rival",
         "WARP_MAP_PALLET_TOWN_OAKS_LAB": "lab"}
TREES = ["plants_me_tree_beech04", "plants_me_tree_beech08_cv01", "plants_me_tree_oak02", "plants_me_tree_oak03",
         "plants_me_tree_cypress01", "plants_me_tree_beech10_cv00"]
LAWN, TALL = "plants_me_level_grass01", "plants_me_main_grass01"
FLOWERS = ["plants_me_cosmos02_yellow", "plants_me_cosmos02_pink", "plants_me_amapola01_white"]
HEDGE = "objects_un_t01hedge01"
# HeartGold's people: script -> line (msg_0446_T01); Cameron (FLAG_HIDE_CAMERON) is a post-game visitor, left out
PEOPLE = {"_EV_scr_seq_T01_000 + 1": ("npc_tr1510_villagerf", 0), "_EV_scr_seq_T01_001 + 1": ("npc_tr1500_villagerm", 1)}
SIGNS = {"_EV_scr_seq_T01_002 + 1": ["Pallet Town", "A Pure White Beginning"],
         "_EV_scr_seq_T01_003 + 1": ["{PLAYER}'s House"], "_EV_scr_seq_T01_005 + 1": ["{RIVAL}'s House"],
         "_EV_scr_seq_T01_004 + 1": ["Oak Pokémon Research Lab"]}
HGSS_TEXT = "/home/user/pokeheartgold/files/msgdata/msg/msg_0446_T01.json"


def glb_bounds(path):
    b = open(path, "rb").read()
    n = struct.unpack_from("<I", b, 12)[0]
    j = json.loads(b[20:20 + n])
    lo, hi = np.full(3, 1e9), np.full(3, -1e9)
    for m in j.get("meshes", []):
        for pr in m["primitives"]:
            a = j["accessors"][pr["attributes"]["POSITION"]]
            lo = np.minimum(lo, a["min"]); hi = np.maximum(hi, a["max"])
    return lo.tolist(), hi.tolist()


def model_file(name, models_dir):
    """A converted model: build/sv, else download it from R2 (the game's own copy)."""
    p = os.path.join(models_dir, name + ".glb")
    if not os.path.exists(p):
        import urllib.request
        os.makedirs(models_dir, exist_ok=True)
        urllib.request.urlretrieve("https://pub-dfcaaedee0214c4c9d3110a38de815f8.r2.dev/sv/v4/%s.glb" % name, p)
    return p


def dilate(m, n=1):
    for _ in range(n):
        g = m.copy()
        g[1:, :] |= m[:-1, :]; g[:-1, :] |= m[1:, :]; g[:, 1:] |= m[:, :-1]; g[:, :-1] |= m[:, 1:]
        m = g
    return m


def distance(mask, cap):
    """Grid steps (1 m) to the nearest True cell, up to cap."""
    d = np.where(mask, 0.0, float(cap))
    cur = mask.copy()
    for k in range(1, cap):
        nxt = dilate(cur)
        d[nxt & ~cur] = k
        cur = nxt
        if cur.all():
            break
    return d


def smooth(a, n):
    for _ in range(n):
        a[1:-1, 1:-1] = (a[1:-1, 1:-1] * 4 + a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:]) / 8
    return a


def main(game, models_dir="build/sv"):
    out = os.path.join(game, "assets/sv/pallet")
    os.makedirs(out, exist_ok=True)
    m = json.load(open(os.path.join(game, "assets/field/pallet_town/map.json")))
    attrs = np.array(m["cells"][0]["attrs"], np.int64).reshape(32, 32)
    beh, blocked = attrs & 0xFF, (attrs & 0x8000) != 0
    W, H = X1 - X0, Z1 - Z0
    rnd = random.Random(1996)
    rng = np.random.default_rng(1996)

    # --- what each square metre is ---------------------------------------------------------------------------
    xs = np.arange(W) + X0 + 0.5
    zs = np.arange(H) + Z0 + 0.5
    tx = np.floor(xs / TILE).astype(int)
    tz = np.floor(zs / TILE).astype(int)
    inx, inz = (tx >= 0) & (tx < 32), (tz >= 0) & (tz < 32)
    town = np.zeros((H, W), bool); water = np.zeros((H, W), bool); forest = np.zeros((H, W), bool)
    for j in np.nonzero(inz)[0]:
        for i in np.nonzero(inx)[0]:
            b, bl = beh[tz[j], tx[i]], blocked[tz[j], tx[i]]
            if b == 21:
                water[j, i] = True
            elif bl and b == 6:
                forest[j, i] = True
            else:
                town[j, i] = True              # walkable ground and the house plots
    # Route 1 leaves north through the gap at tiles 14..17 (x 56..72): a 16 m road to the region's north edge, tall
    # grass both sides; south of the town the water channel opens onto a beach and the sea
    route = (xs[None, :] >= 56) & (xs[None, :] < 72) & (zs[:, None] < 0) & (zs[:, None] > Z0 + 8)
    route_grass = (xs[None, :] >= 44) & (xs[None, :] < 84) & (zs[:, None] < -14) & (zs[:, None] > Z0 + 20) & ~route
    sea = zs[:, None] > 158 + 6 * np.sin(xs[None, :] / 23.0)
    beach = (zs[:, None] > 128) & ~sea
    water |= sea
    outside = ~(town | water | forest | route | route_grass | beach)
    forest |= outside

    # --- heights ---------------------------------------------------------------------------------------------
    open_ground = town | route | route_grass | beach
    d_open = distance(open_ground, 70)
    hills = np.minimum(32.0, np.maximum(d_open - 2.0, 0) ** 1.18 * 0.55)
    noise = np.kron(rng.random((H // 16 + 2, W // 16 + 2)), np.ones((16, 16)))[:H, :W]
    noise = smooth(noise, 12)
    h = TOWN_Y + hills + noise * np.clip(d_open / 12, 0, 1) * 9
    # the road climbs gently north: 0 at the town edge, +6 m at the north end
    north = np.clip(-zs / (-(Z0 + 8)), 0, 1)[:, None]
    h = np.where(route | route_grass, TOWN_Y + north * 6, h)
    h = np.where(forest & (d_open < 3), np.maximum(h, TOWN_Y + north * 6 * (zs[:, None] < 0)), h)
    # beach: down from the town to the waterline, then the seabed
    sz = (zs[:, None] - 128) / 30.0
    h = np.where(beach, TOWN_Y - np.clip(sz, 0, 1) * (TOWN_Y - 0.4), h)
    h = np.where(water, -1.8 - np.clip(distance(~water, 20) / 6, 0, 3), h)
    h = smooth(h, 3)
    h[town] = TOWN_Y                            # the town itself stays flat
    h[route] = (TOWN_Y + north * 6 * np.ones((1, W)))[route]
    # corners (1 m): average of the four squares around
    hp = np.pad(h, 1, mode="edge")
    corners = (hp[:-1, :-1] + hp[1:, :-1] + hp[:-1, 1:] + hp[1:, 1:]) / 4
    np.asarray(corners, np.float16).tofile(os.path.join(out, "heights.bin"))

    def height(x, z):
        fx, fz = x - X0, z - Z0
        i, j = int(np.clip(fx, 0, W - 1)), int(np.clip(fz, 0, H - 1))
        u, v = fx - i, fz - j
        c = corners
        return float((c[j, i] * (1 - u) + c[j, i + 1] * u) * (1 - v) + (c[j + 1, i] * (1 - u) + c[j + 1, i + 1] * u) * v)

    # --- houses -----------------------------------------------------------------------------------------------
    models, houses, plot = {}, [], np.zeros((H, W), bool)
    for w in m["warps"]:
        key = DOORS.get(w["id"])
        if not key:
            continue
        name = HOUSE_MODELS[key]
        lo, hi = glb_bounds(model_file(name, models_dir))
        models[name] = {"min": lo, "max": hi}
        ltx, ltz = w["x"] - CELL[0] * 32, w["z"] - CELL[1] * 32
        door = [(ltx + 0.5) * TILE, (ltz + 0.5) * TILE]
        x, z = door[0], door[1] + TILE * 0.5 - hi[2] - 0.5     # front (+z) faces south, front edge at the door tile
        houses.append({"key": key, "model": name, "pos": [x, TOWN_Y, z], "door": door})
        j0, j1 = int(z + lo[2] - Z0) - 2, int(z + hi[2] - Z0) + 2
        i0, i1 = int(x + lo[0] - X0) - 2, int(x + hi[0] - X0) + 2
        plot[j0:j1, i0:i1] = True
    houses.sort(key=lambda k: ["player", "rival", "lab"].index(k["key"]))

    # --- paths (dirt) between the doors, the sign and the road north ----------------------------------------
    path = np.zeros((H, W), bool)
    def line(a, b, width=2.2):
        n = int(max(abs(b[0] - a[0]), abs(b[1] - a[1]))) + 1
        for t in np.linspace(0, 1, n * 2):
            x, z = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            i, j = int(x - X0), int(z - Z0)
            r = int(np.ceil(width))
            for dj in range(-r, r + 1):
                for di in range(-r, r + 1):
                    if di * di + dj * dj <= width * width and 0 <= j + dj < H and 0 <= i + di < W:
                        path[j + dj, i + di] = True
    hub = (64.0, 62.0)                          # the square in the middle of town
    for hs in houses:
        d = hs["door"]
        line((d[0], d[1]), (d[0], d[1] + 6))
        line((d[0], d[1] + 6), (hub[0], d[1] + 6))
        line((hub[0], d[1] + 6), hub)
    line(hub, (64.0, Z0 + 8.0), 3.5)              # Route 1
    line(hub, (64.0, 132.0), 2.0)                 # down to the beach
    path &= ~plot

    # --- ground layers ----------------------------------------------------------------------------------------
    gy, gx = np.gradient(h)
    steep = np.hypot(gx, gy) > 0.9
    l0 = np.full((H, W), L_GRASS, np.uint8); l1 = np.full((H, W), L_GRASS2, np.uint8)
    w0 = np.full((H, W), 200, np.int32)
    w0 += (noise * 110 - 55).astype(np.int32)
    l0[forest] = L_FOREST; l1[forest] = L_GRASS
    l0[beach] = L_SAND; l1[beach] = L_GRASS
    w0[beach] = np.clip(((zs[:, None] - 128) / 6.0 * 255) * np.ones((1, W)), 60, 255).astype(np.int32)[beach]
    l0[water] = L_SEABED; l1[water] = L_SAND
    l0[steep] = L_ROCK; l1[steep] = L_FOREST
    edge = dilate(path, 1) & ~path
    l0[path] = L_PATH; l1[path] = L_GRASS; w0[path] = 235
    l0[edge] = L_PATH; l1[edge] = L_GRASS; w0[edge] = 110
    w0 = np.clip(w0, 0, 255)
    sp = np.stack([l0, l1, w0.astype(np.uint8), (255 - w0).astype(np.uint8)], 2)
    Image.fromarray(sp, "RGBA").save(os.path.join(out, "splat.png"))
    shutil.copy(os.path.join(game, "assets/sv/paldea/layers.png"), os.path.join(out, "layers.png"))

    # --- trees and hedges (instances) -------------------------------------------------------------------------
    placed = {}
    def put(name, x, z, yaw, s):
        c, si = np.cos(yaw) * s, np.sin(yaw) * s
        mtx = [c, 0, -si, 0, 0, s, 0, 0, si, 0, c, 0, x, height(x, z) - 0.1, z, 1]
        placed.setdefault(name, []).append(mtx)
    trunks = np.zeros((H, W), bool)
    for j in range(2, H - 2, 5):
        for i in range(2, W - 2, 5):
            x, z = i + X0 + rnd.uniform(-2, 2), j + Z0 + rnd.uniform(-2, 2)
            jj, ii = int(z - Z0), int(x - X0)
            if not (0 <= jj < H and 0 <= ii < W) or not forest[jj, ii] or water[jj, ii] or plot[jj, ii]:
                continue
            dd = d_open[jj, ii]
            if dd > 60 or (dd > 18 and rnd.random() < 0.45):
                continue
            put(rnd.choice(TREES), x, z, rnd.uniform(0, 6.283), rnd.uniform(0.75, 1.1))
            trunks[jj, ii] = True
    # hedges along the front of each garden
    for hs in houses:
        if hs["key"] == "lab":
            continue
        d = hs["door"]
        for k in range(-3, 4):
            if k == 0:
                continue
            put(HEDGE, d[0] + k * 3.0, d[1] + 3.0, 0.0, 1.0)
    blob, index = bytearray(), {}
    for name, ms in placed.items():
        a = np.asarray(ms, np.float32).reshape(-1, 16)
        index[name] = [len(blob), len(a), 400.0 if "tree" in name else 150.0]
        blob += a.tobytes()
    open(os.path.join(out, "instances.bin"), "wb").write(bytes(blob))

    # --- ground plants (density grids, grown around the player) -----------------------------------------------
    gw, gh = int(W / TEXEL), int(H / TEXEL)
    def up(mask):
        return np.kron(mask.astype(np.uint8), np.ones((2, 2), np.uint8))[:gh, :gw]
    lawn = town & ~path & ~dilate(path, 1) & ~plot
    tall = route_grass | (forest & (d_open < 6) & (zs[:, None] < 0))
    flowers = np.zeros((H, W), bool)
    for hs in houses:
        d = hs["door"]
        if hs["key"] != "lab":
            flowers[int(d[1] - Z0) + 1:int(d[1] - Z0) + 3, int(d[0] - X0) - 9:int(d[0] - X0) + 10] = True
    flowers &= ~path
    grids = {LAWN: up(lawn) * 120, TALL: up(tall) * 240}
    for k, f in enumerate(FLOWERS):
        g = up(flowers) * 200
        g[(np.arange(gh)[:, None] + np.arange(gw)[None, :] + k) % 3 != 0] = 0
        grids[f] = g
    pdef = {LAWN: {"range": 40, "density": 10.0, "most": 2.0, "fewest": 1.0, "scale": [0.8, 1.0]},
            TALL: {"range": 64, "density": 16.0, "most": 2.0, "fewest": 1.0, "scale": [1.9, 2.1]}}
    pblob, plist = bytearray(), {}
    for name, g in grids.items():
        z = zlib.compress(g.astype(np.uint8).tobytes(), 9)
        info = pdef.get(name, {"range": 32, "density": 15.0, "most": 2.0, "fewest": 1.0, "scale": [0.9, 1.1]})
        plist[name] = dict(info, data=[len(pblob), len(z)])
        pblob += z
    open(os.path.join(out, "plants.bin"), "wb").write(bytes(pblob))

    # --- people and signs -------------------------------------------------------------------------------------
    txt = json.load(open(HGSS_TEXT))["messages"]
    def msg(k):
        v = txt[k]["en_US"]
        v = "".join(v) if isinstance(v, list) else v
        return [p.replace("\n", " ").replace("\x0c", " ").strip() for p in v.split("\r") if p.strip()]
    people, signs = [], []
    for o in m["objects"]:
        pm = PEOPLE.get(o["scriptId"])
        if not pm:
            continue
        x, z = (o["x"] - CELL[0] * 32 + 0.5) * TILE, (o["z"] - CELL[1] * 32 + 0.5) * TILE
        people.append({"id": o["id"], "model": pm[0], "pos": [x, TOWN_Y, z], "heading": 0.0, "lines": msg(pm[1]),
                       "wander": o["movement"] in (2, 3, 4, 5)})
    # Professor Oak in his lab (room coordinates of Legends Z-A's lab t1_i006_2: in front of the machines, the door at +z)
    people.append({"id": "PROF_OAK", "model": "npc_tr0350_researcher", "room": "lab", "pos": [-0.4, 0.0, -1.6],
                   "heading": 0.0, "wander": False,
                   "lines": ["Oak: Ah, {PLAYER}! Come in, come in.",
                             "Oak: Route 1 runs north out of town. Take your partner and see what's out there!"]})
    for b in m["bg_events"]:
        lines = SIGNS.get(b["scriptId"])
        if lines:
            x, z = (b["x"] - CELL[0] * 32 + 0.5) * TILE, (b["z"] - CELL[1] * 32 + 0.5) * TILE
            signs.append({"pos": [x, TOWN_Y, z], "lines": [" ".join(lines)] if len(lines) > 1 else lines})

    # --- the town map (Menu -> Map): ground colours by layer, hill-shaded, water, the houses' roofs -------------
    strip = np.asarray(Image.open(os.path.join(out, "layers.png")).convert("RGB"), np.float32).reshape(60, 256 * 256, 3).mean(1)
    rgb = (strip[l0] * (w0[..., None] / 255.0) + strip[l1] * (1 - w0[..., None] / 255.0))
    shade = np.clip(1.0 + (gx - gy) * 0.35, 0.6, 1.3)
    rgb = rgb * shade[..., None] * 1.25
    rgb[water] = (60, 125, 200)
    for hs in houses:
        lo, hi = models[hs["model"]]["min"], models[hs["model"]]["max"]
        x, z = hs["pos"][0], hs["pos"][2]
        rgb[int(z + lo[2] - Z0):int(z + hi[2] - Z0), int(x + lo[0] - X0):int(x + hi[0] - X0)] = \
            (70, 90, 190) if hs["key"] == "lab" else (205, 85, 55)
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).save(os.path.join(out, "map.png"))

    # --- the scene's files ------------------------------------------------------------------------------------
    json.dump({"region": [X0, X1, Z0, Z1], "sea": SEA, "layer_repeat": 5.0, "layers": 60,
               "instances": {"placed": index, "scatter": {}},
               "plants": {"texel": TEXEL, "size": [gw, gh], "list": plist}, "name": "Pallet Town",
               "wild": [{"dex": 16, "name": "PIDGEY", "w": 55, "h": 0.3, "speed": 1.3},
                        {"dex": 19, "name": "RATTATA", "w": 45, "h": 0.3, "speed": 1.2}],
               "music": {"day": "SEQ_GS_T_MASARA", "night": "SEQ_GS_T_MASARA"}},
              open(os.path.join(out, "paldea.json"), "w"), indent=0)
    spawn = houses[0]["door"]
    json.dump({"tile": TILE, "size": [128.0, 128.0], "origin_tiles": [0, 0], "pad": 0, "people": people,
               "signs": signs, "people_models": sorted({p["model"] for p in people}), "models": models,
               "houses": houses, "player_speeds": {"walk": 1.9, "run": 6.0},
               "spawn": [spawn[0], TOWN_Y, spawn[1] + TILE], "paldea": True},
              open(os.path.join(out, "pallet.json"), "w"), indent=0)
    print("houses", [(hs["key"], [round(v) for v in hs["pos"]]) for hs in houses], "trees", sum(len(v) for v in placed.values()),
          "people", len(people), "signs", len(signs))


if __name__ == "__main__":
    main(sys.argv[1], *(sys.argv[2:3] or []))
