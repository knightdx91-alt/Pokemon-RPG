#!/usr/bin/env python3
"""Legends Z-A .truiv view files (UIKit): dump each screen's components (Body, GridPanel, Button, Cursor, Gauge, Shortcut,
OptionGuide) with their settings, read schema-less. A .truiv pack holds the view FlatBuffer(s) + the SARCs; root field 0 = the
components: {0 type name, 1 [ubyte] = a nested FlatBuffer of settings (0 instance name, 1 class "[GF]UIKit...", ...), 2 child
components}. GridPanel settings: 1 cursor name, 2 (columns, rows), 4 cells [{0 button, 1 (x, y), 2 span}], sound events
(5 select, 6 cursor return, 10 catch, 11 release) when the panel has its own. Buttons are bound to layout parts by the
screen code, not here.

    python3 tools/za_truiv.py <file.truiv>
"""
import struct, sys
def u32(b,o): return struct.unpack_from('<I',b,o)[0]
def i32(b,o): return struct.unpack_from('<i',b,o)[0]
def is_str(b,p):
    if p+4>len(b) or p%4: return None
    n=u32(b,p)
    if 0<n<300 and p+4+n<len(b) and b[p+4+n]==0:
        s=b[p+4:p+4+n]
        if all(32<=c<127 for c in s): return s.decode()
    return None
def is_table(b,p):
    if p+4>len(b) or p%4: return False
    vt=p-i32(b,p)
    if vt<0 or vt+4>len(b) or vt%2: return False
    vl,tl=struct.unpack_from('<HH',b,vt)
    if not(vl>=4 and vl%2==0 and vl<256 and 4<=tl<4096): return False
    for k in range((vl-4)//2):
        o=struct.unpack_from('<H',b,vt+4+2*k)[0]
        if o and o>=tl: return False
    return True
def fmtval(b,q,size):
    raw=b[q:q+size]
    if size==1: return 'u8=%d'%raw[0]
    if size==2: return 'u16=%d'%struct.unpack('<H',raw)[0]
    if size>=4:
        v=u32(b,q); f=struct.unpack_from('<f',b,q)[0]
        return 'u32=%d f=%.5g'%(v,f) + (' +%s'%raw[4:].hex() if size>4 else '')
    return raw.hex()
def dump(b,p,ind=0,depth=0):
    if depth>14: print(' '*ind+'...'); return
    vt=p-i32(b,p); vl,tl=struct.unpack_from('<HH',b,vt)
    offs=[(i,struct.unpack_from('<H',b,vt+4+2*i)[0]) for i in range((vl-4)//2)]
    present=sorted([o for _,o in offs if o]+[tl])
    for i,o in offs:
        if not o: continue
        size=present[present.index(o)+1]-o
        q=p+o; pre=' '*ind+'%d:'%i
        if size>=4 and q%4==0:
            t=q+u32(b,q)
            if t<len(b):
                s=is_str(b,t)
                if s is not None: print(pre,repr(s)); continue
                if is_table(b,t): print(pre,'{'); dump(b,t,ind+2,depth+1); continue
                if t%4==0 and t+4<=len(b):
                    n=u32(b,t)
                    if 0<n<500 and t+4+4*n<=len(b):
                        el=[t+4+4*k+u32(b,t+4+4*k) for k in range(n)]
                        if all(e<len(b) and (is_table(b,e) or is_str(b,e) is not None) for e in el):
                            print(pre,'[%d]'%n)
                            for k,e in enumerate(el):
                                ss=is_str(b,e)
                                if ss is not None: print(' '*(ind+2)+'%d: %r'%(k,ss))
                                else: print(' '*(ind+2)+'#%d {'%k); dump(b,e,ind+4,depth+1)
                            continue
                    if 0<n<64 and t+4+n<=len(b) and u32(b,q)<len(b) and u32(b,q)>4:
                        print(pre,'vec?n=%d %s'%(n,b[t+4:t+4+min(n*4,32)].hex())); continue
        print(pre,fmtval(b,q,size))
if False:
  b=open(sys.argv[1],"rb").read(); dump(b,u32(b,0))

def comps(b,p,ind=0):
    vt=p-i32(b,p)
    def fld(i):
        o=struct.unpack_from('<H',b,vt+4+2*i)[0] if 4+2*i < struct.unpack_from('<H',b,vt)[0] else 0
        return p+o if o else None
    q=fld(0)
    if q is None: return
    t=q+u32(b,q); n=u32(b,t)
    for k in range(n):
        e=t+4+4*k+u32(b,t+4+4*k)
        evt=e-i32(b,e)
        def ef(i):
            vl=struct.unpack_from('<H',b,evt)[0]
            o=struct.unpack_from('<H',b,evt+4+2*i)[0] if 4+2*i<vl else 0
            return e+o if o else None
        nm=is_str(b,ef(0)+u32(b,ef(0)))
        print(' '*ind+'== %s'%nm)
        q1=ef(1)
        if q1:
            t1=q1+u32(b,q1); n1=u32(b,t1); sub=b[t1+4:t1+4+n1]
            try: dump(sub,u32(sub,0),ind+4)
            except Exception as ex: print(' '*(ind+4),'ERR',ex,sub[:40].hex())
        q2=ef(2)
        if q2:
            # children components
            comps(b,e,ind+2) if False else None
            t2=q2+u32(b,q2); n2=u32(b,t2)
            for kk in range(n2):
                e2=t2+4+4*kk+u32(b,t2+4+4*kk)
                # wrap: treat e2 as a component; reuse via fake parent
                sub_print(b,e2,ind+2)
def sub_print(b,e,ind):
    evt=e-i32(b,e); vl=struct.unpack_from('<H',b,evt)[0]
    def ef(i):
        o=struct.unpack_from('<H',b,evt+4+2*i)[0] if 4+2*i<vl else 0
        return e+o if o else None
    nm=is_str(b,ef(0)+u32(b,ef(0)))
    print(' '*ind+'== %s'%nm)
    q1=ef(1)
    if q1:
        t1=q1+u32(b,q1); n1=u32(b,t1); sub=b[t1+4:t1+4+n1]
        try: dump(sub,u32(sub,0),ind+4)
        except Exception as ex: print(' '*(ind+4),'ERR',ex)
    q2=ef(2)
    if q2:
        t2=q2+u32(b,q2); n2=u32(b,t2)
        for kk in range(n2):
            sub_print(b,t2+4+4*kk+u32(b,t2+4+4*kk),ind+2)
b=open(sys.argv[1],'rb').read()
root=u32(b,0)
vt=root-i32(b,root); q=root+struct.unpack_from('<H',b,vt+4)[0]
t=q+u32(b,q)
for k in range(u32(b,t)): sub_print(b,t+4+4*k+u32(b,t+4+4*k),0)
