#!/usr/bin/env python3
"""Step 1 of Sinnoh in Scarlet's style (owner, 1 Dec 2026: "Every map like Scarlet"): one height + surface grid for the
whole Sinnoh overworld, from Platinum's own map data (game/assets/field/sinnoh/map.json: 468 cells of 32 x 32 tiles, each
tile's behaviour + collision, the cell's BDHC height planes and altitude).

    python3 tools/sinnoh_terrain.py <sinnoh dir> <pokeplatinum> <out dir>

Writes grid.npz (heights in Platinum units per tile, behaviour byte, collision flag, class index), classes.json and
preview.png (one pixel per tile: colour by class, shaded by height). Tile behaviours from
include/constants/field/map_tile_behaviors.h. Classes: what the Scarlet-style terrain will paint / place at each tile.
"""
import json
import os
import re
import sys

import numpy as np
from PIL import Image

CLASSES = ["void", "ground", "tall_grass", "very_tall_grass", "water", "sea", "shallow", "sand", "snow", "deep_snow",
           "ice", "mud", "cave", "mountain", "blocked", "ledge", "bridge", "door", "building_floor", "waterfall"]
COLORS = {"void": (0, 0, 0), "ground": (128, 172, 96), "tall_grass": (52, 140, 52), "very_tall_grass": (30, 100, 30),
          "water": (64, 120, 210), "sea": (40, 80, 170), "shallow": (110, 160, 220), "sand": (220, 205, 150),
          "snow": (235, 240, 245), "deep_snow": (210, 220, 235), "ice": (180, 225, 245), "mud": (120, 90, 60),
          "cave": (110, 100, 90), "mountain": (150, 130, 110), "blocked": (70, 80, 60), "ledge": (180, 150, 100),
          "bridge": (160, 110, 70), "door": (220, 60, 60), "building_floor": (200, 200, 200), "waterfall": (150, 200, 255)}


def behaviours(pokeplatinum):
    t = open(os.path.join(pokeplatinum, "include/constants/field/map_tile_behaviors.h")).read()
    body = t[t.index("TILE_BEHAVIOR_NONE"):]
    out, v = {}, -1
    for n, val in re.findall(r"(TILE_BEHAVIOR_\w+)\s*(?:=\s*(0x[0-9A-Fa-f]+|\d+))?\s*,", body):
        v = int(val, 0) if val else v + 1
        out[v] = n[14:]
    return out


def classify(name, blocked):
    n = name or ""
    if n in ("TALL_GRASS",):
        return "tall_grass"
    if n == "VERY_TALL_GRASS":
        return "very_tall_grass"
    if n == "WATERFALL":
        return "waterfall"
    if n == "WATER_SEA":
        return "sea"
    if n.startswith("WATER") or n in ("PUDDLE", "PUDDLE_NO_SPLASHING") and False:
        return "water"
    if n in ("SHALLOW_WATER", "PUDDLE", "PUDDLE_NO_SPLASHING"):
        return "shallow"
    if n == "SAND" or "SAND" in n and "BRIDGE" not in n:
        return "sand"
    if "DEEP_SNOW" in n or n.startswith("SNOW_DEEP"):
        return "deep_snow"
    if "SNOW" in n and "BRIDGE" not in n:
        return "snow"
    if n == "ICE" or n.startswith("ICE"):
        return "ice"
    if "MUD" in n:
        return "mud"
    if n == "CAVE_FLOOR":
        return "cave"
    if n == "MOUNTAIN_FLOOR":
        return "mountain"
    if n.startswith("JUMP"):
        return "ledge"
    if "BRIDGE" in n:
        return "bridge"
    if n == "DOOR" or n.startswith("WARP"):
        return "door"
    if blocked:
        return "blocked"
    return "ground"


def plate_height(plates, x, z, near):
    """Height of the BDHC plate under (x, z) closest to `near` (as field.gd does), or None."""
    best = None
    for x1, z1, x2, z2, nx, ny, nz, d in plates:
        if x1 <= x <= x2 and z1 <= z <= z2 and ny:
            y = -(nx * x + nz * z + d) / ny
            if best is None or abs(y - near) < abs(best - near):
                best = y
    return best


def main():
    sinnoh, pp, out = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(out, exist_ok=True)
    m = json.load(open(os.path.join(sinnoh, "map.json")))
    beh = behaviours(pp)
    cols = max(c["col"] for c in m["cells"]) + 1
    rows = max(c["row"] for c in m["cells"]) + 1
    N = 32
    H = np.full((rows * N, cols * N), np.nan, np.float32)
    B = np.zeros((rows * N, cols * N), np.uint8)
    C = np.zeros((rows * N, cols * N), np.uint8)
    K = np.zeros((rows * N, cols * N), np.uint8)
    cidx = {c: i for i, c in enumerate(CLASSES)}
    for c in m["cells"]:
        attrs = c["attrs"]
        oy = c.get("y", 0.0)
        for tz in range(N):
            for tx in range(N):
                a = attrs[tz * N + tx]
                b = a & 0xFF
                blocked = bool(a & 0x8000)
                gx, gz = c["col"] * N + tx, c["row"] * N + tz
                B[gz, gx] = b
                C[gz, gx] = blocked
                K[gz, gx] = cidx[classify(beh.get(b), blocked)]
                x, z = -256 + 16 * tx + 8, -256 + 16 * tz + 8
                h = plate_height(c.get("plates", []), x, z, 0.0)
                H[gz, gx] = oy + (h if h is not None else 0.0)
    np.savez_compressed(os.path.join(out, "grid.npz"), height=H, behaviour=B, blocked=C, cls=K)
    json.dump(CLASSES, open(os.path.join(out, "classes.json"), "w"))
    # preview: colour by class, shaded by height
    valid = ~np.isnan(H)
    lo, hi = np.nanmin(H), np.nanmax(H)
    shade = np.where(valid, 0.55 + 0.45 * (H - lo) / max(1.0, hi - lo), 0)
    rgb = np.zeros(H.shape + (3,), np.float32)
    for i, name in enumerate(CLASSES):
        rgb[K == i] = COLORS[name]
    rgb *= shade[..., None]
    rgb[~valid] = 0
    Image.fromarray(rgb.clip(0, 255).astype(np.uint8)).save(os.path.join(out, "preview.png"))
    counts = {CLASSES[i]: int((K == i).sum()) for i in range(len(CLASSES)) if (K == i).sum()}
    print("grid %d x %d tiles, height %.0f .. %.0f units; %s" % (cols * N, rows * N, lo, hi, counts))


if __name__ == "__main__":
    main()
