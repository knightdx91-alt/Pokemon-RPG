#!/usr/bin/env python3
"""Let's Go Eevee's own music -> the "Pokémon" app's assets (music/lge_<name>.ogg + .json).

    python3 tools/lge_music.py <dir with BGM_Common.bnk and the .wem files> <out dir> [vgmstream-cli]

Let's Go's sound is Wwise (bank version 128, bin/sound/NX64/wwise/bank/). Its field music is ONE Music Switch Container in
BGM_Common.bnk on the state group "bgm_field", whose state values are Let's Go's own place names (FNV-1 32 of the lower-
cased name, as Wwise hashes names; cracked against guesses): masara (Pallet Town), road1, road2, road4, tokiwa, nibi,
hanada, kuchiba, tamamushi, shion, silent, annai, ajito, naminori, pokecen, gym, labo (Oak's lab), cycling, game_corner,
st_anne (the S.S. Anne), + more not yet named. ONLY=<state,...> renders just those (vorbis output isn't byte-stable, so
re-rendering every song changes every file). The battle switch ("bgm_battle") has vs_wild, vs_trainer, vs_gymleader, vs_champ, eye_shisen01, eye_rocket, win_win1..3, none.
Each state leads to a Music Random/Sequence container -> segments -> tracks -> streamed .wem files (Wwise Opus, fmt 0x3039,
decoded by vgmstream with FFmpeg). A song = its segments in playlist order, written as one ogg; the loop point in the json
is after the first segment when that is a short intro (< 6 s), else the whole file loops. The playlist's own loop rules
aren't decoded: that split is OUR reading, not checked by ear. Event names (Play_BGM_field, Push_BGM_field_to_battle ...)
are strings in the program (exefs main).
"""
import json
import os
import struct
import subprocess
import sys
import wave

SONGS = {'masara': 'lge_masara', 'road1': 'lge_road1', 'labo': 'lge_labo', 'pokecen': 'lge_pokecen',
         'road2': 'lge_road2', 'road4': 'lge_road4', 'tokiwa': 'lge_tokiwa', 'nibi': 'lge_nibi', 'gym': 'lge_gym',
         'otukimi': 'lge_otsukimi', 'hanada': 'lge_hanada', 'kuchiba': 'lge_kuchiba', 'shion': 'lge_shion', 'tamamushi': 'lge_tamamushi', 'game_corner': 'lge_game_corner',
         'ajito': 'lge_ajito', 'st_anne': 'lge_st_anne', 'cycling': 'lge_cycling', 'go_park': 'lge_go_park',
         'vs_wild': 'lge_vs_wild', 'vs_trainer': 'lge_vs_trainer', 'eye_shisen01': 'lge_eye_trainer',
         'vs_gymleader': 'lge_vs_gymleader', 'vs_champ': 'lge_vs_champ', 'win_win1': 'lge_win_wild', 'win_win2': 'lge_win_trainer', 'win_win3': 'lge_win_gym'}


def fnv1(s):
    h = 2166136261
    for c in s.lower().encode():
        h = (h * 16777619) & 0xffffffff
        h ^= c
    return h


def hirc(path):
    b = open(path, 'rb').read()
    o, objs = 0, {}
    while o < len(b):
        tag, sz = b[o:o + 4], struct.unpack_from('<I', b, o + 4)[0]
        if tag == b'HIRC':
            cnt, p = struct.unpack_from('<I', b, o + 8)[0], o + 12
            for _ in range(cnt):
                t = b[p]
                ln, oid = struct.unpack_from('<II', b, p + 1)
                objs[oid] = (t, b[p + 9:p + 5 + ln])
                p += 5 + ln
        o += 8 + sz
    return objs


