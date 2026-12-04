"""Catalogue of Wwise sound banks (.bnk): every event, what it does, which sounds it plays, and their names.

Wwise stores names only as FNV-1 32 hashes of the lower-cased name (events, buses, switches, states, game
parameters), so names are recovered by hashing candidates (strings from the game's files and program) and also the
usual forms of each (PLAY_x <-> STOP_x / PAUSE_x / RESUME_x / SET_x).

  python3 tools/wwise_catalogue.py <bank dir> <candidates.pkl | words.txt> <out dir>

Bank layout: sections (4-char tag, u32 size): BKHD (version, bank id), DIDX (u32 media id, u32 offset, u32 size)
+ DATA (embedded WEM), HIRC (u32 count, then objects: u8 type, u32 size, u32 id, body), STID (bank names).
HIRC types: 1 State, 2 Sound (body: u32 plugin, u8 stream type 0 embedded / 1 streamed / 2 prefetch, u32 media id),
3 Action (u16 type: 0x04xx play, 0x01xx stop, 0x02xx pause, 0x03xx resume, 0x12xx set state, 0x19xx set switch,
0x13xx / 0x14xx set game parameter...; u32 target), 4 Event (u8 action count, u32 action ids), 5 Random / sequence
container, 6 Switch container (v>=?), 7 Actor-mixer / switch, 8 Bus, 9 Layer container, 10 Music segment, 11 Music
track, 12 Music switch, 13 Music playlist, 14 Attenuation, 16 FX, 18 Aux bus...
"""
import sys, os, struct, pickle, collections, json, gzip

TYPES = {1: 'State', 2: 'Sound', 3: 'Action', 4: 'Event', 5: 'RandomSequence', 6: 'SwitchContainer',
         7: 'ActorMixer', 8: 'Bus', 9: 'LayerContainer', 10: 'MusicSegment', 11: 'MusicTrack', 12: 'MusicSwitch',
         13: 'MusicPlaylist', 14: 'Attenuation', 15: 'DialogueEvent', 16: 'FxShareSet', 17: 'FxCustom',
         18: 'AuxBus', 19: 'LFO', 20: 'Envelope', 21: 'AudioDevice', 22: 'TimeMod'}
ACTIONS = {0x01: 'Stop', 0x02: 'Pause', 0x03: 'Resume', 0x04: 'Play', 0x05: 'PlayAndContinue', 0x06: 'Mute',
           0x07: 'Unmute', 0x08: 'SetPitch', 0x09: 'ResetPitch', 0x0A: 'SetVolume', 0x0B: 'ResetVolume',
           0x0C: 'SetBusVolume', 0x0D: 'ResetBusVolume', 0x0E: 'SetLPF', 0x0F: 'ResetLPF', 0x10: 'UseState',
           0x11: 'UnuseState', 0x12: 'SetState', 0x13: 'SetGameParameter', 0x14: 'ResetGameParameter',
           0x19: 'SetSwitch', 0x1A: 'ToggleBypass', 0x1B: 'ResetBypass', 0x1C: 'Break', 0x1D: 'Trigger',
           0x1E: 'Seek', 0x1F: 'Release', 0x20: 'SetHPF', 0x21: 'PlayEvent', 0x22: 'ResetPlaylist',
           0x30: 'SetFX', 0x31: 'ResetFX', 0x32: 'BypassFX', 0x33: 'ResetBypassFX', 0x34: 'NoOp'}


def fnv1(s):
    h = 0x811c9dc5
    for c in s.lower().encode():
        h = (h * 0x01000193) & 0xffffffff
        h ^= c
    return h


