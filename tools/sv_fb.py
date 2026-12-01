"""Minimal schema-less FlatBuffer reader."""
import struct
class Table:
    def __init__(s, buf, pos):
        s.b = buf; s.pos = pos
        vt = pos - struct.unpack_from('<i', buf, pos)[0]
        s.vt = vt; s.vlen = struct.unpack_from('<H', buf, vt)[0]
    def off(s, i):
        o = 4 + 2*i
        if o >= s.vlen: return 0
        return struct.unpack_from('<H', s.b, s.vt + o)[0]
    def has(s, i): return s.off(i) != 0
    def scalar(s, i, fmt, d=0):
        o = s.off(i)
        return struct.unpack_from('<'+fmt, s.b, s.pos+o)[0] if o else d
    def _ind(s, i):
        o = s.off(i)
        if not o: return None
        p = s.pos + o
        return p + struct.unpack_from('<I', s.b, p)[0]
    def table(s, i):
        p = s._ind(i); return Table(s.b, p) if p is not None else None
    def string(s, i):
        p = s._ind(i)
        if p is None: return None
        n = struct.unpack_from('<I', s.b, p)[0]; return bytes(s.b[p+4:p+4+n]).decode('utf-8','replace')
    def vec_raw(s, i):
        p = s._ind(i)
        if p is None: return None, 0
        return p+4, struct.unpack_from('<I', s.b, p)[0]
    def vec_scalar(s, i, fmt):
        p, n = s.vec_raw(i)
        if p is None: return []
        return list(struct.unpack_from('<%d%s' % (n, fmt), s.b, p))
    def vec_bytes(s, i):
        p, n = s.vec_raw(i)
        return None if p is None else bytes(s.b[p:p+n])
    def vec_table(s, i):
        p, n = s.vec_raw(i)
        if p is None: return []
        return [Table(s.b, p+4*k + struct.unpack_from('<I', s.b, p+4*k)[0]) for k in range(n)]
    def vec_string(s, i):
        p, n = s.vec_raw(i); out = []
        if p is None: return out
        for k in range(n):
            q = p+4*k + struct.unpack_from('<I', s.b, p+4*k)[0]
            m = struct.unpack_from('<I', s.b, q)[0]; out.append(bytes(s.b[q+4:q+4+m]).decode('utf-8','replace'))
        return out
def root(buf, pos=0):
    return Table(buf, pos + struct.unpack_from('<I', buf, pos)[0])
