#!/usr/bin/env python3
"""Lua 5.4 bytecode splitter for Scarlet / Violet's scripts (romfs script/lua/bin/release/*.blua).

unluac decompiles a whole chunk at once and gives up on the entire file when one function trips it (main.blua does).
This reads the chunk, then writes each function as its own small chunk:
  - the parent with every child function replaced by a stub (same parameters, vararg flag and upvalues, body = return),
    so the parent's own statements decompile with the children shown as `function ... end` placeholders;
  - each child, recursively, as the main function of its own chunk.
A function that unluac can't decompile is printed as unluac's disassembly instead, and its children are still
decompiled one by one. Output: one .lua per script with every function under a `-- @fn <path>` header
(path = child indexes from the main chunk, e.g. 0.12.3).

    python3 tools/sv_luasplit.py <file.blua> <out.lua> [--unluac ~/tools/unluac/unluac.jar] [--jobs 4]
"""
import argparse
import os
import struct
import subprocess
import sys
import tempfile

VARARGPREP = 81
RETURN0 = 71
CLOSURE = 79


class Reader:
    def __init__(self, b):
        self.b = b
        self.p = 0

    def byte(self):
        v = self.b[self.p]
        self.p += 1
        return v

    def raw(self, n):
        v = self.b[self.p:self.p + n]
        self.p += n
        return v

    def size(self):
        x = 0
        while True:
            c = self.byte()
            x = (x << 7) | (c & 0x7F)
            if c & 0x80:
                return x

    def string(self):
        n = self.size()
        return None if n == 0 else self.raw(n - 1)


def w_size(x):
    out = [x & 0x7F | 0x80]
    x >>= 7
    while x:
        out.append(x & 0x7F)
        x >>= 7
    return bytes(reversed(out))


def w_string(s):
    return w_size(0) if s is None else w_size(len(s) + 1) + s


class Proto:
    __slots__ = ("source", "line", "lastline", "nparams", "vararg", "maxstack", "code", "consts", "upvals", "protos",
                 "debug")


def read_proto(r):
    f = Proto()
    f.source = r.string()
    f.line = r.size()
    f.lastline = r.size()
    f.nparams, f.vararg, f.maxstack = r.byte(), r.byte(), r.byte()
    n = r.size()
    f.code = r.raw(4 * n)
    start = r.p
    for _ in range(r.size()):
        t = r.byte()
        if t in (3, 19):
            r.raw(8)
        elif t in (4, 20):
            r.string()
        elif t not in (0, 1, 17):
            raise ValueError("constant type %d" % t)
    f.consts = r.b[start:r.p]
    f.upvals = [r.raw(3) for _ in range(r.size())]
    f.protos = [read_proto(r) for _ in range(r.size())]
    start = r.p
    r.raw(r.size())                                   # lineinfo
    for _ in range(r.size()):                          # abslineinfo
        r.size(); r.size()
    for _ in range(r.size()):                          # locvars
        r.string(); r.size(); r.size()
    for _ in range(r.size()):                          # upvalue names
        r.string()
    f.debug = r.b[start:r.p]
    return f


def stub(f):
    s = Proto()
    s.source, s.line, s.lastline = None, f.line, f.lastline
    s.nparams, s.vararg, s.maxstack = f.nparams, f.vararg, max(2, f.nparams + 1)
    code = b""
    if f.vararg:
        code += struct.pack("<I", VARARGPREP | (f.nparams << 7))
    s.code = code + struct.pack("<I", RETURN0)
    s.consts = w_size(0)
    s.upvals = f.upvals
    s.protos = []
    s.debug = w_size(0) * 4
    return s


