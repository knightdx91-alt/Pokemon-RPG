#!/usr/bin/env python3
"""Legends Z-A English message tables -> game/data/za_text/<name>.json ({label: text}).

Same .dat / .tbl format as Scarlet (tools/sv_text.py), under ik_message/dat/English/<group>/<name>. A ui2d text pane's
text id "main_menu.mstxt:main_menu_01_01" = table main_menu, label main_menu_01_01 (game/scripts/ui2d_pane.gd reads it).

    python3 tools/za_text.py <romfs> <out dir> [table ...]     (no tables = every English table)
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from sv_trinity import Romfs  # noqa: E402
import sv_text  # noqa: E402


def main():
    rf = Romfs(sys.argv[1])
    out = sys.argv[2]
    want = set(sys.argv[3:])
    os.makedirs(out, exist_ok=True)
    n = 0
    for name in rf.names:
        m = re.match(r"arc/ik_messagedatEnglish(common)([a-z0-9_]+)\.(dat|tbl)\.trpak$", name)
        if not m:
            continue
        group, table = m.group(1), m.group(2)
        if want and table not in want:
            continue
        try:
            d = sv_text.load(rf, "ik_message/dat/English/%s/%s" % (group, table))
        except Exception as e:  # noqa: BLE001
            print("skip", table, e)
            continue
        items = dict(d.items()) if isinstance(d, dict) else dict(d)
        with open(os.path.join(out, table + ".json"), "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=0)
        n += 1
    print(n, "tables")


if __name__ == "__main__":
    main()
