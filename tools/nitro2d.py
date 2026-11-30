"""Nitro 2D decoders (NCGR tiles, NCLR palettes, NSCR tilemaps) and a tilemap renderer, for Platinum's prebuilt NARCs.

DS colours become 8-bit as floor(c * 255 / 31) (the conversion the decomp's PNGs use). render() places each 8x8 tile
per the NSCR entry (tile index, H/V flip, palette bank); colour 0 is transparent unless transparent=False;
bpp8=True for 256-colour BGs (colour index = pixel, no palette bank).
"""
import struct
from PIL import Image


def narc_files(path):
    import ndspy.narc
    return ndspy.narc.NARC(open(path, 'rb').read()).files

def block(d, magic):
    off=struct.unpack_from('<H',d,0xC)[0]
    while off<len(d):
        m=d[off:off+4]; sz=struct.unpack_from('<I',d,off+4)[0]
        if m==magic: return d[off+8:off+sz]
        off+=sz
def ncgr(d):
    b=block(d,b'RAHC')
    h,w,bd=struct.unpack_from('<HHI',b,0); dsz,doff=struct.unpack_from('<II',b,0x10)
    data=b[0x18:0x18+dsz]
    tiles=[]
    if bd==3:
        for t in range(len(data)//32):
            px=[]
            for by in data[t*32:t*32+32]: px+= [by&15, by>>4]
            tiles.append(px)
    else:
        for t in range(len(data)//64): tiles.append(list(data[t*64:t*64+64]))
    return tiles,(w,h,bd)
def nclr(d):
    b=block(d,b'TTLP')
    bd,_,sz,off=struct.unpack_from('<IIII',b,0)
    raw=b[0x10:0x10+sz]
    cols=[struct.unpack_from('<H',raw,i)[0] for i in range(0,len(raw),2)]
    return [((c&31)*255//31,((c>>5)&31)*255//31,((c>>10)&31)*255//31) for c in cols]
def nscr(d):
    b=block(d,b'NRCS')
    w,h,_,sz=struct.unpack_from('<HHII',b,0)
    raw=b[0xC:0xC+sz]
    return w,h,[struct.unpack_from('<H',raw,i)[0] for i in range(0,len(raw),2)]
def render(tiles, pal, scr, paloverride=None, transparent=True, bpp8=False):
    w,h,ents=scr
    im=Image.new('RGBA',(w,h),(0,0,0,0)); p=im.load()
    tw=w//8
    for i,e in enumerate(ents):
        ti=e&0x3ff; hf=(e>>10)&1; vf=(e>>11)&1; pb=e>>12
        if paloverride is not None: pb=paloverride
        if ti>=len(tiles): continue
        t=tiles[ti]
        cx=(i%tw)*8; cy=(i//tw)*8
        for y in range(8):
            for x in range(8):
                v=t[(7-y if vf else y)*8+(7-x if hf else x)]
                if v==0 and transparent: continue
                ci=v if bpp8 else pb*16+v
                c=pal[ci] if ci<len(pal) else (255,0,255)
                p[cx+x,cy+y]=c+(255,)
    return im
