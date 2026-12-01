"""Pokémon Scarlet / Violet program analysis: makes the stripped ARM64 game code (exefs `main`) readable.

The counterpart of Pokemon-Game's Ultra Moon pipeline (cro_symbols / cro_map / cro_disasm / cro_callgraph / cro_vtables).
Ultra Moon's CRO modules kept Game Freak's C++ names; Scarlet's `main` keeps 68, so names are recovered instead:

  * functions   every function's start + size, exactly, from the exception tables (.eh_frame_hdr -> FDE pc ranges)
  * relocations R_AARCH64_RELATIVE applied, so pointers in .rodata / .data (vtables, typeinfo, string tables) read right
  * calls       every BL / B into another function (call graph, callers / callees)
  * references  every ADRP + ADD / LDR pair -> the address it forms (strings, globals, float constants)
  * classes     C++ RTTI: typeinfo objects (class name, bases) and the vtables that point at them; each vtable slot
                names its function `Class::vfN` (N = slot)
  * labels      the strings each function uses (Class::Method names in log / assert text, data file paths, setting
                names) as hints

Usage (the program stays outside the repo, e.g. /tmp/svx/main.raw from `hactool -t nso --uncompressed`):
  python3 tools/sv_code.py index <main.raw> [out_dir]      build the index (cache next to main.raw) + the tables in out_dir
  python3 tools/sv_code.py find <text>                      strings containing <text> and the functions that use them
  python3 tools/sv_code.py func <addr|name> [n]             disassembly with names, strings and call targets filled in
  python3 tools/sv_code.py callers <addr|name>              who calls it
  python3 tools/sv_code.py callees <addr|name>              what it calls
  python3 tools/sv_code.py class <text>                     classes matching <text>: bases, vtable, methods
Set SV_MAIN to the program's path (default /tmp/svx/main.raw).
"""
import os, re, sys, struct, pickle, bisect, subprocess
import numpy as np

MAIN = os.environ.get('SV_MAIN', '/tmp/svx/main.raw')


# --- loading ------------------------------------------------------------------------------------------------------------

def nso_image(path):
    """An uncompressed NSO -> (memory image, [(file_off, addr, size)] for text, rodata, data, bss size)."""
    d = open(path, 'rb').read()
    assert d[:4] == b'NSO0', 'not an uncompressed NSO (hactool -t nso --uncompressed=...)'
    segs = [struct.unpack_from('<III', d, o) for o in (0x10, 0x20, 0x30)]
    bss = struct.unpack_from('<I', d, 0x3C)[0]
    end = max(a + s for _, a, s in segs) + bss
    m = bytearray(end)
    for fo, a, s in segs:
        m[a:a + s] = d[fo:fo + s]
    return m, segs, bss


def dynamic(m):
    mod = struct.unpack_from('<I', m, 4)[0]
    assert m[mod:mod + 4] == b'MOD0'
    f = struct.unpack_from('<7i', m, mod + 4)
    info = {'dynamic': mod + f[0], 'eh_hdr': mod + f[3], 'eh_hdr_end': mod + f[4]}
    tags = {}
    o = info['dynamic']
    while True:
        t, v = struct.unpack_from('<QQ', m, o)
        o += 16
        if t == 0:
            break
        tags.setdefault(t, v)
    info['tags'] = tags
    return info


def apply_relocations(m, tags):
    """R_AARCH64_RELATIVE (1027): *where = base + addend (base 0). Returns the count and the symbol relocs (imports)."""
    rela, size = tags.get(7), tags.get(8, 0)
    n = 0
    imports = {}
    strtab, symtab = tags.get(5), tags.get(6)
    for i in range(0, size, 24):
        off, info, add = struct.unpack_from('<QQq', m, rela + i)
        typ, sym = info & 0xffffffff, info >> 32
        if typ == 1027:
            struct.pack_into('<Q', m, off, add & 0xffffffffffffffff)
            n += 1
        elif sym:
            st_name = struct.unpack_from('<I', m, symtab + sym * 24)[0]
            imports[off] = m[strtab + st_name:m.index(b'\0', strtab + st_name)].decode('latin1')
    # the jump-table relocations (DT_JMPREL / PLTRELSZ) name the imported functions too
    jr, jsz = tags.get(23), tags.get(2, 0)
    if jr:
        for i in range(0, jsz, 24):
            off, info, add = struct.unpack_from('<QQq', m, jr + i)
            sym = info >> 32
            if sym:
                st_name = struct.unpack_from('<I', m, symtab + sym * 24)[0]
                imports[off] = m[strtab + st_name:m.index(b'\0', strtab + st_name)].decode('latin1')
    return n, imports


