"""Scarlet/Violet romfs (Trinity engine) archive reader: arc/data.trpfd (index) + arc/data.trpfs (ONEPACK) + trpak packs.
Usage:
  trinity.py <romfs> list [substring]          list pack names (slash-free, as in trpfd)
  trinity.py <romfs> extract <pack-substring> <outdir>   extract every file of the matching packs (named by hash)
  trinity.py <romfs> file <path> <out>          extract one file by its real path (FNV-1a 64 hash)
"""
import sys, os, struct, json, ctypes, pickle
sys.path.insert(0, os.path.dirname(__file__))
import sv_fb as fb

LIB = ctypes.CDLL((os.environ.get("OOZ_LIB", os.path.expanduser("~/tools/ooz/libooz.so"))))
LIB.ooz_decompress.restype = ctypes.c_int

def fnv1a(s):
    h = 0xCBF29CE484222645   # Game Freak's FNV-1a offset basis (not the standard ...2325)
    for c in s.encode():
        h = ((h ^ c) * 0x100000001b3) & 0xFFFFFFFFFFFFFFFF
    return h

def oodle(data, size):
    out = ctypes.create_string_buffer(size + 64)
    n = LIB.ooz_decompress(data, len(data), out, size)
    if n != size:
        raise RuntimeError('oodle failed (%d of %d)' % (n, size))
    return out.raw[:size]

class Romfs:
    def __init__(self, root):
        self.root = root
        d = fb.root(open(os.path.join(root, 'arc/data.trpfd'), 'rb').read())
        self.file_hashes = d.vec_scalar(0, 'Q')
        self.names = d.vec_string(1)
        self.file_pack = [t.scalar(0, 'Q') for t in d.vec_table(2)]
        self.pack_size = [t.scalar(0, 'Q') for t in d.vec_table(3)]
        self.file_index = {h: i for i, h in enumerate(self.file_hashes)}
        self.fs = open(os.path.join(root, 'arc/data.trpfs'), 'rb')
        self.fs.seek(8); off = struct.unpack('<Q', self.fs.read(8))[0]
        self.fs.seek(off); r = fb.root(self.fs.read())
        offsets = r.vec_scalar(1, 'Q')
        cache = os.path.join(root, '..', 'trpfs_map.pkl')
        if os.path.exists(cache):
            self.pack_off = pickle.load(open(cache, 'rb'))
        else:
            # trpfs keys are hashes of the real (slashed) pack paths; map each by its first file's hash
            self.pack_off = [None] * len(self.names)
            for o in offsets:
                self.fs.seek(o); head = self.fs.read(4096)
                t = fb.Table(head, struct.unpack_from('<I', head, 0)[0])
                fo = t.off(0); q = t.pos + fo
                vec = q + struct.unpack_from('<I', head, q)[0]
                if vec + 12 <= len(head):
                    h = struct.unpack_from('<Q', head, vec + 4)[0]
                else:
                    self.fs.seek(o + vec + 4); h = struct.unpack('<Q', self.fs.read(8))[0]
                k = self.file_index.get(h)
                if k is not None:
                    self.pack_off[self.file_pack[k]] = o
            pickle.dump(self.pack_off, open(cache, 'wb'))

    def pack(self, idx):
        """{file_hash: bytes} for one pack."""
        self.fs.seek(self.pack_off[idx]); b = self.fs.read(self.pack_size[idx])
        p = fb.root(b)
        out = {}
        for h, t in zip(p.vec_scalar(0, 'Q'), p.vec_table(1)):
            comp = t.scalar(1, 'b', -1); size = t.scalar(3, 'Q'); data = t.vec_bytes(4)
            out[h] = oodle(data, size) if comp == 3 else data
        return out

    def pack_of(self, path):
        """Pack holding a file: its pack is usually named "arc/" + the path without slashes + ".trpak"."""
        k = self.file_index.get(fnv1a(path))
        return None if k is None else self.file_pack[k]

    _packs = {}
    def file(self, path):
        h = fnv1a(path)
        k = self.file_index.get(h)
        if k is None:
            return None
        pi = self.file_pack[k]
        if pi not in self._packs:
            if len(self._packs) > 64: self._packs.clear()
            self._packs[pi] = self.pack(pi)
        return self._packs[pi].get(h)

if __name__ == '__main__':
    rf = Romfs(sys.argv[1]); cmd = sys.argv[2]
    if cmd == 'list':
        sub = sys.argv[3] if len(sys.argv) > 3 else ''
        for i, n in enumerate(rf.names):
            if sub in n: print(i, n, rf.pack_size[i])
    elif cmd == 'extract':
        sub, outd = sys.argv[3], sys.argv[4]
        for i, n in enumerate(rf.names):
            if sub in n:
                d = os.path.join(outd, os.path.basename(n)); os.makedirs(d, exist_ok=True)
                for h, data in rf.pack(i).items():
                    open(os.path.join(d, '%016x' % h), 'wb').write(data)
    elif cmd == 'file':
        data = rf.file(sys.argv[3])
        if data is None: sys.exit('not found')
        open(sys.argv[4], 'wb').write(data)


def recover_path(rf, pack_index, max_slashes=5):
    """The real path of a pack's main file: put slashes back into the pack name until the hash matches one of the
    pack's files (packs are named "arc/" + path-without-slashes + ".trpak")."""
    name = rf.names[pack_index]
    s = name[4:-6] if name.startswith('arc/') and name.endswith('.trpak') else name
    want = {h for h, k in rf.file_index.items() if rf.file_pack[k] == pack_index} if not hasattr(rf, '_by_pack') else rf._by_pack[pack_index]
    import itertools
    # a slash never goes before '_' or '.', nor after '_'
    cuts = [j for j in range(1, len(s) - 1) if s[j] not in '_.' and s[j - 1] != '_' and '.' not in s[:j]]
    for k in range(0, max_slashes + 1):
        for comb in itertools.combinations(cuts, k):
            p, last = [], 0
            for c in comb:
                p.append(s[last:c]); last = c
            p.append(s[last:])
            t = '/'.join(p)
            if fnv1a(t) in want:
                return t
    return None
