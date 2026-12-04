"""FlatBuffers binary schema (.bfbs, reflection.fbs) -> readable .fbs text, and a schema-driven reader for the data it
describes. Game Freak ships a .bfbs next to many data tables (world/ik_data, param_chr, param_ai...), which gives every
field's real name and type.

  python3 tools/bfbs.py schema <file.bfbs>                 print the schema as .fbs text
  python3 tools/bfbs.py read <file.bfbs> <data.bin>        print the data as JSON using the schema
"""
import sys, json, struct, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sv_fb as fb

BASE = ['none', 'utype', 'bool', 'byte', 'ubyte', 'short', 'ushort', 'int', 'uint', 'long', 'ulong', 'float',
        'double', 'string', 'vector', 'obj', 'union', 'array', 'vector64']
FMT = {'bool': '?', 'byte': 'b', 'ubyte': 'B', 'utype': 'B', 'short': 'h', 'ushort': 'H', 'int': 'i', 'uint': 'I',
       'long': 'q', 'ulong': 'Q', 'float': 'f', 'double': 'd'}


class Schema:
    def __init__(self, data):
        r = fb.root(data)
        self.objects = []
        for o in r.vec_table(0):
            fields = []
            for f in o.vec_table(1):
                t = f.table(1)
                fields.append({'name': f.string(0), 'base': BASE[t.scalar(0, 'B')], 'element': BASE[t.scalar(1, 'B')],
                               'index': t.scalar(2, 'i', -1), 'fixed': t.scalar(3, 'H'), 'id': f.scalar(2, 'H'),
                               'offset': f.scalar(3, 'H'), 'default': f.scalar(4, 'q'), 'default_real': f.scalar(5, 'd'),
                               'deprecated': f.scalar(6, '?'), 'key': f.scalar(8, '?')})
            fields.sort(key=lambda x: x['id'])
            self.objects.append({'name': o.string(0), 'fields': fields, 'struct': o.scalar(2, '?'),
                                 'bytesize': o.scalar(4, 'i')})
        self.enums = []
        for e in r.vec_table(1):
            vals = [(v.string(0), v.scalar(1, 'q')) for v in e.vec_table(1)]
            ut = e.table(3)
            self.enums.append({'name': e.string(0), 'values': vals, 'union': e.scalar(2, '?'),
                               'type': BASE[ut.scalar(0, 'B')] if ut else 'int'})
        self.ident = r.string(2) or ''
        self.ext = r.string(3) or ''
        rt = r.table(4)
        self.root = rt.string(0) if rt else None

    def type_name(self, f, el=False):
        b = f['element'] if el else f['base']
        if b in ('obj',) or (b in FMT and f['index'] >= 0 and b != 'utype'):
            if b == 'obj':
                return self.objects[f['index']]['name']
            return self.enums[f['index']]['name']
        if b == 'union':
            return self.enums[f['index']]['name']
        if b == 'vector':
            return '[%s]' % self.type_name(f, True)
        if b == 'array':
            return '[%s:%d]' % (self.type_name(f, True), f['fixed'])
        return b

    def text(self):
        L = []
        if self.ident:
            L.append('file_identifier "%s";' % self.ident)
        if self.ext:
            L.append('file_extension "%s";' % self.ext)
        for e in self.enums:
            L.append('%s %s%s {' % ('union' if e['union'] else 'enum', e['name'],
                                    '' if e['union'] else ' : ' + e['type']))
            for n, v in e['values']:
                L.append('  %s%s,' % (n, '' if e['union'] else ' = %d' % v))
            L.append('}')
        for o in self.objects:
            L.append('%s %s {' % ('struct' if o['struct'] else 'table', o['name']))
            for f in o['fields']:
                if f['base'] == 'utype':
                    continue
                d = ''
                if f['base'] in ('float', 'double') and f['default_real']:
                    d = ' = %g' % f['default_real']
                elif f['base'] in FMT and f['default']:
                    d = ' = %d' % f['default']
                L.append('  %s:%s%s;%s' % (f['name'], self.type_name(f), d,
                                          '  // deprecated' if f['deprecated'] else ''))
            L.append('}')
        if self.root:
            L.append('root_type %s;' % self.root)
        return '\n'.join(L) + '\n'

    # --- reading data with the schema ----------------------------------------------------------------------------------
    def obj_index(self, name):
        for i, o in enumerate(self.objects):
            if o['name'] == name:
                return i
        return -1

    def read(self, data):
        return self._table(data, struct.unpack_from('<I', data, 0)[0], self.obj_index(self.root))

    def _scalar(self, b, q, base):
        return struct.unpack_from('<' + FMT[base], b, q)[0]

    def _value(self, b, q, f, base, el_of=None):
        if base in FMT:
            v = self._scalar(b, q, base)
            if f['index'] >= 0 and base != 'utype':
                e = self.enums[f['index']]
                for n, x in e['values']:
                    if x == v:
                        return n
            return v
        if base == 'string':
            p = q + struct.unpack_from('<I', b, q)[0]
            n = struct.unpack_from('<I', b, p)[0]
            return b[p + 4:p + 4 + n].decode('utf-8', 'replace')
        if base == 'obj':
            o = self.objects[f['index']]
            if o['struct']:
                return self._struct(b, q, f['index'])
            return self._table(b, q + struct.unpack_from('<I', b, q)[0], f['index'])
        return None

    def _struct(self, b, q, oi):
        o = self.objects[oi]
        out = {}
        for f in o['fields']:
            if f['base'] == 'array':
                sz = struct.calcsize(FMT.get(f['element'], 'B'))
                out[f['name']] = [self._scalar(b, q + f['offset'] + k * sz, f['element']) for k in range(f['fixed'])]
            elif f['base'] == 'obj':
                out[f['name']] = self._struct(b, q + f['offset'], f['index'])
            else:
                out[f['name']] = self._value(b, q + f['offset'], f, f['base'])
        return out

    def _table(self, b, p, oi):
        t = fb.Table(b, p)
        o = self.objects[oi]
        out = {}
        utypes = {}
        for f in o['fields']:
            off = t.off(f['id'])
            if not off:
                continue
            q = p + off
            base = f['base']
            if base == 'utype':
                utypes[f['name']] = self._scalar(b, q, 'utype'); continue
            if base == 'vector':
                v = q + struct.unpack_from('<I', b, q)[0]
                n = struct.unpack_from('<I', b, v)[0]
                el = f['element']
                if el in FMT:
                    sz = struct.calcsize(FMT[el])
                    out[f['name']] = [self._value(b, v + 4 + k * sz, f, el) for k in range(n)]
                elif el == 'string':
                    out[f['name']] = [self._value(b, v + 4 + 4 * k, f, 'string') for k in range(n)]
                elif el == 'obj':
                    so = self.objects[f['index']]
                    if so['struct']:
                        out[f['name']] = [self._struct(b, v + 4 + k * so['bytesize'], f['index']) for k in range(n)]
                    else:
                        out[f['name']] = [self._table(b, v + 4 + 4 * k + struct.unpack_from('<I', b, v + 4 + 4 * k)[0],
                                                      f['index']) for k in range(n)]
                else:
                    out[f['name']] = '<vector of %s>' % el
            elif base == 'union':
                e = self.enums[f['index']]
                ut = utypes.get(f['name'] + '_type', 0)
                name = dict((x, n) for n, x in e['values']).get(ut)
                target = self.obj_index(name.split('.')[-1]) if name else -1
                if target < 0:
                    for k, ob in enumerate(self.objects):
                        if name and ob['name'].endswith(name):
                            target = k
                if target >= 0:
                    out[f['name']] = {name: self._table(b, q + struct.unpack_from('<I', b, q)[0], target)}
            else:
                out[f['name']] = self._value(b, q, f, base)
        return out


if __name__ == '__main__':
    s = Schema(open(sys.argv[2], 'rb').read())
    if sys.argv[1] == 'schema':
        print(s.text())
    elif sys.argv[1] == 'read':
        print(json.dumps(s.read(open(sys.argv[3], 'rb').read()), indent=1, ensure_ascii=False))
