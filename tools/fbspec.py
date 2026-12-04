#!/usr/bin/env python3
"""FlatBuffer format specs from the files themselves: infer a schema, read every file strictly with a written schema,
account for every byte, and write a field-by-field spec page.

Holds no game data: it reads files you point it at.

    python3 tools/fbspec.py infer  <dir of files> [-n N]            draft schema (.fbs-like) from every file in <dir>
    python3 tools/fbspec.py check  <schema.fbs> <dir> [--json out]  read every file with the schema, mark every byte
    python3 tools/fbspec.py doc    <schema.fbs> <dir> <out.md> [--title T]   check + spec page (fields, values seen)
    python3 tools/fbspec.py dump   <schema.fbs> <file>              one file as JSON through the schema

Schema language (a subset of FlatBuffers .fbs, plus explicit slots):
    root_type Name;   file_identifier "ABCD";
    table Name { field:type (id: N); ... }        id = vtable slot (0-based). Without (id:) slots count up from 0
                                                  (a union takes two slots: <name>_type then the value).
    struct Name { a:float; b:float; }             fixed-size inline record (natural alignment)
    enum Name : ubyte { A = 0, B = 1 }            union Name { T1, T2 }   (type byte 1 = T1, 2 = T2 ...)
    none = a slot the vtable has room for but no file ever fills (its type can't be read from the files).
    types: bool byte ubyte short ushort int uint long ulong float double string, [T] vectors, struct / table names.
    //! lines = the spec page's introduction (an empty //! line starts a new paragraph).
    /// doc comment lines before a field = its meaning in the spec page. A trailing `// units: m` style note is kept too.

How the byte check works: every object the schema reaches is marked (root offset, file identifier, vtables, table
bodies, strings with their NUL, vectors with their elements). What is left must be zero padding that only aligns the next
object; any other byte left over is reported as unexplained, with its offset. A field present in a file but not in the
schema, a vtable slot beyond the schema, an offset that leads outside the file or a type that doesn't fit is an error.
"""
import json
import os
import re
import struct
import sys
import collections

SCALARS = {'bool': ('<?', 1), 'byte': ('<b', 1), 'ubyte': ('<B', 1), 'int8': ('<b', 1), 'uint8': ('<B', 1),
           'short': ('<h', 2), 'ushort': ('<H', 2), 'int16': ('<h', 2), 'uint16': ('<H', 2),
           'int': ('<i', 4), 'uint': ('<I', 4), 'int32': ('<i', 4), 'uint32': ('<I', 4), 'float': ('<f', 4),
           'long': ('<q', 8), 'ulong': ('<Q', 8), 'int64': ('<q', 8), 'uint64': ('<Q', 8), 'double': ('<d', 8),
           'float32': ('<f', 4), 'float64': ('<d', 8)}


def u32(b, o): return struct.unpack_from('<I', b, o)[0]
def i32(b, o): return struct.unpack_from('<i', b, o)[0]
def u16(b, o): return struct.unpack_from('<H', b, o)[0]


# ---------------------------------------------------------------------------------------------------------------- schema
class Field:
    def __init__(self, name, typ, slot, doc, attrs):
        self.name, self.type, self.slot, self.doc, self.attrs = name, typ, slot, doc, attrs


class Schema:
    def __init__(self, text):
        self.tables, self.structs, self.enums, self.unions = {}, {}, {}, {}
        self.order = []
        self.root = None
        self.ident = None
        self.doc = {}
        self.intro = []
        self.parse(text)

    def parse(self, text):
        lines = []
        for raw in text.split('\n'):
            st = raw.strip()
            if st.startswith('//') or re.match(r'(enum|union)\b', st) or '//' in st:
                lines.append(raw)
                continue
            lines += raw.replace('{', '{\n').replace('}', '\n}\n').replace(';', ';\n').split('\n')
        doc, cur, kind, slot = [], None, None, 0
        for raw in lines:
            line = raw.strip()
            if line.startswith('//!'):
                self.intro.append(line[3:].strip())
                continue
            if line.startswith('///'):
                doc.append(line[3:].strip())
                continue
            note = ''
            if '//' in line:
                line, note = line.split('//', 1)
                line, note = line.strip(), note.strip()
            if not line:
                continue
            m = re.match(r'root_type\s+(\w+)\s*;', line)
            if m:
                self.root = m.group(1); continue
            m = re.match(r'file_identifier\s+"(.{4})"\s*;', line)
            if m:
                self.ident = m.group(1).encode(); continue
            m = re.match(r'(table|struct)\s+(\w+)\s*\{?', line)
            if m and cur is None:
                kind, cur, slot = m.group(1), m.group(2), 0
                (self.tables if kind == 'table' else self.structs)[cur] = []
                self.doc[cur] = ' '.join(doc); doc = []
                self.order.append(cur)
                continue
            m = re.match(r'enum\s+(\w+)\s*:\s*(\w+)\s*\{(.*)\}', line)
            if m:
                vals = {}
                for kv in m.group(3).split(','):
                    if '=' in kv:
                        k, v = kv.split('='); vals[int(v.strip(), 0)] = k.strip()
                self.enums[m.group(1)] = (m.group(2), vals)
                self.doc[m.group(1)] = ' '.join(doc); doc = []
                continue
            m = re.match(r'union\s+(\w+)\s*\{(.*)\}', line)
            if m:
                self.unions[m.group(1)] = [t.strip() for t in m.group(2).split(',') if t.strip()]
                self.doc[m.group(1)] = ' '.join(doc); doc = []
                continue
            if line.startswith('}'):
                cur = None; continue
            if line == '{':
                continue
            m = re.match(r'(\w+)\s*:\s*([\w\[\]]+)\s*(=\s*[-\w.]+)?\s*(\((.*)\))?\s*;', line)
            if m and cur:
                name, typ = m.group(1), m.group(2)
                attrs = {}
                if m.group(5):
                    for a in m.group(5).split(','):
                        if ':' in a:
                            k, v = a.split(':', 1); attrs[k.strip()] = v.strip()
                        else:
                            attrs[a.strip()] = True
                if m.group(3):
                    attrs['default'] = m.group(3)[1:].strip()
                if 'id' in attrs:
                    slot = int(attrs['id'])
                f = Field(name, typ, slot, ' '.join(doc + ([note] if note else [])), attrs)
                doc = []
                if kind == 'table' and (typ in self.unions or 'union' in attrs):
                    # a union takes two slots: <name>_type (ubyte), then the value. (id:) names the value's slot.
                    if 'id' not in attrs:
                        slot += 1
                    f.slot = slot
                    self.tables[cur].append(Field(name + '_type', '__utype__' + typ, slot - 1, 'type of ' + name, {}))
                    f.is_union = True
                self.tables[cur].append(f) if kind == 'table' else self.structs[cur].append(f)
                slot += 1
                continue
            raise SyntaxError('schema line not understood: %r' % raw)
        for t, fl in self.tables.items():
            have = {f.name for f in fl}
            for f in list(fl):
                if f.type.startswith('[') and f.type[1:-1] in self.unions and f.name + '_type' not in have:
                    if 'id' not in f.attrs:
                        raise SyntaxError('give the union vector %s.%s an (id:)' % (t, f.name))
                    fl.insert(fl.index(f), Field(f.name + '_type', '[ubyte]', f.slot - 1,
                                                 'type of each element of ' + f.name, {}))
                    continue
                if f.type in self.unions and f.name + '_type' not in have:
                    if 'id' not in f.attrs:
                        raise SyntaxError('declare union %s before %s.%s, or give it an (id:)' % (f.type, t, f.name))
                    fl.insert(fl.index(f), Field(f.name + '_type', '__utype__' + f.type, f.slot - 1,
                                                 'type of ' + f.name, {}))

    def size_align(self, typ):
        if typ in SCALARS:
            return SCALARS[typ][1], SCALARS[typ][1]
        if typ in self.enums:
            return self.size_align(self.enums[typ][0])
        if typ in self.structs:
            off, al = 0, 1
            for f in self.structs[typ]:
                s, a = self.size_align(f.type)
                off = (off + a - 1) // a * a + s
                al = max(al, a)
            return (off + al - 1) // al * al, al
        if typ.startswith('__utype__'):
            return 1, 1
        if typ == 'none':
            return 0, 1
        return 4, 4      # offsets


