#!/usr/bin/env python3
"""Legends Z-A .truiv view files (UIKit) -> JSON.

A .truiv pack holds a view FlatBuffer: root field 0 = the components, each {0 type name ("UikitGridPanel" ...),
1 [ubyte] = a nested FlatBuffer of that component's settings, 2 child components}. The settings are read schema-less:
every field is resolved as a string (empty strings included: an empty sound event = the default sound), a table, a vector
of tables / strings, or a scalar (u8 / u16 / u32 with its float reading). Known settings (checked on main_menu, bag,
option views):
  every component   0 instance name, 1 class ("[GF]UIKitGridPanel" ...)
  UikitGridPanel    1 cursor name, 2 (columns, rows), 4 cells [{0 button, 1 (x, y), 2 (w, h) span}], sound events
                    (5 select, 6 cursor return, 10 catch, 11 release) when the panel has its own
  UikitOptionGuide  8 sound event, 6 / 9 flags
Buttons are bound to layout parts by the game's code (C++), not here.

    python3 tools/za_truiv.py <file.truiv>                 print the tree
    python3 tools/za_truiv.py --json <file.truiv> <out.json>
    python3 tools/za_truiv.py --all <za romfs> <out dir>   every .truiv in the game -> <out dir>/<view>.json
"""
import json, os, struct, sys


def u32(b, o): return struct.unpack_from('<I', b, o)[0]
def i32(b, o): return struct.unpack_from('<i', b, o)[0]


def as_str(b, p):
    if p < 0 or p + 4 > len(b) or p % 4:
        return None
    n = u32(b, p)
    if n > 400 or p + 4 + n >= len(b) or b[p + 4 + n] != 0:
        return None
    s = b[p + 4:p + 4 + n]
    if all(32 <= c < 127 for c in s):
        return s.decode()
    return None


def is_table(b, p):
    if p < 0 or p + 4 > len(b) or p % 4:
        return False
    vt = p - i32(b, p)
    if vt < 0 or vt + 4 > len(b) or vt % 2:
        return False
    vl, tl = struct.unpack_from('<HH', b, vt)
    if not (vl >= 4 and vl % 2 == 0 and vl < 256 and 4 <= tl < 4096):
        return False
    for k in range((vl - 4) // 2):
        o = struct.unpack_from('<H', b, vt + 4 + 2 * k)[0]
        if o and o >= tl:
            return False
    return True


def scalar(b, q, size):
    if size == 1:
        return b[q]
    if size == 2:
        return struct.unpack_from('<H', b, q)[0]
    if size == 4:
        v = u32(b, q)
        f = struct.unpack_from('<f', b, q)[0]
        # floats that read as small whole numbers stay ints; real floats (0.5, 1.25 ...) keep their float value
        if v > 0x00ffffff and abs(f) < 1e6 and f == f:
            return round(f, 5)
        return v
    if size == 8:
        return [scalar(b, q, 4), scalar(b, q + 4, 4)]
    return b[q:q + size].hex()


def table(b, p, depth=0):
    if depth > 16:
        return '...'
    vt = p - i32(b, p)
    vl, tl = struct.unpack_from('<HH', b, vt)
    offs = [(i, struct.unpack_from('<H', b, vt + 4 + 2 * i)[0]) for i in range((vl - 4) // 2)]
    present = sorted([o for _, o in offs if o] + [tl])
    out = {}
    for i, o in offs:
        if not o:
            continue
        size = present[present.index(o) + 1] - o
        q = p + o
        out[str(i)] = field(b, q, size, depth)
    return out


def field(b, q, size, depth):
    if size >= 4 and q % 4 == 0:
        t = q + u32(b, q)
        if 0 < u32(b, q) and t < len(b):
            s = as_str(b, t)
            if s is not None:
                return s
            if is_table(b, t):
                return table(b, t, depth + 1)
            if t % 4 == 0 and t + 4 <= len(b):
                n = u32(b, t)
                if 0 < n < 2000 and t + 4 + 4 * n <= len(b):
                    el = [t + 4 + 4 * k + u32(b, t + 4 + 4 * k) for k in range(n)]
                    if all(e < len(b) and (is_table(b, e) or as_str(b, e) is not None) for e in el):
                        return [as_str(b, e) if as_str(b, e) is not None else table(b, e, depth + 1) for e in el]
                if n == 0:
                    return []
    return scalar(b, q, size)


def component(b, e):
    evt = e - i32(b, e)
    vl = struct.unpack_from('<H', b, evt)[0]

    def ef(i):
        o = struct.unpack_from('<H', b, evt + 4 + 2 * i)[0] if 4 + 2 * i < vl else 0
        return e + o if o else None
    c = {'type': as_str(b, ef(0) + u32(b, ef(0))) if ef(0) else None}
    q1 = ef(1)
    if q1:
        t1 = q1 + u32(b, q1)
        n1 = u32(b, t1)
        sub = b[t1 + 4:t1 + 4 + n1]
        try:
            s = table(sub, u32(sub, 0))
            c['name'] = s.pop('0', None)
            c['class'] = s.pop('1', None)
            c['settings'] = s
        except Exception as ex:      # noqa: BLE001 - keep going, report it
            c['error'] = str(ex)
    q2 = ef(2)
    if q2:
        t2 = q2 + u32(b, q2)
        c['children'] = [component(b, t2 + 4 + 4 * k + u32(b, t2 + 4 + 4 * k)) for k in range(u32(b, t2))]
    return c


def view(b):
    root = u32(b, 0)
    vt = root - i32(b, root)
    q = root + struct.unpack_from('<H', b, vt + 4)[0]
    t = q + u32(b, q)
    return [component(b, t + 4 + 4 * k + u32(b, t + 4 + 4 * k)) for k in range(u32(b, t))]


def show(cs, ind=0):
    for c in cs:
        print(' ' * ind + '== %s %s' % (c.get('type'), c.get('name')))
        for k, v in (c.get('settings') or {}).items():
            print(' ' * ind + '    %s: %s' % (k, json.dumps(v)[:200]))
        show(c.get('children', []), ind + 2)


def main():
    a = sys.argv[1:]
    if a[0] == '--all':
        sys.path.insert(0, os.path.dirname(__file__))
        import sv_trinity
        rf = sv_trinity.Romfs(a[1])
        os.makedirs(a[2], exist_ok=True)
        n = 0
        for pk in rf.names:
            if '.truiv' not in pk:
                continue
            # recover the path: arc/uidata<app>view<name>.truiv.trpak -> try the usual places
            base = pk[len('arc/uidata'):-len('.truiv.trpak')]
            nm = None
            for cut in range(1, len(base)):
                app, rest = base[:cut], base[cut:]
                for mid in ('view', ''):
                    if rest.startswith(mid):
                        p = 'ui/data/%s/%s%s%s.truiv' % (app, mid, '/' if mid else '', rest[len(mid):])
                        try:
                            b = rf.file(p)
                        except Exception:     # noqa: BLE001 - not this split
                            b = None
                        if b:
                            nm = rest[len(mid):]
                            break
                if nm:
                    break
            if not nm:
                print('not found:', pk)
                continue
            json.dump({'view': nm, 'path': p, 'components': view(b)}, open(os.path.join(a[2], nm + '.json'), 'w'),
                      indent=1)
            n += 1
        print(n, 'views')
    elif a[0] == '--json':
        json.dump(view(open(a[1], 'rb').read()), open(a[2], 'w'), indent=1)
    else:
        show(view(open(a[0], 'rb').read()))


if __name__ == '__main__':
    main()
