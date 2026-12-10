#!/usr/bin/env python3
"""Shaping the land (used by tools/town_dress.py and tools/wild_zone.py on a world_land.Land): slopes, softened terraces,
hills, cuts, building pads, natural shores and rock faces. Every operation is a recipe entry {"op": ...} in world metres;
all are deterministic (seeded noise), so a re-run from the same base land gives the same result.

  tilt    {"rect": [x0, z0, x1, z1], "fade": m, "z_low": z, "z_high": z, "rise": m, "north_end": z, "north_fade": m}
          the ground rises from z_low (+0) to z_high (+rise) and stays up north of it until north_end, easing back to +0
          over north_fade; x fades out over `fade` outside the rect. A town sloping down to its shore.
  soften  {"rects": [[x0, z0, x1, z1]...], "except": [[...]...], "sigma": m, "noise": m, "edge": m}
          terraces and stepped banks become rounded slopes with a little unevenness.
  bump    {"at": [x, z], "r": m, "h": m}                      a hill (h < 0: a hollow)
  cut     {"pts": [[x, z]...], "width": m, "soft": m}          a ramp / notch: heights run evenly between the ends
  level   {"rect": [x0, z0, x1, z1], "y": m | null, "soft": m}  a flat pad (null = the mean height there)
  shore   {"rect": [...], "reach": m, "ragged": 0..1, "beach": m, "keep": [[x0, z0, x1, z1]...]}
          a straight-edged water body gets an irregular shoreline: the water eats `reach` m into the land (more or
          less by noise), then a beach slopes up over `beach` m. `keep` boxes are left alone (streets, buildings).
  rock    {"rects": [...], "slope": 0.7, "regrass": true}      steep ground is painted rock (two rock layers mixed);
          regrass = rock paint on ground that is gentle now (softened terraces) goes back to grass
"""
import math
import numpy as np
from scipy import ndimage

L_ROCK, L_ROCK2, L_SAND = 42, 43, 16


def _fbm(shape, sigma, seed):
    n = ndimage.gaussian_filter(np.random.default_rng(seed).standard_normal(shape).astype(np.float32), sigma)
    return n / max(float(n.std()), 1e-6)


def _win(land, x0, z0, x1, z1, pad=0):
    """Corner-array slices for a world box (clipped) and the world coordinates of its corners."""
    i0 = max(int(math.floor(x0 - pad - land.ox)), 0); i1 = min(int(math.ceil(x1 + pad - land.ox)) + 1, land.h.shape[1])
    j0 = max(int(math.floor(z0 - pad - land.oz)), 0); j1 = min(int(math.ceil(z1 + pad - land.oz)) + 1, land.h.shape[0])
    xs = np.arange(i0, i1) + land.ox; zs = np.arange(j0, j1) + land.oz
    X, Z = np.meshgrid(xs, zs)
    return (slice(j0, j1), slice(i0, i1)), X, Z


def _box_weight(X, Z, rect, fade):
    x0, z0, x1, z1 = rect
    dx = np.maximum(np.maximum(x0 - X, X - x1), 0); dz = np.maximum(np.maximum(z0 - Z, Z - z1), 0)
    d = np.hypot(dx, dz)
    return np.where(d <= 0, 1.0, np.where(d >= fade, 0.0, 0.5 + 0.5 * np.cos(np.pi * d / max(fade, 1e-6))))


def _smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def tilt(land, o):
    fade = float(o.get('fade', 40))
    sl, X, Z = _win(land, *o['rect'], pad=fade)
    zl, zh = float(o['z_low']), float(o['z_high'])
    s = _smooth((zl - Z) / (zl - zh))
    if 'north_end' in o:
        s = s * _smooth(1 - (float(o['north_end']) - Z) / float(o.get('north_fade', 60)))
    w = _box_weight(X, Z, o['rect'], fade)
    h = land.h[sl]
    land.h[sl] = np.where(h > 0.3, h + float(o['rise']) * s * w, h)