# ---------------------------------------------------------------------------------------------------------- strict read
class ReadError(Exception):
    pass


class Reader:
    """Reads one file through a schema, marking every byte, collecting per-field values."""

    def __init__(self, schema, b, stats=None):
        self.s, self.b = schema, b
        self.mark = bytearray(len(b))
        self.stats = stats
        self.vtables = set()
        self.objs = {}
        self.shared = 0

    def need(self, o, n, what):
        if o < 0 or o + n > len(self.b):
            raise ReadError('%s at 0x%x runs past the end' % (what, o))

    def take(self, o, n, what):
        self.need(o, n, what)
        if self.objs.get(o) == n:
            self.shared += 1          # the same object reached twice (the builder shared it): fine
            return
        self.objs[o] = n
        if self.mark.find(1, o, o + n) >= 0:
            raise ReadError('%s at 0x%x overlaps another object' % (what, o))
        self.mark[o:o + n] = b'\x01' * n

    def read(self):
        b = self.b
        self.take(0, 4, 'root offset')
        if self.s.ident is not None:
            self.take(4, 4, 'file identifier')
            if b[4:8] != self.s.ident:
                raise ReadError('file identifier %r' % b[4:8])
        return self.table(self.s.root, u32(b, 0), self.s.root)

    def note(self, key, val):
        if self.stats is not None:
            self.stats.add(key, val)

    def scalar(self, typ, o):
        if typ in self.s.enums:
            return self.scalar(self.s.enums[typ][0], o)
        fmt, n = SCALARS[typ]
        self.need(o, n, typ)
        return struct.unpack_from(fmt, self.b, o)[0]

    def struct_(self, typ, o, key):
        out = {}
        off = 0
        for f in self.s.structs[typ]:
            s, a = self.s.size_align(f.type)
            off = (off + a - 1) // a * a
            if f.type in self.s.structs:
                out[f.name] = self.struct_(f.type, o + off, key + '.' + f.name)
            else:
                v = self.scalar(f.type, o + off)
                out[f.name] = v
                self.note(key + '.' + f.name, v)
            off += s
        return out

    def table(self, typ, p, key):
        b = self.b
        self.need(p, 4, 'table ' + typ)
        if p % 4:
            raise ReadError('table %s at 0x%x not aligned' % (typ, p))
        vt = p - i32(b, p)
        self.need(vt, 4, 'vtable of ' + typ)
        vl, tl = u16(b, vt), u16(b, vt + 2)
        if vl < 4 or vl % 2:
            raise ReadError('vtable of %s at 0x%x has length %d' % (typ, vt, vl))
        self.need(vt, vl, 'vtable')
        if vt not in self.vtables:
            self.mark[vt:vt + vl] = b'\x01' * vl
            self.vtables.add(vt)
        if self.objs.get(p) == -tl:
            self.shared += 1
        else:
            # only the soffset and each field's own bytes count as explained: a field read with too narrow a type
            # leaves its other bytes unmarked, and a non-zero leftover fails the file
            self.take(p, 4, 'table ' + typ)
            self.objs[p] = -tl
        self.need(p, tl, 'table ' + typ)
        fields = {f.slot: f for f in self.s.tables[typ]}
        nslots = (vl - 4) // 2
        out = {}
        if self.stats is not None:
            self.stats.add_table(key, nslots)
        for i in range(nslots):
            fo = u16(b, vt + 4 + 2 * i)
            if not fo:
                continue
            f = fields.get(i)
            if f is not None and f.type == 'none':
                raise ReadError('%s.%s (slot %d) is present: the schema says it never is' % (typ, f.name, i))
            if f is None:
                raise ReadError('%s: slot %d present but not in the schema (table at 0x%x)' % (typ, i, p))
            s, _ = self.s.size_align(f.type)
            if fo + s > tl:
                raise ReadError('%s.%s: field runs past the table' % (typ, f.name))
            if fo < 4:
                raise ReadError('%s.%s: field inside the soffset' % (typ, f.name))
            if self.objs.get(-(p + fo)) is None:
                self.objs[-(p + fo)] = s
                if self.mark.find(1, p + fo, p + fo + s) >= 0:
                    raise ReadError('%s.%s: field overlaps another field' % (typ, f.name))
                self.mark[p + fo:p + fo + s] = b'\x01' * s
            out[f.name] = self.value(f, p + fo, key + '.' + f.name, out)
        if self.stats is not None:
            for f in self.s.tables[typ]:
                self.stats.presence(key + '.' + f.name, f.name in out)
        return out

    def value(self, f, q, key, sibling):
        t = f.type
        b = self.b
        if t.startswith('__utype__'):
            v = b[q]
            self.note(key, v)
            return v
        if t in SCALARS or t in self.s.enums:
            v = self.scalar(t, q)
            self.note(key, v)
            return v
        if t in self.s.structs:
            return self.struct_(t, q, key)
        tgt = q + u32(b, q)
        if t == 'string':
            return self.string(tgt, key)
        if t in self.s.tables:
            return self.table(t, tgt, key)
        if t in self.s.unions:
            k = sibling.get(f.name + '_type', 0)
            members = self.s.unions[t]
            if not 1 <= k <= len(members):
                raise ReadError('%s: union type %d not in the schema' % (key, k))
            m = members[k - 1]
            if m in self.s.structs:          # a union of structs (FlatBuffers C++ allows it): the offset leads to the struct
                s_, a_ = self.s.size_align(m)
                if tgt % a_:
                    raise ReadError('%s: struct %s at 0x%x not aligned' % (key, m, tgt))
                self.take(tgt, s_, 'struct ' + m)
                return {'type': m, 'value': self.struct_(m, tgt, key + '<' + m + '>')}
            if m == 'string':
                return {'type': m, 'value': self.string(tgt, key + '<string>')}
            return {'type': m, 'value': self.table(m, tgt, key + '<' + m + '>')}
        if t.startswith('[') and t[1:-1] in self.s.unions:
            kinds = sibling.get(f.name + '_type')
            members = self.s.unions[t[1:-1]]
            self.need(tgt, 4, 'vector')
            n = u32(b, tgt)
            if kinds is None or len(kinds) != n:
                raise ReadError('%s: union vector without a matching type vector' % key)
            self.take(tgt, 4 + 4 * n, 'vector')
            out = []
            for k, kind in enumerate(kinds):
                if not 1 <= kind <= len(members):
                    raise ReadError('%s: union type %d not in the schema' % (key, kind))
                q = tgt + 4 + 4 * k
                m = members[kind - 1]
                out.append({'type': m, 'value': self.table(m, q + u32(b, q), key + '[]<' + m + '>')})
            return out
        if t.startswith('['):
            return self.vector(t[1:-1], tgt, key)
        raise ReadError('unknown type ' + t)

    def string(self, o, key):
        self.need(o, 4, 'string')
        if o % 4:
            raise ReadError('%s: string at 0x%x not aligned' % (key, o))
        n = u32(self.b, o)
        self.need(o, 4 + n + 1, 'string')
        if self.b[o + 4 + n] != 0:
            raise ReadError('%s: string at 0x%x has no NUL' % (key, o))
        if self.objs.get(o) != 4 + n:
            self.take(o, 4 + n, 'string')
            # the terminating NUL may double as the first byte of the next object (seen in .trabt: an empty string
            # whose NUL is an empty vector's zero length); it is a zero byte either way
            self.mark[o + 4 + n] = 1
        else:
            self.shared += 1
        s = self.b[o + 4:o + 4 + n].decode('utf-8', 'replace')
        self.note(key, s)
        return s

    def vector(self, et, o, key):
        b = self.b
        self.need(o, 4, 'vector')
        if o % 4:
            raise ReadError('%s: vector at 0x%x not aligned' % (key, o))
        n = u32(b, o)
        s, a = self.s.size_align(et)
        if a == 8 and (o + 4) % 8:
            raise ReadError('%s: vector of 8-byte elements at 0x%x not aligned' % (key, o))
        self.take(o, 4 + n * s, 'vector')
        if self.stats is not None:
            self.stats.add(key + '#', n)
        out = []
        for k in range(n):
            q = o + 4 + k * s
            if et == 'string':
                out.append(self.string(q + u32(b, q), key + '[]'))
            elif et in self.s.tables:
                out.append(self.table(et, q + u32(b, q), key + '[]'))
            elif et in self.s.structs:
                out.append(self.struct_(et, q, key + '[]'))
            else:
                v = self.scalar(et, q)
                out.append(v)
                self.note(key + '[]', v)
        return out

    def leftovers(self):
        """Unmarked bytes that are not zero alignment padding: [(offset, length)]."""
        bad, k, b, n = [], 0, self.b, len(self.b)
        while k < n:
            k = self.mark.find(0, k)
            if k < 0:
                break
            j = self.mark.find(1, k)
            if j < 0:
                j = n
            run = b[k:j]
            # padding: zeros, shorter than 8 bytes, or the tail of the file (the builder pads the buffer's start)
            if any(run) or (j - k >= 8 and j != n and k != 0):
                bad.append((k, j - k))
            k = j
        return bad


