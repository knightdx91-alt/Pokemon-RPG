#!/usr/bin/env python3
"""Data and icons for the Scarlet-style menus (party, summary, bag, Pokédex), from Scarlet's own files.

    python3 tools/sv_ui_data.py <scarlet romfs> <game dir>

Writes game/data/sv/: species.json (national dex 1..1025: name, types, base stats, abilities, height, weight, category,
Pokédex entry, growth, level-up moves), moves.json (name, type, category, power, accuracy, PP, description), items.json
(name, description, bag pocket, price, what it does in the field), names.json (types, natures, abilities); and
game/assets/sv_ui/: pokemon_icons.png (64 px, one row of 32 per 32 dex numbers, index = dex - 1) and item_icons.png
(64 px, index in items.json "icon"). Text: message/dat/English/common (tools/sv_text.py); items: itemdata_array with its
.bfbs schema (tools/sv_bfbs.py: FieldPocket, Work* fields).
"""
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sv_bfbs  # noqa: E402
import sv_bntx  # noqa: E402
import sv_text  # noqa: E402
from sv_trinity import Romfs  # noqa: E402

POCKETS = {"FPOCKET_DRUG": "Medicine", "FPOCKET_BALL": "Poké Balls", "FPOCKET_BATTLE": "Battle Items",
           "FPOCKET_NUTS": "Berries", "FPOCKET_OTHER": "Other Items", "FPOCKET_WAZA": "TMs",
           "FPOCKET_TREASURE": "Treasures", "FPOCKET_PICNIC": "Picnic Items", "FPOCKET_EVENT": "Key Items",
           "FPOCKET_MATERIAL": "Materials"}


def text(rf, name):
    return [t for _, t in sv_text.load(rf, "message/dat/English/common/" + name)]


def pokemon_icons(rf, icons, cols=32):
    """pokemon_icons.png, index = dex - 1. Scarlet's pmNNNN folders are NOT dex numbers from Gen 6 on, so each species'
    folder comes from the game's poke_resource_table (sv_pokemon.catalog); 3 Dec 2026: Oranguru (765) showed Goodra's icon."""
    import sv_pokemon
    folder = sv_pokemon.catalog(rf)
    sheet = Image.new("RGBA", (cols * 64, 33 * 64))
    for dex in range(1, 1026):
        f = folder.get(dex)
        if f is None:
            continue
        d = rf.file("pokemon/data/pm%04d/pm%04d_00_00/icon/pm%04d_00_00_00.bntx" % (f, f, f))
        if d is None:
            continue
        im = sv_bntx.read(d)[1].convert("RGBA").resize((64, 64), Image.LANCZOS)
        sheet.paste(im, (((dex - 1) % cols) * 64, ((dex - 1) // cols) * 64))
    sheet.save(os.path.join(icons, "pokemon_icons.png"))


def main(romfs, game):
    rf = Romfs(romfs)
    out = os.path.join(game, "data/sv")
    icons = os.path.join(game, "assets/sv_ui")
    os.makedirs(out, exist_ok=True)
    os.makedirs(icons, exist_ok=True)
    mons, moves_n, abil, items_n = text(rf, "monsname"), text(rf, "wazaname"), text(rf, "tokusei"), text(rf, "itemname")
    types_n, natures = text(rf, "typename"), text(rf, "seikaku")
    entries, cats = text(rf, "zukan_comment_A"), text(rf, "zkn_type")
    move_info, item_info, abil_info = text(rf, "wazainfo"), text(rf, "iteminfo"), text(rf, "tokuseiinfo")
    pm = os.environ.get("POKEMON_GAME", "/home/user/Pokemon-Game") + "/data/pokemon/"
    battle = {(s["species"], s["form"]): s for s in json.load(open(pm + "battle_species.json"))}
    bmoves = {m["id"]: m for m in json.load(open(pm + "battle_moves.json"))}

    species = {}
    for dex in range(1, 1026):
        s = battle.get((dex, 0))
        if not s:
            continue
        species[dex] = {
            "name": mons[dex] if dex < len(mons) else s["name"], "types": s.get("types", ["Normal"]), "stats": s.get("base_stats", {}),
            "abilities": [abil[a] if a < len(abil) else "" for a in s.get("abilities", [])],
            "ability_info": [abil_info[a] if a < len(abil_info) else "" for a in s.get("abilities", [])],
            "height": s.get("height_cm", 0), "weight": s.get("weight_hg", 0), "growth": s.get("growth", "medium_fast"),
            "category": cats[dex] if dex < len(cats) else "", "entry": (entries[dex] if dex < len(entries) else "").replace("\n", " "),
            "moves": [[x["level"], x["move"]] for x in s.get("learnset", [])], "catch": s.get("catch_rate", 45),
            "gender": (s.get("gender") or {}).get("ratio", 127)}
    json.dump(species, open(os.path.join(out, "species.json"), "w"), ensure_ascii=False, separators=(",", ":"))

    moves = {}
    for mid, m in bmoves.items():
        moves[mid] = {"name": moves_n[mid] if mid < len(moves_n) else m["name"], "type": m["type"], "cat": m["category"],
                      "power": m["power"], "acc": m["accuracy"], "pp": m["pp"],
                      "desc": (move_info[mid] if mid < len(move_info) else "").replace("\n", " ")}
    json.dump(moves, open(os.path.join(out, "moves.json"), "w"), ensure_ascii=False, separators=(",", ":"))

    rows = sv_bfbs.decode(rf.file("world/data/item/itemdata/itemdata_array.bin"),
                          rf.file("world/data/item/itemdata/itemdata_array.bfbs"))
    rows = rows if isinstance(rows, list) else list(rows.values())[0]
    items, icon_imgs = {}, []
    for r in rows:
        iid = r["Id"]
        if iid <= 0 or iid >= len(items_n) or not items_n[iid] or items_n[iid] in ("???", "None"):
            continue
        pocket = POCKETS.get(r.get("FieldPocket", ""), "")
        if not pocket:
            continue
        icon = -1
        nm = r.get("IconName", "")
        if nm:
            num = nm.split("_")[-1]
            d = rf.file("appli/tex/icon_item/item_%04d/item_%04d.bntx" % (int(num), int(num))) if num.isdigit() else None
            if d is not None:
                try:
                    icon_imgs.append(sv_bntx.read(d)[1].convert("RGBA").resize((64, 64), Image.LANCZOS))
                    icon = len(icon_imgs) - 1
                except Exception:
                    pass
        items[iid] = {"name": items_n[iid], "desc": (item_info[iid] if iid < len(item_info) else "").replace("\n", " "),
                      "pocket": pocket, "price": r.get("Price", 0), "icon": icon,
                      "heal": r.get("WorkRecvPower", 0) or r.get("WorkStatusHp", 0), "revive": r.get("WorkRevival", 0),
                      "ball": r.get("FieldPocket") == "FPOCKET_BALL", "field": r.get("FieldFunctionType", "")}
    json.dump(items, open(os.path.join(out, "items.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    json.dump({"types": types_n[:18], "natures": natures[:25]}, open(os.path.join(out, "names.json"), "w"),
              ensure_ascii=False)
    cols = 32
    sheet = Image.new("RGBA", (cols * 64, ((len(icon_imgs) + cols - 1) // cols) * 64))
    for k, im in enumerate(icon_imgs):
        sheet.paste(im, ((k % cols) * 64, (k // cols) * 64))
    sheet.save(os.path.join(icons, "item_icons.png"))
    pokemon_icons(rf, icons)
    print("species", len(species), "moves", len(moves), "items", len(items), "item icons", len(icon_imgs))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
