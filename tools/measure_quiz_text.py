#!/usr/bin/env python3
"""Measure the partner quiz text with Platinum's fonts and check it fits.

Questions: FONT_MESSAGE, at most 2 lines of 208 px. Answers: FONT_SYSTEM, 150 px.
Width = sum of glyphWidths[charcode - 1], charcodes from tools/msgenc/charmap.txt.
Usage: python3 tools/measure_quiz_text.py [game/data/partner_quiz.json]  (exit 1 if anything is too wide)
"""
import json, sys
PP = '/home/user/pokeplatinum'
CM = {}
for line in open(PP + '/tools/msgenc/charmap.txt', encoding='utf-8'):
    line = line.rstrip('\n')
    if len(line) > 5 and line[4] == '=' and not line.startswith('//'):
        try: code = int(line[:4], 16)
        except ValueError: continue
        if len(line[5:]) == 1: CM.setdefault(line[5:], code)
FM = json.load(open(PP + '/res/fonts/font_message.json'))['glyphWidths']
FS = json.load(open(PP + '/res/fonts/font_system.json'))['glyphWidths']

def width(s, font):
    return sum(font[CM[c] - 1] for c in s)  # KeyError = a character Platinum can't print

def main(path):
    bad = 0
    for q in json.load(open(path))['questions']:
        lines = q['text'].split('\n')
        if len(lines) > 2: print('3+ lines:', q['id']); bad += 1
        for ln in lines:
            w = width(ln, FM); print('Q %3d %s' % (w, ln)); bad += w > 208
        for a in q['answers']:
            w = width(a['text'], FS); print('  A %3d %s' % (w, a['text'])); bad += w > 150
    print('too wide:', bad); return 1 if bad else 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'game/data/partner_quiz.json'))
