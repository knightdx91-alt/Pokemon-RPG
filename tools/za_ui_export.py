#!/usr/bin/env python3
"""Export Legends Z-A UI archives into game/assets/ui2d/<folder> (every SARC a pack holds: one per view).

    python3 tools/za_ui_export.py <za romfs> <out root> <pack app name> <folder> [<pack app name> <folder> ...]

<pack app name> = the pack name between "arc/uidata" and ".arc.trpak", e.g. tipstips_top_00_eng, or a view pack such as msgview_msg_body_01.truiv. Afterwards run
`python3 tools/ui2d.py --index <out root>` to share textures and write tex_index.json.
"""
import os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sv_trinity, sv_sarc

rf = sv_trinity.Romfs(sys.argv[1])
root = sys.argv[2]
pairs = sys.argv[3:]
idx = {n: i for i, n in enumerate(rf.names)}
here = os.path.dirname(os.path.abspath(__file__))
for k in range(0, len(pairs), 2):
    app, folder = pairs[k], pairs[k + 1]
    i = idx.get('arc/uidata%s.trpak' % app) if app.endswith('.truiv') else idx.get('arc/uidata%s.arc.trpak' % app)
    if i is None:
        print('no pack', app)
        continue
    n = 0
    for h, b in rf.pack(i).items():
        if b[:4] != b'SARC':
            continue
        with tempfile.TemporaryDirectory() as d:
            for name, data in sv_sarc.read(b).items():
                p = os.path.join(d, name)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, 'wb').write(data)
            subprocess.run([sys.executable, '-I', os.path.join(here, 'ui2d.py'), d, os.path.join(root, folder)],
                           check=True, stdout=subprocess.DEVNULL)
        n += 1
    print(app, '->', folder, n, 'archives')
