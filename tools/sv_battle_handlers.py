#!/usr/bin/env python3
"""Scarlet battle handler map: (key, getter) lookups for items (name hash) / abilities / moves (id) in main data
0x44f1000..0x4500000, each getter -> a table of (event number, handler function). Needs /tmp/svx/main.raw indexed by
sv_code.py and /tmp/svx/data/out/sv_names.json (sv_data.py). Writes /tmp/svx/data/battle_handlers.json. See
decomp/scarlet/BATTLE.md."""
import sys,struct,json,collections; sys.path.insert(0,'/home/user/Pokemon-RPG/tools'); import sv_code as s
m,idx=s.load(); b=bytes(m)
fs={a for a,_ in idx['funcs']}
gi={a:k for k,(a,_) in enumerate(idx['funcs'])}
N=json.load(open('/tmp/svx/data/out/sv_names.json'))
GLO,GHI=0x2d0e000,0x2d20000            # table getters
lo,hi=0x44e0000,0x4510000
# walk the region in 16-byte pairs (key, func)
pairs=[]
a=0x44f1000
while a<0x4500000:
    k,f=struct.unpack_from('<QQ',b,a)
    if f in fs: pairs.append((a,k,f))
    a+=16
maps={'item':[], 'ability':[], 'move':[]}
handlers=[]
for a,k,f in pairs:
    if GLO<=f<GHI:
        if k>0xffffffff: maps['item'].append((k,f))
        elif a<0x44f7dd0: maps['ability'].append((k,f))
        else: maps['move'].append((k,f))
    else:
        handlers.append((a,k,f))
print({k:len(v) for k,v in maps.items()}, 'handler pairs', len(handlers))
haddr={a:(k,f) for a,k,f in handlers}
# every table start = a handler-pair address referenced by code
refd=set()
for fi,l in idx['refs'].items():
    for (src,t,kk) in l:
        if t in haddr: refd.add(t)
starts=sorted(refd)
def table_of(g):
    ts=[t for (src,t,kk) in idx['refs'].get(gi[g],[]) if t in haddr]
    if not ts: return None
    t=ts[0]; out=[]
    while t in haddr:
        out.append(haddr[t]); t+=16
        if t in refd: break
    return [[e,hex(fn)] for e,fn in out]
res={}
for kind,lst in maps.items():
    d={}
    for k,g in lst:
        name=None
        if kind=='ability' and k<len(N['abilities']): name=N['abilities'][k]
        if kind=='move' and k<len(N['moves']): name=N['moves'][k]
        d[str(k) if kind!='item' else '%016x'%k]={'name':name,'getter':hex(g),'handlers':table_of(g)}
    res[kind]=d
    print(kind, len(d), 'with tables', sum(1 for v in d.values() if v['handlers']))
json.dump(res,open('/tmp/svx/data/battle_handlers.json','w'),indent=1)
A=res['ability']
for aid in ('22','65','288','289','281','282','26','2'): print(aid, A.get(aid,{}).get('name'), A.get(aid,{}).get('handlers'))
M=res['move']; print('moves sample', [(k,v['name'],len(v['handlers'] or [])) for k,v in list(M.items())[:6]])
