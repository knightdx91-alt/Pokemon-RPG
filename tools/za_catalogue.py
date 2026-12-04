"""Catalogue of every file in a Trinity-engine romfs (Legends Z-A; Scarlet / Violet use the same layout).

What it answers, for each of the archive's files: its real path (where it can be recovered), the pack it is stored in,
its size, its format (magic, FlatBuffer file id, or the extension of its name) and which part of the program reads
that kind of file.

The archive index (arc/data.trpfd) stores files only as FNV-1a 64 hashes of their paths (Game Freak's basis), so names
are recovered by hashing candidates until they match:
  1. pack names: a pack is "arc/" + its main file's path without slashes + ".trpak" -> put the slashes back
  2. every string in the program (exefs main) and in the Lua scripts
  3. every path-like string inside every file (models name their meshes, materials, textures...), both as written and
     joined to the folder of the file that holds it ("../../share/x.bntx")
  4. siblings: every recovered folder x every recovered file stem x every extension seen
  repeated until nothing new is found.

Steps (the archive stays outside the repo; the output belongs in the PRIVATE Pokemon-Game repo):
  python3 tools/za_catalogue.py scan  <romfs> <work>          one pass over every pack: sizes, magics, strings (4 cores)
  python3 tools/za_catalogue.py names <romfs> <work> [main.raw] [lua files...]   recover names
  python3 tools/za_catalogue.py code  <work> <main.raw>       which functions reference each extension / folder
  python3 tools/za_catalogue.py write <romfs> <work> <out>    the tables + README
"""
import os, re, sys, struct, pickle, gzip, json, collections, itertools, posixpath
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sv_trinity as tr
import sv_fb as fb

PATHLIKE = re.compile(rb'[A-Za-z0-9_\-\.][A-Za-z0-9_\-\./]{2,200}')
EXT = re.compile(r'\.([a-z][a-z0-9_]{1,10})$')


def keep(s):
    if '/' in s:
        return any(c.isalpha() for c in s)
    m = EXT.search(s)
    return bool(m) and len(s) > len(m.group(0))


def strings_of(b):
    out = set()
    for m in PATHLIKE.finditer(b):
        s = m.group(0).decode('ascii', 'ignore').strip('./') if m.group(0)[:3] != b'../' else m.group(0).decode()
        if keep(s):
            out.add(s)
    return out


def sniff(b):
    """A short format tag from the bytes alone."""
    if len(b) < 8:
        return 'tiny'
    h = b[:4]
    if all(32 <= c < 127 for c in h):
        return 'magic:' + h.decode()
    # FlatBuffer: root offset, optional 4-char file identifier, vtable before the root table
    root = struct.unpack_from('<I', b, 0)[0]
    if 8 <= root < len(b) - 4 and root % 4 == 0:
        try:
            soff = struct.unpack_from('<i', b, root)[0]
            vt = root - soff
            if 0 <= vt < len(b) - 4:
                vlen, tlen = struct.unpack_from('<HH', b, vt)
                if 4 <= vlen < 512 and vlen % 2 == 0 and 4 <= tlen < 65536:
                    ident = b[4:8]
                    if all(48 <= c < 123 for c in ident) and root >= 8:
                        return 'fb:' + ident.decode()
                    return 'fb'
        except struct.error:
            pass
    return 'bin:' + b[:4].hex()


_rf = None


def _worker(args):
    root, ids = args
    global _rf
    if _rf is None:
        _rf = tr.Romfs(root)
    res = []
    for pi in ids:
        if _rf.pack_off[pi] is None:
            res.append((pi, None)); continue
        _rf.fs.seek(_rf.pack_off[pi]); raw = _rf.fs.read(_rf.pack_size[pi])
        p = fb.root(raw)
        files = []
        for h, t in zip(p.vec_scalar(0, 'Q'), p.vec_table(1)):
            comp = t.scalar(1, 'b', -1); size = t.scalar(3, 'Q'); data = t.vec_bytes(4)
            try:
                d = tr.oodle(data, size) if comp == 3 else data
            except Exception:
                files.append((h, comp, len(data), size, 'bad', set())); continue
            files.append((h, comp, len(data), size, sniff(d), strings_of(d)))
        res.append((pi, files))
    return res