def functions_from_eh(m, h):
    """.eh_frame_hdr (version 1, table datarel sdata4) -> sorted [(start, size)] from each FDE's pc range."""
    assert m[h] == 1
    cnt = struct.unpack_from('<I', m, h + 8)[0]
    out = []
    for i in range(cnt):
        a, fde = struct.unpack_from('<ii', m, h + 12 + 8 * i)
        fa = h + fde
        pcb = fa + 8 + struct.unpack_from('<i', m, fa + 8)[0]
        rng = struct.unpack_from('<I', m, fa + 12)[0]
        out.append((pcb, rng))
    out.sort()
    return out


def strings_in(m, lo, hi, minlen=4):
    """NUL-terminated printable (UTF-8 allowed) strings in [lo, hi) -> {addr: text}."""
    out = {}
    for mt in re.finditer(rb'[\x20-\x7e\x80-\xff\t\n]{%d,}\x00' % minlen, bytes(m[lo:hi])):
        s = mt.group()[:-1]
        try:
            t = s.decode('utf-8')
        except UnicodeDecodeError:
            continue
        if sum(c.isalnum() for c in t) < min(3, len(t)):
            continue
        out[lo + mt.start()] = t
    return out


# --- instruction scan (vectorised) --------------------------------------------------------------------------------------

def scan_text(m, text_size):
    w = np.frombuffer(bytes(m[:text_size]), '<u4').astype(np.int64)
    pc = np.arange(len(w), dtype=np.int64) * 4
    # BL (call) and B (tail call / jump)
    res = {}
    for name, op in (('bl', 0x94000000), ('b', 0x14000000)):
        sel = np.nonzero((w & 0xFC000000) == op)[0]
        imm = w[sel] & 0x3FFFFFF
        imm = np.where(imm & 0x2000000, imm - 0x4000000, imm)
        res[name] = (pc[sel], pc[sel] + imm * 4)
    # ADRP + ADD / LDR within the next 4 instructions using the same register
    sel = np.nonzero((w & 0x9F000000) == 0x90000000)[0]
    rd = w[sel] & 31
    immlo = (w[sel] >> 29) & 3
    immhi = (w[sel] >> 5) & 0x7FFFF
    imm = (immhi << 2) | immlo
    imm = np.where(imm & 0x100000, imm - 0x200000, imm)
    page = (pc[sel] & ~0xFFF) + (imm << 12)
    target = np.full(len(sel), -1, np.int64)
    kind = np.zeros(len(sel), np.int8)       # 1 address (ADD), 2 load 64, 3 load 32, 4 load float/double/quad
    dreg = np.full(len(sel), -1, np.int64)   # the register that ends up holding it
    at = np.full(len(sel), -1, np.int64)     # the instruction that completes it
    for k in range(1, 5):
        idx = np.minimum(sel + k, len(w) - 1)
        n = w[idx]
        rn = (n >> 5) & 31
        free = target < 0
        add = ((n & 0xFF800000) == 0x91000000) | ((n & 0xFF800000) == 0x91400000)
        sh = np.where((n & 0x00400000) != 0, 12, 0)
        imm12 = (n >> 10) & 0xFFF
        hit = free & add & (rn == rd)
        target = np.where(hit, page + (imm12 << sh), target); kind = np.where(hit, 1, kind)
        dreg = np.where(hit, n & 31, dreg); at = np.where(hit, pc[idx], at)
        free = target < 0
        for mask, val, scale, kd in ((0xFFC00000, 0xF9400000, 8, 2), (0xFFC00000, 0xB9400000, 4, 3),
                                     (0xFFC00000, 0xBD400000, 4, 4), (0xFFC00000, 0xFD400000, 8, 4),
                                     (0xFFC00000, 0x3DC00000, 16, 4)):
            hit = free & ((n & mask) == val) & (rn == rd)
            target = np.where(hit, page + imm12 * scale, target); kind = np.where(hit, kd, kind)
            dreg = np.where(hit, n & 31, dreg); at = np.where(hit, pc[idx], at)
            free = target < 0
    ok = target >= 0
    res['ref'] = (pc[sel][ok], target[ok], kind[ok], dreg[ok], at[ok])
    return res


