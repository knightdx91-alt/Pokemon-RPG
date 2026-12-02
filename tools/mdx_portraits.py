#!/usr/bin/env python3
"""Mystery Dungeon Rescue Team DX face portraits -> one image per national dex number.

    python3 tools/mdx_portraits.py <DX romfs> <out dir>

Which bundle is which Pokemon: the bundle names are the Japanese names in Game Freak's romaji (pikachuu, rizaadon, iibui),
matched to national dex numbers once from the Japanese names (katakana -> romaji, long vowels doubled, small tsu doubling the
next consonant; 11 set by hand) and kept in tools/mdx_dex.json. DX's own pokemon_data_info.bin numbers species in its own
order, not the dex. Bundles with "_" (Megas, Unown letters, forms) are left out.

The portrait bundle (Unity asset bundle ab/<name>.ab, read with UnityPy) holds one 1024 x 1024 sheet of 160 px cells, six
to a row; cells 0..19 are the expressions (EXPRESSIONS below, the order Mystery Dungeon uses), the rest are placeholders.
Output: <dex>.webp = the first four rows (960 x 640, 24 cells) and index.json {dex: name}.
"""
import json, os, sys
import UnityPy
from PIL import Image

EXPRESSIONS = ["normal", "happy", "pain", "angry", "worried", "sad", "crying", "shouting", "teary", "determined",
               "joyous", "inspired", "surprised", "dizzy", "special0", "special1", "sigh", "stunned", "special2",
               "special3"]


def main():
    root, out = sys.argv[1], sys.argv[2]
    ab = os.path.join(root, 'Data/StreamingAssets/ab')
    by_dex = {dex: name for name, dex in json.load(open(os.path.join(os.path.dirname(__file__), 'mdx_dex.json'))).items()}
    os.makedirs(out, exist_ok=True)
    index = {}
    for dex, name in sorted(by_dex.items()):
        f = os.path.join(ab, name + '.ab')
        if not os.path.isfile(f):
            continue
        img = None
        for o in UnityPy.load(f).objects:
            if o.type.name == 'Texture2D':
                img = o.read().image
                break
        if img is None:
            continue
        img.convert('RGBA').crop((0, 0, 960, 640)).save(os.path.join(out, '%d.webp' % dex), 'WEBP', quality=88)
        index[dex] = name
    json.dump({'cell': 160, 'cols': 6, 'expressions': EXPRESSIONS, 'species': index},
              open(os.path.join(out, 'index.json'), 'w'), separators=(',', ':'))
    print(len(index), 'portraits ->', out)


if __name__ == '__main__':
    main()
