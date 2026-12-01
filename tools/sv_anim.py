"""Trinity skeletal animations (.tranm): 0 info {0 loop, 1 frame count, 2 fps}, 1 skeleton {0 tracks [{0 bone name,
1/2 scale (union type, value), 3/4 rotation, 5/6 translation}]}.
Union types: 1 fixed {0 value}, 2 per frame {0 [values]}, 3 keyed {0 [u16 frame], 1 [values]}, 4 keyed {0 [u8 frame], 1 [values]}.
Vectors are 3 floats; rotations are packed "smallest three" quaternions in 3 u16 (48 bits: 2-bit index of the largest
component, 1 unused bit, then three 15-bit components)."""
import struct, math
import numpy as np
import sv_fb as fb

def unpack_quat(x, y, z):
    pack = (z << 32) | (y << 16) | x
    def expand(i):
        return i * (math.pi / 2 / 0x7FFF) - math.pi / 4
    q = [expand((pack >> 3) & 0x7FFF), expand((pack >> 18) & 0x7FFF), expand((pack >> 33) & 0x7FFF)]
    w = math.sqrt(max(0.0, 1.0 - sum(c * c for c in q)))
    # the largest component is always stored positive; bit 2 is NOT its sign (reading it as one flipped arms and
    # feet 180 degrees for a frame whenever the largest component changed: the arm flinging up mid-run)
    q.insert(pack & 3, w)
    return q            # x, y, z, w

def _track(t, ti, vi, frames, kind):
    typ = t.scalar(ti, 'B', 0)
    v = t.table(vi)
    if v is None or typ == 0:
        return None
    size = 12 if kind == 'v' else 6
    def values(field):
        p, n = v.vec_raw(field)
        out = []
        for k in range(n):
            if kind == 'v':
                out.append(list(struct.unpack_from('<3f', v.b, p + 12 * k)))
            else:
                out.append(unpack_quat(*struct.unpack_from('<3H', v.b, p + 6 * k)))
        return out
    if typ == 1:
        o = v.off(0)
        val = list(struct.unpack_from('<3f', v.b, v.pos + o)) if kind == 'v' else unpack_quat(*struct.unpack_from('<3H', v.b, v.pos + o))
        return {'times': [0], 'values': [val]}
    if typ == 2:
        vals = values(0)
        return {'times': list(range(len(vals))), 'values': vals}
    if typ in (3, 4):
        times = v.vec_scalar(0, 'H' if typ == 3 else 'B')
        return {'times': times, 'values': values(1)}
    return None

def read(data):
    r = fb.root(data)
    info = r.table(0)
    loop, frames, fps = info.scalar(0, 'I'), info.scalar(1, 'I'), info.scalar(2, 'I')
    tracks = {}
    sk = r.table(1)
    for t in (sk.vec_table(0) if sk else []):
        tracks[t.string(0)] = {'scale': _track(t, 1, 2, frames, 'v'), 'rot': _track(t, 3, 4, frames, 'q'),
                               'pos': _track(t, 5, 6, frames, 'v')}
    return {'loop': bool(loop), 'frames': frames, 'fps': fps or 30, 'tracks': tracks}
