#!/usr/bin/env python3
"""Let's Go Eevee's own sound effects -> the "Pokémon" app's assets (sound/<name>.ogg).

    python3 tools/lge_sounds.py <dir with System_Common.bnk> <out dir> [vgmstream-cli]

The event names are strings in Let's Go's program (exefs main: Play_SE_System_Message, Play_SE_field_door_001_open_wood
...); Wwise ids are FNV-1 32 of the lower-cased name. Each event here has one Play action -> one Sound whose media is
embedded in the bank (DIDX / DATA), Wwise Opus or PCM, decoded by vgmstream. Events with more than one Play action (the
menu's open sound has two) take the first.
"""
import os
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lge_music import fnv1  # noqa: E402

# our name -> Let's Go's event
SOUNDS = {
    'lge_message': 'Play_SE_System_Message',          # a talk window page
    'lge_decide': 'Play_SE_System_Decide00',
    'lge_cancel': 'Play_SE_System_Cancel00',
    'lge_menu_open': 'Play_SE_System_Menu00',
    'lge_menu_close': 'Play_SE_System_Menu01',
    'lge_door_open': 'Play_SE_field_door_001_open_wood',
    'lge_door_close': 'Play_SE_field_door_002_close_wood',
    'lge_door_auto_open': 'Play_SE_field_door_004_auto_open',
    'lge_door_auto_close': 'Play_SE_field_door_005_auto_close',
    'lge_stairs': 'Play_SE_Field_gimmick_014_stair_updown',
    'lge_walk_grass': 'Play_SE_boy_walk_007_grass',
    'lge_run_grass': 'Play_SE_boy_run_007_grass',
    'lge_jump': 'Play_SE_field_001_jump',
    # Secret Techniques (hiden): names cracked by hashing guesses against the bank's events (FNV-1 32). 003 is still
    # unnamed (a guess matched only by chance: it has no Play action), so there's no tree-cutting sound yet.
    'lge_hiden_cut_in': 'Play_SE_field_hiden_008_cut_in',
    'lge_rock_move': 'Play_SE_field_hiden_001_kairiki_move',
    'lge_rock_fall': 'Play_SE_field_hiden_002_kairiki_fall',
    'lge_rock_push': 'Play_SE_field_hiden_004_kairiki_push',
    'lge_flash': 'Play_SE_field_hiden_007_flash',
    'lge_sky': 'Play_SE_field_hiden_005_sky',
    'lge_wave': 'Play_SE_field_hiden_006_wave',
    'lge_sky_jump': 'Play_SE_field_hiden_010_sky_jump',
}


def load(path):
    b = open(path, 'rb').read()
    o, objs, media, data = 0, {}, {}, 0
    while o < len(b):
        tag, sz = b[o:o + 4], struct.unpack_from('<I', b, o + 4)[0]
        if tag == b'HIRC':
            cnt, p = struct.unpack_from('<I', b, o + 8)[0], o + 12
            for _ in range(cnt):
                t = b[p]
                ln, oid = struct.unpack_from('<II', b, p + 1)
                objs[oid] = (t, b[p + 9:p + 5 + ln])
                p += 5 + ln
        elif tag == b'DIDX':
            for k in range(sz // 12):
                mid, off, ms = struct.unpack_from('<III', b, o + 8 + 12 * k)
                media[mid] = (off, ms)
        elif tag == b'DATA':
            data = o + 8
        o += 8 + sz
    return b, objs, media, data


def first_sound(objs, oid, seen=None):
    """The first Sound (HIRC type 2) under an event's action."""
    seen = seen if seen is not None else set()
    if oid in seen or oid not in objs:
        return None
    seen.add(oid)
    t, body = objs[oid]
    if t == 2:
        return oid
    for sh in range(4):
        for v in struct.unpack_from('<%dI' % ((len(body) - sh) // 4), body, sh):
            if v in objs and v != oid and objs[v][0] in (2, 3, 5, 7):
                r = first_sound(objs, v, seen)
                if r:
                    return r
    return None


def main():
    src, out = sys.argv[1], sys.argv[2]
    vgm = sys.argv[3] if len(sys.argv) > 3 else 'vgmstream-cli'
    b, objs, media, data = load(os.path.join(src, 'System_Common.bnk'))
    events = {oid: body for oid, (t, body) in objs.items() if t == 4}
    os.makedirs(os.path.join(out, 'sound'), exist_ok=True)
    for name, ev in SOUNDS.items():
        body = events.get(fnv1(ev))
        if body is None:
            print(name, 'no event', ev)
            continue
        actions = struct.unpack_from('<%dI' % body[0], body, 1)
        snd = None
        for a in actions:
            snd = first_sound(objs, a)
            if snd:
                break
        if snd is None:
            print(name, 'no sound')
            continue
        src_id = struct.unpack_from('<I', objs[snd][1], 5)[0]
        if src_id not in media:
            print(name, 'streamed media', src_id, '(not handled)')
            continue
        off, ms = media[src_id]
        wem = os.path.join(src, '%d.wem' % src_id)
        open(wem, 'wb').write(b[data + off:data + off + ms])
        wav = wem[:-4] + '.wav'
        subprocess.run([vgm, '-o', wav, wem], capture_output=True, check=True)
        ogg = os.path.join(out, 'sound', name + '.ogg')
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', wav, '-c:a', 'libvorbis', '-q:a', '5', ogg], check=True)
        print(name, ev, src_id, os.path.getsize(ogg))


if __name__ == '__main__':
    main()
