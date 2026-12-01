#!/usr/bin/env python3
"""Scarlet / Violet game data -> JSON (species, moves, names). Fields mapped by checking known values; see
decomp/scarlet/DATA.md for the layouts and what each was checked against.

    python3 tools/sv_data.py <romfs> <out dir>

Writes sv_species / moves / items / trainers / encounters / names .json. Fields not identified yet are kept under their FlatBuffer field number
("f19", "flag_41") so nothing is thrown away.
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sv_fb as fb          # noqa: E402
import sv_text              # noqa: E402
import sv_trinity           # noqa: E402

TYPES = ["Normal", "Fighting", "Flying", "Poison", "Ground", "Rock", "Bug", "Ghost", "Steel", "Fire", "Water", "Grass",
         "Electric", "Psychic", "Ice", "Dragon", "Dark", "Fairy"]
CATEGORY = ["Status", "Physical", "Special"]
STATS = ["hp", "atk", "def", "spa", "spd", "spe"]
GROWTH = ["medium_fast", "erratic", "fluctuating", "medium_slow", "fast", "slow"]

# move flags 20..59 (field number -> name); checked against moves known to have them (DATA.md)
MOVE_FLAGS = {20: "contact", 21: "charge", 22: "recharge", 23: "protect", 24: "reflectable", 25: "snatch", 26: "mirror",
              27: "punch", 28: "sound", 29: "dance", 30: "gravity", 31: "defrost", 32: "distance_triple", 33: "heal",
              34: "ignore_substitute", 35: "fail_sky_battle", 36: "animate_ally", 37: "metronome", 38: "fail_encore",
              39: "fail_me_first", 40: "future_attack", 43: "no_sleep_talk", 44: "no_assist", 45: "fail_copycat",
              46: "fail_mimic", 47: "fail_instruct", 48: "powder", 49: "bite", 50: "bullet", 52: "no_effectiveness",
              54: "slicing", 55: "wind"}


def raw(t, f, n):
    o = t.off(f)
    return bytes(t.b[t.pos + o:t.pos + o + n]) if o else bytes(n)


def u8(t, f):
    return t.scalar(f, "B")


def u16(t, f):
    return t.scalar(f, "H")


def vec_struct(t, f, size):
    p, n = t.vec_raw(f)
    if p is None:
        return []
    return [bytes(t.b[p + size * k:p + size * (k + 1)]) for k in range(n)]


def text(rf, name):
    try:
        return [t for _, t in sv_text.load(rf, "message/dat/English/common/" + name)]
    except Exception:
        return []


def species(rf, names):
    d = rf.file("avalon/data/personal_array.bin")
    out = []
    for e in fb.root(d).vec_table(0):
        info = raw(e, 0, 24)
        nat, form, _a, _b, color, shape, height, weight = struct.unpack_from("<HHBBBBHH", info)
        gender = raw(e, 12, 2)
        hatch = raw(e, 15, 4)
        rec = {
            "species": nat, "form": form, "name": names["species"][nat] if nat < len(names["species"]) else None,
            "present": bool(u8(e, 1)),
            "dex": {"paldea": u16(e, 2), "kitakami": u16(e, 3), "blueberry": u16(e, 4)},
            "types": [TYPES[u8(e, 5)]] + ([TYPES[u8(e, 6)]] if u8(e, 6) != u8(e, 5) else []),
            "abilities": [u16(e, 7), u16(e, 8), u16(e, 9)],
            "growth": GROWTH[u8(e, 10)] if u8(e, 10) < 6 else u8(e, 10),
            "catch_rate": u8(e, 11),
            "gender": {"group": gender[0], "ratio": gender[1]},
            "egg_groups": [u8(e, 13), u8(e, 14)],
            "hatch_species": struct.unpack_from("<HH", hatch),
            "hatch_cycles": u8(e, 16), "base_friendship": u8(e, 17), "evo_stage": u8(e, 19),
            "ev_yield": dict(zip(STATS, raw(e, 21, 6))),
            "base_stats": dict(zip(STATS, raw(e, 22, 6))),
            "height_cm": height, "weight_hg": weight, "color": color, "shape": shape,
            "evolutions": [dict(zip(["level", "method", "argument", "r3", "r4", "r5", "species", "form"],
                                    struct.unpack_from("<8H", r))) for r in vec_struct(e, 23, 16)],
            "tm_moves": e.vec_scalar(24, "H"),
            "egg_moves": e.vec_scalar(25, "H"),
            "reminder_moves": e.vec_scalar(26, "H"),
            "learnset": [{"move": m, "level": lv} for m, lv in (struct.unpack_from("<Hh", r)
                                                                 for r in vec_struct(e, 27, 4))],
        }
        rec["ability_names"] = [names["abilities"][a] if a < len(names["abilities"]) else a for a in rec["abilities"]]
        out.append(rec)
    return out


def moves(rf, names):
    d = rf.file("avalon/data/waza_array.bin")
    out = []
    for e in fb.root(d).vec_table(0):
        mid = u16(e, 0)
        inf = raw(e, 11, 7)
        amps = raw(e, 18, 9)
        rec = {
            "id": mid, "name": names["moves"][mid] if mid < len(names["moves"]) else None,
            "usable": bool(u8(e, 1)), "type": TYPES[u8(e, 2)], "quality": u8(e, 3),
            "category": CATEGORY[u8(e, 4)], "power": u8(e, 5), "accuracy": u8(e, 6), "pp": u8(e, 7),
            "priority": e.scalar(8, "b"), "hit_max": u8(e, 9), "hit_min": u8(e, 10),
            "inflict": {"condition": struct.unpack_from("<H", inf)[0], "chance": inf[2], "turn_mode": inf[3],
                        "turn_min": inf[4], "turn_max": inf[5], "raw": inf.hex()},
            "crit_stage": u8(e, 12), "flinch": u8(e, 13), "effect": u16(e, 14),
            "recoil": e.scalar(15, "b"), "heal": e.scalar(16, "b"), "target": u8(e, 17),
            "stat_changes": [{"stat": amps[3 * k], "stages": struct.unpack("b", amps[3 * k + 1:3 * k + 2])[0],
                              "chance": amps[3 * k + 2]} for k in range(3) if amps[3 * k]],
            "f19": u8(e, 19),
            "flags": sorted(MOVE_FLAGS.get(f, "flag_%d" % f) for f in range(20, 64) if e.off(f) and u8(e, f)),
        }
        out.append(rec)
    return out


def safe_string(t, f):
    """A string field, or None when the field isn't one (these tables mix strings and sub-tables)."""
    o = t.off(f)
    if not o:
        return None
    b = t.b
    q = t.pos + o + struct.unpack_from("<I", b, t.pos + o)[0]
    if q + 4 > len(b):
        return None
    n = struct.unpack_from("<I", b, q)[0]
    s = bytes(b[q + 4:q + 4 + n])
    if n > 400 or q + 4 + n > len(b) or not all(32 <= c < 127 for c in s):
        return None
    return s.decode()


