#!/usr/bin/env python3
"""Byte-exact checkers for Trinity / Nintendo binary formats that aren't FlatBuffers (Legends Z-A, Scarlet / Violet).

Each checker parses a file, marks every byte it explains, and checks the format's own invariants (counts, sizes,
hashes, alignment). A file passes when nothing is left but zero padding. No game data here: it reads the files you
give it.

    python3 tools/binspec.py <kind> <dir of files>      e.g. binspec.py dat /tmp/za/kinds/dat
Kinds: dat, tbl (more are added as they are specified). Prints files / ok / failures and the first problems, and
the value ranges each checker collects (pass --stats).
"""
import collections
import os
import struct
import sys


class Bad(Exception):
    pass


class Bytes:
    def __init__(self, b):
        self.b = b
        self.mark = bytearray(len(b))
        self.stats = collections.defaultdict(collections.Counter)
        self.collect = None

    def take(self, o, n, what):
        if o < 0 or o + n > len(self.b):
            raise Bad('%s at 0x%x+%d runs past the end (size 0x%x)' % (what, o, n, len(self.b)))
        if self.mark.find(1, o, o + n) >= 0:
            raise Bad('%s at 0x%x overlaps another part' % (what, o))
        self.mark[o:o + n] = b'\x01' * n

    def pad(self, o, n, what):
        """Zero padding the format requires (alignment): marked as explained once checked to be zero."""
        if n <= 0:
            return
        if any(self.b[o:o + n]):
            raise Bad('%s at 0x%x not zero' % (what, o))
        self.take(o, n, what)

    def u(self, fmt, o, what):
        n = struct.calcsize('<' + fmt)
        self.take(o, n, what)
        return struct.unpack_from('<' + fmt, self.b, o)

    def stat(self, key, v, n=1):
        c = self.stats[key]
        if len(c) < 2000 or v in c:
            c[v] += n

    def leftovers(self, pad=16):
        bad, k, n = [], 0, len(self.b)
        while k < n:
            k = self.mark.find(0, k)
            if k < 0:
                break
            j = self.mark.find(1, k)
            if j < 0:
                j = n
            if any(self.b[k:j]) or (j - k >= pad and j != n):
                bad.append((k, j - k))
            k = j
        return bad


def fnv1a64(data, basis=0xCBF29CE484222325):
    h = basis
    for c in data:
        h = ((h ^ c) * 0x100000001b3) & 0xFFFFFFFFFFFFFFFF
    return h


# ------------------------------------------------------------------------------------------------------------- .dat
def check_dat(x):
    """Message text. Header: u16 section count, u16 line count, u32 section length, u32 initial key (0), u32 offset of
    the section. Section: u32 length (= header's), per line (u32 offset from the section start, u16 length in UTF-16
    units, u16 flags), then the lines' text (XOR-encrypted UTF-16, see sv_text.py), each line 4-byte aligned."""
    sections, lines, total, key0, sec = x.u('HHIII', 0, 'header')
    x.stat('sections', sections)
    x.stat('key0', key0)
    if sections != 1:
        raise Bad('sections %d' % sections)
    (slen,) = x.u('I', sec, 'section length')
    if slen != total:
        raise Bad('section length %d != header %d' % (slen, total))
    if sec + slen != len(x.b):
        raise Bad('section ends at 0x%x, file 0x%x' % (sec + slen, len(x.b)))
    if sec != 0x10:
        raise Bad('section at 0x%x' % sec)
    x.stat('lines', lines)
    prev = 4 + 8 * lines
    for n in range(lines):
        off, length, flags = x.u('IHH', sec + 4 + 8 * n, 'line entry')
        x.stat('line flags', flags)
        x.take(sec + off, 2 * length, 'line %d text' % n)
        # the last unit, decrypted, is the terminating 0
        key = (0x7C89 + n * 0x2983) & 0xFFFF
        units = struct.unpack_from('<%dH' % length, x.b, sec + off)
        out = []
        for u in units:
            out.append(u ^ key)
            key = ((key << 3) | (key >> 13)) & 0xFFFF
        if length and out[-1] != 0:
            raise Bad('line %d not 0-terminated' % n)
        if off < prev:
            raise Bad('line %d before the previous one' % n)
        # the gap after a line (2 bytes when its length is odd) is alignment; a nonzero gap is reported by leftovers
        prev = off + 2 * length


# ------------------------------------------------------------------------------------------------------------- .tbl
def check_tbl(x):
    """Message labels ("AHTB"): u32 magic, u32 count, then per entry u64 FNV-1a 64 hash of the label, u16 length
    (with the NUL), the label and a NUL. Checks every hash."""
    (magic,) = x.u('4s', 0, 'magic')
    if magic != b'AHTB':
        raise Bad('magic %r' % magic)
    (count,) = x.u('I', 4, 'count')
    p = 8
    x.stat('count', count)
    for k in range(count):
        h, n = x.u('QH', p, 'entry')
        p += 10
        x.take(p, n, 'label')
        name = x.b[p:p + n]
        if not name.endswith(b'\0'):
            raise Bad('label %d not NUL-terminated' % k)
        hs = fnv1a64(name[:-1])
        if hs != h:
            g = fnv1a64(name[:-1], 0xCBF29CE484222645)
            x.stat('hash basis', 'game freak' if g == h else 'none matched')
            if g != h:
                raise Bad('label %d hash mismatch' % k)
        else:
            x.stat('hash basis', 'standard FNV-1a 64')
        p += n
    if p != len(x.b):
        x.stat('tail bytes', len(x.b) - p)


