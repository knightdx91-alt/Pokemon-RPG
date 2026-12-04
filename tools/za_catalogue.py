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
    if b[4:8] == b'TAG0':
        return 'havok'                       # Havok tagfile: u32 big-endian size + "TAG0"
    if b[8:22] == b'TypeCompendium':
        return 'havok'
    if all(32 <= c < 127 for c in h):
        return 'magic:' + h.decode()
    # FlatBuffer: root offset, optional 4-char file identifier, vtable before the root table
    root = struct.unpack_from('<I', b, 0)[0]
    if root == 4 and len(b) > 12:
        root = 4
        try:
            vt = root - struct.unpack_from('<i', b, root)[0]
            if 0 <= vt < len(b) - 4:
                vlen, tlen = struct.unpack_from('<HH', b, vt)
                if 4 <= vlen < 512 and vlen % 2 == 0:
                    return 'fb'
        except struct.error:
            pass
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


def resniff(root, work):
    """Identify the still-unnamed files again with the current sniff() (cheaper than a full scan)."""
    rf = tr.Romfs(root)
    found = pickle.load(open(os.path.join(work, 'names.pkl'), 'rb'))
    by_pack = collections.defaultdict(list)
    for h, k in rf.file_index.items():
        if h not in found:
            by_pack[rf.file_pack[k]].append(h)
    out = {}
    for pi in sorted(by_pack, key=lambda i: rf.pack_off[i] or 0):
        d = rf.pack(pi)
        for h in by_pack[pi]:
            if h in d:
                out[h] = sniff(d[h])
    pickle.dump(out, open(os.path.join(work, 'resniff.pkl'), 'wb'))
    print('resniffed', len(out), collections.Counter(out.values()).most_common(8))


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


_FNV = None


def walk(rf, by_pack, found, try_many):
    """Numbered names in packs with unnamed files: change one run of digits at a time over its whole range (up to 4
    digits), keep every hit as a new starting point, until nothing new turns up."""
    seen = set()
    frontier = []
    for pi, hs in by_pack.items():
        if any(h not in found for h in hs):
            reps = {}   # one name per shape per pack; hits seed the rest
            for h in hs:
                if h in found and re.search(r'\d', found[h]):
                    reps.setdefault(re.sub(r'\d', '#', found[h]), found[h])
            frontier += list(reps.values())
    rounds = 0
    before = set(found)
    while frontier:
        rounds += 1
        cands = []
        for p in frontier:
            m = EXT.search(p)
            stem, ext = (p[:m.start()], m.group(1)) if m else (p, None)
            parts = re.split(r'(\d+)', stem)
            nums = parts[1::2]
            for i, v in enumerate(nums):
                w = len(v)
                if w > 4:
                    continue
                key = (tuple(parts[0::2]), tuple(nums[:i]), tuple(nums[i + 1:]), i, ext)
                if key in seen:
                    continue
                seen.add(key)
                for k in range(10 ** w):
                    q = list(parts)
                    q[2 * i + 1] = '%0*d' % (w, k)
                    st = ''.join(q)
                    for e in ((ext, 'bin', 'bfbs') if ext in ('bin', 'bfbs') else (ext,)):
                        cands.append(st + ('.' + e if e else ''))
                if len(cands) > 2000000:
                    try_many(cands); cands = []
        try_many(cands)
        frontier = [found[h] for h in found if h not in before]
        before = set(found)
        print('  walk %d: +%d' % (rounds, len(frontier)), flush=True)


