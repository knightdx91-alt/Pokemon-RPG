"""Trinity skeletons (.trskl): 1 nodes [{0 name, 1 {0 scale, 1 euler xyz (radians), 2 translate}, 2 scale pivot,
3 rotate pivot, 4 parent, 5 bone index (-1 = not a bone)}], 2 bones [{0 inherit scale, 1 skins, 2 inverse bind 4x3}],
3 rig offset. A part (face, hair, outfit) has its own trskl holding its extra bones; they hang off the base skeleton's
nodes by name."""
import struct, numpy as np
import sv_fb as fb

def euler(x, y, z, order='zyx'):
    cx, sx, cy, sy, cz, sz = np.cos(x), np.sin(x), np.cos(y), np.sin(y), np.cos(z), np.sin(z)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    M = {'x': Rx, 'y': Ry, 'z': Rz}
    return M[order[0]] @ M[order[1]] @ M[order[2]]

def read(data):
    r = fb.root(data)
    nodes = []
    for t in r.vec_table(1):
        tr = t.table(1)
        def v3(i):
            o = tr.off(i)
            return np.array(struct.unpack_from('<3f', data, tr.pos + o)) if o else None
        nodes.append({'name': t.string(0), 'scale': v3(0), 'rot': v3(1), 'pos': v3(2),
                      'parent': t.scalar(4, 'i', -1), 'bone': t.scalar(5, 'i', -1)})
    bones = []
    for b in r.vec_table(2):
        m = b.table(2)
        rows = [struct.unpack_from('<3f', data, m.pos + m.off(i)) for i in range(4)] if m else None
        bones.append({'skin': b.scalar(1, 'B', 1), 'ibm': np.array(rows) if rows else None})
    return {'nodes': nodes, 'bones': bones, 'rig_offset': r.scalar(3, 'I', 0)}

def local_matrix(n, order='zyx'):
    M = np.eye(4)
    M[:3, :3] = euler(*n['rot'], order=order) @ np.diag(n['scale'])
    M[:3, 3] = n['pos']
    return M

def world_matrices(nodes, order='zyx'):
    W = [None] * len(nodes)
    def get(i):
        if W[i] is None:
            p = nodes[i]['parent']
            L = local_matrix(nodes[i], order)
            W[i] = (get(p) @ L) if 0 <= p < len(nodes) and p != i else L
        return W[i]
    for i in range(len(nodes)):
        get(i)
    return W
