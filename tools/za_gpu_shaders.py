#!/usr/bin/env python3
"""Legends Z-A shaders -> readable GLSL catalogue (no game data in this file).

Steps
  1. extract  <shader dir> <codes dir>            : every stage program of every .bnsh (NVN, nn::gfx BNSH 2.4), deduplicated
                                                     by content, NVN's 0x30-byte prefix removed -> <stage>_<key>.bin, plus
                                                     <codes dir>/variants.tsv (file, variation, stage:key ...)
  2. translate (C#)  dotnet za_shader_glsl/.../ZaShaderGlsl.dll <codes dir> <glsl dir>   (Ryujinx's translator, MIT)
  3. catalogue <shader dir> <codes dir> <glsl dir> <out dir> : per shader file, <name>.variants.tsv (the game's run-time
     variant name, switch values, program keys) and <name>.glsl.gz (every distinct program: header + resources + GLSL);
     shaders with few programs also get plain <name>.glsl.

Formats (all verified over the 113 files):
  .bnsh   : see the private catalogue formats/bnsh.md. Program record +0x08.. 6 code-record pointers (VS,HS,DS,GS,PS,CS);
            code record +0x10 code ptr, +0x18 size. The code starts with NVN's 0x30-byte prefix (magic 0x12345678), then the
            0x50-byte Maxwell shader program header (none for compute).
  .trsha  : FlatBuffer Shader {0 name, 1 binary, 2 material switches, 3 system switches, 4 [uint] variation keys,
            5 (words per variation - 1, roughly), 6 flag}. Switch {0 name, 1 options [{0 value, 1 index}], 2 default?,
            3 group, 4 key word, 5 bit shift, 6 bit mask}. Variation i has k = len(keys)/variations key words
            keys[i*k:(i+1)*k]; a switch's option = options[(word[switch.word] & mask) >> shift].
            The game names a variant "<Shader><word0 %08X>_<word1 %08X>_..." (e.g. Standard059C0803_00000001_00004203),
            the names seen in the run-time log.
"""
import sys, os, struct, glob, hashlib, gzip, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

STAGES = ['vertex', 'hull', 'domain', 'geometry', 'pixel', 'compute']
u32 = lambda b, o: struct.unpack_from('<I', b, o)[0]
u64 = lambda b, o: struct.unpack_from('<Q', b, o)[0]


def parse_bnsh(b):
    assert b[:4] == b'BNSH'
    n, va, out = u32(b, 0x7c), u64(b, 0x80), []
    for i in range(n):
        prog = u64(b, va + i * 0x40 + 0x10); st = {}
        for s in range(6):
            cr = u64(b, prog + 8 + 8 * s)
            if cr:
                code, size = u64(b, cr + 0x10), u32(b, cr + 0x18)
                c = b[code:code + size]
                assert u32(c, 0) == 0x12345678
                st[STAGES[s]] = c[0x30:]
        out.append(st)
    return out


def read_trsha(path):
    import sv_fb as fb
    def sw(t):
        return dict(name=t.string(0), options=[o.string(0) for o in t.vec_table(1)], group=t.scalar(3, 'B'),
                    word=t.scalar(4, 'B'), shift=t.scalar(5, 'B'), mask=t.scalar(6, 'I'))
    r = fb.root(open(path, 'rb').read())
    return dict(name=r.string(0), binary=r.string(1), switches=[sw(t) for t in r.vec_table(2)] + [sw(t) for t in r.vec_table(3)],
                nmat=len(r.vec_table(2)), keys=list(r.vec_scalar(4, 'I')) if r.has(4) else [])


def key(code): return hashlib.sha1(code).hexdigest()[:16]


def extract(shdir, codes):
    os.makedirs(codes, exist_ok=True); seen = set()
    with open(os.path.join(codes, 'variants.tsv'), 'w') as idx:
        for f in sorted(glob.glob(shdir + '/*/*.bnsh')):
            name = os.path.relpath(f, shdir)[:-5]
            for i, st in enumerate(parse_bnsh(open(f, 'rb').read())):
                row = [name, str(i)]
                for s, c in st.items():
                    k = key(c)
                    if k not in seen:
                        seen.add(k); open(f'{codes}/{s}_{k}.bin', 'wb').write(c)
                    row.append(f'{s}:{k}')
                idx.write('\t'.join(row) + '\n')
    print('programs', len(seen))


def catalogue(shdir, codes, glsl, out):
    var = collections.defaultdict(list)
    for l in open(os.path.join(codes, 'variants.tsv')):
        p = l.rstrip('\n').split('\t'); var[p[0]].append(p[2:])
    trsha = {}
    for f in glob.glob(shdir + '/*/*.trsha'):
        d = read_trsha(f); trsha[os.path.dirname(os.path.relpath(f, shdir)) + '/' + d['binary'][:-5]] = d
    summary = []
    for name, vs in sorted(var.items()):
        d = trsha.get(name); n = len(vs)
        k = len(d['keys']) // n if d and d['keys'] else 0
        od = os.path.join(out, os.path.dirname(name)); os.makedirs(od, exist_ok=True)
        users = collections.defaultdict(list); rows = []
        for i, progs in enumerate(vs):
            words = d['keys'][i * k:(i + 1) * k] if k else []
            vname = (d['name'] if d else os.path.basename(name)) + '_'.join('%08X' % w for w in words)
            sws = []
            if d and words:
                for s in d['switches']:
                    v = (words[s['word']] & s['mask']) >> s['shift'] if s['word'] < len(words) else 0
                    sws.append('%s=%s' % (s['name'], s['options'][v] if v < len(s['options']) else v))
            for p in progs: users[p].append(i)
            rows.append([str(i), vname, ' '.join(p for p in progs), ' '.join(sws)])
        with open(os.path.join(out, name + '.variants.tsv'), 'w') as w:
            w.write('variation\tgame variant name\tprograms (stage:key)\tswitches\n')
            for r in rows: w.write('\t'.join(r) + '\n')
        parts = []
        for p, us in sorted(users.items(), key=lambda x: (x[1][0], x[0])):
            st, kk = p.split(':')
            res = open(os.path.join(glsl, f'{st}_{kk}.res')).read().strip()
            code = open(os.path.join(glsl, f'{st}_{kk}.glsl')).read()
            ul = ','.join(map(str, us[:40])) + (' ... (%d)' % len(us) if len(us) > 40 else '')
            parts.append(f'// ===== {st} program {kk} — used by variations {ul}\n// ' + res.replace('\n', '\n// ') + '\n' + code + '\n')
        text = ''.join(parts)
        with gzip.open(os.path.join(out, name + '.glsl.gz'), 'wt') as w: w.write(text)
        if len(users) <= 8:
            open(os.path.join(out, name + '.glsl'), 'w').write(text)
        summary.append((name, d['name'] if d else '', n, len(users), len(d['switches']) if d else 0))
    with open(os.path.join(out, 'shaders.tsv'), 'w') as w:
        w.write('file\tshader name\tvariations\tdistinct programs\tswitches\n')
        for s in summary: w.write('\t'.join(map(str, s)) + '\n')


if __name__ == '__main__':
    {'extract': lambda: extract(*sys.argv[2:4]), 'catalogue': lambda: catalogue(*sys.argv[2:6])}[sys.argv[1]]()