def scan(root, work):
    os.makedirs(work, exist_ok=True)
    rf = tr.Romfs(root)
    n = len(rf.names); step = 40
    order = sorted(range(n), key=lambda i: rf.pack_off[i] or 0)   # read the archive front to back
    jobs = [(root, order[i:i + step]) for i in range(0, n, step)]
    out = {}
    with Pool(4) as pool:
        for k, res in enumerate(pool.imap(_worker, jobs, chunksize=1)):
            for pi, files in res:
                out[pi] = files
            if k % 20 == 0:
                print('packs %d / %d' % (len(out), n), flush=True)
    pickle.dump(out, open(os.path.join(work, 'scan.pkl'), 'wb'))
    print('scanned', len(out))


# --- names ----------------------------------------------------------------------------------------------------------------

def program_strings(main_raw):
    d = open(main_raw, 'rb').read()
    return {s for s in strings_of(d)} | {m.group(0).decode() for m in re.finditer(rb'[a-z0-9_]{3,80}', d)}


def names(root, work, extra):
    rf = tr.Romfs(root)
    sc = pickle.load(open(os.path.join(work, 'scan.pkl'), 'rb'))
    want = set(rf.file_hashes)
    by_pack = collections.defaultdict(set)
    for h, k in rf.file_index.items():
        by_pack[rf.file_pack[k]].add(h)
    rf._by_pack = by_pack
    file_strings = {}
    for pi, files in sc.items():
        for f in files or []:
            file_strings[f[0]] = f[5]
    found = {}
    nf = os.path.join(work, 'names.pkl')
    if os.path.exists(nf):
        found = pickle.load(open(nf, 'rb'))

    def try_name(s):
        if not s or len(s) > 250:
            return False
        h = tr.fnv1a(s)
        if h in want and h not in found:
            found[h] = s
            return True
        return False

    # strings from the program, the Lua scripts and every file
    pool = set()
    for f in extra:
        pool |= program_strings(f)
    all_strings = set()
    for ss in file_strings.values():
        all_strings |= ss
    for s in pool | all_strings:
        try_name(s); try_name(s.lower())
    print('after strings', len(found), flush=True)
    # pack main files: put the slashes back, using every folder any string names
    def pack_names():
        dirs = {}
        for s in itertools.chain(pool, all_strings, found.values()):
            parts = s.split('/')
            for k in range(1, len(parts)):
                d = '/'.join(parts[:k])
                if d and '.' not in d[:1]:
                    dirs.setdefault(d.replace('/', ''), set()).add(d)
        lens = sorted({len(k) for k in dirs}, reverse=True)
        for pi in range(len(rf.names)):
            if all(h in found for h in by_pack[pi]):
                continue
            name = rf.names[pi]
            sq = name[4:-6] if name.startswith('arc/') and name.endswith('.trpak') else name
            hit = False
            for L in lens:
                if L >= len(sq) or hit:
                    continue
                for d in dirs.get(sq[:L], ()):
                    rest = sq[L:]
                    cuts = [j for j in range(1, len(rest) - 1) if rest[j] not in '_.' and rest[j - 1] != '_' and '.' not in rest[:j]]
                    for k in range(0, 3):
                        for comb in itertools.combinations(cuts, k):
                            q, last = [], 0
                            for c in comb:
                                q.append(rest[last:c]); last = c
                            q.append(rest[last:])
                            if try_name(d + '/' + '/'.join(q)):
                                hit = True; break
                        if hit:
                            break
                    if hit:
                        break
            if not hit:
                p = tr.recover_path(rf, pi, max_slashes=3)
                if p:
                    try_name(p)
    pack_names()
    print('after pack names', len(found), flush=True)
    # 3 + 4. iterate: relative strings, then siblings
    exts = set()
    for _ in range(6):
        before = len(found)
        for h, path in list(found.items()):
            base = posixpath.dirname(path)
            for s in file_strings.get(h, ()):
                try_name(posixpath.normpath(posixpath.join(base, s)))
        for p in found.values():
            m = EXT.search(p)
            if m:
                exts.add(m.group(1))
        dirs = {posixpath.dirname(p) for p in found.values()}
        stems = collections.defaultdict(set)   # folder -> stems known there
        for p in found.values():
            b = posixpath.basename(p)
            stems[posixpath.dirname(p)].add(b.split('.')[0])
        # sibling extensions in the same folder
        for d, ss in stems.items():
            for st in ss:
                for e in exts:
                    try_name('%s/%s.%s' % (d, st, e) if d else '%s.%s' % (st, e))
        # bare strings (no folder) placed in every folder that holds files of that extension
        ext_dirs = collections.defaultdict(set)
        for p in found.values():
            m = EXT.search(p)
            if m:
                ext_dirs[m.group(1)].add(posixpath.dirname(p))
        for s in all_strings:
            if '/' in s:
                continue
            m = EXT.search(s)
            if m:
                for d in ext_dirs.get(m.group(1), ()):
                    try_name(d + '/' + s)
        pack_names()
        print('round: %d names' % len(found), flush=True)
        pickle.dump(found, open(nf, 'wb'))
        if len(found) == before:
            break
    print('named %d of %d (%.1f%%)' % (len(found), len(want), 100.0 * len(found) / len(want)))