def items(rf, names):
    """Items: every present field kept as int32 under its field number, plus the identified ones by name."""
    d = rf.file("world/data/item/itemdata/itemdata_array.bin")
    out = []
    for e in fb.root(d).vec_table(0):
        fields = {"f%d" % f: e.scalar(f, "i") for f in range((e.vlen - 4) // 2) if e.off(f)}
        iid = e.scalar(0, "i")
        out.append({"id": iid, "name": names["items"][iid] if iid < len(names["items"]) else None,
                    "price": e.scalar(3, "i"), "fling_power": e.scalar(7, "i"), "max_stack": e.scalar(24, "i"),
                    "fields": fields})
    return out


def trainers(rf, names):
    d = rf.file("world/data/trainer/trdata/trdata_array.bin")
    out = []
    for e in fb.root(d).vec_table(0):
        party = []
        for f in range(8, 14):
            p = e.table(f)
            if p is None or not p.scalar(0, "H"):
                continue
            mv = []
            for g in (7, 8, 9, 10):
                m = p.table(g)
                if m is not None and m.scalar(0, "H"):
                    mv.append(m.scalar(0, "H"))

            def stats(x):
                return dict(zip(STATS, [x.scalar(j, "B") for j in range(6)])) if x is not None else None
            sp = p.scalar(0, "H")
            party.append({"species": sp, "name": names["species"][sp] if sp < len(names["species"]) else None,
                          "form": p.scalar(1, "H"), "f2": p.scalar(2, "i"), "f3": p.scalar(3, "i"),
                          "level": p.scalar(4, "i"), "f5": p.scalar(5, "i"), "f6": p.scalar(6, "i"),
                          "moves": mv, "move_names": [names["moves"][m] for m in mv],
                          "ivs": stats(p.table(15)), "evs": stats(p.table(17)),
                          "f14": p.scalar(14, "i"), "f16": p.scalar(16, "i"), "f18": p.scalar(18, "i"),
                          "f19": p.scalar(19, "i"), "f20": p.scalar(20, "H")})
        out.append({"id": e.string(0), "name_label": e.string(1), "class": e.string(2), "f6": e.scalar(6, "B"),
                    "f14": e.scalar(14, "B"), "f15": e.scalar(15, "B"), "f16": e.scalar(16, "B"), "party": party})
    return out


ENCOUNTER_TABLES = {"paldea": "world/data/encount/pokedata/pokedata/pokedata_array.bin",
                    "kitakami": "world/data/encount/pokedata/pokedata_su1/pokedata_su1_array.bin",
                    "blueberry": "world/data/encount/pokedata/pokedata_su2/pokedata_su2_array.bin"}


def encounters(rf, names):
    out = {}
    for region, path in ENCOUNTER_TABLES.items():
        d = rf.file(path)
        rows = []
        for e in fb.root(d).vec_table(0):
            sp = e.scalar(0, "H")
            rows.append({
                "species": sp, "name": names["species"][sp] if sp < len(names["species"]) else None,
                "sex": e.scalar(1, "H"), "form": e.scalar(2, "H"),
                "min_level": e.scalar(3, "H"), "max_level": e.scalar(4, "H"), "weight": e.scalar(5, "H"),
                "biomes": [{"biome": e.scalar(f, "H"), "weight": e.scalar(f + 1, "H")} for f in (6, 8, 10, 12)
                           if e.scalar(f, "H") or e.scalar(f + 1, "H")],
                "areas": [int(a) for a in (safe_string(e, 14) or "").split(",") if a.strip().isdigit()],
                "locations": [a for a in (safe_string(e, 15) or "").split(",") if a],
                "flag": safe_string(e, 20) or None,
                "band_type": safe_string(e, 27), "band_rate": e.scalar(26, "B"),
                "band_poke": safe_string(e, 29) or None,
            })
        out[region] = rows
    return out


def main():
    rf = sv_trinity.Romfs(sys.argv[1])
    out = sys.argv[2]
    os.makedirs(out, exist_ok=True)
    names = {"species": text(rf, "monsname"), "moves": text(rf, "wazaname"), "abilities": text(rf, "tokusei"),
             "items": text(rf, "itemname"), "types": text(rf, "typename"), "natures": text(rf, "seikaku")}
    sp = species(rf, names)
    mv = moves(rf, names)
    it = items(rf, names)
    tr = trainers(rf, names)
    en = encounters(rf, names)
    for name, obj in (("sv_names.json", names), ("sv_species.json", sp), ("sv_moves.json", mv), ("sv_items.json", it),
                      ("sv_trainers.json", tr), ("sv_encounters.json", en)):
        with open(os.path.join(out, name), "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=0, separators=(",", ":"))
    print("species entries %d (present %d), moves %d (usable %d), items %d, trainers %d, encounters %s" % (
        len(sp), sum(s["present"] for s in sp), len(mv), sum(m["usable"] for m in mv), len(it), len(tr),
        {k: len(v) for k, v in en.items()}))


if __name__ == "__main__":
    main()
