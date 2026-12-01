#!/usr/bin/env python3
"""Checks tools/sv_data.py's output against values known from the real game.

    python3 tools/sv_data_verify.py <out dir>        (exit code 1 on any mismatch)
"""
import json
import os
import sys

out = sys.argv[1]


def load(n):
    with open(os.path.join(out, n), encoding="utf-8") as f:
        return json.load(f)


S, M, I, T, E = (load("sv_%s.json" % n) for n in ("species", "moves", "items", "trainers", "encounters"))
sp = {(s["species"], s["form"]): s for s in S}
mv = {m["id"]: m for m in M}
it = {i["name"]: i for i in I}
tr = {t["id"]: t for t in T}
fails = []


def check(what, got, want):
    if got != want:
        fails.append("%s: got %r, want %r" % (what, got, want))


b = sp[(1, 0)]
check("Bulbasaur stats", list(b["base_stats"].values()), [45, 49, 49, 65, 65, 45])
check("Bulbasaur types", b["types"], ["Grass", "Poison"])
check("Bulbasaur abilities", b["ability_names"], ["Overgrow", "Overgrow", "Chlorophyll"])
check("Bulbasaur catch", b["catch_rate"], 45)
check("Bulbasaur EVs", b["ev_yield"]["spa"], 1)
check("Bulbasaur height / weight", (b["height_cm"], b["weight_hg"]), (70, 69))
check("Bulbasaur evolution", [(x["level"], x["species"]) for x in b["evolutions"]], [(16, 2)])
check("Bulbasaur first moves", [(x["move"], x["level"]) for x in b["learnset"][:3]], [(33, 1), (45, 1), (22, 3)])
check("Charizard", (list(sp[(6, 0)]["base_stats"].values()), sp[(6, 0)]["types"]),
      ([78, 84, 78, 109, 85, 100], ["Fire", "Flying"]))
check("Sprigatito Paldea dex", sp[(906, 0)]["dex"]["paldea"], 1)
check("Eevee evolutions", len(sp[(133, 0)]["evolutions"]), 8)
check("Cresselia (Gen 9 buff)", list(sp[(488, 0)]["base_stats"].values()), [120, 70, 110, 75, 120, 85])
check("Flamethrower", (mv[53]["type"], mv[53]["category"], mv[53]["power"], mv[53]["accuracy"], mv[53]["pp"],
                       mv[53]["inflict"]["condition"], mv[53]["inflict"]["chance"]), ("Fire", "Special", 90, 100, 15, 4, 10))
check("Quick Attack priority", mv[98]["priority"], 1)
check("Recover PP (SV)", mv[105]["pp"], 5)
check("Swords Dance", mv[14]["stat_changes"], [{"stat": 1, "stages": 2, "chance": 0}])
check("Thunder Punch flags", {"contact", "punch"} <= set(mv[9]["flags"]), True)
check("Hyper Voice sound", "sound" in mv[304]["flags"], True)
check("Potion price", it["Potion"]["price"], 200)
check("Rare Candy price", it["Rare Candy"]["price"], 10000)
check("Katy", [(p["name"], p["level"]) for p in tr["gym_mushi_leader_01"]["party"]],
      [("Nymble", 14), ("Tarountula", 14), ("Teddiursa", 15)])
check("Iono", [(p["name"], p["level"]) for p in tr["gym_denki_leader_01"]["party"]],
      [("Wattrel", 23), ("Bellibolt", 23), ("Luxio", 23), ("Mismagius", 24)])
lech = next(r for r in E["paldea"] if r["name"] == "Lechonk")
check("Lechonk levels", (lech["min_level"], lech["max_level"]), (2, 18))

if fails:
    print("FAIL\n  " + "\n  ".join(fails))
    sys.exit(1)
print("PASS (%d checks)" % 25)