def check_dat_sort(x):
    """Sort index (ik_message/sort/<language>/<table>_initial_to_sort.dat): u16 pairs (first, last) = the range of
    sorted entries under each initial (letter / kana row ...), in the order of the language's initials; 0xFFFF, 0xFFFF
    = no entries under that initial."""
    if len(x.b) % 4:
        raise Bad('size %d not a multiple of 4' % len(x.b))
    prev = -1
    for k in range(len(x.b) // 4):
        a, b = x.u('HH', 4 * k, 'range')
        if (a, b) == (0xFFFF, 0xFFFF):
            x.stat('empty initials', 1)
            continue
        if a > b or a <= prev:
            raise Bad('range %d (%d, %d) out of order' % (k, a, b))
        prev = b
    x.stat('initials', len(x.b) // 4)


def check_dat_grammar(x):
    """Articles (ik_message/grammar/<language>.dat): u8 sets, u8 forms; u16 offset of each set's strings; u8 table
    [sets][forms] = byte offset, inside the set's strings, of the article for each form; then the sets' strings (UTF-16,
    each NUL-terminated). English: 4 sets (the / The / a / A) x 6 forms; German 8 x 9; Japanese, Korean, Chinese: 0."""
    sets, forms = x.u('BB', 0, 'counts')
    x.stat('sets x forms', (sets, forms))
    offs = x.u('%dH' % sets, 2, 'set offsets') if sets else ()
    table = x.u('%dB' % (sets * forms), 2 + 2 * sets, 'form table') if sets else ()
    ends = list(offs[1:]) + [len(x.b)]
    for k, (o, e) in enumerate(zip(offs, ends)):
        x.take(o, e - o, 'set %d strings' % k)
        blk = x.b[o:e]
        if len(blk) % 2 or blk[-2:] != b'\0\0':
            raise Bad('set %d strings not NUL-terminated UTF-16' % k)
        starts = {0}
        for j in range(0, len(blk) - 2, 2):
            if blk[j:j + 2] == b'\0\0':
                starts.add(j + 2)
        for f in range(forms):
            if table[k * forms + f] not in starts:
                raise Bad('set %d form %d offset %d is not a string start' % (k, f, table[k * forms + f]))


def check_dat_any(x):
    """The .dat kind holds three formats; pick by content (by path when the name is known: ik_message/dat/...,
    ik_message/sort/..., ik_message/grammar/...)."""
    b = x.b
    if len(b) >= 16 and struct.unpack_from('<H', b, 0)[0] == 1 and struct.unpack_from('<I', b, 12)[0] == 0x10:
        x.stat('format', 'message')
        return check_dat(x)
    if len(b) >= 2 and (b[0], b[1]) == (0, 0) and len(b) == 2 or (len(b) > 2 and b[0] and 2 + 2 * b[0] + b[0] * b[1] ==
                                                                  struct.unpack_from('<H', b, 2)[0]):
        x.stat('format', 'grammar')
        return check_dat_grammar(x)
    x.stat('format', 'sort')
    return check_dat_sort(x)


def check_trtx(x):
    """Trinity texture wrapper around a DDS: "TRTX0010" header, one "TRTD" record (offset / size of the DDS and
    the texture's size, mips, format), then the DDS itself (standard 124-byte header + DX10 extension + data).
    Checks: offsets, the DDS size = record size, width / height / mip count agree between the record and the DDS,
    the data length = the sum of the mip levels for the block size of the DXGI format."""
    magic, hdr = x.u('8sQ', 0, 'TRTX header')
    if magic != b'TRTX0010':
        raise Bad('magic %r' % magic)
    tag, count, off1 = x.u('4sIQ', 0x10, 'TRTD record')
    z1, off2 = x.u('QQ', 0x20, 'record offsets')
    size, w, h = x.u('QII', 0x30, 'record size')
    depth, unk44, arr, fmt = x.u('4I', 0x40, 'record dims')
    mips, unk54, pitch, z5c = x.u('4I', 0x50, 'record mips')
    off3, z68 = x.u('QQ', 0x60, 'record data offset')
    for k, v in (('header size', hdr), ('count', count), ('off1', off1), ('off2', off2), ('off3', off3),
                 ('depth', depth), ('unk44', unk44), ('array', arr), ('format', fmt), ('unk54', unk54),
                 ('pitch', pitch), ('zeros', (z1, z5c, z68))):
        x.stat(k, v)
    if tag != b'TRTD' or count != 1 or not (hdr == off1 == off2 == off3 == 0x70):
        raise Bad('record header')
    if 0x70 + size != len(x.b):
        raise Bad('DDS size %d, file %d' % (size, len(x.b)))
    d = 0x70
    dm, dsize, flags, dh, dw, dpitch, ddepth, dmips = x.u('4s7I', d, 'DDS header')
    x.take(d + 32, 44, 'DDS reserved')
    pf = x.u('2I4s5I', d + 76, 'DDS pixel format')
    caps = x.u('5I', d + 108, 'DDS caps')
    dx = x.u('5I', d + 128, 'DX10 header')
    if dm != b'DDS ' or dsize != 124 or pf[2] != b'DX10':
        raise Bad('DDS header')
    if (dw, dh, dmips) != (w, h, mips):
        raise Bad('size / mips differ between TRTD and DDS')
    bc = {70: 8, 71: 8, 72: 8, 73: 16, 74: 16, 75: 16, 76: 16, 77: 16, 78: 16, 79: 8, 80: 8, 81: 8, 82: 16, 83: 16,
          84: 16, 94: 16, 95: 16, 96: 16, 97: 16, 98: 16, 99: 16}
    bs = bc.get(dx[0])
    if bs is None:
        raise Bad('DXGI format %d not handled' % dx[0])
    data = sum(max(1, ((w >> i) + 3) // 4) * max(1, ((h >> i) + 3) // 4) * bs for i in range(mips))
    x.take(d + 148, data, 'DDS data')
    x.stat('dxgi format', dx[0])
    x.stat('size', (w, h, mips))


def check_imap(x):
    """AI influence map (.imap): four sections, each a 64-byte header (u32 header size 0x40, u32 data size, then
    section fields, zero-padded) followed by its data. 0 version (u32 3), 1 flags (u32), 2 grid (u16 cell size 8,
    s16 x0, s16 z0 in cells, u16 width, u16 height, u16 kind: 3 = 2-byte cells, 2 = 3-byte cells (1 file), 4 = no cells stored; data =
    width x height cells, padded to 4 bytes), 3 records (u32 record size 24, u32 count; data = count x 24 bytes). Checks the sections tile the file,
    the header padding is zero and the data sizes match."""
    o = 0
    for k in range(4):
        hs, ds = x.u('II', o, 'section %d header' % k)
        if hs != 0x40:
            raise Bad('section %d header size %d' % (k, hs))
        if k == 0:
            (ver,) = x.u('I', o + 8, 'version')
            x.stat('version', ver)
        elif k == 1:
            (flags,) = x.u('I', o + 8, 'flags')
            x.stat('flags', flags)
        elif k == 2:
            cell, x0, z0, w, h, kind = x.u('Hhh3H', o + 8, 'grid')
            x.stat('cell size', cell)
            x.stat('grid kind, data', (kind, 'cells' if ds else 'none'))
            per = {3: 2, 2: 3}.get(kind, 0)
            if ds not in (0, (w * h * per + 3) // 4 * 4) or (ds == 0) != (kind == 4):
                raise Bad('grid %dx%d kind %d, data %d' % (w, h, kind, ds))
        else:
            rs, n = x.u('II', o + 8, 'records')
            if rs != 24 or ds != n * rs:
                raise Bad('records %d x %d, data %d' % (n, rs, ds))
            x.stat('records', min(n, 1000) // 100 * 100)
        hdr_used = {0: 12, 1: 12, 2: 20, 3: 16}[k]
        x.take(o + hdr_used, 0x40 - hdr_used, 'section %d header padding' % k)
        if any(x.b[o + hdr_used:o + 0x40]):
            raise Bad('section %d header padding not zero' % k)
        x.take(o + 0x40, ds, 'section %d data' % k)
        o += 0x40 + ds
    if o != len(x.b):
        raise Bad('sections end at 0x%x, file 0x%x' % (o, len(x.b)))


# ------------------------------------------------------------------------------------------------- Havok tagfiles
def hk_vint(b, o):
    """Havok's packed integer: 0xxxxxxx = 1 byte; 10xxxxxx = 2 bytes (14 bits); 110xxxxx = 3 bytes (21 bits);
    11100xxx = 4 bytes (27 bits); 11101xxx = 5 bytes (35 bits); 11110xxx = 9 bytes, big-endian."""
    c = b[o]
    if not c & 0x80:
        return c, o + 1
    t = c >> 3
    if 0x10 <= t <= 0x17:
        return ((c << 8) | b[o + 1]) & 0x3FFF, o + 2
    if 0x18 <= t <= 0x1B:
        return ((c << 16) | (b[o + 1] << 8) | b[o + 2]) & 0x1FFFFF, o + 3
    if t == 0x1C:
        return ((c << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]) & 0x7FFFFFF, o + 4
    if t == 0x1D:
        return ((c & 7) << 32) | struct.unpack_from('>I', b, o + 1)[0], o + 5
    if t == 0x1E:
        return struct.unpack_from('>Q', b, o + 1)[0] & 0x7FFFFFFFFFFFFFFF, o + 9 - 1 + 1 if False else o + 9
    raise Bad('packed int 0x%x at 0x%x' % (c, o))


def hk_sections(x, o, end, what):
    """A tagfile section list: u32 big-endian (2 flag bits << 30 | size including this 8-byte header), 4-char tag."""
    out = []
    while o < end:
        (sz,) = struct.unpack_from('>I', x.b, o)
        tag = x.b[o + 4:o + 8].decode('latin1')
        size = sz & 0x3FFFFFFF
        x.take(o, 8, 'section header')
        x.stat('section', (what, tag, sz >> 30))
        if size < 8 or o + size > end:
            raise Bad('section %s at 0x%x size %d' % (tag, o, size))
        out.append((tag, o + 8, o + size))
        o += size
    if o != end:
        raise Bad('sections overrun')
    return out


def hk_types(x, secs):
    """Decode TST1 / FST1 (NUL-separated strings), TNA1 (type names + template parameters) and TBDY (type bodies);
    every one must end exactly at its section's end. Returns {type index: (name, size, members)}."""
    b = x.b
    s, e = secs['TST1']
    x.take(s, e - s, 'TST1')
    tst = b[s:e].split(b'\0')
    s, e = secs['FST1']
    x.take(s, e - s, 'FST1')
    fst = b[s:e].split(b'\0')
    s, e = secs['TNA1']
    o = s
    n, o = hk_vint(b, o)
    names = [None]
    for i in range(1, n):
        ni, o = hk_vint(b, o)
        nt, o = hk_vint(b, o)
        for _ in range(nt):
            _, o = hk_vint(b, o)
            _, o = hk_vint(b, o)
        names.append(tst[ni].decode('latin1') if ni < len(tst) else '?')
    if any(b[o:e]):
        raise Bad('TNA1 has data after its last type')
    x.take(s, e - s, 'TNA1')
    s, e = secs['TBDY']
    o = s
    types = {}
    while o < e:
        ti, o = hk_vint(b, o)
        if ti == 0:
            continue
        par, o = hk_vint(b, o)
        fl, o = hk_vint(b, o)
        sub = size = 0
        mem = []
        if fl & 1:
            sub, o = hk_vint(b, o)
        if fl & 2 and (sub & 0xF) >= 6:
            _, o = hk_vint(b, o)
        if fl & 4:
            _, o = hk_vint(b, o)
        if fl & 8:
            size, o = hk_vint(b, o)
            _, o = hk_vint(b, o)
        if fl & 16:
            _, o = hk_vint(b, o)
        if fl & 32:
            nm, o = hk_vint(b, o)
            if nm >> 16:
                x.stat('member count high bits by type', (names[ti] if ti < len(names) else '?', nm >> 16, nm & 0xFFFF))
            for _ in range(nm & 0xFFFF):
                a, o = hk_vint(b, o)
                mf, o = hk_vint(b, o)
                if mf & 0x80:                       # one more packed int (3, 4 or 15 seen); meaning not known
                    ex, o = hk_vint(b, o)
                    x.stat('member extra', ex)
                    x.stat('member extra by member', (names[ti] if ti < len(names) else '?', fst[a].decode('latin1') if a < len(fst) else '?', ex))
                off, o = hk_vint(b, o)
                t, o = hk_vint(b, o)
                mem.append((a, mf, off, t))
        if fl & 64:
            ni, o = hk_vint(b, o)
            for _ in range(ni):
                _, o = hk_vint(b, o)
                _, o = hk_vint(b, o)
        if fl & 128:
            _, o = hk_vint(b, o)
        if fl & ~0xFF:
            x.stat('TBDY unknown flag bits', fl & ~0xFF)
        types[ti] = (names[ti] if ti < len(names) else '?', size, mem, par)
        if x.collect is not None:
            x.collect.append({'name': names[ti] if ti < len(names) else '?', 'parent': names[par] if 0 < par < len(names) else '',
                              'flags': fl, 'format': sub, 'size': size,
                              'members': [(fst[a].decode('latin1') if a < len(fst) else '?', mf, off,
                                           names[t] if t < len(names) else '?') for a, mf, off, t in mem]})
        x.stat('type', names[ti] if ti < len(names) else '?')
    if o != e:
        raise Bad('TBDY overrun')
    x.take(s, e - s, 'TBDY')
    return types


def hk_size(types, t, depth=0):
    """Byte size of a type: its own, else its parent's (typedefs like hkUint32 have only a parent)."""
    while t in types and depth < 20:
        nm, size, mem, par = types[t]
        if size:
            return size
        t = par
        depth += 1
    return 0


def check_tagfile(x, o, end, compendium=None):
    secs = {}
    for tag, s, e in hk_sections(x, o, end, 'top'):
        secs[tag] = (s, e)
        if tag in ('TYPE', 'INDX'):
            for t2, s2, e2 in hk_sections(x, s, e, tag):
                secs[t2] = (s2, e2)
    b = x.b
    types = compendium
    if 'SDKV' in secs:
        s, e = secs['SDKV']
        x.take(s, e - s, 'SDKV')
        x.stat('sdk version', b[s:e].decode('latin1'))
    if 'TCID' in secs:
        s, e = secs['TCID']
        x.take(s, e - s, 'TCID')
        x.stat('TCID ids', (e - s) // 8)
    if 'TCRF' in secs:
        s, e = secs['TCRF']
        x.take(s, e - s, 'TCRF')
    if 'TBDY' in secs:
        types = hk_types(x, secs)
    for tag in ('TPTR', 'TPAD'):
        if tag in secs:
            s, e = secs[tag]
            if any(b[s:e]):
                raise Bad(tag + ' not zero')
            x.take(s, e - s, tag)
    if 'THSH' in secs:
        s, e = secs['THSH']
        n, q = hk_vint(b, s)
        for _ in range(n):
            _, q = hk_vint(b, q)
            q += 4
        if q > e or any(b[q:e]):
            raise Bad('THSH overrun')
        x.take(s, e - s, 'THSH')
    if 'DATA' in secs:
        ds, de = secs['DATA']
        cov = bytearray(de - ds)
        if 'ITEM' in secs:
            s, e = secs['ITEM']
            if (e - s) % 12:
                raise Bad('ITEM size')
            x.take(s, e - s, 'ITEM')
            for k in range(1, (e - s) // 12):
                ft, off, cnt = struct.unpack_from('<3I', b, s + 12 * k)
                t, kind = ft & 0xFFFFFF, ft >> 24
                x.stat('item kind', kind)
                size = hk_size(types or {}, t) * cnt
                if off + size > de - ds:
                    raise Bad('item %d runs past DATA' % k)
                cov[off:off + size] = b'\x01' * size
        if 'PTCH' in secs:
            s, e = secs['PTCH']
            q = s
            while q < e:
                t, n = struct.unpack_from('<2I', b, q)
                offs = struct.unpack_from('<%dI' % n, b, q + 8)
                if any(v >= de - ds for v in offs):
                    raise Bad('patch outside DATA')
                q += 8 + 4 * n
            if q != e:
                raise Bad('PTCH overrun')
            x.take(s, e - s, 'PTCH')
        x.take(ds, de - ds, 'DATA')
        tot = de - ds
        x.stat('DATA bytes', 'total')
        x.stats['DATA coverage']['items'] += cov.count(1)
        x.stats['DATA coverage']['all'] += tot
        nz = sum(1 for i in range(tot) if not cov[i] and b[ds + i])
        x.stats['DATA coverage']['uncovered non-zero'] += nz
    return types


def check_havok(x):
    """Havok 2022 ("20220200") tagfiles: .trcol / .hkx / unnamed "havok" (a TAG0 tree), and .trnm (a list of named
    blobs: u32 count, then per blob u32 name length, name, u32 size, blob; blob 0 "TypeCompendium" is a TCM0 holding the
    types the other TAG0 blobs refer to through TCRF)."""
    b = x.b
    if b[4:8] in (b'TAG0', b'TCM0'):
        (sz,) = struct.unpack_from('>I', b, 0)
        if (sz & 0x3FFFFFFF) != len(b):
            raise Bad('TAG0 size')
        x.take(0, 8, 'TAG0 header')
        check_tagfile(x, 8, len(b))
        return
    (n,) = x.u('I', 0, 'blob count')
    o = 4
    comp = None
    for k in range(n):
        (ln,) = x.u('I', o, 'name length')
        x.take(o + 4, ln, 'name')
        name = b[o + 4:o + 4 + ln].decode('latin1')
        o += 4 + ln
        (size,) = x.u('I', o, 'blob size')
        o += 4
        tag = b[o + 4:o + 8]
        x.take(o, 8, tag.decode('latin1') + ' header')
        x.stat('blob', (k, name, tag.decode('latin1')))
        t = check_tagfile(x, o + 8, o + size, comp)
        if tag == b'TCM0':
            comp = t
        o += size
    if o != len(b):
        raise Bad('blobs end at 0x%x' % o)


# ------------------------------------------------------------------------------------------------------------ BNTX
def check_bntx(x):
    """Nintendo Switch texture container (BNTX, version 4.1). Marks and checks: the 0x20 header, the "NX  " block with
    its memory-pool area, the texture-info pointer array, _STR (string pool), _DIC (radix-tree dictionary of texture
    names), every BRTI (texture info: size, format, mips, layout, its pointer slots and mip-offset array), BRTD (pixel
    data: each texture's bytes = its image size at its first mip offset) and _RLT (relocation table)."""
    b = x.b
    magic, z0, ver, bom, align, asz, fname, flags, first, rlt, size = x.u('4sIIHBBIHHII', 0, 'header')
    x.stat('version', hex(ver))
    if magic != b'BNTX' or bom != 0xFEFF or size != len(b):
        raise Bad('header')
    tag, count, info, brtd, dic, pool, poolptr, poolbase, z1 = x.u('4sIQQQQQII', 0x20, 'NX block')
    if tag != b'NX  ':
        raise Bad('NX tag')
    x.stat('textures', count)
    # memory pool: zero bytes from pool to the info pointer array (a GPU memory-pool object filled at run time)
    x.pad(pool, info - pool, 'memory pool')
    infos = x.u('%dQ' % count, info, 'info pointers')
    # _STR
    st = first
    tag, nxt, bsz, z2, scount = x.u('4sIIII', st, '_STR header')
    if tag != b'_STR':
        raise Bad('_STR')
    o = st + 0x14
    for k in range(scount + 1):                       # an empty string first, then the names
        (ln,) = x.u('H', o, 'string length')
        x.take(o + 2, ln + 1, 'string')
        o = (o + 2 + ln + 1 + 1) // 2 * 2
    # _DIC
    tag, dcount = x.u('4sI', dic, '_DIC header')
    if tag != b'_DIC':
        raise Bad('_DIC')
    for k in range(dcount + 1):
        x.u('iHHQ', dic + 8 + 16 * k, 'dictionary node')
    datas = []
    mipslots = []
    for p in infos:
        tag, nxt, bsz, z4 = x.u('4sIII', p, 'BRTI header')
        if tag != b'BRTI':
            raise Bad('BRTI')
        (fl, dim, tile, swz, mips, samples, rsv, fmt, acc, w, h, d, arr, lay1, lay2) = x.u('BBHHHHHIIiiiiII', p + 0x10, 'BRTI fields')
        x.take(p + 0x3C, 20, 'BRTI reserved')
        if any(b[p + 0x3C:p + 0x50]):
            raise Bad('BRTI reserved not zero')
        isz, ali, comp, tdim = x.u('IIII', p + 0x50, 'BRTI size')
        name, parent, mipp, udata, tex, view, udesc, udic = x.u('8Q', p + 0x60, 'BRTI pointers')
        x.stat('format', hex(fmt))
        x.stat('dim', dim)
        x.stat('mips', mips)
        x.stat('tile mode', tile)
        if parent != 0x20:
            raise Bad('BRTI parent')
        for q, n in ((tex, 0x100), (view, 0x100)):
            x.take(q, n, 'BRTI run-time slot')
            if any(b[q:q + n]):
                raise Bad('run-time slot not zero')
        moffs = x.u('%dQ' % mips, mipp, 'mip offsets')
        mipslots.extend(mipp + 8 * i for i in range(mips))
        datas.append((moffs[0], isz))
        if any(moffs[i] < moffs[i - 1] for i in range(1, mips)):
            raise Bad('mip offsets out of order')
    # zero padding from the end of the last structure before BRTD so that the pixel data starts aligned
    k = x.mark.rfind(1, 0, brtd) + 1
    x.pad(k, brtd - k, 'padding before BRTD')
    tag, z5, dsz = x.u('4sIQ', brtd, 'BRTD header')
    if tag != b'BRTD':
        raise Bad('BRTD')
    for off, isz in datas:
        if not brtd + 0x10 <= off and off + isz <= brtd + dsz:
            raise Bad('texture data outside BRTD')
        x.take(off, isz, 'texture data')
    # gaps between textures inside BRTD and up to _RLT: alignment padding
    k = brtd + 0x10
    for off, isz in sorted(datas):
        x.pad(k, off - k, 'BRTD alignment')
        k = off + isz
    x.pad(k, rlt - k, 'padding before _RLT')
    # _RLT
    tag, self_, nsec, z6 = x.u('4sIII', rlt, '_RLT header')
    if tag != b'_RLT' or self_ != rlt:
        raise Bad('_RLT')
    nent = 0
    for k in range(nsec):
        ptr, off, sz, idx, cnt = x.u('QIIII', rlt + 0x10 + 0x18 * k, 'RLT section')
        nent += cnt
    slots = set()
    for k in range(nent):
        eo, sc, oc, pc = x.u('IHBB', rlt + 0x10 + 0x18 * nsec + 8 * k, 'RLT entry')
        for j in range(sc):
            base = eo + j * (oc + pc) * 8
            for i in range(oc):
                slots.add(base + 8 * i)
    # replay: the relocated slots must be exactly the pointer fields read above
    known = {0x28, 0x30, 0x38, 0x40} | {info + 8 * i for i in range(count)}
    known |= {dic + 8 + 16 * k + 8 for k in range(dcount + 1)}
    for p in infos:
        known |= {p + 0x60 + 8 * i for i in range(8)}
    known |= set(mipslots)
    for sl in slots:
        v = struct.unpack_from('<Q', b, sl)[0]
        if v >= len(b):
            raise Bad('relocated pointer outside the file')
    extra, missing = slots - known, {k for k in known - slots if struct.unpack_from('<Q', b, k)[0]}
    if extra or missing:
        raise Bad('relocation replay: %d slots not read as pointers, %d non-zero pointers not relocated (%s %s)'
                  % (len(extra), len(missing), sorted(hex(e) for e in extra)[:4], sorted(hex(e) for e in missing)[:4]))
    x.stat('relocations replayed', 1)
    x.stat('bytes', 'ok')


# --------------------------------------------------------------------------------------------------------- Lua 5.4
def check_blua(x):
    """Lua 5.4 precompiled chunk (luac format 0): header (signature, version 0x54, LUAC_DATA, instruction / integer /
    number sizes, LUAC_INT 0x5678, LUAC_NUM 370.5), upvalue count, then the main function: source, line range, params,
    vararg, stack size, code, constants, upvalues, nested functions and debug info, recursively. Sizes are Lua's
    varints (7 bits per byte, most significant first, last byte has bit 7 set)."""
    b = x.b
    sig, ver, fmt, data, si, sint, snum, lint, lnum, nup = x.u('4sBB6sBBBqdB', 0, 'header')
    if sig != b'\x1bLua' or ver != 0x54 or data != b'\x19\x93\r\n\x1a\n' or lint != 0x5678 or lnum != 370.5:
        raise Bad('Lua header')
    x.stat('sizes', (si, sint, snum))
    o = [struct.calcsize('<4sBB6sBBBqdB')]

    def vint():
        v = 0
        while True:
            c = b[o[0]]
            x.take(o[0], 1, 'varint')
            o[0] += 1
            v = (v << 7) | (c & 0x7F)
            if c & 0x80:
                return v

    def byte():
        x.take(o[0], 1, 'byte')
        o[0] += 1
        return b[o[0] - 1]

    def string():
        n = vint()
        if n:
            x.take(o[0], n - 1, 'string')
            o[0] += n - 1
        return n

    def function(depth):
        if depth > 200:
            raise Bad('nesting')
        string()                      # source
        vint(); vint()                # line defined, last line defined
        byte(); byte(); byte()        # params, is_vararg, max stack size
        n = vint()
        x.take(o[0], 4 * n, 'code')
        o[0] += 4 * n
        x.stats['instructions']['total'] += n
        for _ in range(vint()):       # constants
            t = byte()
            if t in (0x03, 0x13):     # float / integer
                x.take(o[0], 8, 'number')
                o[0] += 8
            elif t in (0x04, 0x14):   # short / long string
                string()
            elif t not in (0x00, 0x01, 0x11):
                raise Bad('constant type 0x%x' % t)
            x.stat('constant type', t)
        for _ in range(vint()):       # upvalues: in stack, index, kind
            byte(); byte(); byte()
        for _ in range(vint()):       # nested functions
            function(depth + 1)
        n = vint()                    # line info (one signed byte per instruction)
        x.take(o[0], n, 'line info')
        o[0] += n
        for _ in range(vint()):       # absolute line info
            vint(); vint()
        for _ in range(vint()):       # local variables
            string(); vint(); vint()
        for _ in range(vint()):       # upvalue names
            string()
        x.stats['functions']['total'] += 1
    function(0)
    if o[0] != len(b):
        raise Bad('chunk ends at 0x%x of 0x%x' % (o[0], len(b)))


# ------------------------------------------------------------------------------------------------------------ SARC
def sarc_hash(name, key):
    h = 0
    for c in name:
        h = (h * key + (c if c < 0x80 else c - 0x100)) & 0xFFFFFFFF
    return h


def check_sarc(x):
    """SARC archive (the UI .arc files and the unnamed SARCs): header, SFAT (one 16-byte node per file, sorted by name
    hash), SFNT (names), file data. Checks every name hash, name offset, data range and that gaps between files are zero
    padding; embedded files with a known checker (BNTX) are checked too. Counts embedded files by their magic."""
    b = x.b
    magic, hsz, bom, size, data, ver, rsv = x.u('4sHHIIHH', 0, 'SARC header')
    if magic != b'SARC' or hsz != 0x14 or bom != 0xFEFF or size != len(b):
        raise Bad('SARC header')
    tag, fsz, n, key = x.u('4sHHI', 0x14, 'SFAT header')
    if tag != b'SFAT':
        raise Bad('SFAT')
    nodes = [x.u('IIII', 0x20 + 16 * k, 'SFAT node') for k in range(n)]
    nt = 0x20 + 16 * n
    tag, nsz, z = x.u('4sHH', nt, 'SFNT header')
    if tag != b'SFNT':
        raise Bad('SFNT')
    names_start = nt + 8
    prev = -1
    ranges = []
    for h, attr, s0, e0 in nodes:
        if h < prev:
            raise Bad('SFAT not sorted by hash')
        prev = h
        if attr >> 24 == 1:
            no = names_start + (attr & 0xFFFFFF) * 4
            end = b.index(b'\0', no)
            name = b[no:end]
            x.take(no, end - no + 1, 'name')
            if sarc_hash(name, key) != h:
                raise Bad('name hash')
            k = end + 1
            k2 = (k + 3) // 4 * 4
            if any(b[k:k2]):
                raise Bad('name padding')
            x.take(k, k2 - k, 'name padding')
            ext = name.rsplit(b'.', 1)[-1].decode('latin1') if b'.' in name else ''
            x.stat('file extension', ext)
        else:
            ext = ''
        ranges.append((data + s0, data + e0, ext))
    k = x.mark.rfind(1, 0, data) + 1
    x.pad(k, data - k, 'padding before data')
    k = data
    for s0, e0, ext in sorted(ranges):
        x.pad(k, s0 - k, 'padding between files')
        if e0 > len(b) or s0 > e0:
            raise Bad('file range')
        sub = b[s0:e0]
        x.stat('file magic', sub[:4].decode('latin1') if sub[:4].isalnum() or sub[:4] in (b'FLYT', b'FLAN', b'BNTX', b'BNSH') else 'other')
        if sub[:4] == b'BNTX':
            y = Bytes(sub)
            check_bntx(y)
            if y.leftovers():
                raise Bad('embedded BNTX has unexplained bytes')
            x.stat('embedded BNTX checked', 1)
        elif ext == 'bushvt':
            y = Bytes(sub)
            check_bushvt(y)
            x.stat('embedded bushvt checked', 1)
        elif sub[:4] in (b'FLYT', b'FLAN', b'BNSH'):
            y = Bytes(sub)
            {b'FLYT': check_bflyt, b'FLAN': check_bflan, b'BNSH': check_bnsh}[sub[:4]](y)
            if y.leftovers():
                raise Bad('embedded %s has unexplained bytes' % sub[:4].decode())
            x.stat('embedded %s checked' % sub[:4].decode(), 1)
        elif sub[:4] == b'FCPX':
            y = Bytes(sub)
            check_bfcpx(y)
            if y.leftovers():
                raise Bad('embedded FCPX has unexplained bytes')
            x.stat('embedded FCPX checked', 1)
        elif sub[:4] == b'SARC':
            y = Bytes(sub)
            check_sarc(y)
            if y.leftovers():
                raise Bad('embedded SARC has unexplained bytes')
            for k2, v2 in y.stats.items():
                for vv, nn in v2.items():
                    x.stat('inner ' + k2, vv, nn)
            x.stat('embedded SARC checked', 1)
        x.take(s0, e0 - s0, 'file data')
        k = max(k, e0)
    x.pad(k, len(b) - k, 'padding at the end')


# ----------------------------------------------------------------------------------------------------------- bfcpx
def check_bfcpx(x):
    """FCPX v9 complex-font description: a tree of nodes, every node offset relative to the node that holds it.
    Node 0 = bitmap font (name, char ranges), 1 = scalable font (size, faces, each face: name, settings, char ranges),
    2 = pair (first, second; the first is tried before the second). Strings NUL-terminated, 4-aligned."""
    b = x.b
    magic, bom, hs, ver, size, one, root = x.u('4sHHIIII', 0, 'header')
    if magic != b'FCPX' or bom != 0xFEFF or hs != 0x14 or size != len(b):
        raise Bad('FCPX header')
    x.stat('version', '%#x' % ver)
    x.stat('header u32 at 0x10', one)
    seen = set()

    def name(o):
        if o in seen:
            return
        seen.add(o)
        e = b.index(b'\0', o)
        x.take(o, e - o + 1, 'name')
        k = (e + 4) // 4 * 4
        x.pad(e + 1, min(k, len(b)) - e - 1, 'name padding')
        x.stat('font file extension', b[o:e].rsplit(b'.', 1)[-1].decode('latin1'))

    def ranges(base, n, off):
        if n > 16:
            raise Bad('more than 16 ranges (the loader copies 16)')
        for i in range(n):
            a, z = x.u('II', base + off + 8 * i, 'char range')
            if a > z:
                raise Bad('range')
        x.stat('range count', n)

    def node(o, depth):
        t = x.u('I', o, 'node type')[0]
        x.stat('node type', t)
        if t == 2:
            f, s2 = x.u('II', o + 4, 'pair offsets')
            node(o + f, depth + 1)
            node(o + s2, depth + 1)
        elif t == 0:
            no, n, ro = x.u('III', o + 4, 'bitmap font')
            name(o + no)
            ranges(o, n, ro)
        elif t == 1:
            sz, u2, n, fo, alt, r5, r6, r7 = x.u('fIIIHHII', o + 4, 'scalable font')
            x.stat('scalable size', sz)
            x.stat('scalable u32 at +8', u2)
            x.stat('scalable u16 at +0x14', alt)
            if r5 or r6 or r7:
                raise Bad('scalable reserved not zero')
            for i in range(n):
                fa = o + fo + 0x28 * i
                (w0, w1, w2, no, bw, fl, s12, f14, h18, h1a, h1c, h1e, rn, ro) = x.u('fffIBBhfHHHHII', fa, 'face')
                for k, v in (('face +0x00', w0), ('face +0x04', w1), ('face +0x08', w2), ('face u8 +0x10', bw),
                             ('face flags +0x11', fl), ('face s16 +0x12', s12), ('face +0x14', f14),
                             ('face u16 +0x18', h18), ('face u16 +0x1a', h1a), ('face u16 +0x1c', h1c),
                             ('face u16 +0x1e', h1e)):
                    x.stat(k, round(v, 4) if isinstance(v, float) else v)
                name(o + no)
                ranges(o, rn, ro)
        else:
            raise Bad('node type %d' % t)
    node(0x14 + root, 0)


# ----------------------------------------------------------------------------------------------------------- bffnt
def check_bffnt(x):
    """FFNT v4 bitmap font: header + blocks (FINF, TGLP with its BNTX glyph sheets, CWDH width runs, CMAP code maps,
    optional KRNG kerning). Every in-file pointer (FINF -> TGLP/CWDH/CMAP, the CWDH and CMAP chains) points 8 bytes into
    its block and is checked; the sheet BNTX is checked with the BNTX checker."""
    b = x.b
    magic, bom, hs, ver, size, nb, z = x.u('4sHHIIHH', 0, 'header')
    if magic != b'FFNT' or bom != 0xFEFF or hs != 0x14 or size != len(b) or z:
        raise Bad('FFNT header')
    x.stat('version', '%#x' % ver)
    blocks = {}
    o = hs
    for i in range(nb):
        tag, sz = x.u('4sI', o, 'block header')
        blocks.setdefault(tag, []).append(o)
        tg = tag.decode('latin1')
        x.stat('block', tg)
        if tag == b'FINF':
            (ft, h, w, asc, lf, alt, dl, dgw, dcw, enc, tg_, cw_, cm_) = x.u('BBBBHHbBBBIII', o + 8, 'FINF')
            x.stat('font type', ft)
            x.stat('encoding', enc)
            finf = (tg_, cw_, cm_)
            if sz != 0x20:
                raise Bad('FINF size')
        elif tag == b'TGLP':
            cw, ch, ns, mw, ss, base, fmt, cols, rows, sw, sh, so = x.u('BBBBIHHHHHHI', o + 8, 'TGLP')
            x.stat('sheet format', fmt)
            x.stat('sheet count', ns)
            x.pad(o + 0x28, so - o - 0x28, 'padding before the sheets')
            if so + ns * ss != o + sz:
                raise Bad('TGLP sheet size')
            y = Bytes(b[so:so + ns * ss])
            check_bntx(y)
            if y.leftovers():
                raise Bad('sheet BNTX has unexplained bytes')
            x.take(so, ns * ss, 'glyph sheets (BNTX)')
        elif tag == b'CWDH':
            first, last, nxt = x.u('HHI', o + 8, 'CWDH')
            n = last - first + 1
            x.take(o + 16, 3 * n, 'glyph widths (s8 left, u8 glyph width, u8 char width)')
            x.pad(o + 16 + 3 * n, sz - 16 - 3 * n, 'CWDH padding')
        elif tag == b'CMAP':
            cb, ce, method, z2, nxt = x.u('IIHHI', o + 8, 'CMAP')
            x.stat('cmap method', method)
            q = o + 0x18
            if method == 0:
                x.u('HH', q, 'direct: first index, pad')
                used = 4
            elif method == 1:
                n = ce - cb + 1
                x.u('%dH' % n, q, 'table indices')
                used = 2 * n
            elif method == 2:
                n = x.u('I', q, 'scan count')[0]
                for k in range(n):
                    c, ind, z3 = x.u('IHH', q + 4 + 8 * k, 'scan entry')
                    if z3:
                        raise Bad('scan pad')
                used = 4 + 8 * n
            else:
                raise Bad('cmap method')
            x.pad(q + used, o + sz - q - used, 'CMAP padding')
        elif tag == b'KRNG':
            n = x.u('I', o + 8, 'kerning first count')[0]
            base8 = o + 8
            end = base8 + 4 + 8 * n
            for k in range(n):
                c1, off = x.u('II', base8 + 4 + 8 * k, 'kerning first entry')
                m = x.u('I', base8 + off, 'kerning second count')[0]
                for j in range(m):
                    c2, kv, z4 = x.u('IhH', base8 + off + 4 + 8 * j, 'kerning pair')
                    if z4:
                        raise Bad('kerning pad')
                    x.stat('kerning value', kv)
                end = max(end, base8 + off + 4 + 8 * m)
            x.pad(end, o + sz - end, 'KRNG padding')
        else:
            raise Bad('block %r' % tag)
        o += sz
    if o != len(b):
        raise Bad('blocks do not end at the file end')
    tg_, cw_, cm_ = finf
    if tg_ - 8 not in blocks.get(b'TGLP', []) or cw_ - 8 not in blocks.get(b'CWDH', []) or cm_ - 8 not in blocks.get(b'CMAP', []):
        raise Bad('FINF pointers')
    for tag, off_at, fmt in ((b'CWDH', 12, 'I'), (b'CMAP', 0x14, 'I')):
        for bo in blocks.get(tag, []):
            nxt = struct.unpack_from('<I', b, bo + off_at)[0]
            if nxt and nxt - 8 not in blocks[tag]:
                raise Bad('%s chain' % tag.decode())


# ----------------------------------------------------------------------------------------------------------- bfotf
BFOTF_KEY = bytes.fromhex('49621806')


def check_bfotf(x):
    """Nintendo-wrapped OpenType / TrueType font (.bfotf / .bfttf): every 4 bytes XOR'd with a fixed key; word 0 =
    signature 0x7F9A0218, word 1 = big-endian size of the font that follows. The unwrapped font is checked as an
    sfnt: table directory sorted by tag, every table inside the file, every table checksum right (head with its
    checksum-adjustment word taken as 0), the whole-font checksum adjustment right, and every byte not in a table zero
    (4-byte table padding)."""
    b = x.b
    n4 = len(b) // 4 * 4
    k = (BFOTF_KEY * (n4 // 4))
    d = bytes(p ^ q for p, q in zip(b[:n4], k)) + b[n4:]
    sig, size = struct.unpack_from('>II', d, 0)
    if sig != 0x7F9A0218 or size + 8 != len(b):
        raise Bad('bfotf signature / size')
    x.take(0, 8, 'signature + size')
    f = d[8:]
    flavour, nt = struct.unpack_from('>IH', f, 0)
    x.stat('sfnt flavour', f[:4].decode('latin1') if flavour != 0x10000 else 'TrueType')
    x.take(8, 12 + 16 * nt, 'sfnt header + table directory')
    tags = []

    def csum(buf):
        buf = buf + bytes(-len(buf) % 4)
        return sum(struct.unpack('>%dI' % (len(buf) // 4), buf)) & 0xFFFFFFFF
    for i in range(nt):
        tag, cs, off, ln = struct.unpack_from('>4sIII', f, 12 + 16 * i)
        tags.append(tag)
        if off + ln > len(f):
            raise Bad('table outside the font')
        t = f[off:off + ln]
        if tag == b'head':
            t = t[:8] + b'\0\0\0\0' + t[12:]
            adj = struct.unpack_from('>I', f, off + 8)[0]
        if csum(t) != cs:
            raise Bad('checksum of %r' % tag)
        x.take(8 + off, ln, 'table')
        x.stat('table', tag.decode('latin1'))
    if tags != sorted(tags):
        raise Bad('table directory not sorted')
    # the font checksum: sum over the font with the adjustment word zeroed must give 0xB1B0AFBA - adj
    ho = [struct.unpack_from('>I', f, 12 + 16 * i + 8)[0] for i in range(nt) if tags[i] == b'head'][0]
    z = f[:ho + 8] + b'\0\0\0\0' + f[ho + 12:]
    if (0xB1B0AFBA - csum(z)) & 0xFFFFFFFF != adj:
        raise Bad('font checksum adjustment')
    m = x.mark
    k2 = 0
    while True:
        k2 = m.find(0, k2)
        if k2 < 0:
            break
        e = m.find(1, k2)
        e = len(b) if e < 0 else e
        if any(d[k2:e]):
            raise Bad('non-zero bytes outside the tables')
        x.take(k2, e - k2, 'table padding')
        k2 = e


# ------------------------------------------------------------------------------------------------------------ bnsh
def nx_relocations(x, rlt):
    """Read an nn::util relocation table (_RLT) fully; return {slot offset: pointer value} for every pointer it lists."""
    b = x.b
    tag, own, ns, z = x.u('4sIII', rlt, '_RLT header')
    if tag != b'_RLT' or own != rlt or z:
        raise Bad('_RLT')
    secs = [x.u('QIIII', rlt + 16 + 24 * i, '_RLT section') for i in range(ns)]
    eo = rlt + 16 + 24 * ns
    ne = sum(s_[4] for s_ in secs)
    P = {}
    for (pp, so, sz, fe, n) in secs:
        if pp:
            raise Bad('_RLT section pointer')
        for e in range(fe, fe + n):
            off, sc, oc, pc = x.u('IHBB', eo + 8 * e, '_RLT entry')
            for k in range(sc):
                base = off + k * (oc + pc) * 8
                for j in range(oc):
                    v = struct.unpack_from('<Q', b, base + 8 * j)[0]
                    if not so <= v <= so + sz:
                        raise Bad('relocated pointer outside its section')
                    P[base + 8 * j] = v
    if eo + 8 * ne != len(b):
        raise Bad('_RLT does not end the file')
    return P, secs


def check_bnsh(x):
    """BNSH (nn::gfx shader container, NVN). Header like BNTX; block grsc = the container; variations -> programs ->
    per-stage code records -> NVN control sections and GPU code in the memory pool; _STR; _RLT. The relocation table is
    replayed: every pointer read below must be a slot it lists, and every slot it lists must be read below."""
    b = x.b
    (magic, z0, ver, bom, align, asz, name, flags, first, rlt, size) = x.u('4sIIHBBIHHII', 0, 'header')
    if magic != b'BNSH' or z0 or bom != 0xFEFF or size != len(b) or first != 0x60:
        raise Bad('BNSH header')
    x.stat('version', '%#x' % ver)
    x.pad(0x20, 0x40, 'header reserved')
    P, secs = nx_relocations(x, rlt)
    used = set()

    def ptr(o, what):
        x.take(o, 8, what)
        v = struct.unpack_from('<Q', b, o)[0]
        if o in P:
            used.add(o)
            return v
        if v:
            raise Bad('%s: non-zero pointer not in _RLT' % what)
        return 0
    tag, nxt, bsz, z1 = x.u('4sIII', 0x60, 'grsc header')
    if tag != b'grsc' or z1:
        raise Bad('grsc')
    api, apiv, ctype, r1, r2, compv, nvar = x.u('HHBBHII', 0x70, 'container')
    x.stat('api type / version / code type', (api, apiv, ctype, r1, r2))
    x.stat('compiler version', '%#x' % compv)
    va = ptr(0x80, 'variation array')
    pool = ptr(0x88, 'memory pool')
    x.u('8H', 0x90, 'container u16 x 8')
    x.pad(0xA0, 0x20, 'container reserved')
    progs, codes, ctrls, blobs = set(), set(), set(), set()
    refl_seen, dic_seen = set(), set()

    def nx_dic(o):
        tag, n = x.u('4si', o, '_DIC header')
        if tag != b'_DIC':
            raise Bad('_DIC')
        if o in dic_seen:
            return n
        dic_seen.add(o)
        for j in range(n + 1):
            x.u('iHH', o + 8 + 16 * j, '_DIC node (reference bit, left, right)')
            ptr(o + 8 + 16 * j + 8, '_DIC node name')
        return n
    for i in range(nvar):
        v = va + 0x40 * i
        if ptr(v, 'source program') or ptr(v + 8, 'IL program'):
            raise Bad('source / IL program')
        pr = ptr(v + 16, 'binary program')
        if ptr(v + 24, 'parent') != 0x60:
            raise Bad('variation parent')
        x.pad(v + 32, 32, 'variation reserved')
        if pr in progs:
            raise Bad('program shared')
        progs.add(pr)
        x.u('BBBBI', pr, 'program flags')
        x.stat('program flags', b[pr:pr + 8].hex())
        for k, st in enumerate(('vertex', 'hull', 'domain', 'geometry', 'pixel', 'compute')):
            c = ptr(pr + 8 + 8 * k, st + ' code')
            if c:
                x.stat('stage', st)
                codes.add(c)
        x.pad(pr + 0x38, 0x28, 'program reserved')
        osz, z2 = x.u('II', pr + 0x60, 'object size')
        ob = ptr(pr + 0x68, 'program object')
        x.pad(ob, osz, 'program object (run-time, zero)')
        if ptr(pr + 0x70, 'parent variation') != v:
            raise Bad('program parent')
        rf = ptr(pr + 0x78, 'reflection')
        if rf and rf not in refl_seen:
            refl_seen.add(rf)
            x.stat('reflection', 1)
            for k, st in enumerate(('vertex', 'hull', 'domain', 'geometry', 'pixel', 'compute')):
                sr = ptr(rf + 8 * k, st + ' reflection')
                if sr and sr not in refl_seen:
                    refl_seen.add(sr)
                    counts = []
                    for j, dn in enumerate(('input', 'output', 'sampler', 'constant buffer', 'unordered access buffer')):
                        dic = ptr(sr + 8 * j, dn + ' dictionary')
                        counts.append(nx_dic(dic) if dic else 0)
                    offs = x.u('4i', sr + 0x28, 'slot offsets: output, sampler, constant buffer, unordered access')
                    sl = ptr(sr + 0x38, 'shader slot array')
                    wg = x.u('3I', sr + 0x40, 'compute work group size')
                    oimg = x.u('i', sr + 0x4C, 'slot offset: image')[0]
                    img = ptr(sr + 0x50, 'image dictionary')
                    counts.append(nx_dic(img) if img else 0)
                    x.pad(sr + 0x58, 8, 'stage reflection reserved')
                    exp = [counts[0], sum(counts[:2]), sum(counts[:3]), sum(counts[:4])]
                    if list(offs) != exp or oimg != sum(counts[:5]):
                        raise Bad('reflection slot offsets')
                    if sl:
                        x.take(sl, 4 * sum(counts), 'shader slot per resource (s32)')
                    x.stat('reflected stage', st)
            x.pad(rf + 0x30, 0x10, 'reflection reserved')
        x.pad(pr + 0x80, 0x20, 'program reserved')
    for c in codes:
        x.pad(c, 8, 'code reserved')
        ct = ptr(c + 8, 'control section')
        cd = ptr(c + 16, 'GPU code')
        csz, ksz = x.u('II', c + 24, 'code / control sizes')
        x.pad(c + 32, 8, 'code reserved')
        rec, pw = x.u('II', c + 40, 'scratch memory: recommended, per warp')
        if rec != 256 * pw:
            raise Bad('scratch memory relation')
        x.stat('scratch per warp', pw)
        x.pad(c + 48, 16, 'code reserved')
        if ct not in ctrls:
            ctrls.add(ct)
            if x.u('I', ct, 'NVN control magic')[0] != 0x98761234:
                raise Bad('control magic')
            x.take(ct + 4, ksz - 4, 'NVN control section (compiler output)')
            x.stat('control size', ksz)
        if cd not in blobs:
            blobs.add(cd)
            x.take(cd, csz, 'GPU code')
    pp, psz = x.u('II', pool, 'memory pool property, size')
    x.stat('pool property', '%#x' % pp)
    pd = ptr(pool + 8, 'memory pool data')
    x.pad(pool + 16, 16, 'memory pool reserved')
    ptr(pool + 32, 'memory pool object (run-time, zero)')
    if pd + psz > len(b):
        raise Bad('pool size')
    tag, z3, ssz, z4, ns_ = x.u('4sIIII', nxt + 0x60, '_STR header') if b[nxt + 0x60:nxt + 0x64] == b'_STR' else (None,) * 5
    if tag is None:
        k = b.find(b'_STR', 0x60)
        tag, z3, ssz, z4, ns_ = x.u('4sIIII', k, '_STR header')
    else:
        k = nxt + 0x60
    q = k + 20
    for i in range(ns_ + 1):
        n = x.u('H', q, 'string length')[0]
        x.take(q + 2, n + 1, 'string')
        q = (q + 2 + n + 1 + 1) // 2 * 2
    if set(P) - used:
        raise Bad('%d relocated slots never read' % len(set(P) - used))
    x.stat('variations', min(nvar, 10) if nvar < 10 else '10+')
    # whatever is left must be zero: alignment, pool slack, run-time object space
    m = x.mark
    k2 = 0
    while True:
        k2 = m.find(0, k2)
        if k2 < 0:
            break
        e = m.find(1, k2)
        e = len(b) if e < 0 else e
        if any(b[k2:e]):
            raise Bad('unexplained non-zero bytes at %#x' % k2)
        x.take(k2, e - k2, 'zero (alignment / run-time space)')
        k2 = e


# ------------------------------------------------------------------------------------------------------------ ptcl
VFX_NONE = 0xFFFFFFFF
VFX_BIN_SIZED = {b'GRTF', b'GTNT', b'G3PR', b'G3NT', b'GRSN', b'GRSC', b'PRMA', b'PRIM'}   # size = data length


def check_ptcl(x):
    """VFXB v22 effect binary (nn::vfx). A tree of 0x20-byte section headers (magic, u32 size, u32 child, u32 next,
    u32 attribute, u32 data offset, u32 0, u16 child count, u16 0; offsets relative to the section, 0xFFFFFFFF = none).
    Emitter sets -> emitters (fixed 0xAC0-byte data) -> attribute blocks (fixed-size blocks; EA** key-frame curves);
    GRTF textures (name table + BNTX), G3PR models (name table + BFRES), GRSN / GRSC shaders (BNSH), PRMA primitives.
    Embedded BNTX and BNSH are re-checked byte-exact; BFRES is range-checked (header, size, relocation table)."""
    b = x.b
    magic, sp, ver, bom, align, asz, z0, z1, first, z5, size = x.u('4s4sIHBBIHHII', 0, 'header')
    if magic != b'VFXB' or sp != b'    ' or bom != 0xFEFF or size != len(b):
        raise Bad('VFXB header')
    x.stat('version', '%#x' % ver)
    x.stat('header u32 at 0x10, u16 at 0x14, u32 at 0x18', (z0, z1, z5))
    x.pad(0x20, first - 0x20, 'header padding')

    def data(o, a, n, what):
        x.take(o + a, n, what)

    def sec(o, depth, parent, limit):
        k = 0
        while True:
            mg, sz, ch, nx, at, bo, z2, n, z3 = x.u('4sIIIIIIHH', o, 'section header')
            if z2 or z3:
                raise Bad('section header reserved')
            tag = mg.decode('latin1')
            x.stat('section', tag)
            if mg in VFX_BIN_SIZED:
                if bo != VFX_NONE and sz:
                    d0 = o + bo
                    blob = b[d0:d0 + sz]
                    if mg == b'GRTF':
                        y = Bytes(blob)
                        check_bntx(y)
                        if y.leftovers():
                            raise Bad('GRTF BNTX unexplained')
                        x.take(d0, sz, 'textures (BNTX)')
                    elif mg in (b'GRSN', b'GRSC'):
                        y = Bytes(blob)
                        check_bnsh(y)
                        if y.leftovers():
                            raise Bad('shader BNSH unexplained')
                        x.take(d0, sz, 'shaders (BNSH)')
                    elif mg == b'G3PR':
                        y = Bytes(blob)
                        check_bfres(y)
                        if y.leftovers():
                            raise Bad('G3PR BFRES unexplained')
                        x.take(d0, sz, 'models (BFRES)')
                        x.stat('BFRES version', blob[8:12].hex())
                    elif mg in (b'GTNT', b'G3NT'):
                        q = d0
                        while True:
                            hid, nxt_e, ln = x.u('QII', q, 'name entry')
                            if mg == b'GTNT':
                                x.take(q + 16, ln + 1, 'texture name')
                                end = q + 16 + ln + 1
                            else:
                                x.take(q + 16, 8, 'model entry bytes')
                                end = q + 24
                            if not nxt_e:
                                x.pad(end, d0 + sz - end, 'name table padding')
                                break
                            x.pad(end, q + nxt_e - end, 'name entry padding')
                            q += nxt_e
                        x.stat(tag + ' entries', 1)
                    elif mg == b'PRIM':
                        x.take(d0, 0x58, 'primitive header')
                        x.stat('PRIM header', 1)
                        x.take(d0 + 0x58, sz - 0x58, 'primitive vertex streams (0xCC fill between)')
                    elif mg == b'PRMA':
                        pass
                else:
                    if sz and bo == VFX_NONE:
                        raise Bad('size without data')
            elif mg == b'EMTR':
                data(o, bo, 0xAC0, 'emitter data')
                if at != VFX_NONE and at != bo + 0xAC0:
                    x.pad(o + bo + 0xAC0, at - bo - 0xAC0, 'zero after emitter data')
                x.stat('emitter', 1)
            elif mg in (b'ESTA', b'ESET'):
                if ch != VFX_NONE and ch > bo:
                    data(o, bo, ch - bo, tag + ' data')
                    x.stat(tag + ' data size', ch - bo)
            else:
                ln = sz - bo
                if mg[:2] == b'EA':
                    en, cnt, z4 = x.u('III', o + bo, 'curve header')
                    if 12 + 16 * cnt != ln:
                        raise Bad('curve size')
                    x.take(o + bo + 12, 16 * cnt, 'curve keys (x, y, z, time)')
                    x.stat('curve keys', cnt)
                else:
                    data(o, bo, ln, tag + ' block')
                    x.stat(tag + ' size', ln)
            if ch != VFX_NONE:
                sec(o + ch, depth + 1, mg, 1 if mg in (b'GRTF', b'G3PR') else None)   # their name table's 'next' runs past it
            if at != VFX_NONE:
                sec(o + at, depth + 1, mg + b'@', None)
            k += 1
            if nx == VFX_NONE or (limit and k >= limit):
                break
            o += nx
    sec(first, 0, None, None)
    m = x.mark
    k2 = 0
    while True:
        k2 = m.find(0, k2)
        if k2 < 0:
            break
        e = m.find(1, k2)
        e = len(b) if e < 0 else e
        if any(b[k2:e]):
            raise Bad('unexplained non-zero bytes at %#x (%d)' % (k2, e - k2))
        x.take(k2, e - k2, 'zero (alignment)')
        k2 = e


# ----------------------------------------------------------------------------------------------------------- bflan
def ui2d_usd1(x, o, hdr_taken=False):
    """usd1 user data: tag, u32 size, u16 count, u16 0, then count x 12-byte entries (u32 name offset, u32 data offset,
    both relative to the entry; u16 data count; u8 type 0 string / 1 s32 / 2 f32; u8 0). Returns the block end."""
    b = x.b
    if hdr_taken:
        tag, sz = struct.unpack_from('<4sI', b, o)
        n, z = x.u('HH', o + 8, 'usd1 count')
    else:
        tag, sz, n, z = x.u('4sIHH', o, 'usd1 header')
    if tag != b'usd1' or z:
        raise Bad('usd1')
    targets = set()
    for i in range(n):
        e = o + 12 + 12 * i
        no, do = struct.unpack_from('<II', b, e)
        targets.update((e + no, e + do))
    for i in range(n):
        e = o + 12 + 12 * i
        no, do, cnt, ty, z2 = x.u('IIHBB', e, 'usd1 entry')
        x.stat('user data type', ty)
        k = b.index(b'\0', e + no)
        x.take(e + no, k - e - no + 1, 'user data name')
        x.stat('user data name', b[e + no:k].decode('latin1'))
        if ty == 0:
            x.take(e + do, cnt, 'user data string')
            if b[e + do + cnt] == 0:
                x.take(e + do + cnt, 1, 'NUL')
        elif ty in (1, 2):
            x.u('%d%s' % (cnt, 'i' if ty == 1 else 'f'), e + do, 'user data values')
        elif ty == 3:
            # "ui2dsys" system data: u16 0, u16 item count, item offsets (relative to the block); item = u32 kind + data.
            d = e + do
            v, c = x.u('HH', d, 'system data header')
            its = [d + x.u('I', d + 4 + 4 * j, 'system item offset')[0] for j in range(c)]
            for io in its:
                en = min([t for t in targets | set(its) if t > io] + [o + struct.unpack_from('<I', b, o + 4)[0]])
                kind = x.u('I', io, 'system item kind')[0]
                x.stat('system item kind', kind)
                if kind == 0:
                    n2 = x.u('I', io + 4, 'string count')[0]
                    for j in range(n2):
                        so = io + x.u('I', io + 8 + 4 * j, 'string offset')[0]
                        k2 = b.index(b'\0', so)
                        x.take(so, k2 - so + 1, 'system string')
                else:
                    last = max([q for q in range(io + 4, en) if b[q]] or [io + 3])
                    x.take(io + 4, last - io - 3, 'system item %d data (kept whole)' % kind)
        else:
            raise Bad('user data type %d' % ty)
    return o + sz


def ui2d_info(x, io):
    """Animation info: tag (FLPA FLVC ...), u8 target count, 3 pad, target offsets (relative to the info); target: u8 index,
    u8 target, u8 curve (0 constant, 1 step, 2 hermite), pad, u16 key count, pad, u32 key offset (relative to the target)."""
    itag, nt, z6, z7 = x.u('4sBBH', io, 'info')
    x.stat('info tag', itag.decode('latin1'))
    for q in range(nt):
        to = io + x.u('I', io + 8 + 4 * q, 'target offset')[0]
        idx, tgt, curve, z8, nk, z9, ko = x.u('BBBBHHI', to, 'target')
        x.stat('curve', curve)
        if curve == 2:
            x.u('%df' % (3 * nk), to + ko, 'hermite keys (frame, value, slope)')
        elif curve == 1:
            for kk in range(nk):
                x.u('fHH', to + ko + 8 * kk, 'step key (frame, value)')
        elif curve == 0:
            x.u('%df' % (2 * nk), to + ko, 'constant keys')
        else:
            raise Bad('curve %d' % curve)


def check_bflan(x):
    """ui2d layout animation (FLAN v9): pat1 (animation tag: order, groups, frame range) and pai1 (animation info:
    frame count, loop, textures, per-pane / per-material entries -> tagged infos -> targets -> key frames)."""
    b = x.b
    m, bom, hs, ver, size, ns, z = x.u('4sHHIIHH', 0, 'header')
    if m != b'FLAN' or bom != 0xFEFF or hs != 0x14 or size != len(b) or z:
        raise Bad('FLAN header')
    x.stat('version', '%#x' % ver)
    o = hs

    def name(a, n, what):
        x.take(a, n, what)
        if any(b[b.index(b'\0', a, a + n) if b'\0' in b[a:a + n] else a + n:a + n]):
            raise Bad('name padding')

    for i in range(ns):
        tag, sz = x.u('4sI', o, 'section header')
        if tag == b'pat1':
            order, ng, no, go, ud, st, en, bind, z2, z3 = x.u('HHIIIhhBBH', o + 8, 'pat1')
            x.stat('pat1 child binding', bind)
            x.stat('pat1 user data offset', ud)
            if z2 or z3:
                raise Bad('pat1 reserved')
            if ud:
                ui2d_usd1(x, o + ud)
            e = b.index(b'\0', o + no)
            x.take(o + no, e - o + 1 - no, 'tag name')
            x.pad(e + 1, o + go - e - 1, 'tag name padding')
            for g in range(ng):
                name(o + go + 36 * g, 36, 'group name')
            pe = o + (ud if ud else sz)
            x.pad(o + go + 36 * ng, pe - (o + go + 36 * ng), 'pat1 padding')
        elif tag == b'pai1':
            fr, loop, z4, ntex, nent, eo = x.u('HBBHHI', o + 8, 'pai1')
            x.stat('loop', loop)
            tt = o + 0x14
            tend = tt
            for t in range(ntex):
                to = x.u('I', tt + 4 * t, 'texture name offset')[0]
                e = b.index(b'\0', tt + to)
                x.take(tt + to, e - tt - to + 1, 'texture name')
                tend = max(tend, e + 1)
            tend = max(tend, tt + 4 * ntex)
            x.pad(tend, o + eo - tend, 'texture names padding')
            for k in range(nent):
                en_ = o + x.u('I', o + eo + 4 * k, 'entry offset')[0]
                name(en_, 28, 'entry name')
                ni, kind, z5 = x.u('BBH', en_ + 28, 'entry info count, kind')
                x.stat('entry kind', kind)
                for j in range(ni):
                    io = en_ + x.u('I', en_ + 32 + 4 * j, 'info offset')[0]
                    ui2d_info(x, io)
        else:
            raise Bad('section %r' % tag)
        o += sz
    m2 = x.mark
    k2 = 0
    while True:
        k2 = m2.find(0, k2)
        if k2 < 0:
            break
        e = m2.find(1, k2)
        e = len(b) if e < 0 else e
        if any(b[k2:e]):
            raise Bad('unexplained non-zero bytes at %#x (%d)' % (k2, e - k2))
        x.take(k2, e - k2, 'zero (alignment)')
        k2 = e


# ----------------------------------------------------------------------------------------------------------- bflyt
def ui2d_pane(x, o):
    """The 76-byte pane base at section + 8: u8 flags, u8 origin, u8 alpha, u8 scale flags, name[24], user info[8],
    translate xyz, rotate xyz, scale xy, size wh (f32)."""
    fl, org, al, fl2 = x.u('BBBB', o + 8, 'pane flags, origin, alpha, flags 2')
    x.take(o + 12, 24, 'pane name')
    x.take(o + 36, 8, 'pane user info')
    x.u('10f', o + 44, 'translate xyz, rotate xyz, scale xy, size wh')
    x.stat('pane flags', fl)
    return o + 84


def ui2d_names(x, o, sz, what):
    """txl1 / fnl1: u16 count, u16 0, count x u32 offsets (relative to the table at +0xC), names."""
    n, z = x.u('HH', o + 8, what + ' count')
    for i in range(n):
        no = x.u('I', o + 12 + 4 * i, what + ' name offset')[0]
        a = o + 12 + no
        e = x.b.index(b'\0', a)
        x.take(a, e - a + 1, what + ' name')


BFLYT_TODO = set()


def check_bflyt(x):
    """ui2d layout (FLYT v9): header + sections; panes nest with pas1 / pae1, groups with grs1 / gre1."""
    b = x.b
    m, bom, hs, ver, size, ns, z = x.u('4sHHIIHH', 0, 'header')
    if m != b'FLYT' or bom != 0xFEFF or hs != 0x14 or size != len(b) or z:
        raise Bad('FLYT header')
    x.stat('version', '%#x' % ver)
    o = hs
    def section(o):
        tag, sz = x.u('4sI', o, 'section header')
        t = tag.decode('latin1')
        x.stat('section', t)
        if tag == b'lyt1':
            org, z1, z2 = x.u('BBH', o + 8, 'origin type')
            x.u('4f', o + 12, 'layout size wh, parts size wh')
            e = b.index(b'\0', o + 28)
            x.take(o + 28, e - o - 27, 'layout name')
        elif tag in (b'txl1', b'fnl1'):
            ui2d_names(x, o, sz, 'texture' if tag == b'txl1' else 'font')
        elif tag in (b'pas1', b'pae1', b'grs1', b'gre1'):
            if sz != 8:
                raise Bad('%s size' % t)
        elif tag in (b'pan1', b'bnd1', b'scr1'):
            ui2d_pane(x, o)
            if sz != 84:
                raise Bad('%s size %d' % (t, sz))
        elif tag == b'pic1':
            e = ui2d_pane(x, o)
            x.u('4I', e, 'vertex colours (RGBA8 x 4)')
            mi, nc, f = x.u('HBB', e + 16, 'material index, tex coord count, flags')
            x.stat('pic1 flags', f)
            x.u('%df' % (8 * nc), e + 20, 'tex coords (4 corners x uv)')
            if e + 20 + 32 * nc != o + sz:
                raise Bad('pic1 size')
        elif tag == b'grp1':
            x.take(o + 8, 34, 'group name')
            n = x.u('H', o + 42, 'group pane count')[0]
            for k in range(n):
                x.take(o + 44 + 24 * k, 24, 'group pane name')
            if o + 44 + 24 * n != o + sz:
                raise Bad('grp1 size')
        elif tag == b'usd1':
            ui2d_usd1(x, o, True)
        elif tag == b'mat1':
            n, z1 = x.u('HH', o + 8, 'material count')
            offs = [o + x.u('I', o + 12 + 4 * k, 'material offset')[0] for k in range(n)]
            for k, m0 in enumerate(offs):
                end = offs[k + 1] if k + 1 < n else o + sz
                x.take(m0, 28, 'material name')
                fl, ext = x.u('II', m0 + 28, 'material flags, extra flags')
                x.stat('material flag bits', tuple(i for i in range(32) if fl >> i & 1 and i > 8))
                x.stat('material extra flags', '%#x' % ext)
                q = m0 + 36
                x.u('II', q, 'black colour, white colour')
                q += 8
                for _ in range(fl & 3):
                    x.u('HBB', q, 'texture map (texture, wrap s, wrap t)'); q += 4
                for _ in range(fl >> 2 & 3):
                    x.u('5f', q, 'texture SRT (translate xy, rotate, scale xy)'); q += 20
                for _ in range(fl >> 4 & 3):
                    x.u('BBH12B', q, 'tex coord gen (matrix, source, 0, 12 bytes)'); q += 16
                for _ in range(fl >> 6 & 7):
                    x.u('4B', q, 'TEV stage'); q += 4
                if fl >> 9 & 1:
                    x.u('B3xf', q, 'alpha compare (function, reference)'); q += 8
                if fl >> 10 & 1:
                    x.u('4B', q, 'blend mode (op, src, dst, logic)'); q += 4
                if fl >> 12 & 1:
                    x.u('4B', q, 'alpha blend mode'); q += 4
                if fl >> 14 & 1:
                    x.u('3f', q, 'indirect (rotate, scale xy)'); q += 12
                for _ in range(fl >> 15 & 3):
                    x.u('5f', q, 'projection map (5 x f32)'); q += 20
                if fl >> 17 & 1:
                    x.u('II', q, 'font shadow (black, white)'); q += 8
                if fl >> 19 & 1:
                    n19 = 28 + 16 * (fl >> 6 & 7)
                    x.take(q, n19, 'detailed combiner (28 + 16 per TEV stage, kept whole)'); q += n19
                if q < end:
                    x.take(q, end - q, 'TODO material tail')
                    x.stat('material tail', (tuple(i for i in range(17, 32) if fl >> i & 1), end - q))
                elif q > end:
                    raise Bad('material overruns')
        elif tag == b'txt1':
            e = ui2d_pane(x, o)
            buf, sb, mi, fi, pos, al, tf, z1 = x.u('HHHHBBBB', e, 'text: buffer bytes, string bytes, material, font, position, alignment, flags, 0')
            x.stat('txt1 flags', tf)
            x.u('f', e + 12, 'italic ratio')
            to = x.u('I', e + 16, 'text offset')[0]
            x.u('II4f', e + 20, 'colours top / bottom, font size xy, character space, line space')
            tid = x.u('I', e + 44, 'text id offset')[0]
            x.u('4fIIf', e + 48, 'shadow offset xy, scale xy, colours top / bottom, italic ratio')
            lw, pct = x.u('II', e + 76, 'line width offset, per-character transform offset')
            x.stat('txt1 has text id / line width / per-char transform', (bool(tid), bool(lw), bool(pct)))
            if to:
                x.take(o + to, sb, 'text (UTF-16, NUL-terminated)')
            if tid:
                k = b.index(b'\0', o + tid)
                x.take(o + tid, k - o - tid + 1, 'text id (message label)')
            if lw:
                raise Bad('txt1 line width table not seen before')
            if pct:
                hdr = x.u('ffBBBBI3I', o + pct, 'per-character transform: offset, width, loop, origin v, has info, 0, 4 x u32')
                x.stat('per-char transform header', tuple(round(v, 3) if isinstance(v, float) else v for v in hdr))
                ui2d_info(x, o + pct + 0x20)
        elif tag == b'wnd1':
            e = ui2d_pane(x, o)
            x.u('4h4H', e, 'window: content inflation l r t b, frame size l r t b')
            nf, wf, z1, co, fo = x.u('BBHII', e + 16, 'frame count, window flags, 0, content offset, frame table offset')
            x.stat('wnd1 frames / flags', (nf, wf))
            x.u('4I', o + co, 'content vertex colours')
            mi, nc, z2 = x.u('HBB', o + co + 16, 'content material, tex coord count, 0')
            x.u('%df' % (8 * nc), o + co + 20, 'content tex coords')
            q = o + co + 20 + 32 * nc
            for k in range(nf):
                fr = o + x.u('I', o + fo + 4 * k, 'frame offset')[0]
                fm, flip, z3 = x.u('HBB', fr, 'frame material, texture flip, 0')
                x.stat('frame flip', flip)
                q = max(q, fr + 4)
            if q != o + sz and any(b[q:o + sz]):
                x.stat('wnd1 tail', o + sz - q)
        elif tag == b'ctl1':
            n = x.u('I', o + 8, 'ctl1 record count')[0]
            for k in range(n):
                r = o + 12 + 0x30 * k
                a_, c_ = x.u('II', r, 'pane name offsets (first, second)')
                for no in sorted({a_, c_}):         # both may name the same string
                    kk = b.index(b'\0', o + no)
                    if not x.mark[o + no]:
                        x.take(o + no, kk - o - no + 1, 'pane name')
                fv = x.u('6f', r + 8, 'ctl1 record: 6 x f32 (0, 0, 0, 0, 0, 0 or 0, 0, 1, 1, 1, 1)')
                x.stat('ctl1 record floats', fv)
                v = x.u('4BIIf', r + 32, 'ctl1 record values')
                x.stat('ctl1 record values', v)
        elif tag == b'ali1':
            e = ui2d_pane(x, o)
            ha, z1, z2, gap, fl = x.u('BBHfI', e, 'alignment: horizontal mode, 0, 0, spacing, flags')
            x.stat('ali1 mode / flags', (ha, fl))
        elif tag == b'cnt1':
            def strz(a, what):
                k = b.index(b'\0', a)
                x.take(a, k - a + 1, what)
            cno, po, npn, nan, ppo, apo = x.u('IIHHII', o + 8, 'control header')
            strz(o + 0x1C, 'control user name')
            strz(o + cno, 'control name')
            for k in range(npn):
                x.take(o + po + 24 * k, 24, 'bound pane name')
            ao = o + po + 24 * npn
            for k in range(nan):
                strz(ao + x.u('I', ao + 4 * k, 'animation name offset')[0], 'bound animation name')
            for base, cnt, what in ((o + ppo, npn, 'pane parameter name'), (o + apo, nan, 'animation parameter name')):
                for k in range(cnt):
                    strz(base + x.u('I', base + 4 * k, what + ' offset')[0], what)
            x.stat('control', b[o + 0x1C:b.index(b'\0', o + 0x1C)].decode('latin1'))
        elif tag == b'prt1':
            e = ui2d_pane(x, o)
            n, mx, my = x.u('Iff', e, 'part property count, magnify xy')
            q = e + 12
            for k in range(n):
                x.take(q, 24, 'property pane name')
                us, bu, mu, z1, po, uo, bo = x.u('BBBBIII', q + 24, 'usage flags, offsets: pane, user data, basic info')
                x.stat('prt1 usage', (us, bu, mu, bool(po), bool(uo), bool(bo)))
                if po:
                    section(o + po)
                if uo:
                    ui2d_usd1(x, o + uo)
                if bo:
                    x.take(o + bo, 8, 'basic info: user info')
                    x.u('10fB3x', o + bo + 8, 'basic info: translate xyz, rotate xyz, scale xy, size wh, alpha')
                q += 40
            k2 = b.index(b'\0', q)
            x.take(q, k2 - q + 1, 'part layout name')
        else:
            BFLYT_TODO.add(t)
            x.take(o + 8, sz - 8, 'TODO ' + t)
            x.stat('TODO', t)
        return sz
    for i in range(ns):
        sz = section(o)
        o += sz
    if o != len(b):
        raise Bad('sections do not end at the file end')
    m2 = x.mark
    k2 = 0
    while True:
        k2 = m2.find(0, k2)
        if k2 < 0:
            break
        e = m2.find(1, k2)
        e = len(b) if e < 0 else e
        if any(b[k2:e]):
            raise Bad('unexplained non-zero bytes at %#x (%d)' % (k2, e - k2))
        x.take(k2, e - k2, 'zero (alignment / name padding)')
        k2 = e


def check_bushvt(x):
    """ui2d user-shader variation table (.bushvt, inside UI archives): u32 record count, then records of a 4-char tag
    ("NORM", "DRSH" ...), u32 value count and that many u32 values."""
    b = x.b
    n = x.u('I', 0, 'record count')[0]
    q = 4
    for i in range(n):
        tag, c = x.u('4sI', q, 'record tag, value count')
        x.stat('bushvt tag / count', (tag.decode('latin1'), c))
        x.u('%dI' % c, q + 8, 'values')
        q += 8 + 4 * c
    if q != len(b):
        raise Bad('bushvt size')


# ----------------------------------------------------------------------------------------------------------- bfres
BFRES_RECORD = {'FRES': 208, 'FMDL': 120, 'FVTX': 88, 'FSHP': 96, 'FMAT': 168, 'FSKL': 64}
# fixed record sizes of the objects reached through a field (type + field offset), found over every sample
BFRES_FIELD = {'FRES+90': 32, 'FVTX+20': 72, 'FVTX+28': 8, 'FVTX+30': 16, 'FVTX+38': 16, 'FSHP+18': 56,
               'FSHP+18+0': 8, 'FSHP+18+10': 72, 'FSHP+18+18': 16, 'FSHP+38': 48, 'FSHP+40': 8, 'FSKL+10': 96,
               'FMAT+38': 120, 'FMAT+40': 32, 'FMAT+28': 8, 'FMAT+30': 8, 'FMAT+88': 8, 'FMAT+90': 8}


def bfres_objects(b, P, lo, hi):
    """Every relocated pointer target in [lo, hi) starts an object; an object's type is the magic it starts with or
    "<type of the object holding the pointer>+<field offset within its record>"."""
    import bisect
    starts = sorted({v for v in P.values() if v and lo <= v < hi} | {0x20})
    obj = {0x20: 'FRES'}
    for s0 in starts:
        m = b[s0:s0 + 4]
        if m in (b'FMDL', b'FVTX', b'FSHP', b'FMAT', b'FSKL', b'_DIC'):
            obj[s0] = m.decode()
    changed = True
    while changed:
        changed = False
        for slot, v in sorted(P.items()):
            if v in obj or not v or not lo <= v < hi:
                continue
            i = bisect.bisect_right(starts, slot) - 1
            if i < 0:
                continue
            o = starts[i]
            if o in obj:
                t = obj[o]
                rec = BFRES_RECORD.get(t) or BFRES_FIELD.get(t)
                off = slot - o
                if rec:
                    off %= rec
                obj[v] = '%s+%x' % (t, off)
                changed = True
    return starts, obj


def check_bfres(x):
    """BFRES (nn::g3d model resource; the models inside .ptcl G3PR sections). Header like BNTX / BNSH; _RLT replayed both
    ways; _STR strings and _DIC dictionaries parsed; every other relocated pointer target starts an object, typed by the
    field that points to it, and must span whole records of its type's size; the memory pool (vertex / index data) is
    taken as one block; everything else must be zero."""
    b = x.b
    (magic, ver, bom, align, asz, name, flags, first, rlt, size) = x.u('8sIHBBIHHII', 0, 'header')
    if magic != b'FRES    ' or bom != 0xFEFF or size != len(b):
        raise Bad('FRES header')
    x.stat('version', '%#x' % ver)
    P, secs = nx_relocations(x, rlt)
    sp = b.find(b'_STR', 0x20)
    if sp < 0:
        raise Bad('no _STR')
    tag, z3, ssz, z4, ns_ = x.u('4sIIII', sp, '_STR header')
    q = sp + 20
    for i in range(ns_ + 1):
        n = x.u('H', q, 'string length')[0]
        x.take(q + 2, n + 1, 'string')
        q = (q + 2 + n + 1 + 1) // 2 * 2
    # memory pool: FRES+0x90 -> pool info (u32 property, u32 size, ptr data ...); the data block is vertex / index buffers
    starts, obj = bfres_objects(b, P, 0x20, sp)
    pool_lo = pool_hi = None
    for s0, t in obj.items():
        if t == 'FRES+90':
            psz = struct.unpack_from('<I', b, s0 + 4)[0]
            pdata = P.get(s0 + 8)
            if pdata is not None:
                pool_lo, pool_hi = pdata, pdata + psz
    ends = starts[1:] + [sp]
    for s0, e in zip(starts, ends):
        t = obj.get(s0)
        if pool_lo is not None and pool_lo <= s0 < pool_hi:
            continue
        if t is None:
            raise Bad('untyped object at %#x' % s0)
        if t == '_DIC':
            n = x.u('4si', s0, '_DIC header')[1]
            for j in range(n + 1):
                x.u('iHH', s0 + 8 + 16 * j, '_DIC node')
                x.take(s0 + 16 + 16 * j, 8, '_DIC name pointer')
            continue
        if s0 == 0x20:
            x.take(0x20, 208, 'FRES block')
            span = 208
        else:
            rec = BFRES_RECORD.get(t) or BFRES_FIELD.get(t)
            span = e - s0
            last = max([k for k in range(s0, e) if b[k]] or [s0]) + 1
            if rec:
                n = -(-(last - s0) // rec)
                if n * rec > span:
                    raise Bad('%s at %#x: %d bytes is not whole %d-byte records' % (t, s0, span, rec))
                span = n * rec
            else:
                span = (last - s0 + 7) // 8 * 8
            x.take(s0, span, 'object ' + t)
        x.stat('object type', t)
    if pool_lo is not None:
        x.take(pool_lo, pool_hi - pool_lo, 'memory pool (vertex / index buffers)')
    m = x.mark
    k2 = 0
    while True:
        k2 = m.find(0, k2)
        if k2 < 0:
            break
        e = m.find(1, k2)
        e = len(b) if e < 0 else e
        if any(b[k2:e]):
            raise Bad('unexplained non-zero bytes at %#x (%d)' % (k2, e - k2))
        x.take(k2, e - k2, 'zero')
        k2 = e


CHECKERS = {'dat': check_dat_any, 'tbl': check_tbl, 'trtx': check_trtx, 'imap': check_imap, 'havok': check_havok, 'trcol': check_havok, 'hkx': check_havok, 'trnm': check_havok, 'bntx': check_bntx, 'blua': check_blua, 'sarc': check_sarc, 'arc': check_sarc, 'bfcpx': check_bfcpx, 'bffnt': check_bffnt, 'bfotf': check_bfotf, 'bnsh': check_bnsh, 'ptcl': check_ptcl, 'bflan': check_bflan, 'bflyt': check_bflyt, 'bushvt': check_bushvt, 'bfres': check_bfres}


def run(kind, d, show=10):
    fn = CHECKERS[kind]
    n = ok = 0
    fails = []
    stats = collections.defaultdict(collections.Counter)
    for f in sorted(os.listdir(d)):
        b = open(os.path.join(d, f), 'rb').read()
        n += 1
        x = Bytes(b)
        try:
            fn(x)
            lo = x.leftovers()
            if lo:
                raise Bad('unexplained bytes ' + ', '.join('0x%x+%d' % t for t in lo[:5]))
            ok += 1
        except (Bad, struct.error) as e:
            fails.append((f, str(e)))
        for k, c in x.stats.items():
            stats[k].update(c)
    return n, ok, fails, stats


def main(argv):
    kind, d = argv[1], argv[2]
    n, ok, fails, stats = run(kind, d)
    print('files %d ok %d failed %d' % (n, ok, len(fails)))
    for f, e in fails[:10]:
        print('  FAIL', f, e)
    if '--stats' in argv:
        for k, c in sorted(stats.items()):
            print(' ', k, dict(c.most_common(12)))


if __name__ == '__main__':
    main(sys.argv)
