"""Scarlet's romfs read from the PRIVATE bucket with ranged requests (no 8 GB download): data.trpfd local, packs fetched
one by one out of scarlet/romfs/arc/data.trpfs. `RangedRomfs(trpfd).file(path)` like sv_trinity.Romfs."""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sv_fb as fb            # noqa: E402
import sv_trinity as T        # noqa: E402
import r2_private as R2       # noqa: E402

KEY = 'scarlet/romfs/arc/data.trpfs'


class RangedRomfs(T.Romfs):
    def __init__(self, trpfd):
        d = fb.root(open(trpfd, 'rb').read())
        self.file_hashes = d.vec_scalar(0, 'Q')
        self.names = d.vec_string(1)
        self.file_pack = [t.scalar(0, 'Q') for t in d.vec_table(2)]
        self.pack_size = [t.scalar(0, 'Q') for t in d.vec_table(3)]
        self.file_index = {h: i for i, h in enumerate(self.file_hashes)}
        self._packs = {}
        self.s3 = R2.client()
        off = struct.unpack('<Q', self._get(8, 8))[0]
        total = self.s3.head_object(Bucket=R2.BUCKET, Key=KEY)['ContentLength']
        r = fb.root(self._get(off, total - off))
        self.hashes = r.vec_scalar(0, 'Q')
        self.offsets = r.vec_scalar(1, 'Q')
        self.by_hash = dict(zip(self.hashes, self.offsets))

    def _get(self, off, n):
        o = self.s3.get_object(Bucket=R2.BUCKET, Key=KEY, Range='bytes=%d-%d' % (off, off + n - 1))
        return o['Body'].read()

    def pack(self, idx):
        name = self.names[idx]
        o = self.by_hash.get(T.fnv1a(name))
        if o is None:
            raise KeyError(name)
        b = self._get(o, self.pack_size[idx])
        p = fb.root(b)
        out = {}
        for h, t in zip(p.vec_scalar(0, 'Q'), p.vec_table(1)):
            comp = t.scalar(1, 'b', -1); size = t.scalar(3, 'Q'); data = t.vec_bytes(4)
            out[h] = T.oodle(data, size) if comp == 3 else data
        return out