# --- what each format is (what we know; the rest is marked unknown) -------------------------------------------------------

FORMATS = {
    'trmdl': 'Model: lists its meshes per level of detail, skeleton and materials (FlatBuffer; tools/sv_model.py)',
    'trmsh': 'Mesh: vertex layouts, index ranges, material per part, blend-shape names (FlatBuffer)',
    'trmbf': 'Mesh buffers: the raw vertex and index data for a .trmsh (FlatBuffer)',
    'trmtr': 'Materials: shader name, settings, textures per slot, float / colour parameters (FlatBuffer)',
    'trmmt': 'Material variations: per-preset colour indices and visible mesh groups (FlatBuffer; tools/za_people.py)',
    'trskl': 'Skeleton: bones with transforms and parents, inverse bind matrices (FlatBuffer; tools/sv_skel.py)',
    'tranm': 'Animation: per-bone scale / rotation / position tracks (FlatBuffer; tools/sv_anim.py)',
    'tracm': 'Animation (material / camera / visibility tracks) (FlatBuffer)',
    'tracn': 'Animation container / state list (FlatBuffer)',
    'bntx': 'Texture (Nintendo BNTX, Tegra block-linear; tools/sv_bntx.py)',
    'trpak': 'Pack: a group of files stored together, Oodle-compressed (tools/sv_trinity.py)',
    'trpokecfg': 'Pokemon config: size range (min / max scale) and menu-camera framing',
    'trpmcatalog': 'Pokemon resource table: species / form / gender -> model folder',
    'trins': 'Instance buffer: transforms of placed copies of a model (FlatBuffer SrtInstanceBuffer)',
    'trtrr': 'Terrain tile settings: trees, ground plants, detail maps (FlatBuffer)',
    'trtbf': 'Terrain detail / density map (FlatBuffer)',
    'truiv': 'UI view: screen controls (Body, GridPanel, Button, Cursor, Gauge...) and their sounds (tools/za_truiv.py)',
    'bflyt': 'UI layout (Nintendo ui2d; tools/ui2d.py)',
    'bflan': 'UI layout animation (Nintendo ui2d)',
    'bflim': 'UI image (Nintendo)',
    'bfbs': 'FlatBuffers binary schema (describes another FlatBuffer file type)',
    'bfsar': 'Sound archive (Nintendo)',
    'blua': 'Lua 5.4 bytecode: the game scripts (Haxe output)',
    'mstxt': 'Message text table (tools/za_text.py)',
    'tbl': 'Message label table (hash -> label)',
    'bnsh': 'Compiled shader programs (Nintendo NVN)',
    'trsha': 'Shader definition: shader name -> programs, settings, defaults',
    'trshm': 'Shader material template',
    'trowc': 'Engine configuration',
    'trcol': 'Collision mesh',
    'trcmn': 'Collision / physics data',
    'trpfd': 'Archive index: file hashes, pack names, sizes',
    'trpfs': 'Archive data: every pack back to back',
    'imap': 'AI influence map (battle areas)',
    'bin': 'Generic binary data (usually a FlatBuffer table of game data)',
    'bfres': 'Nintendo graphics resource',
    'bfttf': 'Font (Nintendo-wrapped TrueType)',
    'bffnt': 'Bitmap font (Nintendo; tools/za_bmpfont.py)',
    'fcpx': 'Font container',
    'otf': 'OpenType font', 'ttf': 'TrueType font',
    'bnk': 'Wwise sound bank', 'pck': 'Wwise package of streamed sounds', 'wem': 'Wwise sound',
    'json': 'JSON text', 'txt': 'Plain text', 'csv': 'CSV text', 'xml': 'XML text',
    'mp4': 'Video', 'bfstm': 'Streamed sound (Nintendo)',
    'havok': 'Havok physics data', 'hkx': 'Havok physics / animation data', 'hkt': 'Havok tagfile',
    'tref': 'Trinity effect', 'ptcl': 'Particle effects (Nintendo eset)', 'eset': 'Particle effect set',
    'trscn': 'Scene: object placements and components (FlatBuffer)', 'trsot': 'Scene object template',
    'trsog': 'Scene object group', 'trenv': 'Environment / lighting settings', 'trlgt': 'Light settings',
    'trsky': 'Sky settings', 'trcam': 'Camera settings', 'trmcl': 'Model collision', 'trpt': 'Particle',
}