# --- RTTI and vtables ---------------------------------------------------------------------------------------------------

MANGLED = re.compile(r'^(N[0-9A-Za-z_]+E|[0-9]+[A-Za-z_][0-9A-Za-z_]*(I[0-9A-Za-z_]+E)?)$')


def rtti(m, segs, strs, func_starts):
    """Itanium C++ RTTI: a typeinfo is [vtable ptr][name ptr][...]; si_class adds [base ptr]; vmi_class adds
    [flags u32][count u32][(base ptr, offset_flags) ...]. A vtable is [offset_to_top][typeinfo ptr][functions...]."""
    lo = segs[1][1]
    hi = segs[2][1] + segs[2][2]
    q = np.frombuffer(bytes(m[lo - lo % 8:hi - hi % 8]), '<u8').astype(np.int64)
    base = lo - lo % 8
    names = {a: t for a, t in strs.items() if MANGLED.match(t) and len(t) > 3}
    name_addrs = np.array(sorted(names), np.int64)
    # slots holding a pointer to a mangled name -> typeinfo at slot - 8
    hit = np.nonzero(np.isin(q, name_addrs))[0]
    tinfo = {}
    for i in hit:
        ti = base + (i - 1) * 8
        if i < 1:
            continue
        tinfo[ti] = {'name': names[int(q[i])], 'bases': []}
    ti_addrs = np.array(sorted(tinfo), np.int64)
    # bases: si (one base pointer right after the name) or vmi (flags, count, entries)
    tiset = set(int(x) for x in ti_addrs)
    for ti in list(tinfo):
        j = (ti - base) // 8 + 2
        if j < len(q) and int(q[j]) in tiset:
            tinfo[ti]['bases'].append(int(q[j]))
        elif j < len(q):
            flags_count = int(q[j])
            cnt = flags_count >> 32
            if 0 < cnt < 16:
                for e in range(cnt):
                    if j + 1 + 2 * e < len(q) and int(q[j + 1 + 2 * e]) in tiset:
                        tinfo[ti]['bases'].append(int(q[j + 1 + 2 * e]))
    # vtables: a slot pointing at a typeinfo, preceded by offset_to_top (0 or small negative), followed by code pointers
    text_end = segs[0][1] + segs[0][2]
    vt = {}
    for i in np.nonzero(np.isin(q, ti_addrs))[0]:
        if i < 1:
            continue
        top = int(q[i - 1])
        if top > 0x7fffffffffffffff:
            top -= 1 << 64
        if not (-0x10000 <= top <= 0):
            continue
        fns = []
        k = i + 1
        while k < len(q) and 0 < int(q[k]) < text_end:
            fns.append(int(q[k]))
            k += 1
        if not fns:
            continue
        ti = int(q[i])
        vt[base + (i + 1) * 8] = {'class': ti, 'offset_to_top': top, 'functions': fns}
    return tinfo, vt


def demangle(names, types=True):
    if not names:
        return {}
    p = subprocess.run(['c++filt'] + (['-t'] if types else []), input='\n'.join(names), capture_output=True, text=True)
    out = p.stdout.split('\n')
    return {a: b for a, b in zip(names, out)}


# --- the index ----------------------------------------------------------------------------------------------------------

