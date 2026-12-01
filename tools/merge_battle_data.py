#!/usr/bin/env python3
"""The game's battle data (owner's decision, 1 Dec 2026): Scarlet / Violet's rules and data wherever Scarlet has the
Pokémon or move, Ultra Moon's verified data for the Pokémon Scarlet left out, and every move Scarlet removed brought back.

    python3 tools/merge_battle_data.py <dir with sv_*.json and usum_*.json> <out dir>

Inputs (private Pokemon-Game repo, data/pokemon/): sv_species / sv_moves / sv_names (tools/sv_data.py) and usum_base_stats /
learnsets / tm_compat / eggmoves / evolutions / moves. Writes battle_species.json, battle_moves.json, battle_report.json.

Species (national dex 1..max): Scarlet's entry (form 0 and forms) when it is in the game (`present`), else Ultra Moon's,
with Ultra Moon learnsets / TMs / egg moves translated to move ids. Moves: Scarlet's record for every move id (including
the ~200 it marks unusable: their numbers are Scarlet's own), `restored: true` on those; moves known only to Ultra Moon
(none expected) are added from its record. `source` says where each entry came from.
"""
import json
import os
import re
import sys

TYPES = ["Normal", "Fighting", "Flying", "Poison", "Ground", "Rock", "Bug", "Ghost", "Steel", "Fire", "Water", "Grass",
         "Electric", "Psychic", "Ice", "Dragon", "Dark", "Fairy"]
GROWTH = {"MediumFast": "medium_fast", "Erratic": "erratic", "Fluctuating": "fluctuating", "MediumSlow": "medium_slow",
          "Fast": "fast", "Slow": "slow"}


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower().replace("é", "e"))


def main():
    src, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)

    def load(n):
        with open(os.path.join(src, n), encoding="utf-8") as f:
            return json.load(f)
    sv_sp, sv_mv, sv_names = load("sv_species.json"), load("sv_moves.json"), load("sv_names.json")
    u_base, u_learn, u_tm = load("usum_base_stats.json"), load("usum_learnsets.json"), load("usum_tm_compat.json")
    u_egg, u_evo, u_moves = load("usum_eggmoves.json"), load("usum_evolutions.json"), load("usum_moves.json")

    move_id = {norm(n): i for i, n in enumerate(sv_names["moves"]) if n and i}
    species_id = {norm(n): i for i, n in enumerate(sv_names["species"]) if n and i}

    renamed = {"vicegrip": "visegrip"}            # Gen 8 spelling change

    def mid(slug, name=None):
        a, b = norm(name), norm(slug)
        return move_id.get(renamed.get(a, a)) or move_id.get(renamed.get(b, b))

    # moves: Scarlet's records for all; flag the restored ones
    moves = {}
    for m in sv_mv:
        if not m["id"]:
            continue
        r = dict(m)
        r["restored"] = not m["usable"]
        r["source"] = "scarlet"
        moves[m["id"]] = r
    unknown = []
    for slug, um in u_moves.items():
        i = mid(slug, um.get("name"))
        if i is None:
            unknown.append(slug)
        elif i not in moves:
            moves[i] = {"id": i, "name": um["name"], "type": um["type"], "category": um["category"].capitalize(),
                        "power": um["power"], "accuracy": um["accuracy"], "pp": um["pp"], "flags": um.get("flags", []),
                        "restored": True, "source": "ultra_moon"}

    # species
    tm_moves = {t["tm"]: t["move"] for t in u_tm["tms"]}
    tm_names = {t["tm"]: t["name"] for t in u_tm["tms"]}
    present = {}
    for s in sv_sp:
        if s["present"]:
            present.setdefault(s["species"], []).append(s)
    max_dex = max(max(present), max(int(k) for k in u_base))
    species, report = [], {"from_scarlet": 0, "from_ultra_moon": 0, "missing": [], "unmapped_moves": set()}
    for dex in range(1, max_dex + 1):
        if dex in present:
            for s in sorted(present[dex], key=lambda x: x["form"]):
                r = dict(s)
                r["source"] = "scarlet"
                species.append(r)
            report["from_scarlet"] += 1
            continue
        u = u_base.get(str(dex))
        if u is None:
            report["missing"].append(dex)
            continue

        def ids(lst, key="move"):
            out_ = []
            for e in lst:
                i = mid(e[key], e.get("name"))
                if i is None:
                    report["unmapped_moves"].add(e[key])
                else:
                    out_.append(i)
            return out_
        learn = []
        for e in u_learn.get(str(dex), []):
            i = mid(e["move"], e.get("name"))
            if i is None:
                report["unmapped_moves"].add(e["move"])
            else:
                learn.append({"move": i, "level": e["level"]})
        tms = []
        for t in u_tm["compat"].get(str(dex), []):
            i = mid(tm_moves.get(t), tm_names.get(t))
            if i is not None:
                tms.append(i)
        evos = []
        for e in u_evo.get(str(dex), []):
            evos.append({"level": e.get("level", 0), "method": e.get("method"), "method_name": e.get("methodName"),
                         "argument": e.get("argument", 0), "species": species_id.get(norm(e.get("name"))), "form": 0})
        st = u["baseStats"]
        species.append({
            "species": dex, "form": 0, "name": u["name"], "present": False, "source": "ultra_moon",
            "types": u["types"], "abilities": u["abilities"], "ability_names": u.get("abilityNames"),
            "growth": GROWTH.get(u["growthRate"], u["growthRate"]), "catch_rate": u["catchRate"],
            "base_exp": u.get("baseExp"), "gender_ratio_gen7": u.get("genderRatio"), "egg_groups": u.get("eggGroups"),
            "hatch_cycles": u.get("eggCycles"), "base_friendship": u.get("baseFriendship"),
            "ev_yield": {k: u.get("evYield", {}).get(k, 0) for k in ("hp", "atk", "def", "spa", "spd", "spe")},
            "base_stats": {k: st[k] for k in ("hp", "atk", "def", "spa", "spd", "spe")},
            "evolutions": evos, "tm_moves": tms, "egg_moves": ids(u_egg.get(str(dex), [])), "reminder_moves": [],
            "learnset": learn})
        report["from_ultra_moon"] += 1
    report["unmapped_moves"] = sorted(report["unmapped_moves"])
    report["moves"] = {"total": len(moves), "restored": sum(1 for m in moves.values() if m["restored"]),
                       "usum_only_unmapped": unknown}
    with open(os.path.join(out, "battle_species.json"), "w", encoding="utf-8") as f:
        json.dump(species, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(out, "battle_moves.json"), "w", encoding="utf-8") as f:
        json.dump([moves[k] for k in sorted(moves)], f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(out, "battle_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("species: %d from Scarlet, %d from Ultra Moon, missing %s; moves %d (%d restored); unmapped %s" % (
        report["from_scarlet"], report["from_ultra_moon"], report["missing"][:10], report["moves"]["total"],
        report["moves"]["restored"], report["unmapped_moves"][:10] + unknown[:10]))


if __name__ == "__main__":
    main()