def u32s(body):
    for sh in range(4):
        for v in struct.unpack_from('<%dI' % ((len(body) - sh) // 4), body, sh):
            yield v


def state_targets(objs, names):
    """state name -> the container its leaf in a music switch's decision tree points at (u32 key, u32 node, u16, u16)."""
    want = {fnv1(n): n for n in names}
    out = {}
    for oid, (t, body) in objs.items():
        if t != 12:
            continue
        for off in range(0, len(body) - 8):
            k, node = struct.unpack_from('<II', body, off)
            if k in want and node in objs and objs[node][0] == 13:
                out.setdefault(want[k], node)
    return out


def wems_of(objs, oid, have, seen=None):
    seen = seen if seen is not None else set()
    out = []
    if oid in seen or oid not in objs:
        return out
    seen.add(oid)
    t, body = objs[oid]
    for v in u32s(body):
        if t == 11 and v in have and v not in out:
            out.append(v)
        elif v in objs and v != oid and objs[v][0] in (10, 11, 13):
            out += [x for x in wems_of(objs, v, have, seen) if x not in out]
    return out


# one-off jingles: event name (exefs strings) -> our name; event -> its Play action -> the jingle's streamed .wem
JINGLES = {'lge_heal': 'Play_jingle_kaifuku', 'lge_item_get': 'Play_Jingle_item_get', 'lge_badge_get': 'Play_Jingle_gym_batch_get'}


def jingles(src, out, vgm, objs, have):
    for name, ev in JINGLES.items():
        t, body = objs[fnv1(ev)]
        ids = []
        for a in struct.unpack_from('<%dI' % body[0], body, 1):
            for v in u32s(objs[a][1]):
                if v in objs:
                    ids += [x for x in wems_of(objs, v, have) if x not in ids]
        if not ids:
            print(name, 'no media')
            continue
        w = os.path.join(src, '%d.wav' % ids[0])
        subprocess.run([vgm, '-o', w, os.path.join(src, '%d.wem' % ids[0])], capture_output=True, check=True)
        ogg = os.path.join(out, 'sound', name + '.ogg')
        os.makedirs(os.path.dirname(ogg), exist_ok=True)
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', w, '-c:a', 'libvorbis', '-q:a', '5', ogg], check=True)
        print(name, ids[0])


def main():
    src, out = sys.argv[1], sys.argv[2]
    vgm = sys.argv[3] if len(sys.argv) > 3 else 'vgmstream-cli'
    objs = hirc(os.path.join(src, 'BGM_Common.bnk'))
    have = {int(f[:-4]) for f in os.listdir(src) if f.endswith('.wem')}
    if not os.environ.get('ONLY'):
        jingles(src, out, vgm, objs, have)
    targets = state_targets(objs, list(SONGS))
    only = [x for x in os.environ.get('ONLY', '').split(',') if x]
    if only:
        targets = {k: v for k, v in targets.items() if k in only}
    os.makedirs(os.path.join(out, 'music'), exist_ok=True)
    for state, node in targets.items():
        ids = wems_of(objs, node, have)
        wavs, lens = [], []
        for i in ids:
            w = os.path.join(src, '%d.wav' % i)
            subprocess.run([vgm, '-i', '-o', w, os.path.join(src, '%d.wem' % i)], capture_output=True, check=True)
            with wave.open(w) as f:
                lens.append(f.getnframes() / f.getframerate())
            wavs.append(w)
        lst = os.path.join(src, state + '.txt')
        open(lst, 'w').write(''.join("file '%s'\n" % w for w in wavs))
        ogg = os.path.join(out, 'music', SONGS[state] + '.ogg')
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', lst, '-c:a', 'libvorbis',
                        '-q:a', '5', ogg], check=True)
        loop = round(lens[0], 3) if lens and lens[0] < 6.0 else 0.0
        json.dump({'loop_start': loop, 'segments': [round(x, 3) for x in lens], 'state': state, 'wem': ids},
                  open(ogg[:-4] + '.json', 'w'))
        print(SONGS[state], ids, [round(x, 1) for x in lens], 'loop', loop)


if __name__ == '__main__':
    main()
