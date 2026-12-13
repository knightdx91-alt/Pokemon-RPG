#!/usr/bin/env python3
"""Let's Go Eevee's field scripts (bin/archive/script_amx.gfpak): Pawn AMX in compact form (magic 0xF1E1, flags 0x04),
natives named by hash. Reader + expander + disassembler.

How a placed person finds its lines (checked on Pallet and Viridian): a person entry's transform table (placement section 1,
entry.table(0).table(0)) field 11 = a u64 hash; the zone's script's main function (cip) SWITCHes on that hash; the case
branch CALLs the person's function, which PUSH_C's the u64 hash of each message label it shows (the .tbl files list
label hash + label). script_lines() maps every hash to its labels. Cells are 64-bit; opcodes are Pawn 3's (46 PROC,
48 RETN, 39 PUSH_C, 49 CALL, 51 JUMP, 129 SWITCH, 130 CASETBL, 135 SYSREQ_N index + bytes), packed opcodes (>= 160)
carry their operand in the high 32 bits. Jumps / calls are relative (bytes) to the opcode's cell.

Header (Pawn amx.h, AMX_HEADER): size, magic u16, file_version u8, amx_version u8, flags u16, defsize u16, cod, dat, hea,
stp, cip, publics, natives, libraries, pubvars, tags, nametable (all u32). Compact encoding (amx.c expand()): from cod to
the end of the file each cell is a run of 7-bit groups, most significant first, continuation bit 0x80 on all but the last
byte, sign from bit 0x40 of the first byte.
"""
import struct
import sys


def header(d):
    k = ['size', 'magic', 'file_version', 'amx_version', 'flags', 'defsize', 'cod', 'dat', 'hea', 'stp', 'cip',
         'publics', 'natives', 'libraries', 'pubvars', 'tags', 'nametable']
    return dict(zip(k, struct.unpack_from('<IHBBHHIIIIIIIIIII', d, 0)))


def expand_signed(d, h, bits=32):
    out = []
    i, n = h['cod'], h['size']
    while i < n:
        start = i
        c = 0
        while True:
            b = d[i]
            i += 1
            c = (c << 7) | (b & 0x7f)
            if not (b & 0x80):
                break
        groups = i - start
        if d[start] & 0x40:
            c -= 1 << (7 * groups)
        c &= (1 << bits) - 1
        if c >= 1 << (bits - 1):
            c -= 1 << bits
        out.append(c)
    return out