class Stats:
    def __init__(self):
        self.vals = collections.defaultdict(collections.Counter)
        self.pres = collections.defaultdict(lambda: [0, 0])
        self.tabs = collections.Counter()
        self.slots = collections.defaultdict(collections.Counter)
        self.files = collections.defaultdict(set)
        self.cur = None

    def add(self, key, v):
        c = self.vals[key]
        if isinstance(v, float):
            v = round(v, 6)
        if len(c) < 5000 or v in c:
            c[v] += 1
        else:
            c['<more>'] += 1

    def presence(self, key, here):
        self.pres[key][0] += 1
        self.pres[key][1] += here
        if here and self.cur:
            s = self.files[key]
            if len(s) < 3:
                s.add(self.cur)

    def add_table(self, key, nslots):
        self.tabs[key] += 1
        self.slots[key][nslots] += 1


def files_in(d):
    for root, _, fs in os.walk(d):
        for f in sorted(fs):
            yield os.path.join(root, f)


def check(schema, d, stats=None, names=None, limit=None):
    """Read every file; returns (n files, n ok, failures [(file, msg)], unexplained [(file, [(off, len)])], bytes)."""
    n = ok = 0
    fails, unexpl = [], []
    total = 0
    for path in files_in(d):
        if limit and n >= limit:
            break
        n += 1
        b = open(path, 'rb').read()
        total += len(b)
        name = (names or {}).get(os.path.basename(path), os.path.basename(path))
        if stats is not None:
            stats.cur = name
        r = Reader(schema, b, stats)
        try:
            r.read()
        except (ReadError, struct.error, IndexError, KeyError) as e:
            fails.append((name, str(e)))
            continue
        lo = r.leftovers()
        if lo:
            unexpl.append((name, lo))
            continue
        ok += 1
    return n, ok, fails, unexpl, total


