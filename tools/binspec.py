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


CHECKERS = {'dat': check_dat_any, 'tbl': check_tbl, 'trtx': check_trtx}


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
