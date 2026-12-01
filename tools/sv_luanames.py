#!/usr/bin/env python3
"""Put recovered names back into Scarlet / Violet's decompiled Lua (output of tools/sv_luasplit.py).

The game's Haxe-made Lua hides its own identifiers as <letter><16 hex>: C = class, E = enum, F = field, S = static /
method, the hex being FNV-1a 64 of the real name with Game Freak's basis 0xCBF29CE484222645 (classes use the full Haxe
path, e.g. main.battle.BattleManager). Names are recovered by hashing guesses (strings from the program and the
scripts, their words and 2-word compounds) and kept in decomp/scarlet/lua_names.tsv (hash, name).

    python3 tools/sv_luanames.py <names.tsv> <in.lua> <out.lua>

A known name replaces the hashed identifier: in code `C1234...` -> `main_battle_BattleManager` (dots can't be in a Lua
name), `x.S1234...` -> `x.Initialize`; inside a string literal the real text is used ("main.battle.BattleManager").
Unknown hashes are left as they are.
"""
import re
import sys

HASHED = re.compile(r'("?)\b([CEFS])([0-9A-F]{16})\b("?)')


def load(path):
    names = {}
    for line in open(path, encoding="utf-8"):
        p = line.rstrip("\n").split("\t")
        if len(p) >= 2 and len(p[0]) == 16:
            names[p[0].upper()] = p[1]
    return names


def fnv_gf(s):
    x = 0xCBF29CE484222645
    for c in s.encode():
        x = ((x ^ c) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return "%016X" % x


def apply(text, names):
    def sub(m):
        q1, kind, h, q2 = m.groups()
        n = names.get(h)
        if n is None:
            return m.group(0)
        if q1 and q2:
            return '"%s"' % n
        ident = re.sub(r"[^A-Za-z0-9_]", "_", n)
        if ident[:1].isdigit():
            ident = "_" + ident
        return q1 + ident + q2
    return HASHED.sub(sub, text)


SECTION = re.compile(r"^-- @fn (\S+) \[(\w+)\]", re.M)
STRCONST = re.compile(r'= "([^"\n]*)"\s*$')


def annotate(text):
    """Label each `-- @fn <path>` section with where its parent stores it. A parent shows its split-out children as
    empty `function ... end` placeholders in child order, so the k-th placeholder in section P is section P.k; the
    strings assigned just before it name the table (a class, often via "prototype") and the key it is stored under."""
    secs = [(m.group(1), m.start(), m.end()) for m in SECTION.finditer(text)]
    bounds = {path: (e, secs[i + 1][1] if i + 1 < len(secs) else len(text)) for i, (path, s, e) in enumerate(secs)}
    labels = {}
    for path, (s, e) in bounds.items():
        body = text[s:e].split("\n")
        k = 0
        recent = []                      # string constants seen since the last placeholder
        for ln in body:
            # a placeholder is a function definition at the top level of this section (no indentation)
            if re.match(r"(local )?function [\w.:]+\(|\w+ = function\(", ln):
                child = (path + "." if path != "main" else "") + str(k)
                k += 1
                cls = next((x for x in reversed(recent[:-1]) if re.fullmatch(r"[CE][0-9A-F]{16}|[A-Za-z_][\w.]*", x)
                            and x not in ("prototype", "__index", "__fields__", "__properties__")), None)
                key = recent[-1] if recent else None
                proto = "prototype" in recent
                if key and cls and cls != key:
                    labels[child] = "%s%s%s" % (cls, ":" if proto else ".", key)
                elif key:
                    labels[child] = key
                recent = []
                continue
            m = STRCONST.search(ln)
            if m and not ln.startswith(" "):
                recent.append(m.group(1))
                recent = recent[-6:]
            elif ln.startswith("L") and "= _ENV" in ln:
                recent = []
    def head(m):
        lab = labels.get(m.group(1))
        return m.group(0) + ("  " + lab if lab else "")
    return SECTION.sub(head, text), len(labels)


def main():
    names = load(sys.argv[1])
    bad = [h for h, n in names.items() if fnv_gf(n) != h]
    if bad:
        sys.exit("names.tsv has %d entries whose hash doesn't match, e.g. %s" % (len(bad), bad[0]))
    text = open(sys.argv[2], encoding="utf-8", errors="replace").read()
    text, nlab = annotate(text)
    out = apply(text, names)
    open(sys.argv[3], "w", encoding="utf-8").write(out)
    total = len(HASHED.findall(text))
    left = len(HASHED.findall(out))
    print("%s: %d sections labelled, %d hashed identifiers, %d named (%.1f%%)" % (
        sys.argv[2], nlab, total, total - left, 100.0 * (total - left) / max(1, total)))


if __name__ == "__main__":
    main()
