#!/usr/bin/env python3
"""Scarlet / Violet wild-encounter data with the game's own field names (from the .bfbs schemas shipped beside them).

    python3 tools/sv_encounters.py <romfs> <out dir>

Writes sv_encount_rules.json (per region: one row per species spawn rule), sv_encount_points.json.gz (every spawn point:
position, level range, biome, ground type, area) and sv_encount_settings.json (spawn timer, outbreak counts). Decoded by
tools/sv_bfbs.py; see decomp/scarlet/ENCOUNTERS.md.
"""
import gzip
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sv_bfbs      # noqa: E402
import sv_trinity   # noqa: E402

RULES = {"paldea": "world/data/encount/pokedata/pokedata/pokedata_array.bin",
         "kitakami": "world/data/encount/pokedata/pokedata_su1/pokedata_su1_array.bin",
         "blueberry": "world/data/encount/pokedata/pokedata_su2/pokedata_su2_array.bin"}
PACK = "arc/worlddataencountsettingsettingdata.bin.trpak"
# files of the settings pack, by file hash (their paths aren't known); identified by schema + coordinates + areas
POINTS = {0xef059e618d0283e4: ("paldea", "root"), 0x7d94442c06beff51: ("area_zero", "root"),
          0xc01a1d35ace46e6: ("kitakami", "root"), 0x99feb9b7a3f183ef: ("blueberry", "root")}
OUTBREAK_POINTS = {0x918c9311bcb86db7: "paldea", 0xb9d9eb4008c84ceb: "kitakami", 0x83beb03682f5f052: "blueberry"}
SETTINGS = {0xbc99e3f67d19ae81: "SettingData", 0x707958eb65a638f: "OutbreakSetting"}


def main():
    rf = sv_trinity.Romfs(sys.argv[1])
    out = sys.argv[2]
    os.makedirs(out, exist_ok=True)
    rules = {}
    for region, path in RULES.items():
        rows = sv_bfbs.decode(rf.file(path), rf.file(path[:-4] + ".bfbs"))["values"]
        for r in rows:
            r["area"] = [int(a) for a in r["area"].split(",") if a.strip().isdigit()]
            r["locationName"] = [a for a in r["locationName"].split(",") if a]
            r["biomes"] = [{"biome": r.pop("biome%d" % k), "lotvalue": r.pop("lotvalue%d" % k)} for k in range(1, 5)]
            r["biomes"] = [b for b in r["biomes"] if b["biome"] != "NONE"]
        rules[region] = rows
    pack = rf.pack(rf.names.index(PACK))
    schemas = {sv_bfbs.parse(d)["root"]: d for d in pack.values() if d[4:8] == b"BFBS"}
    points = {}
    for h, (region, root) in POINTS.items():
        points[region] = sv_bfbs.decode(pack[h], schemas[root])["encount_point_list"]
    outbreak = {region: sv_bfbs.decode(pack[h], schemas["root_ob"])["encount_point_list"]
                for h, region in OUTBREAK_POINTS.items()}
    settings = {name: sv_bfbs.decode(pack[h], schemas[name]) for h, name in SETTINGS.items()}
    settings["note"] = ("OutbreakSetting Field_0 / 1 / 2 = Paldea / Kitakami / Blueberry (AreaNum areas, LotMin..LotMax "
                        "outbreaks at once); SettingData.spawn_time = the base spawn timer.")
    with open(os.path.join(out, "sv_encount_rules.json"), "w", encoding="utf-8") as f:
        json.dump(rules, f, ensure_ascii=False, separators=(",", ":"))
    with gzip.open(os.path.join(out, "sv_encount_points.json.gz"), "wt", encoding="utf-8") as f:
        json.dump({"spawn": points, "outbreak": outbreak}, f, separators=(",", ":"))
    with open(os.path.join(out, "sv_encount_settings.json"), "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=1)
    print("rules", {k: len(v) for k, v in rules.items()}, "points", {k: len(v) for k, v in points.items()},
          "outbreak points", {k: len(v) for k, v in outbreak.items()})


if __name__ == "__main__":
    main()