def soften(land, o):
    edge = float(o.get('edge', 6))
    for k, rect in enumerate(o['rects']):
        sl, X, Z = _win(land, *rect, pad=edge + 3 * float(o.get('sigma', 3)))
        h = land.h[sl].copy()
        w = _box_weight(X, Z, rect, edge)
        for ex in o.get('except', []):
            w = w * (1 - _box_weight(X, Z, ex, edge))
        dry = h > 0.3
        base = np.where(dry, h, np.nan)
        # blur the land only (water would drag the banks down)
        f = np.where(dry, h, 0.0); m = dry.astype(np.float32)
        sg = float(o.get('sigma', 3))
        b = ndimage.gaussian_filter(f, sg) / np.maximum(ndimage.gaussian_filter(m, sg), 1e-3)
        b = b + _fbm(h.shape, 7, 500 + k) * float(o.get('noise', 0.4)) + _fbm(h.shape, 2.2, 600 + k) * float(o.get('noise', 0.4)) * 0.35
        land.h[sl] = np.where(dry, h * (1 - w) + np.maximum(b, 0.45) * w, h)


def bump(land, o):
    r = float(o['r'])
    sl, X, Z = _win(land, o['at'][0] - 3 * r, o['at'][1] - 3 * r, o['at'][0] + 3 * r, o['at'][1] + 3 * r)
    g = np.exp(-((X - o['at'][0]) ** 2 + (Z - o['at'][1]) ** 2) / (2 * (r / 1.6) ** 2))
    h = land.h[sl]
    land.h[sl] = np.where(h > 0.3, np.maximum(h + float(o['h']) * g, 0.45), h)


def cut(land, o):
    pts = o['pts']
    width, soft = float(o.get('width', 4)), float(o.get('soft', 2))
    ends = o.get('y') or [land.ground(*pts[0]), land.ground(*pts[-1])]
    lens = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])]
    total = sum(lens) or 1.0
    xs = [p[0] for p in pts]; zs = [p[1] for p in pts]
    sl, X, Z = _win(land, min(xs), min(zs), max(xs), max(zs), pad=width / 2 + soft + 1)
    best_d = np.full(X.shape, 1e9); best_t = np.zeros(X.shape)
    acc = 0.0
    for (a, b), ln in zip(zip(pts, pts[1:]), lens):
        dx, dz = b[0] - a[0], b[1] - a[1]
        t = np.clip(((X - a[0]) * dx + (Z - a[1]) * dz) / max(ln * ln, 1e-9), 0, 1)
        d = np.hypot(X - (a[0] + dx * t), Z - (a[1] + dz * t))
        upd = d < best_d
        best_d = np.where(upd, d, best_d); best_t = np.where(upd, (acc + t * ln) / total, best_t)
        acc += ln
    target = ends[0] + (ends[1] - ends[0]) * _smooth(best_t)
    w = np.where(best_d <= width / 2, 1.0, np.where(best_d >= width / 2 + soft, 0.0,
                 0.5 + 0.5 * np.cos(np.pi * (best_d - width / 2) / soft)))
    h = land.h[sl]
    land.h[sl] = np.where(h > -50, h * (1 - w) + target * w, h)


def level(land, o):
    soft = float(o.get('soft', 2))
    sl, X, Z = _win(land, *o['rect'], pad=soft + 1)
    w = _box_weight(X, Z, o['rect'], soft)
    h = land.h[sl]
    y = o.get('y')
    if y is None:
        inside = w >= 1
        y = float(h[inside].mean()) if inside.any() else float(h.mean())
    land.h[sl] = h * (1 - w) + y * w
    return y


