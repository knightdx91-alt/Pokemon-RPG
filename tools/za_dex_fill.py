#!/usr/bin/env python3
"""Fill in the Pokédex height / weight / entry of species Scarlet lacks (game/data/sv/species.json), from Legends Z-A's
own tables in game/data/za_text: zkn_height (feet'inches"), zkn_weight (lbs.), zukan_comment_A (the entry). Z-A's tables
cover every species. Heights are written in cm and weights in 100 g, as species.json keeps Scarlet's.

    python3 tools/za_dex_fill.py [shield_comment_A.json] [platinum pokedex.json]   (rewrites game/data/sv/species.json)

Entries Z-A lacks (it only has its own Lumiose dex's) come next from Pokémon Shield's zukan_comment_A (bin/message/English/
common/zukan_comment_A.dat + .tbl from the private backup, read with sv_text into a {label: text} JSON), then from Platinum's
entries (the private Pokemon-Game repo's data/pokemon/pokedex.json, species 1..493; its line-wrap double spaces are joined).

zukan_comment_A comes from Z-A's ik_message/dat/English/common/zukan_comment_A (read with tools/za_romfs_get.py + sv_text).
"""
import json
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..", "game", "data")


def main():
    sp_path = os.path.join(ROOT, "sv", "species.json")
    sp = json.load(open(sp_path, encoding="utf-8"))
    zt = os.path.join(ROOT, "za_text")
    weight = json.load(open(os.path.join(zt, "zkn_weight.json"), encoding="utf-8"))
    height = json.load(open(os.path.join(zt, "zkn_height.json"), encoding="utf-8"))
    comment = json.load(open(os.path.join(zt, "zukan_comment_A.json"), encoding="utf-8"))
    shield = json.load(open(sys.argv[1], encoding="utf-8")) if len(sys.argv) > 1 else {}
    plat = {}
    if len(sys.argv) > 2:
        for v in json.load(open(sys.argv[2], encoding="utf-8")).values():
            if isinstance(v, dict) and 1 <= int(v.get("num", 0)) <= 493 and v.get("entry"):
                plat[int(v["num"])] = re.sub(r"\s+", " ", v["entry"]).strip()
    n_w = n_h = n_e = 0
    for k, v in sp.items():
        dex = int(k)
        key = "%03d_000" % dex
        w = weight.get("ZKN_WEIGHT_" + key, "")
        m = re.match(r"([\d,.]+) lbs", w)
        if int(v.get("weight", 0) or 0) <= 0 and m:
            v["weight"] = int(round(float(m.group(1).replace(",", "")) * 0.45359237 * 10))
            n_w += 1
        h = height.get("ZKN_HEIGHT_" + key, "")
        m = re.match(r"(\d+)['’](?:(\d+))?", h)
        if int(v.get("height", 0) or 0) <= 0 and m:
            v["height"] = int(round((int(m.group(1)) * 12 + int(m.group(2) or 0)) * 2.54))
            n_h += 1
        e = str(v.get("entry", ""))
        c = comment.get("ZKN_COMMENT_A_" + key, "") or shield.get("ZKN_COMMENT_A_" + key, "") or plat.get(dex, "")
        if (e == "" or e.startswith("[VAR")) and c:
            v["entry"] = c
            n_e += 1
    json.dump(sp, open(sp_path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("filled weight", n_w, "height", n_h, "entry", n_e)


if __name__ == "__main__":
    main()
