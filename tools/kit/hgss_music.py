"""Johto part 7: HGSS's own music for the Pokémon app's Johto (and the land link's Kanto maps HGSS draws).

  python3 tools/kit/hgss_music.py <HeartGold rom.nds> <pokeheartgold> <assets (pk/v1)> johto

Each HGSS map header names its song (pokeheartgold src/data/map_headers.h: dayMusicId / nightMusicId; no Johto map we
build has a different night song). compose_region (chunks, rooms) names a map's song "gs_<name>" (SEQ_GS_T_WAKABA ->
gs_t_wakaba) through song_of(); this tool then renders every gs_* song the region's index uses from the ROM's sound
archive with tools/sdat_render.py (Ogg + loop json, the ROM stays in /tmp) into <assets>/music/, where the app's Music
autoload fetches "gs_*" like Let's Go's "lge_*". Maps whose header says SEQ_DUMMY / SEQ_SILENCE_FIELD keep compose_region's
fallback (a Let's Go song, OURS). Rendered by our software DS sequencer, not checked by ear here.
"""
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_music = {}


def map_music(hg):
    """{MAP_NAME: (day SEQ, night SEQ)} from pokeheartgold's map header table."""
    if hg not in _music:
        t = open(os.path.join(hg, 'src', 'data', 'map_headers.h')).read()
        parts = re.split(r'\n\s*\[(MAP_[A-Z0-9_]+)\]\s*=\s*\{', t)
        m = {}
        for i in range(1, len(parts), 2):
            d = re.search(r'dayMusicId = (\w+)', parts[i + 1])
            n = re.search(r'nightMusicId = (\w+)', parts[i + 1])
            if d:
                m[parts[i]] = (d.group(1), n.group(1) if n else d.group(1))
        _music[hg] = m
    return _music[hg]


def song_of(hg, mname):
    """The app's song name for an HGSS map ("gs_t_wakaba"), or None (no header / a silent or dummy one)."""
    seq = map_music(hg).get(mname, (None, None))[0]
    if not seq or not seq.startswith('SEQ_GS_'):
        return None
    return 'gs_' + seq[len('SEQ_GS_'):].lower()


def main():
    rom, hg, assets, region = sys.argv[1:5]
    idx = json.load(open(os.path.join(assets, region, 'index.json')))
    want = sorted({s for s in idx.get('songs', {}).values() if s.startswith('gs_')})
    md = os.path.join(assets, 'music')
    todo = [s for s in want if not os.path.isfile(os.path.join(md, s + '.ogg'))]
    if todo:
        tmp = '/tmp/hgss_music'
        os.makedirs(tmp, exist_ok=True)
        subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'sdat_render.py'), '--ogg', rom, tmp] +
                       ['SEQ_GS_' + s[3:].upper() for s in todo], check=True)
        for s in todo:
            src = 'seq_gs_' + s[3:]
            for ext in ('.ogg', '.json'):
                shutil.copy(os.path.join(tmp, src + ext), os.path.join(md, s + ext))
    print('%d songs used, %d rendered' % (len(want), len(todo)))


if __name__ == '__main__':
    main()