def read_bank(path):
    b = open(path, 'rb').read()
    o, secs = 0, {}
    while o + 8 <= len(b):
        tag, n = b[o:o + 4], struct.unpack_from('<I', b, o + 4)[0]
        secs[tag] = (o + 8, n)
        o += 8 + n
    objs = {}
    if b'HIRC' in secs:
        s, _ = secs[b'HIRC']
        cnt = struct.unpack_from('<I', b, s)[0]
        q = s + 4
        for _ in range(cnt):
            t = b[q]
            ln, oid = struct.unpack_from('<II', b, q + 1)
            objs[oid] = (t, b[q + 9:q + 5 + ln])
            q += 5 + ln
    didx = {}
    if b'DIDX' in secs:
        s, n = secs[b'DIDX']
        for k in range(n // 12):
            mid, off, sz = struct.unpack_from('<III', b, s + 12 * k)
            didx[mid] = sz
    bank_id = struct.unpack_from('<I', b, secs[b'BKHD'][0] + 4)[0] if b'BKHD' in secs else 0
    return objs, didx, bank_id, len(b)


def main(bdir, cand, out):
    names = pickle.load(open(cand, 'rb')) if cand.endswith('.pkl') else set(open(cand).read().split())
    variants = set()
    for n in names:
        variants.add(n)
        for p in ('PLAY_', 'STOP_', 'PAUSE_', 'RESUME_', 'SET_', 'RESET_'):
            if n.upper().startswith(p):
                rest = n[len(p):]
                for q in ('PLAY_', 'STOP_', 'PAUSE_', 'RESUME_'):
                    variants.add(q + rest)
    by_hash = {}
    for n in variants:
        by_hash.setdefault(fnv1(n), n)
    os.makedirs(out, exist_ok=True)
    rows = []
    summary = []
    sound_media = {}
    for fn in sorted(os.listdir(bdir)):
        if not fn.endswith('.bnk'):
            continue
        objs, didx, bank_id, size = read_bank(os.path.join(bdir, fn))
        cnt = collections.Counter(TYPES.get(t, 'type%d' % t) for t, _ in objs.values())
        # sounds -> media
        for oid, (t, body) in objs.items():
            if t == 2 and len(body) >= 9:
                stream = body[4]; mid = struct.unpack_from('<I', body, 5)[0]
                sound_media[oid] = (mid, 'embedded' if mid in didx else ('streamed' if stream else 'other bank'))
        children = collections.defaultdict(list)   # parent -> children (from the child's parent id in its body)
        events = []
        named = 0
        for oid, (t, body) in objs.items():
            if t != 4:
                continue
            n = body[0]
            acts = struct.unpack_from('<%dI' % n, body, 1) if len(body) >= 1 + 4 * n else ()
            desc = []
            for a in acts:
                if a in objs and objs[a][0] == 3 and len(objs[a][1]) >= 6:
                    at, tgt = struct.unpack_from('<HI', objs[a][1], 0)
                    tname = by_hash.get(tgt)
                    ttype = TYPES.get(objs[tgt][0], '?') if tgt in objs else 'external'
                    desc.append('%s %s%s' % (ACTIONS.get(at >> 8, 'action%02x' % (at >> 8)), tname or '%08x' % tgt,
                                             '' if tgt in objs else ' (other bank)') + ('' if tgt not in objs else ' [%s]' % ttype))
            nm = by_hash.get(oid)
            named += bool(nm)
            events.append((nm or '', '%08x' % oid, '; '.join(desc)))
        summary.append((fn, bank_id, size, len(events), named, cnt, len(didx)))
        for e in sorted(events):
            rows.append((fn,) + e)
    with gzip.open(os.path.join(out, 'events.tsv.gz'), 'wt') as f:
        f.write('bank\tevent\tid\tactions\n')
        for r in rows:
            f.write('\t'.join(r) + '\n')
    L = ['# Sound banks (Wwise)', '',
         'Every bank in `audio/wwise/bin/Switch/`: its events (what the game calls to make a sound), how many have their '
         'name back (names are FNV-1 32 hashes; recovered from strings in the game\'s files and program), and what the '
         'bank holds. Full list with each event\'s actions: `events.tsv.gz`.', '',
         '| Bank | Size | Events | Named | Sounds | Embedded media | Music objects | Other objects |', '|---|---|---|---|---|---|---|---|']
    te = tn = 0
    for fn, bid, size, ne, nn, cnt, nd in summary:
        music = sum(v for k, v in cnt.items() if k.startswith('Music'))
        other = sum(v for k, v in cnt.items() if k not in ('Event', 'Action', 'Sound') and not k.startswith('Music'))
        L.append('| %s | %.1f MB | %d | %d | %d | %d | %d | %d |' % (fn, size / 1e6, ne, nn, cnt.get('Sound', 0), nd,
                                                                     music, other))
        te += ne; tn += nn
    L += ['', 'Total: %d events, %d named (%.0f%%).' % (te, tn, 100.0 * tn / max(1, te)), '',
          'Streamed sounds live in `Stream.pck` / `Stream_dlc.pck` (Wwise file package: media id -> offset).']
    open(os.path.join(out, 'sound.md'), 'w').write('\n'.join(L) + '\n')
    print('events %d named %d' % (te, tn))


if __name__ == '__main__':
    main(*sys.argv[1:])