if __name__ == '__main__':
    sys.path.insert(0, '.')
    import la_gfpak
    p = la_gfpak.Pack(sys.argv[1])
    d = p.data(int(sys.argv[2]))
    h = header(d)
    print(h)
    cells = expand_signed(d, h, 64)
    print(len(cells), (h['hea'] - h['cod']) // 4, (h['dat'] - h['cod']) // 4)
    print(cells[:80])


# Pawn 3 opcodes -> number of operand cells (packed opcodes >= 160 carry their operand in the high bits: none)
_ONE = set(range(1, 9)) | set(range(11, 23)) | {10, 24, 26, 28, 29, 30, 31, 32, 38, 39, 40, 41, 44, 45, 49} | \
    set(range(51, 65)) | set(range(68, 72)) | {87, 88, 91, 92, 105, 106, 109, 110, 114, 115, 117, 118, 119, 120, 121,
                                               123, 129, 131, 132, 133, 136, 158}
_TWO = {127, 135, 154, 155, 156, 157, 159, 138, 139, 140, 141}
OPS = {46: 'PROC', 48: 'RETN', 47: 'RET', 49: 'CALL', 51: 'JUMP', 39: 'PUSH_C', 129: 'SWITCH', 130: 'CASETBL',
       135: 'SYSREQ_N', 120: 'HALT'}


def nargs(op):
    if op in _ONE:
        return 1
    if op in _TWO:
        return 2
    if 142 <= op <= 145:
        return 3
    if 146 <= op <= 149:
        return 4
    if 150 <= op <= 153:
        return 5
    return 0


class Script:
    """One AMX: decoded instructions [(cell, opcode, operands)], functions {proc cell: [instructions]}, main's switch
    {case hash: target cell}. Jumps / calls are relative to the opcode's cell (bytes / 8); a CASETBL pair's offset is
    relative to its value cell."""
    M = (1 << 64) - 1

    def __init__(self, d):
        self.h = header(d)
        self.c = expand_signed(d, self.h, 64)
        self.ncode = (self.h['dat'] - self.h['cod']) // 8
        self.ins = []
        k = 0
        while k < self.ncode:
            op = self.c[k] & 0xFF if (self.c[k] & self.M) >> 8 and (self.c[k] & 0xFF) >= 160 else self.c[k]
            if op == 130:                     # CASETBL n, default, n x (value, offset)
                n = self.c[k + 1]
                self.ins.append((k, 130, self.c[k + 1:k + 3 + 2 * n]))
                k += 3 + 2 * n
                continue
            na = nargs(op) if 0 <= op < 160 else 0
            self.ins.append((k, op, self.c[k + 1:k + 1 + na]))
            k += 1 + na
        self.at = {ins[0]: i for i, ins in enumerate(self.ins)}
        self.procs = [k for k, op, _ in self.ins if op == 46]

    def proc_of(self, cell):
        p = [x for x in self.procs if x <= cell]
        return p[-1] if p else 0

    def body(self, proc):
        i = self.at[proc] + 1
        out = []
        while i < len(self.ins) and self.ins[i][1] != 46:
            out.append(self.ins[i])
            i += 1
        return out

    def switch_cases(self, proc=None):
        """{case value: target cell} of every SWITCH in a function (main by default)."""
        proc = self.proc_of(self.h['cip'] // 8) if proc is None else proc
        out = {}
        for k, op, a in self.body(proc):
            if op == 129:
                t = k + a[0] // 8
                if t in self.at and self.ins[self.at[t]][1] == 130:
                    n = self.c[t + 1]
                    for i in range(n):
                        vc = t + 3 + 2 * i
                        out[self.c[vc] & self.M] = vc + self.c[vc + 1] // 8
        return out

    def calls_from(self, cell, limit=12):
        """CALL targets on the straight path from cell (the case's branch) until a JUMP / RETN."""
        i = self.at.get(cell)
        if i is None:
            return []
        out = []
        for k, op, a in self.ins[i:i + limit]:
            if op == 49:
                out.append(k + a[0] // 8)
            if op in (51, 48, 47):
                break
        return out

    def consts(self, proc):
        return [a[0] & self.M for k, op, a in self.body(proc) if op == 39 and a]

    def callees(self, proc):
        return [k + a[0] // 8 for k, op, a in self.body(proc) if op == 49 and a]


def script_lines(romfs, labels):
    """{placement script hash: [message label, ...]} over every script: main's SWITCH case -> the functions its branch
    CALLs -> every message-label hash those functions (and what they call, 3 deep) push, in code order. labels =
    {label hash: label}. Hashes appearing in several scripts keep the first non-empty list."""
    import os
    import la_gfpak
    p = la_gfpak.Pack(os.path.join(romfs, 'bin/archive/script_amx.gfpak'))
    out = {}
    for i in range(len(p.entries)):
        d = p.data(i)
        if header(d)['magic'] != 0xF1E1:
            continue
        s = Script(d)

        def walk(proc, depth, seen):
            if proc in seen or depth > 3 or proc not in s.at:
                return []
            seen.add(proc)
            r = [labels[v] for v in s.consts(proc) if v in labels]
            for cp in s.callees(proc):
                r += walk(cp, depth + 1, seen)
            return r
        for hv, t in s.switch_cases().items():
            got = []
            for f in s.calls_from(t):
                for x in walk(f, 0, set()):
                    if x not in got:
                        got.append(x)
            if hv and (hv not in out or (got and not out[hv][1])):
                out[hv] = (i, got)
    return out
