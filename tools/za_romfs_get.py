"""Fetch single files out of Legends Z-A's romfs backup (PRIVATE bucket, legends_za/za_romfs_v2.0.2.tar) by path, with ranged
reads only: no 6 GB download. The tar holds romfs/arc/data.trpfs (packs) at FS_OFF and data.trpfd (index) at FD_OFF (found
by walking the tar headers); a file's pack = trpfd's pack name for it, keyed in trpfs by FNV-1a 64 (GF basis) of that name.
    python3 tools/za_romfs_get.py <out dir> <romfs path> ...   e.g. ui/system/bin/uvc_project_setting.bin
Needs boto3 and ~/tools/ooz/libooz.so (sv_trinity.oodle). Index cache: ~/.cache/za_romfs_idx.pkl. Never commit the output."""
import sys, struct, os, pickle
sys.path.insert(0, '/home/user/Pokemon-RPG/tools')
import r2_private, sv_fb as fb
from sv_trinity import fnv1a
s3 = r2_private.client(); B = 'wayfarers-private'; K = 'legends_za/za_romfs_v2.0.2.tar'
FS_OFF, FS_SIZE = 1225421312, 4753821072; FD_OFF, FD_SIZE = 5979243008, 9877520
def rng(a, n): return s3.get_object(Bucket=B, Key=K, Range='bytes=%d-%d' % (a, a + n - 1))['Body'].read()
HERE = os.path.expanduser('~/.cache'); os.makedirs(HERE, exist_ok=True)
def load():
    p = os.path.join(HERE, 'za_romfs_idx.pkl')
    if os.path.exists(p): return pickle.load(open(p, 'rb'))
    fd = rng(FD_OFF, FD_SIZE); d = fb.root(fd)
    fh = d.vec_scalar(0, 'Q'); names = d.vec_string(1)
    fpack = [t.scalar(0, 'Q') for t in d.vec_table(2)]; psize = [t.scalar(0, 'Q') for t in d.vec_table(3)]
    off = struct.unpack('<Q', rng(FS_OFF + 8, 8))[0]
    r = fb.root(rng(FS_OFF + off, FS_SIZE - off))
    ph = dict(zip(r.vec_scalar(0, 'Q'), r.vec_scalar(1, 'Q')))
    idx = dict(fh={h: i for i, h in enumerate(fh)}, names=names, fpack=fpack, psize=psize, ph=ph)
    pickle.dump(idx, open(p, 'wb')); return idx
def pack_at(off, size):
    b = rng(FS_OFF + off, size); p = fb.root(b); out = {}
    for h, t in zip(p.vec_scalar(0, 'Q'), p.vec_table(1)):
        out[h] = (t.scalar(1, 'b', -1), t.scalar(3, 'Q'), t.vec_bytes(4))
    return out
def get(path, idx):
    k = idx['fh'].get(fnv1a(path))
    if k is None: return None, 'no file'
    pi = idx['fpack'][k]; pn = idx['names'][pi]
    # pack hash = fnv of the slashed pack path: try the path itself first
    for cand in [pn, 'arc/' + path + '.trpak']:
        o = idx['ph'].get(fnv1a(cand))
        if o is not None:
            m = pack_at(o, idx['psize'][pi]); return m.get(fnv1a(path)), pn
    return None, 'pack not found ' + pn
if __name__ == '__main__':
    idx = load(); out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    for p in sys.argv[2:]:
        r, info = get(p, idx)
        print(p, info, None if r is None else (r[0], r[1], len(r[2])))
        if r:
            from sv_trinity import oodle
            data = oodle(r[2], r[1]) if r[0] == 3 else r[2]
            open(os.path.join(out, os.path.basename(p)), 'wb').write(data)