# ---------------------------------------------------------------------------------------------------------------- infer
def is_table(b, p):
    if p < 4 or p + 4 > len(b) or p % 4:
        return False
    vt = p - i32(b, p)
    if vt < 0 or vt + 4 > len(b) or vt % 2:
        return False
    vl, tl = struct.unpack_from('<HH', b, vt)
    if not (vl >= 4 and vl % 2 == 0 and vl < 512 and 4 <= tl < 65536 and vt + vl <= len(b) and p + tl <= len(b)):
        return False
    for k in range((vl - 4) // 2):
        o = u16(b, vt + 4 + 2 * k)
        if o and (o < 4 or o >= tl):
            return False
    return True


def is_string(b, p):
    if p % 4 or p + 5 > len(b):
        return False
    n = u32(b, p)
    if p + 4 + n >= len(b) or b[p + 4 + n] != 0:
        return False
    try:
        s = b[p + 4:p + 4 + n].decode('utf-8')
    except UnicodeDecodeError:
        return False
    return all(c >= ' ' or c in '\t\n\r' for c in s)


class SlotObs:
    def __init__(self):
        self.kinds = collections.Counter()   # str / table / vtab / vstr / vec / empty / scalar
        self.gaps = collections.Counter()
        self.last = 0
        self.vals = collections.Counter()
        self.vec_bytes = []                   # (n, bytes available) for scalar vectors


class Infer:
    """Walk files schema-less and gather, for every place a table occurs (its path), what each slot holds."""

    def __init__(self, decided=None):
        self.decided = decided or {}
        self.types = collections.defaultdict(lambda: collections.defaultdict(SlotObs))
        self.count = collections.Counter()
        self.nslots = collections.defaultdict(collections.Counter)
        self.files = 0

    def file(self, b):
        self.files += 1
        starts = set()
        self._objs(b, u32(b, 0), starts, 0)
        self.starts = sorted(starts)
        self._walk(b, u32(b, 0), 'R', 0)

    def _objs(self, b, p, acc, depth):
        # collect object starts (tables, vtables, strings, vectors of offsets) to size scalar vectors afterwards
        if depth > 40 or not is_table(b, p) or p in acc:
            return
        acc.add(p)
        vt = p - i32(b, p)
        acc.add(vt)
        vl, tl = struct.unpack_from('<HH', b, vt)
        for k in range((vl - 4) // 2):
            o = u16(b, vt + 4 + 2 * k)
            if not o:
                continue
            q = p + o
            if q % 4 or q + 4 > len(b):
                continue
            t = q + u32(b, q)
            if not (q < t < len(b)):
                continue
            if is_table(b, t):
                self._objs(b, t, acc, depth + 1)
            elif t % 4 == 0 and t + 4 <= len(b):
                acc.add(t)
                n = u32(b, t)
                if 0 < n < 100000 and t + 4 + 4 * n <= len(b):
                    for e in range(n):
                        qq = t + 4 + 4 * e
                        tt = qq + u32(b, qq)
                        if qq < tt < len(b):
                            if is_table(b, tt):
                                self._objs(b, tt, acc, depth + 1)
                            elif is_string(b, tt):
                                acc.add(tt)

    def _next_start(self, o):
        import bisect
        k = bisect.bisect_right(self.starts, o)
        return self.starts[k] if k < len(self.starts) else None

    def _walk(self, b, p, path, depth):
        if depth > 40:
            return
        self.count[path] += 1
        vt = p - i32(b, p)
        vl, tl = struct.unpack_from('<HH', b, vt)
        offs = [(i, u16(b, vt + 4 + 2 * i)) for i in range((vl - 4) // 2)]
        self.nslots[path][len(offs)] += 1
        present = sorted(set([o for _, o in offs if o] + [tl]))
        T = self.types[path]
        for i, o in offs:
            if not o:
                continue
            so = T[i]
            gap = present[present.index(o) + 1] - o
            if o == present[-2]:
                so.last += 1
            else:
                so.gaps[gap] += 1
            q = p + o
            want = self.decided.get((path, i))
            kind = self._classify(b, q, gap, want)
            t = q + u32(b, q) if kind not in ('scalar',) else None
            if kind == 'table':
                self._walk(b, t, path + '.%d' % i, depth + 1)
            elif kind == 'vtab':
                n = u32(b, t)
                for e in range(n):
                    self._walk(b, t + 4 + 4 * e + u32(b, t + 4 + 4 * e), path + '.%d[]' % i, depth + 1)
            elif kind == 'vstr':
                n = u32(b, t)
                for e in range(min(n, 50)):
                    x = t + 4 + 4 * e + u32(b, t + 4 + 4 * e)
                    so.vals[b[x + 4:x + 4 + u32(b, x)].decode('utf-8', 'replace')] += 1
            elif kind == 'str':
                so.vals[b[t + 4:t + 4 + u32(b, t)].decode('utf-8', 'replace')] += 1
            elif kind == 'vec':
                n = u32(b, t)
                end = self._next_start(t) or len(b)
                so.vec_bytes.append((n, end - t - 4, b[t + 4:t + 4 + min(64, end - t - 4)]))
            elif kind == 'scalar':
                so.vals[b[q:q + min(gap, 16)].hex()] += 1
            so.kinds[kind] += 1

    def _classify(self, b, q, gap, want):
        """What the 4 bytes at q are: an offset to str / table / vtab / vstr / vec / empty, or a scalar.
        `want` = the kind decided from all files so far: it is followed when the bytes allow it."""
        if not (q % 4 == 0 and gap >= 4 and q + 4 <= len(b)):
            return 'scalar'
        t = q + u32(b, q)
        if not (q < t < len(b)):
            return 'scalar'
        if want == 'scalar':
            return 'scalar'
        okv = t % 4 == 0 and t + 4 <= len(b)
        n = u32(b, t) if okv else None
        if want in ('vtab', 'vstr', 'vec', 'str') and okv and n == 0:
            return 'empty'
        if want == 'table' and is_table(b, t):
            return 'table'
        if want == 'str' and is_string(b, t):
            return 'str'
        if want in ('vtab', 'vstr') and okv and t + 4 + 4 * n <= len(b):
            el = [t + 4 + 4 * e + u32(b, t + 4 + 4 * e) for e in range(n)]
            if want == 'vtab' and all(t < x < len(b) and is_table(b, x) for x in el):
                return 'vtab'
            if want == 'vstr' and all(t < x < len(b) and is_string(b, x) for x in el):
                return 'vstr'
        if want == 'vec' and okv and t + 4 + n <= len(b):
            return 'vec'
        # no decision yet (or the bytes refuse it): guess. A vector whose every element is a valid table beats a short
        # string ("vector of 1 element at offset 0x20" also reads as the string " ")
        if okv and 0 < n < 1000000 and t + 4 + 4 * n <= len(b):
            el = [t + 4 + 4 * e + u32(b, t + 4 + 4 * e) for e in range(n)]
            if all(t < x < len(b) and is_table(b, x) for x in el):
                return 'vtab'
        if is_string(b, t) and u32(b, t) > 0:
            return 'str'
        if okv and n == 0:
            return 'empty'
        if okv and n < 1000000 and t + 4 + 4 * n <= len(b):
            el = [t + 4 + 4 * e + u32(b, t + 4 + 4 * e) for e in range(n)]
            if all(t < x < len(b) and is_table(b, x) for x in el):
                return 'vtab'
            if all(t < x < len(b) and is_string(b, x) for x in el):
                return 'vstr'
        if is_table(b, t):
            return 'table'
        if okv and t + 4 + n <= len(b):
            return 'vec'
        return 'scalar'

    def decide(self):
        """Majority kind per (path, slot); the empty vector agrees with any vector kind."""
        d = {}
        for path, T in self.types.items():
            for i, so in T.items():
                k = collections.Counter({a: c for a, c in so.kinds.items() if a != 'empty'})
                if not k:
                    d[(path, i)] = 'vec'
                    continue
                d[(path, i)] = k.most_common(1)[0][0]
        return d

    def draft_valid(self, root_name='Root'):
        """A schema that parses and reads: every slot gets a concrete type (ambiguous ones get the best guess, marked
        'guess' in the doc comment so a person checks it)."""
        names = {}
        order = sorted(self.types, key=lambda s: (s.count('.'), s))
        for path in order:
            names[path] = root_name if path == 'R' else (root_name + '_' + path[2:].replace('.', '_').replace('[]', 'v'))
        structs = set()
        out = []
        for path in order:
            T = self.types[path]
            out.append('/// %d instances' % self.count[path])
            out.append('table %s {' % names[path])
            top = max(list(T) + [-1])
            maxslots = max(self.nslots[path]) if self.nslots[path] else 0
            for i in range(maxslots):
                if i not in T:
                    out.append('  slot%d:none (id: %d);' % (i, i))
                    continue
                so = T[i]
                kinds = collections.Counter({a: c for a, c in so.kinds.items() if a != 'empty'})
                main = kinds.most_common(1)[0][0] if kinds else 'vec'
                gap = min(so.gaps) if so.gaps else None
                note = ''
                if main == 'table' and (path + '.%d' % i) in names:
                    typ = names[path + '.%d' % i]
                elif main == 'vtab' and (path + '.%d[]' % i) in names:
                    typ = '[%s]' % names[path + '.%d[]' % i]
                elif main == 'vstr':
                    typ = '[string]'
                elif main == 'str':
                    typ = 'string'
                elif main in ('vec', 'vtab', 'table'):
                    g = guess_vec(so.vec_bytes)
                    typ = {'ubyte': '[ubyte]', 'ushort': '[ushort]', 'uint/float': '[float]', '8B': '[ulong]',
                           '12B': '[Vec3]', '16B': '[Vec4]'}.get(g.split('?')[0], '[ubyte]')
                    if typ in ('[Vec3]', '[Vec4]'):
                        structs.add(typ[1:-1])
                    note = 'guess: ' + g
                else:
                    g = guess_scalar(gap, so)
                    if g.startswith('S') and '(last)' in g:
                        w = int(g[1:].split('?')[0])
                        vals = [bytes.fromhex(v) for v in so.vals if all(ch in '0123456789abcdef' for ch in v)]
                        if w >= 12 and w < 16:
                            typ = 'Vec3'; structs.add('Vec3')
                        elif w >= 16:
                            typ = 'Vec4'; structs.add('Vec4')
                        elif w >= 8 and any(len(v) >= 8 and v[4:8] != b'\0\0\0\0' for v in vals):
                            typ = 'ulong'
                        elif w >= 4 and any(len(v) >= 4 and v[1:4] != b'\0\0\0' for v in vals):
                            typ = 'float' if any(len(v) >= 4 and struct.unpack('<I', v[:4])[0] > 0xffffff for v in vals) else 'uint'
                        elif w >= 2 and any(len(v) >= 2 and v[1] for v in vals):
                            typ = 'ushort'
                        else:
                            typ = 'ubyte'
                        note = 'guess: last field, width not fixed by the files'
                    else:
                        typ = {'ubyte': 'ubyte', 'ushort': 'ushort', 'ulong': 'ulong', 'Vec3?': 'Vec3',
                               'Vec4?': 'Vec4', 'float': 'float', 'uint': 'uint'}.get(g.split(' ')[0], 'ubyte')
                        if typ in ('Vec3', 'Vec4'):
                            structs.add(typ)
                ex = ', '.join(repr(v)[:30] for v, _ in so.vals.most_common(4))
                out.append('  /// %s%s' % (note + '; ' if note else '', ('e.g. ' + ex) if ex else ''))
                out.append('  f%d:%s (id: %d);' % (i, typ, i))
            out.append('}')
        head = []
        if 'Vec3' in structs:
            head += ['struct Vec3 { x:float; y:float; z:float; }']
        if 'Vec4' in structs:
            head += ['struct Vec4 { x:float; y:float; z:float; w:float; }']
        return '\n'.join(head + out + ['root_type %s;' % root_name])

    def draft(self):
        """A draft schema: one table per path, slot types from what every instance agreed on."""
        out = []
        names = {}
        for path in sorted(self.types, key=lambda s: (s.count('.'), s)):
            names[path] = 'T_' + path.replace('.', '_').replace('[]', 'v')
        for path in sorted(self.types, key=lambda s: (s.count('.'), s)):
            T = self.types[path]
            out.append('/// %d instances; vtable slot counts %s' % (self.count[path], dict(self.nslots[path])))
            out.append('table %s {' % names[path])
            for i in sorted(T):
                so = T[i]
                ks = set(so.kinds)
                nonempty = ks - {'empty'}
                gap = min(so.gaps) if so.gaps else None
                if nonempty == {'table'}:
                    typ = names.get(path + '.%d' % i, 'T?')
                elif nonempty == {'vtab'}:
                    typ = '[%s]' % names.get(path + '.%d[]' % i, 'T?')
                elif nonempty == {'vstr'}:
                    typ = '[string]'
                elif nonempty <= {'str'} and nonempty:
                    typ = 'string'
                elif nonempty == {'vec'} or (not nonempty and ks == {'empty'}):
                    typ = '[%s]' % guess_vec(so.vec_bytes)
                elif nonempty == {'scalar'}:
                    typ = guess_scalar(gap, so)
                elif so.kinds['scalar'] * 2 >= sum(so.kinds.values()):
                    typ = guess_scalar(gap, so) + ' /*mixed %s*/' % dict(so.kinds)
                else:
                    typ = '?MIXED' + str(dict(so.kinds))
                ex = ', '.join(repr(v)[:40] for v, _ in so.vals.most_common(6))
                out.append('  f%d:%s (id: %d);  // n=%d gaps=%s last=%d e.g. %s' % (
                    i, typ, i, sum(so.kinds.values()), dict(so.gaps), so.last, ex))
            out.append('}')
            out.append('')
        out.append('root_type T_R;')
        return '\n'.join(out)


def guess_vec(vb):
    if not vb:
        return 'ubyte?'
    sizes = []
    for n, avail, _ in vb:
        if n:
            sizes.append(avail / n)
    if not sizes:
        return 'ubyte?'
    m = min(sizes)
    for s in (16, 12, 8, 4, 2, 1):
        if s <= m and all(int(x) >= s and int(x) < s + max(1, 8 / max(1, n)) + s for x in sizes):
            break
    for s in (16, 12, 8, 4, 2, 1):
        if s <= m + 1e-9:
            return {1: 'ubyte', 2: 'ushort', 4: 'uint/float', 8: '8B', 12: '12B', 16: '16B'}[s] + '?(min %.2f)' % m
    return 'ubyte?'


def guess_scalar(gap, so):
    if gap is None:
        g = max(len(v) // 2 for v in so.vals) if so.vals else 4
        return 'S%d?(last)' % g
    if gap == 4:
        fl = 0
        for v in so.vals:
            try:
                x = bytes.fromhex(v)[:4]
            except ValueError:
                continue
            if len(x) < 4:
                continue
            iv = struct.unpack('<I', x)[0]
            if iv > 0xffffff:
                fl += 1
        return 'float' if fl else 'uint'
    return {1: 'ubyte', 2: 'ushort', 8: 'ulong', 12: 'Vec3?', 16: 'Vec4?'}.get(gap, 'S%d' % gap)


# ------------------------------------------------------------------------------------------------------------------ doc
def fmt_val(v):
    if isinstance(v, float):
        return ('%.6g' % v)
    if isinstance(v, str):
        return '"%s"' % v.replace('|', '/')[:60]
    return str(v)


def describe_values(c, typ):
    if not c:
        return 'never present'
    vals = [v for v in c if v != '<more>']
    nums = [v for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
    more = '+' if '<more>' in c else ''
    if nums and len(nums) == len(vals):
        lo, hi = min(nums), max(nums)
        if len(vals) <= 8:
            return ', '.join('%s (%d)' % (fmt_val(v), c[v]) for v in sorted(vals))
        return '%s .. %s, %d%s distinct' % (fmt_val(lo), fmt_val(hi), len(vals), more)
    if len(vals) <= 8:
        return ', '.join('%s (%d)' % (fmt_val(v), c[v]) for v, _ in c.most_common() if v != '<more>')
    return '%d%s distinct, e.g. %s' % (len(vals), more, ', '.join(fmt_val(v) for v, _ in c.most_common(7)
                                                                 if v != '<more>'))


def doc(schema, d, out, title, names=None, intro='', limit=None):
    st = Stats()
    n, ok, fails, unexpl, total = check(schema, d, st, names, limit)
    L = ['# %s' % title, '']
    if schema.intro:
        L += [' '.join(x for x in '\n'.join(schema.intro).replace('\n\n', '\x00').split('\n')).replace('\x00', '\n\n'), '']
    if intro:
        L += [intro, '']
    L += ['## Checker result', '',
          '| Files | Bytes | Read with the schema, every byte accounted for | Read errors | Files with unexplained bytes |',
          '|---|---|---|---|---|',
          '| %d | %d | %d (%.2f%%) | %d | %d |' % (n, total, ok, 100.0 * ok / max(1, n), len(fails), len(unexpl)), '']
    for f, e in fails[:10]:
        L.append('- read error: `%s`: %s' % (f, e))
    for f, lo in unexpl[:10]:
        L.append('- unexplained bytes: `%s`: %s' % (f, ', '.join('0x%x+%d' % x for x in lo[:6])))
    if fails or unexpl:
        L.append('')
    L += ['Byte check: every object the schema reaches is marked (root offset, vtables, tables, strings + NUL, vectors);',
          'whatever is left must be zero alignment padding. Values below are over every file.', '']
    for tname in schema.order:
        isstruct = tname in schema.structs
        flds = schema.structs[tname] if isstruct else schema.tables[tname]
        L += ['## %s %s' % ('struct' if isstruct else 'table', tname), '']
        if schema.doc.get(tname):
            L += [schema.doc[tname], '']
        keys = [k for k in st.tabs if k.split('.')[-1].split('<')[0].rstrip('[]') == tname or k == tname]
        if isstruct:
            off = 0
            L += ['| Offset | Field | Type | Meaning | Values seen |', '|---|---|---|---|---|']
            for f in flds:
                s, a = schema.size_align(f.type)
                off = (off + a - 1) // a * a
                c = collections.Counter()
                for k, cc in st.vals.items():
                    if k.endswith('.' + f.name) and tname_of(schema, k, f) == tname:
                        c.update(cc)
                L.append('| 0x%x | %s | %s | %s | %s |' % (off, f.name, f.type, f.doc or 'unknown',
                                                            describe_values(c, f.type)))
                off += s
            L.append('')
            continue
        L += ['| Slot | Field | Type | Meaning | Present | Values seen |', '|---|---|---|---|---|---|']
        for f in flds:
            pres = [0, 0]
            c = collections.Counter()
            cn = collections.Counter()
            for k in st.pres:
                if owner(k) == tname and k.rsplit('.', 1)[1] == f.name:
                    pres[0] += st.pres[k][0]; pres[1] += st.pres[k][1]
            for k, cc in st.vals.items():
                base = k.rstrip('#').rstrip('[]')
                if owner(base) == tname and base.rsplit('.', 1)[1] == f.name:
                    (cn if k.endswith('#') else c).update(cc)
            typ = f.type.replace('__utype__', 'union type of ')
            vs = describe_values(c, f.type) if (c or not f.type.startswith('[')) else ''
            if f.type.startswith('['):
                vs = ('length ' + describe_values(cn, 'uint') + ('; ' + vs if c else '')) if cn else 'never present'
            elif f.type in schema.tables or f.type in schema.unions:
                vs = '(table)'
            if f.type == 'none':
                vs = 'never present in any file'
            L.append('| %d | %s | %s | %s | %s | %s |' % (f.slot, f.name, typ, f.doc or 'unknown',
                                                         '%d / %d' % (pres[1], pres[0]), vs))
        L.append('')
    open(out, 'w').write('\n'.join(L) + '\n')
    return n, ok, fails, unexpl


def owner(key):
    """Table name owning a stats key like 'Root.events[].params[]<IntParam>.value' -> the type the key's last part sits in.
    Keys are built from field names; the owning table is recorded through Stats.owner_of."""
    return OWNERS.get(key.rsplit('.', 1)[0])


def tname_of(schema, k, f):
    return OWNERS.get(k.rsplit('.', 1)[0] + '#struct')


OWNERS = {}


def index_owners(schema):
    """Map every key prefix the reader can produce to the table that holds its fields."""
    OWNERS.clear()

    def walk(t, key, depth, chain=()):
        if depth > 30 or key in OWNERS or t in chain:
            return
        OWNERS[key] = t
        chain = chain + (t,)
        for f in schema.tables[t]:
            ty = f.type
            k = key + '.' + f.name
            if ty.startswith('['):
                et = ty[1:-1]
                if et in schema.unions:
                    for m in schema.unions[et]:
                        walk(m, k + '[]<' + m + '>', depth + 1, chain)
                elif et in schema.tables:
                    walk(et, k + '[]', depth + 1, chain)
                elif et in schema.structs:
                    swalk(et, k + '[]')
            elif ty in schema.tables:
                walk(ty, k, depth + 1, chain)
            elif ty in schema.structs:
                swalk(ty, k)
            elif ty in schema.unions:
                for m in schema.unions[ty]:
                    if m in schema.tables:
                        walk(m, k + '<' + m + '>', depth + 1, chain)
                    elif m in schema.structs:
                        swalk(m, k + '<' + m + '>')

    def swalk(t, key):
        OWNERS[key + '#struct'] = t
        for f in schema.structs[t]:
            if f.type in schema.structs:
                swalk(f.type, key + '.' + f.name)
    walk(schema.root, schema.root, 0)


def raw_print(b, p, ind, depth, limit=12):
    """Schema-less tree of the table at p: slot, offset, field size, and the best guess of what it holds."""
    vt = p - i32(b, p)
    vl, tl = struct.unpack_from('<HH', b, vt)
    offs = [(i, u16(b, vt + 4 + 2 * i)) for i in range((vl - 4) // 2)]
    present = sorted(set([o for _, o in offs if o] + [tl]))
    print('%stable @0x%x vtable @0x%x slots %d size %d' % (ind, p, vt, len(offs), tl))
    if depth > 12:
        return
    for i, o in offs:
        if not o:
            continue
        gap = present[present.index(o) + 1] - o
        q = p + o
        k = Infer()._classify(b, q, gap, None)
        t = q + u32(b, q) if q + 4 <= len(b) else 0
        raw_b = b[q:q + gap]
        if k == 'table':
            print('%s %d: table' % (ind, i))
            raw_print(b, t, ind + '    ', depth + 1, limit)
        elif k == 'str':
            print('%s %d: %r' % (ind, i, b[t + 4:t + 4 + u32(b, t)].decode('utf-8', 'replace')))
        elif k in ('vtab', 'vstr'):
            n = u32(b, t)
            print('%s %d: vector of %s, %d' % (ind, i, 'tables' if k == 'vtab' else 'strings', n))
            for e in range(min(n, limit)):
                x = t + 4 + 4 * e + u32(b, t + 4 + 4 * e)
                if k == 'vtab':
                    raw_print(b, x, ind + '    [%d] ' % e, depth + 1, limit)
                else:
                    print('%s    [%d] %r' % (ind, e, b[x + 4:x + 4 + u32(b, x)].decode('utf-8', 'replace')))
        elif k in ('vec', 'empty'):
            n = u32(b, t)
            print('%s %d: vector n=%d @0x%x bytes %s' % (ind, i, n, t, b[t + 4:t + 4 + min(48, 16 * max(n, 1))].hex()))
        else:
            f = ' f=%g' % struct.unpack_from('<f', raw_b)[0] if gap >= 4 else ''
            print('%s %d: [%d] %s%s' % (ind, i, gap, raw_b.hex(), f))


def to_json(v):
    if isinstance(v, float):
        return round(v, 6)
    if isinstance(v, dict):
        return {k: to_json(x) for k, x in v.items()}
    if isinstance(v, list):
        return [to_json(x) for x in v]
    return v


def main(argv):
    cmd = argv[1]
    if cmd == 'infer':
        d = argv[2]
        lim = int(argv[argv.index('-n') + 1]) if '-n' in argv else None
        paths = list(files_in(d))
        if lim:
            paths = paths[::max(1, len(paths) // lim)][:lim]
        dec = {}
        for it in range(4):
            inf = Infer(dec)
            for p in paths:
                b = open(p, 'rb').read()
                try:
                    inf.file(b)
                except Exception as e:
                    print('// skip', p, e)
            nd = inf.decide()
            if nd == dec:
                break
            dec = nd
        if '--valid' in argv:
            print(inf.draft_valid(argv[argv.index('--valid') + 1]))
        else:
            print('// %d files' % inf.files)
            print(inf.draft())
    elif cmd in ('check', 'doc'):
        sch = Schema(open(argv[2]).read())
        index_owners(sch)
        names = None
        if '--names' in argv:
            names = dict(l.rstrip('\n').split('\t')[:2] for l in open(argv[argv.index('--names') + 1]))
        if cmd == 'check':
            n, ok, fails, unexpl, total = check(sch, argv[3], None, names)
            print('files %d ok %d read errors %d unexplained %d' % (n, ok, len(fails), len(unexpl)))
            for f, e in fails[:15]:
                print('  ERR', f, e)
            for f, lo in unexpl[:15]:
                print('  LEFT', f, ['0x%x+%d' % x for x in lo[:6]])
        else:
            title = argv[argv.index('--title') + 1] if '--title' in argv else os.path.basename(argv[2])
            intro = open(argv[argv.index('--intro') + 1]).read().strip() if '--intro' in argv else ''
            n, ok, fails, unexpl = doc(sch, argv[3], argv[4], title, names, intro)
            print('files %d ok %d read errors %d unexplained %d' % (n, ok, len(fails), len(unexpl)))
            for f, e in fails[:5]:
                print('  ERR', f, e)
            for f, lo in unexpl[:5]:
                print('  LEFT', f, ['0x%x+%d' % x for x in lo[:6]])
    elif cmd == 'raw':
        b = open(argv[2], 'rb').read()
        print('size 0x%x' % len(b))
        raw_print(b, u32(b, 0), '', 0)
    elif cmd == 'dump':
        sch = Schema(open(argv[2]).read())
        b = open(argv[3], 'rb').read()
        r = Reader(sch, b)
        print(json.dumps(to_json(r.read()), indent=1, ensure_ascii=False))
        lo = r.leftovers()
        if lo:
            print('unexplained:', ['0x%x+%d' % x for x in lo], file=sys.stderr)


# ------------------------------------------------------------------------------------------------- from a .bfbs schema
_BASE = ['none', 'utype', 'bool', 'byte', 'ubyte', 'short', 'ushort', 'int', 'uint', 'long', 'ulong', 'float',
         'double', 'string', 'vector', 'obj', 'union', 'array', 'vector64']


def from_bfbs(data):
    """A schema in this tool's language from a FlatBuffers binary schema (.bfbs): real names, ids, structs, enums,
    unions. Fixed-size arrays in structs become numbered fields."""
    sch = Schema(BFBS_SCHEMA)
    r = Reader(sch, data).read()
    objs = r.get('objects', [])
    enums = r.get('enums', [])
    def nm(n):
        return re.sub(r'[^A-Za-z0-9_]', '_', n)

    def tname(t, field_obj_struct=False):
        b = _BASE[t.get('base_type', 0)]
        if b in ('vector', 'vector64'):
            e = _BASE[t.get('element', 0)]
            if e == 'obj':
                return '[%s]' % nm(objs[t['index']]['name'])
            if e == 'union':
                return '[%s]' % nm(enums[t['index']]['name'])
            if e == 'string':
                return '[string]'
            return '[%s]' % e
        if b == 'obj':
            return nm(objs[t['index']]['name'])
        if b == 'union':
            return nm(enums[t['index']]['name'])
        return b
    L = []
    for e in enums:
        if e.get('is_union'):
            mem = [nm(objs[v['union_type']['index']]['name']) if _BASE[v.get('union_type', {}).get('base_type', 0)] == 'obj'
                   else 'string' for v in sorted(e['values'], key=lambda v: v.get('value', 0)) if v.get('value', 0) > 0]
            L.append('union %s { %s }' % (nm(e['name']), ', '.join(mem)))
    for o in objs:
        kind = 'struct' if o.get('is_struct') else 'table'
        L.append('%s %s {' % (kind, nm(o['name'])))
        for f in sorted(o['fields'], key=lambda f: f.get('id', 0)):
            t = f['type']
            b = _BASE[t.get('base_type', 0)]
            if b == 'utype':
                continue                      # written by this tool as <union field>_type
            doc = f['name'] + (' (deprecated)' if f.get('deprecated') else '')
            if kind == 'struct':
                if b == 'array':
                    e = _BASE[t.get('element', 0)]
                    et = nm(objs[t['index']]['name']) if e == 'obj' else e
                    for k in range(t.get('fixed_length', 0)):
                        L.append('  /// %s[%d]' % (f['name'], k))
                        L.append('  %s_%d:%s;' % (nm(f['name']), k, et))
                    continue
                L.append('  /// %s' % doc)
                L.append('  %s:%s;' % (nm(f['name']), tname(t)))
            else:
                L.append('  /// %s' % doc)
                L.append('  %s:%s (id: %d);' % (nm(f['name']), tname(t), f.get('id', 0)))
        L.append('}')
    root = r.get('root_table')
    if root:
        L.append('root_type %s;' % nm(root['name']))
    if r.get('file_ident'):
        L.append('file_identifier "%s";' % r['file_ident'])
    return '\n'.join(L)


# FlatBuffers' own reflection.fbs (public), in this tool's schema language
BFBS_SCHEMA = '''
table Type {
  base_type:byte (id: 0);
  element:byte (id: 1);
  index:int (id: 2);
  fixed_length:ushort (id: 3);
  base_size:uint (id: 4);
  element_size:uint (id: 5);
}
table KeyValue {
  key:string (id: 0);
  value:string (id: 1);
}
table EnumVal {
  name:string (id: 0);
  value:long (id: 1);
  object:none (id: 2);
  union_type:Type (id: 3);
  documentation:[string] (id: 4);
  attributes:[KeyValue] (id: 5);
}
table Enum {
  name:string (id: 0);
  values:[EnumVal] (id: 1);
  is_union:bool (id: 2);
  underlying_type:Type (id: 3);
  attributes:[KeyValue] (id: 4);
  documentation:[string] (id: 5);
  declaration_file:string (id: 6);
}
table Field {
  name:string (id: 0);
  type:Type (id: 1);
  id:ushort (id: 2);
  offset:ushort (id: 3);
  default_integer:long (id: 4);
  default_real:double (id: 5);
  deprecated:bool (id: 6);
  required:bool (id: 7);
  key:bool (id: 8);
  attributes:[KeyValue] (id: 9);
  documentation:[string] (id: 10);
  optional:bool (id: 11);
  padding:ushort (id: 12);
  offset64:bool (id: 13);
}
table Object {
  name:string (id: 0);
  fields:[Field] (id: 1);
  is_struct:bool (id: 2);
  minalign:int (id: 3);
  bytesize:int (id: 4);
  attributes:[KeyValue] (id: 5);
  documentation:[string] (id: 6);
  declaration_file:string (id: 7);
}
table RPCCall {
  name:string (id: 0);
  request:Object (id: 1);
  response:Object (id: 2);
  attributes:[KeyValue] (id: 3);
  documentation:[string] (id: 4);
}
table Service {
  name:string (id: 0);
  calls:[RPCCall] (id: 1);
  attributes:[KeyValue] (id: 2);
  documentation:[string] (id: 3);
  declaration_file:string (id: 4);
}
table SchemaFile {
  filename:string (id: 0);
  included_filenames:[string] (id: 1);
}
table Schema {
  objects:[Object] (id: 0);
  enums:[Enum] (id: 1);
  file_ident:string (id: 2);
  file_ext:string (id: 3);
  root_table:Object (id: 4);
  services:[Service] (id: 5);
  advanced_features:ulong (id: 6);
  fbs_files:[SchemaFile] (id: 7);
}
file_identifier "BFBS";
root_type Schema;
'''


if __name__ == '__main__':
    main(sys.argv)