def dense(rf, by_pack, found, try_many, budget=3000000):
    """Packs with unnamed files: every numbered name in them, all digit runs varied together (ranges cut to fit a
    budget per shape), with every extension the pack's named files use plus bin / bfbs."""
    cands = []
    for pi, hs in by_pack.items():
        if all(h in found for h in hs):
            continue
        known = [found[h] for h in hs if h in found]
        exts = {EXT.search(p).group(1) for p in known if EXT.search(p)} | {'bin', 'bfbs'}
        shapes = {}
        for p in known:
            stem = EXT.sub('', p)
            parts = re.split(r'(\d+)', stem)
            if len(parts) < 3:
                continue
            shapes[(tuple(parts[0::2]), tuple(len(x) for x in parts[1::2]))] = 1
        for texts, widths in shapes:
            if len(widths) > 4:
                continue
            ranges = [10 ** w for w in widths]
            while True:
                tot = 1
                for r in ranges:
                    tot *= r
                if tot * len(exts) <= budget:
                    break
                i = max(range(len(ranges)), key=lambda k: ranges[k])
                ranges[i] = max(1, ranges[i] // 2)
            for combo in itertools.product(*[range(r) for r in ranges]):
                st = ''.join(t + ('%0*d' % (widths[i], combo[i]) if i < len(widths) else '') for i, t in enumerate(texts))
                for e in exts:
                    cands.append(st + '.' + e)
            if len(cands) > 4000000:
                try_many(cands); cands = []
    try_many(cands)


def hash_many(strs):
    """FNV-1a 64 (Game Freak's basis) of many strings at once, in C (~/tools/fnvbatch/libfnv.so; Python if missing)."""
    global _FNV
    import numpy as np, ctypes
    if _FNV is None:
        lib = os.environ.get('FNV_LIB', os.path.expanduser('~/tools/fnvbatch/libfnv.so'))
        _FNV = ctypes.CDLL(lib) if os.path.exists(lib) else False
    enc = [x.encode() for x in strs]
    if not _FNV:
        return np.array([tr.fnv1a(x) for x in strs], dtype=np.uint64)
    buf = b''.join(enc)
    lens = np.array([len(x) for x in enc], dtype=np.uint32)
    out = np.empty(len(enc), dtype=np.uint64)
    _FNV.fnv_batch(ctypes.c_char_p(buf), lens.ctypes.data_as(ctypes.c_void_p), ctypes.c_size_t(len(enc)),
                   out.ctypes.data_as(ctypes.c_void_p))
    return out


def names(root, work, extra):
    import numpy as np
    rf = tr.Romfs(root)
    sc = pickle.load(open(os.path.join(work, 'scan.pkl'), 'rb'))
    want = np.array(sorted(rf.file_hashes), dtype=np.uint64)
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

    def try_many(cands):
        cands = [c for c in set(cands) if c and len(c) <= 250]
        new = 0
        for i in range(0, len(cands), 2000000):
            part = cands[i:i + 2000000]
            hs = hash_many(part)
            hit = np.isin(hs, want)
            for j in np.nonzero(hit)[0]:
                h = int(hs[j])
                if h not in found:
                    found[h] = part[j]; new += 1
        return new

    def try_name(s):
        return try_many([s]) > 0

    def save(tag):
        pickle.dump(found, open(nf, 'wb'))
        print('%s: %d names' % (tag, len(found)), flush=True)

    # strings from the program, the Lua scripts and every file
    pool = set()
    for f in extra:
        pool |= program_strings(f)
    all_strings = set()
    for ss in file_strings.values():
        all_strings |= ss
    try_many(list(pool | all_strings) + [x.lower() for x in pool])
    save('after strings')

    def pack_names():
        dirs = {}
        for s in itertools.chain(pool, all_strings, found.values()):
            parts = s.split('/')
            for k in range(1, len(parts)):
                d = '/'.join(parts[:k])
                if d and d[0] != '.':
                    dirs.setdefault(d.replace('/', ''), set()).add(d)
        lens = sorted({len(k) for k in dirs}, reverse=True)
        cands = []
        for pi in range(len(rf.names)):
            if all(h in found for h in by_pack[pi]):
                continue
            name = rf.names[pi]
            sq = name[4:-6] if name.startswith('arc/') and name.endswith('.trpak') else name
            for L in lens:
                if L >= len(sq):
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
                            cands.append(d + '/' + '/'.join(q))
                    break
            # no known folder: up to 4 slashes anywhere
            cuts = [j for j in range(1, len(sq) - 1) if sq[j] not in '_.' and sq[j - 1] != '_' and '.' not in sq[:j]]
            if len(cuts) <= 40:
                for k in range(0, 5 if len(cuts) <= 24 else 4):
                    for comb in itertools.combinations(cuts, k):
                        q, last = [], 0
                        for c in comb:
                            q.append(sq[last:c]); last = c
                        q.append(sq[last:])
                        cands.append('/'.join(q))
            if len(cands) > 3000000:
                try_many(cands); cands = []
        try_many(cands)

    pack_names()
    save('after pack names')

    def numbers():
        # numbered files: each run of digits in a known name, every value seen at that spot in names of the same shape,
        # and the full range of a run (up to 4 digits) with the other runs kept
        groups = collections.defaultdict(list)
        open_packs = {pi for pi, hs in by_pack.items() if any(h not in found for h in hs)}
        for h, p in found.items():
            if rf.file_pack[rf.file_index[h]] not in open_packs:
                continue
            parts = re.split(r'(\d+)', p)
            if len(parts) < 3:
                continue
            key = tuple(parts[0::2]) + tuple(len(x) for x in parts[1::2])
            groups[key].append(parts[1::2])
        cands = []
        for key, vals in groups.items():
            n = len(vals[0]); texts = key[:n + 1]; widths = key[n + 1:]
            seen = [sorted({v[i] for v in vals}) for i in range(n)]
            total = 1
            for sv in seen:
                total *= len(sv)
            combos = itertools.product(*seen) if total <= 300000 else []
            for c in combos:
                cands.append(''.join(t + (c[i] if i < n else '') for i, t in enumerate(texts)))
            for i, w in enumerate(widths):
                if w > 4 or len(seen[i]) < 2:
                    continue
                rng = ['%0*d' % (w, k) for k in range(10 ** w)]
                bases = {tuple(v[:i] + v[i + 1:]) for v in vals}
                bases = set(sorted(bases)[:max(1, 200000 // len(rng))])
                for b in bases:
                    for r in rng:
                        c = list(b[:i]) + [r] + list(b[i:])
                        cands.append(''.join(t + (c[j] if j < n else '') for j, t in enumerate(texts)))
                if len(cands) > 3000000:
                    try_many(cands); cands = []
        try_many(cands)
    numbers()
    save('after numbers')
    walk(rf, by_pack, found, try_many)
    save('after number walk')

    for rnd in range(8):
        before = len(found)
        exts = collections.Counter()
        ext_dirs = collections.defaultdict(set)
        for p in found.values():
            m = EXT.search(p)
            if m:
                exts[m.group(1)] += 1
                ext_dirs[m.group(1)].add(posixpath.dirname(p))
        # strings joined to the folder of the file holding them
        cands = []
        for h, path in found.items():
            base = posixpath.dirname(path)
            for s in file_strings.get(h, ()):
                cands.append(posixpath.normpath(posixpath.join(base, s)))
        try_many(cands)
        # pack-guided: for every pack with unnamed files, its folders x every name its files mention x extensions
        top_exts = [e for e, _ in exts.most_common(60)]
        cands = []
        for pi, hs in by_pack.items():
            un = [h for h in hs if h not in found]
            if not un:
                continue
            known = [found[h] for h in hs if h in found]
            ds = set()
            for p in known:
                d = posixpath.dirname(p)
                ds.add(d); ds.add(posixpath.dirname(d))
                ds.add(posixpath.join(d, posixpath.basename(p).split('.')[0]))
            if not ds:
                continue
            words = set()
            for h in hs:
                for s in file_strings.get(h, ()):
                    words.add(posixpath.basename(s))
            for p in known:
                words.add(posixpath.basename(p))
            stems = {w.split('.')[0] for w in words}
            own = {EXT.search(p).group(1) for p in known if EXT.search(p)}
            pe = own | set(top_exts[:25])
            if len(ds) * len(stems) * len(pe) > 3000000:
                pe = own or set(top_exts[:5])
            for d in ds:
                for w in words:
                    cands.append(d + '/' + w)
                for st in stems:
                    for e in pe:
                        cands.append('%s/%s.%s' % (d, st, e))
                        cands.append('%s/%s/%s.%s' % (d, st, st, e))
                if len(cands) > 2000000:
                    try_many(cands); cands = []
        try_many(cands)
        # bare file names (no folder) in every folder that holds files of that extension
        cands = []
        for s in all_strings:
            if '/' in s:
                continue
            m = EXT.search(s)
            if m:
                ds = ext_dirs.get(m.group(1), ())
                if len(ds) <= 3000:
                    cands.extend(d + '/' + s for d in ds)
            if len(cands) > 4000000:
                try_many(cands); cands = []
        try_many(cands)
        pack_names()
        numbers()
        walk(rf, by_pack, found, try_many)
        save('round %d' % rnd)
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
    'trtx': 'Trinity texture wrapper ("TRTX0010" + "TRTD" header around a DDS / DX10 image; scene-editor pick icons)',
    'sarc': 'Nintendo SARC archive (ui2d: bflyt / bflan / bntx of one view)',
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
    'dat': 'Message text (ik_message: one per text bank and language; paired with a .tbl of labels)',
    'arc': 'UI archive: a pack of SARCs, one per view (bflyt / bflan / bntx; tools/za_ui_export.py)',
    'ccdata': 'Person record: which face / hair / outfit parts and colour presets a character uses (tools/za_people.py)',
    'trnm': 'Navigation mesh (field/navmesh)',
    'bfcpx': 'Font container (points at the font files used per language)', 'bfotf': 'OpenType font (Nintendo-wrapped)',
    'traef': 'Animation events: sound / voice / effect events on a clip\'s frames, with typed parameters (format-notes.md)',
    'trcrv': 'Animation curves: keyed float curves for a clip',
    'tracs': 'Animation state machine: layers, states, transitions and their conditions',
    'tracl': 'Animation layers and the bones they drive', 'tracr': 'Animation clip list: clip name -> tranm / tracm / traef files',
    'tracp': 'Animation parameters: named variables and setters', 'tracn': 'Animation set root: names the set\'s tracs / tracl / spring files',
    'trtml': 'Timeline: frame-timed commands (bullets, animations, colour blends, labels) for moves, cutscenes, effects',
    'tralk': 'Look-at: head / eye tracking joints, limits, eye UV movement', 'trslp': 'Slope adaptation settings',
    'trssp': 'Spring bones (jiggle physics) and their collision capsules', 'trbik': 'Foot IK: leg chains and limits',
    'trmdt': 'Motion-detector list (points at a .trmdd)', 'trmdd': 'Motion detector: footstep contact thresholds and sounds',
    'trmae': 'Effect attach points: joint -> particle file', 'truno': 'Ride / mount settings', 'trspn': 'Small per-form setting',
    'trbsm': 'Small per-form setting (empty in this game)', 'trslt': 'Small per-form setting (empty in this game)',
    'trcma': 'Cutscene camera animation', 'trabb': 'AI blackboard: the variables a behaviour uses, with defaults',
    'trvat': 'Vertex animation textures (townsfolk talking loops)', 'ccdatam': 'Person preset list -> .ccdata + variation',
    'trhcl': 'Collision layers: ids, names and which collide', 'trcol': 'Collision (Havok tagfile, hknp shapes)',
    'imap': 'AI influence map grid for a battle area', 'trlgt': 'Lights (point / spot / height-map) and their settings',
    'ptcl': 'Particle effects (Nintendo VFXB effect binary)', 'havok': 'Havok tagfile (collision, navmesh, physics data)',
    'trsha': 'Shader definition: shader name -> programs, settings, defaults', 'trcrv_': '',
    'fb': 'FlatBuffer whose name is not recovered yet; its pack (pack_main_file in files.tsv.gz) says what it belongs to',
    'fb:BFBS': 'FlatBuffers binary schema', 'raw': 'Headerless binary (no magic); mostly ik_message/sort/<language>/ = per-language text sort-order tables; the pack says what each belongs to',
    'trscn': 'Scene: object placements and components (FlatBuffer)', 'trsot': 'Scene object template',
    'trsog': 'Scene object group', 'trenv': 'Environment / lighting settings', 'trlgt': 'Light settings',
    'trsky': 'Sky settings', 'trcam': 'Camera settings', 'trmcl': 'Model collision', 'trpt': 'Particle',
}

MAGICS = {
    'magic:BNTX': 'bntx', 'magic:AHTB': 'tbl', 'magic:TRTX': 'trtx', 'magic:BNSH': 'bnsh', 'magic:FCPX': 'bfcpx', 'magic:FFNT': 'bffnt', 'magic:SARC': 'sarc', 'magic:FLYT': 'bflyt',
    'magic:FLAN': 'bflan', 'magic:BKHD': 'Wwise bank', 'magic:AKPK': 'Wwise package', 'magic:RIFF': 'RIFF (wav / wem)',
    'magic:FFNT': 'bffnt', 'magic:BNSH': 'bnsh', 'magic:FRES': 'bfres', 'magic:Yaz0': 'Yaz0-compressed',
    'magic:EFTB': 'Nintendo effect binary', 'magic:VFXB': 'ptcl', 'fb:BFBS': 'bfbs', 'magic:MsgS': 'msbt',
    'magic:FWAV': 'bfwav', 'magic:FSTM': 'bfstm', 'magic:OggS': 'Ogg', 'magic:HKXT': 'Havok',
}


def code(work, main_raw):
    """Functions in the program that use each extension / top folder name as a string (a reader or writer of it)."""
    os.environ['SV_MAIN'] = main_raw
    import sv_code as sc
    _, idx = sc.load(main_raw)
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
    rs = os.path.join(work, 'resniff.pkl')
    resniff = pickle.load(open(rs, 'rb')) if os.path.exists(rs) else {}
    for pi, files in sc_.items():
        for h, comp, csz, size, fmt, ss in files or []:
            info[h] = (pi, comp, csz, size, resniff.get(h, fmt))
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
        if f.startswith('bin:') or f.startswith('magic:'):
            f = MAGICS.get(f, 'raw')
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
    elif cmd == 'resniff':
        resniff(sys.argv[2], sys.argv[3])
    elif cmd == 'write':
        write(sys.argv[2], sys.argv[3], sys.argv[4])
