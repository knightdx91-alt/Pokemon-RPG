"""Minimal glTF binary reader (accessors, primitives with their material names) for the region kit tools."""
import json,struct,numpy as np
def raw(p):
    b=open(p,'rb').read(); jl=struct.unpack('<I',b[12:16])[0]; j=json.loads(b[20:20+jl]); bin_=b[20+jl+8:]
    def acc(i):
        a=j['accessors'][i]; bv=j['bufferViews'][a['bufferView']]; n={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}[a['type']]
        dt={5126:np.float32,5125:np.uint32,5123:np.uint16,5121:np.uint8,5122:np.int16,5120:np.int8}[a['componentType']]
        o=bv.get('byteOffset',0)+a.get('byteOffset',0); st=bv.get('byteStride')
        isz=np.dtype(dt).itemsize*n
        if st and st!=isz:
            arr=np.frombuffer(bin_,np.uint8,st*(a['count']-1)+isz,o)
            return np.stack([np.frombuffer(arr[k*st:k*st+isz].tobytes(),dt) for k in range(a['count'])])
        r=np.frombuffer(bin_,dt,a['count']*n,o).reshape(-1,n)
        if a.get('normalized'): r=r.astype(np.float32)/np.iinfo(dt).max
        return r
    return j,acc
def load(p):
    j,acc=raw(p); out={}
    for m in j['meshes']:
        for k,p_ in enumerate(m['primitives']):
            d={kk:acc(v) for kk,v in p_['attributes'].items()}; d['IDX']=acc(p_['indices'])
            d['mat']=j['materials'][p_['material']]['name'] if 'material' in p_ else None
            out['%s#%d'%(m['name'],k)]=d
    return out