def build(path):
    m, segs, bss = nso_image(path)
    info = dynamic(m)
    nrel, imports = apply_relocations(m, info['tags'])
    funcs = functions_from_eh(m, info['eh_hdr'])
    text_size = segs[0][2]
    # import stubs (PLT) after the last function: adrp x16; ldr x17, [x16, #off]; add x16, x16, #off; br x17. The slot
    # they load is named by its jump-table relocation, so calls into the SDK / middleware get real names.
    plt_names = {}
    a = funcs[-1][0] + funcs[-1][1]
    a = (a + 15) & ~15
    while a + 16 <= text_size:
        w0, w1, _, w3 = struct.unpack_from('<4I', m, a)
        if (w0 & 0x9F00001F) == 0x90000010 and (w1 & 0xFFC003FF) == 0xF9400211 and w3 == 0xD61F0220:
            immlo = (w0 >> 29) & 3; immhi = (w0 >> 5) & 0x7FFFF
            imm = (immhi << 2) | immlo
            if imm & 0x100000:
                imm -= 0x200000
            slot = (a & ~0xFFF) + (imm << 12) + ((w1 >> 10) & 0xFFF) * 8
            if slot in imports:
                plt_names[a] = imports[slot]
            funcs.append((a, 16))
        a += 16
    funcs.sort()
    starts = np.array([a for a, _ in funcs], np.int64)
    ro_lo, ro_hi = segs[1][1], segs[1][1] + segs[1][2]
    strs = strings_in(m, ro_lo, ro_hi)
    strs.update(strings_in(m, segs[2][1], segs[2][1] + segs[2][2]))
    sc = scan_text(m, text_size)

    def owner(pcs):
        i = np.searchsorted(starts, pcs, side='right') - 1
        return np.where(i >= 0, i, -1)

    # calls: BL anywhere, B only when it leaves the function (a tail call)
    calls = {}
    for kind in ('bl', 'b'):
        src, dst = sc[kind]
        fi = owner(src); ti = np.searchsorted(starts, dst)
        good = (ti < len(starts)) & (starts[np.minimum(ti, len(starts) - 1)] == dst)
        if kind == 'b':
            good &= (fi < 0) | (starts[np.maximum(fi, 0)] != dst)
            sizes = np.array([s for _, s in funcs], np.int64)
            inside = (fi >= 0) & (dst >= starts[np.maximum(fi, 0)]) & (dst < starts[np.maximum(fi, 0)] + sizes[np.maximum(fi, 0)])
            good &= ~inside
        for a, b, c in zip(fi[good], ti[good], src[good]):
            calls.setdefault(int(a), {}).setdefault(int(b), []).append(int(c))
    # references (addresses formed by ADRP pairs, plus pointers stored in data)
    rsrc, rdst, rkind, rreg, rat = sc['ref']
    rf = owner(rsrc)
    refs = {}
    str_users = {}
    for f, a, t, k in zip(rf, rsrc, rdst, rkind):
        t = int(t)
        if k == 1 and t in strs:
            str_users.setdefault(t, set()).add(int(f))
        refs.setdefault(int(f), []).append((int(a), t, int(k)))
    tinfo, vtables = rtti(m, segs, strs, starts)
    dem = demangle(sorted(set(v['name'] for v in tinfo.values())))
    for v in tinfo.values():
        v['pretty'] = dem.get(v['name'], v['name'])
    # names: vtable slots first (Class::vfN), primary vtables (offset 0) before secondary ones
    names = {}
    for va, v in sorted(vtables.items(), key=lambda kv: (kv[1]['offset_to_top'] != 0, kv[0])):
        cls = tinfo[v['class']]['pretty']
        for n, fa in enumerate(v['functions']):
            i = bisect.bisect_left(starts.tolist() if False else funcs, (fa, -1))
            if i < len(funcs) and funcs[i][0] == fa and fa not in names:
                names[fa] = '%s::vf%d' % (cls, n)
    # asserts: nn::diag::detail::AbortImpl(condition, function, file, line, ...) -> the function name (__FUNCTION__),
    # source file and line at each call. The name is the code's at the assert (an inlined helper's name shows up in
    # its caller), so a function takes it as its own name only when every assert in it agrees and the file is a .cpp.
    abort_stubs = {a for a, n in plt_names.items() if 'AbortImpl' in n or n.startswith('_ZN2nn4diag6detail9AbortImpl')}
    by_pc = {}
    for a, t, k, r, c in zip(rsrc, rdst, rkind, rreg, rat):
        if k == 1 and t in strs:
            by_pc[int(c)] = (int(r), int(t))
    asserts = {}
    src, dst = sc['bl']
    for c, t in zip(src[np.isin(dst, list(abort_stubs))], dst[np.isin(dst, list(abort_stubs))]):
        c = int(c)
        got = {}
        line = None
        for back in range(4, 64, 4):
            p_ = c - back
            if p_ in by_pc and by_pc[p_][0] in (1, 2) and by_pc[p_][0] not in got:
                got[by_pc[p_][0]] = strs[by_pc[p_][1]]
            w_ = struct.unpack_from('<I', m, p_)[0]
            if line is None and (w_ & 0xFFE0001F) == 0x52800003:
                line = (w_ >> 5) & 0xFFFF
            if len(got) == 2 and line is not None:
                break
        if 1 in got:
            fi = int(owner(np.array([c]))[0])
            asserts.setdefault(fi, []).append((got[1], got.get(2, ''), line))
    pd = demangle(sorted(set(plt_names.values())), types=False)
    for a, n in plt_names.items():
        names[a] = 'imp:' + pd.get(n, n)
    for fi, lst in asserts.items():
        a = funcs[fi][0]
        fnames = {x[0] for x in lst}
        files = {x[1].replace('\\', '/').rsplit('/', 1)[-1] for x in lst}
        if a not in names and len(fnames) == 1 and len(files) == 1:
            f_ = files.pop()
            if f_.endswith('.cpp') and re.fullmatch(r'[A-Za-z_][\w:~<>,]*', next(iter(fnames))):
                names[a] = '%s@%s' % (next(iter(fnames)), f_[:-4])
    idx = {'asserts': asserts, 'segs': segs, 'funcs': funcs, 'calls': calls, 'refs': refs, 'str_users': str_users, 'strings': strs,
           'tinfo': tinfo, 'vtables': vtables, 'names': names, 'imports': imports, 'relocs': nrel}
    return m, idx


