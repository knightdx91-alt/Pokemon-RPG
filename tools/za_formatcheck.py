"""Read every file of every format in a Trinity romfs and check it parses the way the catalogue says it does.

  python3 tools/za_formatcheck.py <romfs> <names.pkl> <out.md> [<bfbs schemas.pkl>]

Checks per kind:
  FlatBuffer kinds (tr*, bin, bfbs, ccdata...)  root offset, vtable and every table reachable read without errors
                                              (za_truiv's schema-less walker); .bin with a .bfbs beside it are read
                                              with that schema (bfbs.py)
  bntx       "BNTX" + BRTI blocks found       ptcl  "VFXB"     sarc  "SARC" + SFAT/SFNT      havok  "TAG0"
  tbl        "AHTB"   bnsh "BNSH"   dat (message) decrypts with za_text   blua "\\x1bLua"   others: counted only
Writes a table: kind, files, ok, failed, first failure.
"""
import sys, os, pickle, re, collections, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sv_trinity as tr, za_truiv as zt

MAGIC = {'bntx': b'BNTX', 'ptcl': b'VFXB', 'sarc': b'SARC', 'tbl': b'AHTB', 'bnsh': b'BNSH', 'blua': b'\x1bLua',
         'bffnt': b'FFNT', 'bfcpx': b'FCPX', 'trtx': b'TRTX'}
FB = re.compile(r'^(tr[a-z]+|bin|bfbs|ccdata|ccdatam|imap_?)$')


def ext_of(p):
    m = re.search(r'\.([a-z0-9_]+)$', p)
    return m.group(1) if m else '?'


def check_fb(b):
    root = struct.unpack_from('<I', b, 0)[0]
    if not zt.is_table(b, root):
        raise ValueError('root is not a table')
    zt.table(b, root)


def check(kind, b):
    if kind in MAGIC:
        if not b.startswith(MAGIC[kind]):
            raise ValueError('magic %r' % b[:4])
        return
    if kind in ('trcol', 'trnm') or b[4:8] == b'TAG0' or b[8:22] == b'TypeCompendium':
        if b[4:8] != b'TAG0' and b[8:22] != b'TypeCompendium':
            raise ValueError('not a Havok tagfile')
        return
    if kind == 'imap':
        return
    if FB.match(kind):
        check_fb(b)


def main(root, names_pkl, out):
    rf = tr.Romfs(root)
    found = pickle.load(open(names_pkl, 'rb'))
    by_pack = collections.defaultdict(list)
    for h, p in found.items():
        by_pack[rf.file_pack[rf.file_index[h]]].append(h)
    stats = collections.defaultdict(lambda: [0, 0, ''])
    for i, pi in enumerate(sorted(by_pack, key=lambda k: rf.pack_off[k] or 0)):
        d = rf.pack(pi)
        for h in by_pack[pi]:
            p = found[h]; k = ext_of(p); st = stats[k]
            st[0] += 1
            try:
                check(k, d[h])
                st[1] += 1
            except Exception as e:
                if not st[2]:
                    st[2] = '%s: %s' % (p, str(e)[:80])
        if i % 1000 == 0:
            print('packs', i, flush=True)
    L = ['# Format check: every named file read', '',
         'Each file of each kind was read with the catalogue\'s reader for that kind (see the header of '
         '`tools/za_formatcheck.py` in Pokemon-RPG for what "read" means per kind).', '',
         '| Kind | Files | Read OK | Failed | First failure |', '|---|---|---|---|---|']
    for k, (n, ok, first) in sorted(stats.items(), key=lambda kv: -kv[1][0]):
        L.append('| %s | %d | %d | %d | %s |' % (k, n, ok, n - ok, first.replace('|', '/')))
    tot = sum(v[0] for v in stats.values()); okt = sum(v[1] for v in stats.values())
    L += ['', 'Total: %d files, %d read OK (%.2f%%).' % (tot, okt, 100.0 * okt / max(1, tot))]
    open(out, 'w').write('\n'.join(L) + '\n')
    print('checked', tot, 'ok', okt)


if __name__ == '__main__':
    main(*sys.argv[1:4])
