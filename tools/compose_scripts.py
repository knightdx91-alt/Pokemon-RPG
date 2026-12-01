#!/usr/bin/env python3
"""
Platinum's event scripts (res/field/maps/<map>/scripts.s and res/field/scripts/common.s) compiled to JSON for the game's
script interpreter (game/scripts/script_vm.gd), plus every text bank they print from.

scripts.s is a list of labels, each followed by commands written as the scrcmd macros ("GoToIfEq VAR_X, 1, Label",
"Message Map_Text_Y", "ApplyMovement LOCALID_Z, Map_Movement_W"); movement lists ("WalkNormalNorth 2", "EndMovement")
are labels too. Output per map: {"entries": [label, ...], "labels": {label: [[command, arg, ...], ...]}, "bank": text
bank}; numbers and a few constants (TRUE/FALSE, MENU_YES/NO, DIR_*, GENDER_*) are resolved, every other argument is kept
as its name (VAR_*, FLAG_*, LOCALID_*, labels, message ids). Execution falls through from one label to the next
(as the bytecode does), so each label stores the index where it starts in one flat list per file.
Text: res/text/<bank>.json -> game/data/text/<bank>.json (tools/compose_text.py format) for each map's bank and
common's.
Usage: python3 tools/compose_scripts.py <pokeplatinum> <game/data>
"""
import json, os, re, sys

CONST = {'TRUE': 1, 'FALSE': 0, 'MENU_YES': 0, 'MENU_NO': 1, 'DIR_NORTH': 0, 'DIR_SOUTH': 1, 'DIR_WEST': 2,
         'DIR_EAST': 3, 'GENDER_MALE': 0, 'GENDER_FEMALE': 1}


def arg(a):
    a = a.strip()
    if re.fullmatch(r'-?\d+', a):
        return int(a)
    if re.fullmatch(r'0x[0-9a-fA-F]+', a):
        return int(a, 16)
    return CONST.get(a, a)


def parse(path):
    code, labels, entries = [], {}, []
    for line in open(path, encoding='utf-8'):
        line = line.split('//')[0].rstrip()
        if not line.strip() or line.lstrip().startswith(('#', '.')):
            continue
        m = re.match(r'^([A-Za-z_][A-Za-z0-9_]*):\s*$', line)
        if m:
            labels[m.group(1)] = len(code)
            continue
        parts = line.strip().split(None, 1)
        cmd = parts[0]
        args = [arg(x) for x in re.split(r',\s*|\s+(?=[^,]*$)', parts[1]) if x.strip()] if len(parts) > 1 else []
        if len(parts) > 1 and ',' in parts[1]:
            args = [arg(x) for x in parts[1].split(',')]
        if cmd == 'ScriptEntry':
            entries.append(args[0])
            continue
        if cmd in ('ScriptEntryEnd',):
            continue
        code.append([cmd] + args)
    return {'entries': entries, 'labels': labels, 'code': code}


def main():
    repo, data = sys.argv[1:3]
    out = os.path.join(data, 'scripts')
    os.makedirs(out, exist_ok=True)
    banks = set()
    maps = os.path.join(repo, 'res/field/maps')
    n = 0
    for name in sorted(os.listdir(maps)):
        sp = os.path.join(maps, name, 'scripts.s')
        hp = os.path.join(maps, name, 'header.json')
        if not os.path.exists(sp):
            continue
        s = parse(sp)
        if os.path.exists(hp):
            tb = json.load(open(hp)).get('textBank', '')
            s['bank'] = tb[len('TEXT_BANK_'):].lower() if tb.startswith('TEXT_BANK_') else ''
            if s['bank']:
                banks.add(s['bank'])
        json.dump(s, open(os.path.join(out, name + '.json'), 'w'), separators=(',', ':'))
        n += 1
    c = parse(os.path.join(repo, 'res/field/scripts/common.s'))
    c['bank'] = 'common_strings'
    banks.add('common_strings')
    json.dump(c, open(os.path.join(out, '_common.json'), 'w'), separators=(',', ':'))
    # InitNewGame (res/field/scripts/init_new_game.s): the flags and variables a new game starts with
    ng = parse(os.path.join(repo, 'res/field/scripts/init_new_game.s'))
    flags = [c[1] for c in ng['code'] if c[0] == 'SetFlag']
    vars_ = {c[1]: c[2] for c in ng['code'] if c[0] == 'SetVar' and isinstance(c[2], int)}
    json.dump({'flags': flags, 'vars': vars_}, open(os.path.join(data, 'new_game.json'), 'w'), indent=0)
    tdir = os.path.join(data, 'text')
    os.makedirs(tdir, exist_ok=True)
    nt = 0
    for b in sorted(banks):
        p = os.path.join(repo, 'res/text', b + '.json')
        if not os.path.exists(p):
            continue
        t = json.load(open(p))
        msgs = {}
        for m in t['messages']:
            v = m.get('en_US', '')
            msgs[m['id']] = ''.join(v) if isinstance(v, list) else v
        json.dump(msgs, open(os.path.join(tdir, b + '.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
        nt += 1
    print(n, 'map scripts,', nt, 'text banks')


if __name__ == '__main__':
    main()