def cache_path(path):
    return path + '.index.pkl'


def load(path=MAIN):
    cp = cache_path(path)
    if not os.path.exists(cp):
        sys.exit('no index yet: python3 tools/sv_code.py index ' + path)
    idx = pickle.load(open(cp, 'rb'))
    m, _, _ = nso_image(path)
    info = dynamic(m)
    apply_relocations(m, info['tags'])
    return m, idx


def fname(idx, a):
    return idx['names'].get(a) or 'sub_%x' % a


def hints(idx, fi, limit=4):
    f = idx['funcs'][fi][0]
    out = []
    for fn, fl, ln in idx.get('asserts', {}).get(fi, [])[:2]:
        h = 'assert in %s (%s:%s)' % (fn, fl.replace('\\', '/').rsplit('/', 1)[-1], ln)
        if h not in out:
            out.append(h)
    for _, t, k in idx['refs'].get(fi, []):
        if k == 1 and t in idx['strings']:
            s = idx['strings'][t].replace('\t', ' ').replace('\n', ' ')
            if s not in out:
                out.append(s)
    out.sort(key=lambda s: ('::' not in s and '/' not in s, len(s)))
    return out[:limit]


def write_tables(idx, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    funcs = idx['funcs']
    callers = {}
    for a, cs in idx['calls'].items():
        for b in cs:
            callers.setdefault(b, set()).add(a)
    with open(os.path.join(out_dir, 'functions.tsv'), 'w') as f:
        f.write('# addr\tsize\tname\tcallers\tcallees\tstrings it uses (first 4)\n')
        for i, (a, s) in enumerate(funcs):
            h = ' | '.join(x[:80] for x in hints(idx, i))
            f.write('%x\t%x\t%s\t%d\t%d\t%s\n' % (a, s, fname(idx, a), len(callers.get(i, ())), len(idx['calls'].get(i, {})), h))
    with open(os.path.join(out_dir, 'classes.tsv'), 'w') as f:
        f.write('# typeinfo\tclass\tbases\tvtable\tvirtual functions\n')
        vt_of = {}
        for va, v in idx['vtables'].items():
            if v['offset_to_top'] == 0:
                vt_of.setdefault(v['class'], (va, len(v['functions'])))
        for ti, v in sorted(idx['tinfo'].items(), key=lambda kv: kv[1]['pretty']):
            b = ', '.join(idx['tinfo'][x]['pretty'] for x in v['bases'] if x in idx['tinfo'])
            va, n = vt_of.get(ti, (0, 0))
            f.write('%x\t%s\t%s\t%x\t%d\n' % (ti, v['pretty'], b, va, n))
    with open(os.path.join(out_dir, 'strings.tsv'), 'w') as f:
        f.write('# addr\tfunctions using it\ttext\n')
        for a, t in sorted(idx['strings'].items()):
            us = idx['str_users'].get(a)
            if not us:
                continue
            f.write('%x\t%s\t%s\n' % (a, ','.join('%x' % funcs[u][0] for u in sorted(us)[:8]),
                                      t.replace('\t', ' ').replace('\n', ' ')[:200]))


def resolve(idx, s):
    if re.fullmatch(r'(0x)?[0-9a-fA-F]+', s):
        a = int(s, 16)
        i = bisect.bisect_right([f for f, _ in idx['funcs']], a) - 1
        return i
    for a, n in idx['names'].items():
        if n == s or n.endswith(s):
            return bisect.bisect_left([f for f, _ in idx['funcs']], a)
    sys.exit('not found: ' + s)


def disasm(m, idx, fi, limit=400):
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
    a, size = idx['funcs'][fi]
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    refs = {src: (t, k) for src, t, k in idx['refs'].get(fi, [])}
    starts = {f: i for i, (f, _) in enumerate(idx['funcs'])}
    print('%s  (0x%x, %d bytes)' % (fname(idx, a), a, size))
    for n, ins in enumerate(md.disasm(bytes(m[a:a + size]), a)):
        if n >= limit:
            print('  ...')
            break
        note = ''
        if ins.mnemonic in ('bl', 'b') and ins.op_str.startswith('#'):
            t = int(ins.op_str[1:], 16)
            if t in starts:
                note = fname(idx, t)
        elif ins.address in refs:
            t, k = refs[ins.address]
            if t in idx['strings']:
                note = repr(idx['strings'][t][:90])
            elif k == 4:
                note = 'const @%x' % t
            elif k == 2 and t in idx['imports']:
                note = 'import ' + idx['imports'][t]
            else:
                note = '@%x' % t
        print('  %08x  %-8s %-40s %s' % (ins.address, ins.mnemonic, ins.op_str, ('; ' + note) if note else ''))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1]
    if cmd == 'index':
        path = sys.argv[2] if len(sys.argv) > 2 else MAIN
        m, idx = build(path)
        pickle.dump(idx, open(cache_path(path), 'wb'))
        nv = sum(1 for v in idx['vtables'].values())
        print('functions %d, calls %d, refs %d, strings %d (%d used), classes %d, vtables %d, named functions %d, relocs %d'
              % (len(idx['funcs']), sum(sum(len(x) for x in c.values()) for c in idx['calls'].values()),
                 sum(len(r) for r in idx['refs'].values()), len(idx['strings']), len(idx['str_users']), len(idx['tinfo']),
                 nv, len(idx['names']), idx['relocs']))
        if len(sys.argv) > 3:
            write_tables(idx, sys.argv[3])
        return
    m, idx = load(os.environ.get('SV_MAIN', MAIN))
    if cmd == 'find':
        q = sys.argv[2]
        for a, t in sorted(idx['strings'].items()):
            if q in t:
                us = idx['str_users'].get(a, ())
                print('%x  %-60s  used by: %s' % (a, t[:60], ', '.join(fname(idx, idx['funcs'][u][0]) for u in sorted(us)[:6]) or '-'))
    elif cmd == 'func':
        disasm(m, idx, resolve(idx, sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 400)
    elif cmd in ('callers', 'callees'):
        fi = resolve(idx, sys.argv[2])
        if cmd == 'callees':
            out = idx['calls'].get(fi, {})
        else:
            out = {a: cs[fi] for a, cs in idx['calls'].items() if fi in cs}
        for i in sorted(out):
            a = idx['funcs'][i][0]
            print('%x  %-50s %s' % (a, fname(idx, a), ' | '.join(hints(idx, i, 2))))
    elif cmd == 'class':
        q = sys.argv[2]
        for ti, v in idx['tinfo'].items():
            if q in v['pretty']:
                print('%s  (typeinfo %x)  bases: %s' % (v['pretty'], ti, ', '.join(idx['tinfo'][b]['pretty'] for b in v['bases'] if b in idx['tinfo'])))
                for va, vt in idx['vtables'].items():
                    if vt['class'] == ti:
                        print('  vtable %x (offset %d): %s' % (va, vt['offset_to_top'], ' '.join('%x' % f for f in vt['functions'][:24])))


if __name__ == '__main__':
    main()