MAGICS = {
    'magic:BNTX': 'bntx', 'magic:SARC': 'sarc (ui2d archive of bflyt / bflan / bntx)', 'magic:FLYT': 'bflyt',
    'magic:FLAN': 'bflan', 'magic:BKHD': 'Wwise bank', 'magic:AKPK': 'Wwise package', 'magic:RIFF': 'RIFF (wav / wem)',
    'magic:FFNT': 'bffnt', 'magic:BNSH': 'bnsh', 'magic:FRES': 'bfres', 'magic:Yaz0': 'Yaz0-compressed',
    'magic:EFTB': 'Nintendo effect binary', 'magic:VFXB': 'Nintendo effect binary (VFXB)', 'magic:MsgS': 'msbt',
    'magic:FWAV': 'bfwav', 'magic:FSTM': 'bfstm', 'magic:OggS': 'Ogg', 'magic:HKXT': 'Havok',
}


def code(work, main_raw):
    """Functions in the program that use each extension / top folder name as a string (a reader or writer of it)."""
    os.environ['SV_MAIN'] = main_raw
    import sv_code as sc
    idx = sc.load(main_raw)
    found = pickle.load(open(os.path.join(work, 'names.pkl'), 'rb'))
    exts = collections.Counter()
    tops = collections.Counter()
    for p in found.values():
        m = EXT.search(p)
        if m:
            exts[m.group(1)] += 1
        tops[p.split('/')[0]] += 1
    strs = idx['strings']
    funcs = idx['funcs']

    def label(fi):
        a = funcs[fi][0]
        n = idx['names'].get(a)
        h = sc.hints(idx, fi, 3)
        return {'addr': '%x' % a, 'name': n or 'sub_%x' % a, 'hints': h}

    out = {'ext': {}, 'top': {}}
    for kind, keys in (('ext', exts), ('top', tops)):
        for k in keys:
            if kind == 'ext':
                pat = re.compile(r'(^|[^A-Za-z0-9_])\.?' + re.escape(k) + r'($|[^A-Za-z0-9_])')
                hits = [(a, t) for a, t in strs.items() if ('.' + k) in t and pat.search(t)]
            else:
                hits = [(a, t) for a, t in strs.items() if t.startswith(k + '/') or ('/' + k + '/') in t]
            users = {}
            for a, t in hits:
                for fi in idx['str_users'].get(a, ()):
                    users.setdefault(fi, set()).add(t)
            out[kind][k] = {'strings': sorted({t for _, t in hits})[:40],
                            'users': [dict(label(fi), uses=sorted(ts)[:4]) for fi, ts in sorted(users.items())[:60]]}
    json.dump(out, open(os.path.join(work, 'code.json'), 'w'), indent=1)
    print('code refs: %d extensions, %d folders' % (len(out['ext']), len(out['top'])))


# --- the tables -------------------------------------------------------------------------------------------------------------

