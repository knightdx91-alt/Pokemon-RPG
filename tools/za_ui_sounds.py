#!/usr/bin/env python3
"""Legends Z-A's menu sounds (romfs audio/wwise/bin/Switch/UI.bnk) -> game/assets/sound/za_ui/<EVENT>.ogg.

    python3 tools/za_ui_sounds.py <z-a romfs> <game dir> [vgmstream-cli]

Wwise bank: sections (tag, u32 size). HIRC objects (u8 type, u32 size, u32 id): Event (4) = u8 action count + action ids;
Action (3) = u16 type (0x04xx = play) + u32 target; Sound (2) = u32 plugin, u8 stream type, u32 media id; containers
(5 random / 7 switch / 9 layer) own the sounds whose bodies name them. Event ids = FNV-1 32 of the lower-cased name.
Media: DIDX (u32 id, u32 offset, u32 size) into DATA, WEM files in Wwise Vorbis; decoded with vgmstream (built from
github.com/vgmstream/vgmstream) to WAV, then to Ogg with ffmpeg if present (else WAV is kept).
"""
import os
import struct
import subprocess
import sys

EVENTS = ["PLAY_UI_COMMON_SELECT", "PLAY_UI_COMMON_DECIDE", "PLAY_UI_COMMON_CANCEL", "PLAY_UI_COMMON_OPEN",
          "PLAY_UI_COMMON_CLOSE", "PLAY_UI_COMMON_TAB", "PLAY_UI_COMMON_BEEP", "PLAY_UI_COMMON_SELECT_POKE",
          "PLAY_UI_COMMON_DECIDE_POKE", "PLAY_UI_COMMON_TAB_POKE", "PLAY_UI_COMMON_REPORT", "PLAY_UI_COMMON_RECOVERY",
          "PLAY_UI_COMMON_RADERCHART", "PLAY_UI_CONFIG_SELECT", "PLAY_UI_CONFIG_SLIDE", "PLAY_UI_CONFIG_CANCEL",
          "PLAY_UI_PAGE_SCROLL", "PLAY_UI_TITLE_OPEN", "PLAY_UI_MAP_ONCURSOR", "PLAY_UI_POKEDEX_ROAR",
          # the UI kit's default sounds (ui/system/bin/uvc_project_setting.bin) and the bag's own
          "PLAY_UI_COMMON_CURSOR_RETURN", "PLAY_UI_COMMON_SELECT_END", "PLAY_UI_COMMON_CURSOR_PAUSE",
          "PLAY_UI_COMMON_PAGE_SWTICH", "PLAY_UI_COMMON_CATCH", "PLAY_UI_COMMON_RELEASE", "PLAY_UI_COMMON_ERROR",
          "PLAY_UI_COMMON_SORT_COMPLETION", "PLAY_UI_BAG_FAVORITE", "PLAY_UI_BAG_FAVORITE_REMOVE",
          "PLAY_UI_COMMON_CATCH_POKE", "PLAY_UI_COMMON_RELEASE_POKE", "PLAY_UI_BOX_LIST_IN", "PLAY_UI_BOX_LIST_OUT", "PLAY_UI_COMMON_WAZA_ACQUIRE", "PLAY_UI_COMMON_ITEM_COUNT", "PLAY_UI_COMMON_ITEM_MINUS", "PLAY_UI_COMMON_MONEY_MINUS", "PLAY_UI_COMMON_REGISTER", "PLAY_UI_COMMON_REGISTER_OUT", "PLAY_UI_SHOP_BULKBUY_ON", "PLAY_UI_SHOP_BULKBUY_OFF", "PLAY_UI_SHOP_ITEM_MINUS", "PLAY_UI_SHOP_ITEM_PLUS", "PLAY_UI_COMMON_MONEY_PLUS", "PLAY_UI_MAP_PIN_SET", "PLAY_UI_MAP_PIN_REMOVE", "PLAY_UI_MAP_WARP", "PLAY_UI_MAP_GUIDE_SET", "PLAY_UI_MAP_GUIDE_REMOVE", "PLAY_UI_POKEDEX_STOP", "PLAY_UI_COMMON_JUDGE", "PLAY_UI_COMMON_MARKING", "PLAY_UI_CONFIG_BGM_VOL", "PLAY_UI_CONFIG_SE_VOL", "PLAY_UI_CONFIG_PM_VOL", "PLAY_UI_COMMON_RESET", "PLAY_UI_COMMON_REPLACE", "PLAY_UI_COMMON_REMOVE", "PLAY_UI_COMMON_MESSAGE_ON"]


def fnv1(s):
    h = 0x811c9dc5
    for c in s.lower().encode():
        h = (h * 0x01000193) & 0xffffffff
        h ^= c
    return h


def main(romfs, game, vgm="vgmstream-cli"):
    b = open(os.path.join(romfs, "audio/wwise/bin/Switch/UI.bnk"), "rb").read()
    o, secs = 0, {}
    while o < len(b):
        tag, n = b[o:o + 4], struct.unpack_from("<I", b, o + 4)[0]
        secs[tag] = (o + 8, n)
        o += 8 + n
    s, _ = secs[b"HIRC"]
    cnt = struct.unpack_from("<I", b, s)[0]
    q, objs = s + 4, {}
    for _ in range(cnt):
        t = b[q]
        ln, oid = struct.unpack_from("<II", b, q + 1)
        objs[oid] = (t, b[q + 9:q + 5 + ln])
        q += 5 + ln
    s, n = secs[b"DIDX"]
    d0, _ = secs[b"DATA"]
    didx = {}
    for k in range(n // 12):
        mid, off, sz = struct.unpack_from("<III", b, s + 12 * k)
        didx[mid] = (d0 + off, sz)

    def media(oid, depth=0):
        if depth > 6 or oid not in objs:
            return []
        t, body = objs[oid]
        if t == 2:
            return [struct.unpack_from("<I", body, 5)[0]]
        out = []
        for so, (st, sb) in objs.items():
            if st in (2, 5, 7, 9) and so != oid and struct.pack("<I", oid) in sb[:60]:
                out += media(so, depth + 1)
        return out

    out = os.path.join(game, "assets/sound/za_ui")
    os.makedirs(out, exist_ok=True)
    tmp = "/tmp/za_ui_wem"
    os.makedirs(tmp, exist_ok=True)
    for name in EVENTS:
        ev = objs.get(fnv1(name))
        if not ev:
            print("missing", name)
            continue
        body = ev[1]
        meds = []
        for a in struct.unpack_from("<%dI" % body[0], body, 1):
            if a in objs and objs[a][0] == 3:
                at, tgt = struct.unpack_from("<HI", objs[a][1], 0)
                if at >> 8 == 4:
                    meds += [m for m in media(tgt) if m in didx]
        if not meds:
            print("no media", name)
            continue
        off, sz = didx[meds[0]]
        wem = os.path.join(tmp, name + ".wem")
        wav = os.path.join(tmp, name + ".wav")
        open(wem, "wb").write(b[off:off + sz])
        subprocess.run([vgm, "-o", wav, wem], check=True, capture_output=True)
        ogg = os.path.join(out, name + ".ogg")
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-c:a", "libvorbis", "-q:a", "5", ogg])
        if r.returncode != 0:
            os.replace(wav, os.path.join(out, name + ".wav"))
        print(name, meds[0])


if __name__ == "__main__":
    main(*sys.argv[1:])
