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

    def u(self, fmt, o, what):
        n = struct.calcsize(fmt)
        self.take(o, n, what)
        return struct.unpack_from('<' + fmt, self.b, o)

    def stat(self, key, v):
        c = self.stats[key]
        if len(c) < 2000 or v in c:
            c[v] += 1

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
            for _ in range(nm & 0xFFFF):
                a, o = hk_vint(b, o)
                mf, o = hk_vint(b, o)
                if mf & 0x80:                       # one more packed int (3, 4 or 15 seen); meaning not known
                    ex, o = hk_vint(b, o)
                    x.stat('member extra', ex)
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


CHECKERS = {'dat': check_dat_any, 'tbl': check_tbl, 'trtx': check_trtx, 'imap': check_imap, 'havok': check_havok, 'trcol': check_havok, 'hkx': check_havok, 'trnm': check_havok}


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
