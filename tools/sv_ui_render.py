#!/usr/bin/env python3
"""Render a Scarlet ui2d layout (.bflyt + its archive's textures) to a PNG, to check our reading against the real game.

    python3 tools/sv_ui_render.py <archive dir (sv_sarc.py out)> <layout name> <out.png> [--all-visible] [--lib dir ...]

Draws picture panes (texture 0 of the material, coloured lerp(black, white, texel) x corner colours), windows (content
only), text panes (with a stand-in font: Scarlet's own fonts aren't decoded yet) and parts (other layouts from the same
archive, or from --lib archive dirs). Coordinates: y up, origin at the layout centre; a pane sits at its position from
its parent's anchor point (origin bits 4-7) and is placed by its own origin (bits 0-3). Rotation and animation are not
applied (layouts at their resting frame).
"""
import glob
import os
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sv_bflyt  # noqa: E402
import sv_bntx   # noqa: E402

FONT = None


def font(px):
    for p in ("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, max(8, int(px)))
    return ImageFont.load_default()


class Archive:
    def __init__(self, dirs):
        self.layouts, self.textures = {}, {}
        for d in dirs:
            for f in glob.glob(os.path.join(d, "blyt", "*.bflyt")):
                self.layouts.setdefault(os.path.basename(f)[:-6], f)
            for f in glob.glob(os.path.join(d, "timg", "*.bntx")):
                b = open(f, "rb").read()
                k = 0
                while True:
                    try:
                        name, img, info = sv_bntx.read(b, tex=k)
                    except Exception:
                        break
                    self.textures.setdefault(name, img)
                    k += 1

    def layout(self, name):
        return sv_bflyt.parse(open(self.layouts[name], "rb").read())


def anchor(origin, w, h, parent=False):
    o = origin >> 4 if parent else origin & 15
    ox = {0: 0.0, 1: -0.5, 2: 0.5}.get(o & 3, 0.0)
    oy = {0: 0.0, 1: 0.5, 2: -0.5}.get((o >> 2) & 3, 0.0)
    return ox * w, oy * h


def draw(img, arc, L, node, cx, cy, pw, ph, alpha, sx, sy, all_visible, W, H, depth=0):
    if not node["visible"] and not all_visible and depth > 0:
        return
    w, h = node["size"]
    ax, ay = anchor(node["origin"], pw, ph, parent=True)
    x = cx + ax + node["pos"][0] * sx
    y = cy + ay + node["pos"][1] * sy
    sx2, sy2 = sx * node["scale"][0], sy * node["scale"][1]
    a = alpha * node["alpha"] / 255.0
    ow, oh = anchor(node["origin"], w * sx2, h * sy2)
    # centre of this pane's box
    bx, by = x - ow, y - oh
    left, top = W / 2 + bx - w * sx2 / 2, H / 2 - by - h * sy2 / 2
    t = node["type"]
    if t in ("pic", "wnd") and w * h > 0:
        mi = node["material"] if t == "pic" else node["content"]["material"]
        cols = node["colors"] if t == "pic" else node["content"]["colors"]
        mat = L["materials"][mi] if mi < len(L["materials"]) else None
        tile = None
        if mat and mat["textures"]:
            tn = L["textures"][mat["textures"][0]["tex"]]
            tex = arc.textures.get(tn.split("^")[0]) or arc.textures.get(tn)
            if tex is not None:
                tile = tex.resize((max(1, int(abs(w * sx2))), max(1, int(abs(h * sy2)))))
        size = (max(1, int(abs(w * sx2))), max(1, int(abs(h * sy2))))
        black = mat["black"] if mat else [0, 0, 0, 0]
        white = mat["white"] if mat else [255, 255, 255, 255]
        vc = [sum(c[k] for c in cols) / 4 / 255 for k in range(4)]
        if tile is None:
            col = tuple(int(white[k] * vc[k]) for k in range(3)) + (int(white[3] * vc[3] * a),)
            layer = Image.new("RGBA", size, col)
        else:
            import numpy as np
            tx = np.asarray(tile.convert("RGBA"), dtype=np.float32) / 255
            bl = np.array(black, np.float32) / 255
            wh = np.array(white, np.float32) / 255
            out = bl + (wh - bl) * tx
            out *= np.array(vc, np.float32)
            out[..., 3] *= a
            layer = Image.fromarray((np.clip(out, 0, 1) * 255).astype("uint8"), "RGBA")
        img.alpha_composite(layer, (int(left), int(top)))
    elif t == "txt" and node["text"]:
        c = node["colors"][0]
        fs = node["font_size"][1] * sy2
        d = ImageDraw.Draw(img)
        d.text((left, top), node["text"], font=font(fs), fill=(c[0], c[1], c[2], int(c[3] * a)))
    elif t == "prt" and node["part"] in arc.layouts:
        P = arc.layout(node["part"])
        root = P["root"]
        for ch in root["children"]:
            draw(img, arc, P, ch, bx, by, w * sx2, h * sy2, a, sx2, sy2, all_visible, W, H, depth + 1)
    for ch in node["children"]:
        draw(img, arc, L, ch, bx, by, w * sx2, h * sy2, a, sx2, sy2, all_visible, W, H, depth + 1)


def render(dirs, name, out, all_visible=False, background=(40, 60, 90, 255)):
    arc = Archive(dirs)
    L = arc.layout(name)
    W, H = int(L["layout"]["width"]), int(L["layout"]["height"])
    img = Image.new("RGBA", (W, H), background)
    draw(img, arc, L, L["root"], 0, 0, W, H, 1.0, 1.0, 1.0, all_visible, W, H)
    img.save(out)
    return img


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    libs = []
    if "--lib" in sys.argv:
        libs = sys.argv[sys.argv.index("--lib") + 1:]
        args = [a for a in args if a not in libs]
    render([args[0]] + libs, args[1], args[2], all_visible="--all-visible" in sys.argv)