def write(root, work, outd):
    rf = tr.Romfs(root)
    sc_ = pickle.load(open(os.path.join(work, 'scan.pkl'), 'rb'))
    found = pickle.load(open(os.path.join(work, 'names.pkl'), 'rb'))
    codej = json.load(open(os.path.join(work, 'code.json'))) if os.path.exists(os.path.join(work, 'code.json')) else {'ext': {}, 'top': {}}
    os.makedirs(outd, exist_ok=True)
    by_path = {v: k for k, v in found.items()}
    info = {}
    strings = {}
    for pi, files in sc_.items():
        for h, comp, csz, size, fmt, ss in files or []:
            info[h] = (pi, comp, csz, size, fmt)
            strings[h] = ss
    pack_main = {}
    for h, p in found.items():
        pi = info.get(h, (None,))[0]
        if pi is None:
            continue
        cand = 'arc/' + p.replace('/', '') + '.trpak'
        if rf.names[pi] == cand:
            pack_main[pi] = p
    ext_dirs = collections.defaultdict(set)
    for p in found.values():
        m = EXT.search(p)
        if m:
            ext_dirs[m.group(1)].add(posixpath.dirname(p))

    def resolve(src, s):
        base = posixpath.dirname(src)
        for c in (s, posixpath.normpath(posixpath.join(base, s))):
            if c in by_path:
                return c
        if '/' not in s:
            m = EXT.search(s)
            if m:
                hits = [d + '/' + s for d in ext_dirs.get(m.group(1), ()) if d + '/' + s in by_path]
                if len(hits) == 1:
                    return hits[0]
                same = [x for x in hits if posixpath.dirname(x) == base]
                if same:
                    return same[0]
        return None

    def kind(h):
        p = found.get(h)
        if p:
            m = EXT.search(p)
            if m:
                return m.group(1)
        f = info.get(h, (0, 0, 0, 0, '?'))[4]
        return MAGICS.get(f, f)

    # files
    links = []
    with gzip.open(os.path.join(outd, 'files.tsv.gz'), 'wt') as f:
        f.write('hash\tpath\tpack\tpack_main_file\tstored_bytes\tbytes\tformat\tsniffed\n')
        for h in rf.file_hashes:
            pi, comp, csz, size, fmt = info.get(h, (rf.file_pack[rf.file_index[h]], -1, 0, 0, 'not read'))
            p = found.get(h, '')
            f.write('%016x\t%s\t%d\t%s\t%d\t%d\t%s\t%s\n' % (h, p, pi, pack_main.get(pi, ''), csz, size, kind(h), fmt))
            if p:
                for s in strings.get(h, ()):
                    r = resolve(p, s)
                    if r and r != p:
                        links.append((p, r))
    links = sorted(set(links))
    with gzip.open(os.path.join(outd, 'links.tsv.gz'), 'wt') as f:
        f.write('file\trefers_to\n')
        for a, b in links:
            f.write('%s\t%s\n' % (a, b))
    with gzip.open(os.path.join(outd, 'packs.tsv.gz'), 'wt') as f:
        f.write('pack\tname\tstored_bytes\tfiles\tmain_file\n')
        cnt = collections.Counter(rf.file_pack)
        for i, n in enumerate(rf.names):
            f.write('%d\t%s\t%d\t%d\t%s\n' % (i, n, rf.pack_size[i], cnt[i], pack_main.get(i, '')))

    # formats
    stats = collections.defaultdict(lambda: [0, 0, 0, collections.Counter(), [], collections.Counter()])
    for h in rf.file_hashes:
        k = kind(h)
        st = stats[k]
        st[0] += 1; st[1] += info.get(h, (0, 0, 0, 0))[3]
        p = found.get(h)
        if p:
            st[2] += 1
            st[3]['/'.join(p.split('/')[:2])] += 1
            if len(st[4]) < 4:
                st[4].append(p)
        st[5][info.get(h, (0, 0, 0, 0, '?'))[4]] += 1
    pair = collections.Counter()
    for a, b in links:
        ea = EXT.search(a); eb = EXT.search(b)
        pair[(ea.group(1) if ea else '?', eb.group(1) if eb else '?')] += 1
    L = ['# Formats in Pokemon Legends Z-A', '',
         'Every kind of file in the archive: how many, how big, how many have a known name, where they live, what they '
         'are, what refers to them and which program functions use that kind of file. Formats come from the file name\'s '
         'extension when the name is known, else from the bytes (`magic:XXXX`, `fb` = FlatBuffer, `fb:ID` = FlatBuffer '
         'with a file identifier, `bin:` = first four bytes).', '']
    for k, st in sorted(stats.items(), key=lambda kv: -kv[1][0]):
        L.append('## %s' % k)
        L.append('')
        L.append('- %s' % FORMATS.get(k, 'Not described yet.'))
        L.append('- %d files, %.1f MB, %d named (%.0f%%)' % (st[0], st[1] / 1e6, st[2], 100.0 * st[2] / max(1, st[0])))
        if st[3]:
            L.append('- Folders: ' + ', '.join('`%s` (%d)' % kv for kv in st[3].most_common(6)))
        if st[4]:
            L.append('- Examples: ' + ', '.join('`%s`' % x for x in st[4]))
        if len(st[5]) and k != list(st[5])[0]:
            L.append('- Bytes look like: ' + ', '.join('%s (%d)' % kv for kv in st[5].most_common(3)))
        to = [(b, n) for (a, b), n in pair.items() if a == k]
        fr = [(a, n) for (a, b), n in pair.items() if b == k]
        if to:
            L.append('- Refers to: ' + ', '.join('%s (%d)' % kv for kv in sorted(to, key=lambda x: -x[1])[:8]))
        if fr:
            L.append('- Referred to by: ' + ', '.join('%s (%d)' % kv for kv in sorted(fr, key=lambda x: -x[1])[:8]))
        cj = codej['ext'].get(k)
        if cj and cj['users']:
            L.append('- Program functions using it (%d):' % len(cj['users']))
            for u in cj['users'][:8]:
                L.append('  - `%s` uses %s%s' % (u['name'], ', '.join('"%s"' % x for x in u['uses'][:2]),
                                                 ('; ' + ' | '.join(u['hints'][:2])) if u['hints'] else ''))
        L.append('')
    open(os.path.join(outd, 'formats.md'), 'w').write('\n'.join(L))

    # folders
    tree = collections.defaultdict(lambda: [0, 0, collections.Counter()])
    for h, p in found.items():
        parts = p.split('/')
        for d in range(1, min(4, len(parts))):
            key = '/'.join(parts[:d])
            t = tree[key]; t[0] += 1; t[1] += info.get(h, (0, 0, 0, 0))[3]; t[2][kind(h)] += 1
    F = ['# Folders of Pokemon Legends Z-A (named files only, three levels)', '']
    for key in sorted(tree):
        t = tree[key]
        depth = key.count('/')
        if depth == 2 and t[0] < 20:
            continue
        top = codej['top'].get(key) if depth == 0 else None
        F.append('%s- `%s/` %d files, %.1f MB: %s%s' % ('  ' * depth, key, t[0], t[1] / 1e6,
                 ', '.join('%s %d' % kv for kv in t[2].most_common(5)),
                 ('  (program: %d functions)' % len(top['users'])) if top and top['users'] else ''))
    open(os.path.join(outd, 'folders.md'), 'w').write('\n'.join(F))
    named = len(found); total = len(rf.file_hashes)
    by_size_named = sum(info[h][3] for h in found if h in info)
    by_size = sum(v[3] for v in info.values())
    json.dump({'files': total, 'named': named, 'packs': len(rf.names), 'bytes': by_size, 'named_bytes': by_size_named,
               'links': len(links), 'formats': len(stats)}, open(os.path.join(outd, 'summary.json'), 'w'), indent=1)
    print('wrote: %d files, %d named (%.1f%%, %.1f%% of bytes), %d links, %d formats'
          % (total, named, 100.0 * named / total, 100.0 * by_size_named / max(1, by_size), len(links), len(stats)))

if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'scan':
        scan(sys.argv[2], sys.argv[3])
    elif cmd == 'names':
        names(sys.argv[2], sys.argv[3], sys.argv[4:])
    elif cmd == 'code':
        code(sys.argv[2], sys.argv[3])
    elif cmd == 'write':
        write(sys.argv[2], sys.argv[3], sys.argv[4])