def write_proto(f):
    out = [w_string(f.source), w_size(f.line), w_size(f.lastline), bytes([f.nparams, f.vararg, f.maxstack]),
           w_size(len(f.code) // 4), f.code, f.consts, w_size(len(f.upvals))]
    out += f.upvals
    out.append(w_size(len(f.protos)))
    out += [write_proto(c) for c in f.protos]
    out.append(f.debug)
    return b"".join(out)


def env_flags(f, parent_env):
    """Which of f's upvalues are _ENV (the main chunk's upvalue 0, passed down through instack=0 links)."""
    return [u[0] == 0 and parent_env[u[1]] if u[1] < len(parent_env) else False for u in f.upvals]


def chunk(header, f, children_stubbed, env=None):
    """f as a standalone chunk. env = f's _ENV flags, or None when f is the real main function.
    A lifted function is wrapped in a synthetic main (one upvalue, _ENV) that holds it as its only closure: its _ENV
    upvalue points at main's _ENV, every other upvalue at one of main's registers, so unluac can name them all."""
    g = Proto()
    for k in Proto.__slots__:
        setattr(g, k, getattr(f, k))
    if children_stubbed:
        g.protos = [stub(c) for c in f.protos]
    if env is None:
        return header + bytes([len(f.upvals)]) + write_proto(g)
    base = max([u[1] for u in f.upvals if u[0] == 1] + [-1]) + 1
    ups, extra = [], 0
    for u, e in zip(f.upvals, env):
        if e:
            ups.append(bytes([0, 0, u[2]]))
        elif u[0] == 1:
            ups.append(u)
        else:
            ups.append(bytes([1, base + extra, u[2]]))
            extra += 1
    g.upvals = ups
    a = base + extra
    m = Proto()
    m.source, m.line, m.lastline, m.nparams, m.vararg = None, 0, 0, 0, 1
    m.maxstack = min(255, a + 2)
    m.code = struct.pack("<III", VARARGPREP, CLOSURE | (a << 7), RETURN0 | (1 << 7) | (1 << 24))
    m.consts = w_size(0)
    m.upvals = [bytes([1, 0, 0])]
    m.protos = [g]
    m.debug = w_size(0) * 4
    return header + b"\x01" + write_proto(m)


def run_unluac(jar, data, disasm=False):
    with tempfile.NamedTemporaryFile(suffix=".luac", delete=False) as t:
        t.write(data)
        name = t.name
    try:
        cmd = ["java", "-Xss64m", "-jar", jar] + (["--disassemble"] if disasm else []) + [name]
        p = subprocess.run(cmd, capture_output=True, timeout=600)
        ok = p.returncode == 0 and b"Exception" not in p.stderr
        return ok, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return False, "", "timeout"
    finally:
        os.unlink(name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("blua")
    ap.add_argument("out")
    ap.add_argument("--unluac", default=os.path.expanduser("~/tools/unluac/unluac.jar"))
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--depth", type=int, default=1, help="split this many levels below the main chunk")
    a = ap.parse_args()
    b = open(a.blua, "rb").read()
    assert b[:5] == b"\x1bLuaT", "not Lua 5.4 bytecode"
    header = b[:31]                                   # signature .. LUAC_NUM
    r = Reader(b)
    r.p = 31
    r.byte()                                          # main closure's upvalue count
    top = read_proto(r)
    assert r.p == len(b), "trailing bytes: %d" % (len(b) - r.p)

    # jobs: (path, proto, stub children?) -- split to --depth, deeper functions stay inline in their parent's output
    jobs = []

    def plan(path, f, d, env):
        split = d < a.depth and f.protos
        jobs.append((path, f, bool(split), env))
        if split:
            mine = env if env is not None else [i == 0 for i in range(len(f.upvals))]
            for i, c in enumerate(f.protos):
                plan(path + "." + str(i) if path else str(i), c, d + 1, env_flags(c, mine))
    plan("", top, 0, None)
    retried = set()
    print("%s: %d functions at the top, %d jobs" % (a.blua, len(top.protos), len(jobs)), file=sys.stderr)

    tmp = tempfile.mkdtemp(prefix="luasplit")
    driver = os.path.join(os.path.dirname(a.unluac), "driver")
    results = {}

    def batch(round_jobs):
        """Decompile every job's chunk in a.jobs JVMs; returns {path: (ok, text)}."""
        files = []
        for n, (path, f, split, env) in enumerate(round_jobs):
            fn = os.path.join(tmp, "%d.luac" % n)
            with open(fn, "wb") as o:
                o.write(chunk(header, f, split, env))
            files.append(fn)
        lists = []
        for k in range(a.jobs):
            ln = os.path.join(tmp, "list%d.txt" % k)
            with open(ln, "w") as o:
                o.write("\n".join(files[k::a.jobs]))
            lists.append(ln)
        procs = [subprocess.Popen(["java", "-Xmx2g", "-Xss256m", "-cp", a.unluac + os.pathsep + driver, "UnluacBatch", ln],
                                  stderr=subprocess.DEVNULL) for ln in lists]
        for pr in procs:
            pr.wait()
        out = {}
        for (path, f, split, env), fn in zip(round_jobs, files):
            if os.path.exists(fn + ".lua"):
                out[path] = (True, open(fn + ".lua", encoding="utf-8", errors="replace").read())
            else:
                err = open(fn + ".err").read().strip() if os.path.exists(fn + ".err") else "no output"
                dis = open(fn + ".dis", encoding="utf-8", errors="replace").read() if os.path.exists(fn + ".dis") else ""
                out[path] = (False, "-- unluac failed: %s\n%s" % (err, dis))
            for ext in ("", ".lua", ".err", ".dis"):
                if os.path.exists(fn + ext):
                    os.unlink(fn + ext)
        return out

    rnd = 0
    while jobs:
        rnd += 1
        print("round %d: %d chunks" % (rnd, len(jobs)), file=sys.stderr)
        res = batch(jobs)
        nxt = []
        for path, f, split, env in jobs:
            ok, text = res[path]
            if ok:
                results[path] = ("split" if (split and rnd > 1 and path in retried) else "ok", text)
            elif not split and f.protos:
                retried.add(path)
                nxt.append((path, f, True, env))      # again with its children split out
                mine = env if env is not None else [i == 0 for i in range(len(f.upvals))]
                for i, c in enumerate(f.protos):
                    nxt.append(((path + "." if path else "") + str(i), c, False, env_flags(c, mine)))
            else:
                results[path] = ("disasm", text)
        jobs = nxt

    def key(p):
        return [int(x) for x in p.split(".")] if p else []
    stats = {}
    with open(a.out, "w") as o:
        o.write("-- %s, decompiled with unluac via tools/sv_luasplit.py\n" % os.path.basename(a.blua))
        o.write("-- Each function is its own section (@fn path = child indexes from the main chunk); inside a parent,\n")
        o.write("-- split-out children show as empty placeholders. Names are hashed in the original (see lua_names).\n")
        for p in sorted(results, key=key):
            how, text = results[p]
            stats[how] = stats.get(how, 0) + 1
            o.write("\n-- @fn %s [%s]\n" % (p or "main", how))
            o.write(text)
    print("done:", stats, file=sys.stderr)


if __name__ == "__main__":
    main()