def pond(land, o):
    """A natural pond in place of a square pit: {at, rx, rz, surface, depth, ragged, beach}. The old pit inside `clear`
    (a rect) is filled to the ground around it first; water cells (2 m) take the new surface."""
    x, z = o['at']; rx, rz = float(o['rx']), float(o['rz'])
    pad = float(o.get('beach', 3)) + 4
    rect = [x - rx - pad, z - rz - pad, x + rx + pad, z + rz + pad]
    if o.get('clear'):
        c = o['clear']
        rect = [min(rect[0], c[0] - 3), min(rect[1], c[1] - 3), max(rect[2], c[2] + 3), max(rect[3], c[3] + 3)]
    sl, X, Z = _win(land, *rect)
    h = land.h[sl].copy()
    surf = float(o['surface'])
    j0, i0 = sl[0].start, sl[1].start
    oz, ox = land.oz, land.ox
    wj0, wi0 = j0 // 2, i0 // 2
    wsub = land.water[wj0:wj0 + h.shape[0] // 2 + 1, wi0:wi0 + h.shape[1] // 2 + 1]
    none = float(o.get('none', -0.84))
    if o.get('clear'):
        c = o['clear']
        inside = _box_weight(X, Z, c, 2.0)
        h = h * (1 - inside) + float(o.get('ground', surf + 0.45)) * inside
        wsub[...] = np.where(wsub > 0.5, none, wsub)
    n = _fbm(h.shape, 4, 311) * float(o.get('ragged', 0.22))
    d = np.hypot((X - x) / rx, (Z - z) / rz) + n                 # < 1 inside the pond
    beach = float(o.get('beach', 3)) / max(rx, rz)
    depth = float(o.get('depth', 1.2))
    bowl = surf - depth * _smooth(np.clip((1 - d) / 0.6, 0, 1)) - 0.12
    t = _smooth(np.clip((d - 1) / beach, 0, 1))                   # 0 at the water's edge, 1 where the ground is untouched
    h = np.where(d < 1, bowl, (surf + 0.05) * (1 - t) + h * t)
    land.h[sl] = h
    wet = d < 1.02
    for j in range(wsub.shape[0]):
        for i in range(wsub.shape[1]):
            jj, ii = min(j * 2, h.shape[0] - 1), min(i * 2, h.shape[1] - 1)
            if wet[jj:jj + 3, ii:ii + 3].any():
                wsub[j, i] = surf
    for j, i in zip(*np.nonzero((d >= 1) & (d < 1 + beach * 0.7))):
        if j < h.shape[0] - 1 and i < h.shape[1] - 1:
            land.paint(i + i0 + ox + 0.5, j + j0 + oz + 0.5, int(o.get('layer', L_SAND)), 0.6, soft=0.7, strength=0.7)
    if not hasattr(land, 'ponds'):
        land.ponds = []
    land.ponds.append([round(x, 2), round(z, 2), round(max(rx, rz) * 1.25 + 1.0, 2), round(surf, 2)])     # the game draws a water disc: [x, z, r, y]
    for j, i in zip(*np.nonzero(d < 1.1)):
        land.tall[(j + j0) * 2:(j + j0) * 2 + 2, (i + i0) * 2:(i + i0) * 2 + 2] = 0
        land.short[(j + j0) * 2:(j + j0) * 2 + 2, (i + i0) * 2:(i + i0) * 2 + 2] = 0


def shore(land, o):
    rect = o['rect']
    sl, X, Z = _win(land, *rect, pad=2)
    h = land.h[sl].copy()
    water = h < 0.2
    if not water.any():
        return
    d = ndimage.distance_transform_edt(~water)
    n = _fbm(h.shape, 5, 77) * 0.5 + _fbm(h.shape, 1.8, 78) * 0.25
    reach = float(o.get('reach', 2.5)) * np.clip(1 + float(o.get('ragged', 0.8)) * n * 2, 0.15, 2.4)
    if o.get('wave'):                 # bays and points: a slow wander of the waterline, so a ruled coast stops reading as one
        lo = _fbm(h.shape, float(o.get('wave_size', 16)), 79)
        lo = (lo - lo.min()) / max(1e-6, float(lo.max() - lo.min()))
        reach = reach + float(o['wave']) * _smooth(lo)
    w = _box_weight(X, Z, rect, 3.0)
    for k in o.get('keep', []):
        w = w * (1 - _box_weight(X, Z, k, 2.5))
    beach = float(o.get('beach', 4.5))
    t = np.clip((d - reach) / beach, 0, 1)                 # 0 at the new waterline, 1 where the land is as it was
    shaped = np.where(d <= reach, -0.75 - 0.25 * np.clip((reach - d) / 2, 0, 1), -0.25 + (h + 0.25) * _smooth(t) ** 0.8)
    shaped = np.minimum(shaped, h)
    land.h[sl] = np.where(water, h, h * (1 - w) + shaped * w)
    # sand on the beach
    j0, i0 = sl[0].start, sl[1].start
    band = (~water) & (t < 0.9) & (w > 0.5)
    for j, i in zip(*np.nonzero(band[:-1, :-1])):
        land.paint(i + i0 + land.ox + 0.5, j + j0 + land.oz + 0.5, L_SAND, 0.6, soft=0.7, strength=float(1 - t[j, i] * 0.6))


def rock(land, o):
    for k, rect in enumerate(o['rects']):
        sl, X, Z = _win(land, *rect)
        h = land.h[sl]
        gz, gx = np.gradient(h)
        sp = np.hypot(gx, gz)
        sp = ndimage.maximum_filter(sp, size=2)
        n = _fbm(h.shape, 3, 900 + k)
        j0, i0 = sl[0].start, sl[1].start
        thr = float(o.get('slope', 0.7))
        thr_map = np.full(h.shape, thr)
        for ex in o.get('grassy', []):    # banks that stay grass unless they are a real face
            thr_map = np.where(_box_weight(X, Z, ex, 1.5) > 0.5, float(o.get('grassy_slope', 1.8)), thr_map)
        to = o.get('regrass_to')
        to_w = _box_weight(X, Z, o['regrass_to_rect'], 1.0) > 0.5 if to and o.get('regrass_to_rect') else np.ones(h.shape, bool)
        if o.get('regrass'):          # rock paint left over from terraces that are gentle slopes now goes back to grass
            n2 = _fbm(h.shape, 5, 950 + k)
            for j, i in zip(*np.nonzero((sp < thr_map * 0.75) & (h > 0.3))):
                if j >= land.splat.shape[0] - j0 or i >= land.splat.shape[1] - i0:
                    continue
                a, b, wa, wb = (int(v) for v in land.splat[j + j0, i + i0])
                lawn = bool(to) and bool(to_w[j, i])
                if a in (L_ROCK, L_ROCK2) or b in (L_ROCK, L_ROCK2) or (lawn and b == 5 and a == 11):
                    t = int(np.clip(0.5 + n2[j, i] * 0.5, 0, 1) * 255)
                    land.splat[j + j0, i + i0] = tuple(to) if lawn else (11, 5, t, 255 - t)
        for j, i in zip(*np.nonzero((sp > thr_map) & (h > 0.3))):
            if j >= land.splat.shape[0] - j0 or i >= land.splat.shape[1] - i0:
                continue
            lay = L_ROCK if n[j, i] > 0 else L_ROCK2
            a = int(np.clip((sp[j, i] - thr_map[j, i]) / 0.5 + 0.55, 0, 1) * 255)
            under = land.layer(i + i0 + land.ox + 0.5, j + j0 + land.oz + 0.5)
            if under in (L_ROCK, L_ROCK2):
                continue
            land.splat[j + j0, i + i0] = (lay, under, a, 255 - a)
            land.short[(j + j0) * 2:(j + j0) * 2 + 2, (i + i0) * 2:(i + i0) * 2 + 2] = 0
            land.tall[(j + j0) * 2:(j + j0) * 2 + 2, (i + i0) * 2:(i + i0) * 2 + 2] = 0


OPS = {'tilt': tilt, 'soften': soften, 'bump': bump, 'cut': cut, 'level': level, 'shore': shore, 'rock': rock, 'pond': pond}


def apply(land, ops):
    for o in ops:
        OPS[o['op']](land, o)
