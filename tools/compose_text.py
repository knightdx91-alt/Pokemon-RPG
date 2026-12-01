#!/usr/bin/env python3
"""
Copy text banks from the decomp (res/text/<bank>.json, Platinum's English text, unaltered) into game/data/text/ as
{message id: text}, the lines joined as the game prints them (\\n, \\r, \\f kept). {STRVAR_1 3, N, 0} (a buffered
name) is kept as written; field_script.gd fills buffer N.
Usage: python3 tools/compose_text.py <pokeplatinum> <out_dir> <bank> [<bank> ...]
"""
import json, os, sys


def main():
    repo, out = sys.argv[1:3]
    os.makedirs(out, exist_ok=True)
    for bank in sys.argv[3:]:
        t = json.load(open(os.path.join(repo, 'res/text', bank + '.json')))
        msgs = {}
        for m in t['messages']:
            v = m.get('en_US', '')
            msgs[m['id']] = ''.join(v) if isinstance(v, list) else v
        json.dump(msgs, open(os.path.join(out, bank + '.json'), 'w'), ensure_ascii=False, indent=0)
        print(bank, len(msgs))


if __name__ == '__main__':
    main()
