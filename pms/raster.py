# -*- coding: utf-8 -*-
"""Software rasterizer for quad soup -> RGBA image (transparent background)."""
import math

import numpy as np
from PIL import Image

from .geometry import rx, ry, rz

LIGHT = np.array([-0.36, 0.55, 0.75])
LIGHT = LIGHT / np.linalg.norm(LIGHT)


def render_quads(quads, rot, tex, W, H, tick=0.0, ss=2, pad=10, zoom=1.0, bg=None):
    if not quads:
        return None
    C = rx(rot[0]) @ ry(rot[1]) @ rz(rot[2])
    Pvs = [q['P'] @ C.T for q in quads]
    allp = np.concatenate(Pvs, axis=0)
    minx, maxx = float(allp[:, 0].min()), float(allp[:, 0].max())
    miny, maxy = float(allp[:, 1].min()), float(allp[:, 1].max())
    W2, H2 = W * ss, H * ss
    aw = W2 - 2 * pad * ss
    ah = H2 - 2 * pad * ss
    scale = min(aw / max(maxx - minx, 1e-6), ah / max(maxy - miny, 1e-6)) * zoom
    cx, cy = (minx + maxx) / 2.0, (miny + maxy) / 2.0

    zbuf = np.full((H2, W2), -1e18, dtype=np.float64)
    cb = np.zeros((H2, W2, 3), dtype=np.float64)
    cov = np.zeros((H2, W2), dtype=bool)
    tcache = {}

    for q, Pv in zip(quads, Pvs):
        tk = q['tk']
        tex_arr = tcache.get(tk)
        if tex_arr is None:
            tex_arr = tex.frame(tk, tick)
            tcache[tk] = tex_arr
        th, tw = tex_arr.shape[:2]
        if tw == 0 or th == 0:
            continue
        sx_ = (Pv[:, 0] - cx) * scale + W2 / 2.0
        sy_ = -(Pv[:, 1] - cy) * scale + H2 / 2.0
        depth = Pv[:, 2]
        nv = C @ q['n']
        nv = nv / (np.linalg.norm(nv) + 1e-9)
        br = (0.46 + 0.54 * max(0.0, float(np.dot(nv, LIGHT)))) if q['shade'] else 1.0
        uvf = q['uv'] * np.array([tw, th], dtype=np.float64)
        for tri in ((0, 1, 2), (0, 2, 3)):
            x = sx_[list(tri)]
            y = sy_[list(tri)]
            area = (x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0])
            if abs(area) < 1e-9:
                continue
            bx0 = max(int(math.floor(x.min())), 0)
            bx1 = min(int(math.ceil(x.max())), W2 - 1)
            by0 = max(int(math.floor(y.min())), 0)
            by1 = min(int(math.ceil(y.max())), H2 - 1)
            if bx1 < bx0 or by1 < by0:
                continue
            xs = np.arange(bx0, bx1 + 1, dtype=np.float64) + 0.5
            ys = np.arange(by0, by1 + 1, dtype=np.float64) + 0.5
            gx, gy = np.meshgrid(xs, ys)
            w0 = ((x[1] - gx) * (y[2] - gy) - (x[2] - gx) * (y[1] - gy)) / area
            w1 = ((x[2] - gx) * (y[0] - gy) - (x[0] - gx) * (y[2] - gy)) / area
            w2 = 1.0 - w0 - w1
            inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
            if not inside.any():
                continue
            d = w0 * depth[tri[0]] + w1 * depth[tri[1]] + w2 * depth[tri[2]]
            u = w0 * uvf[tri[0], 0] + w1 * uvf[tri[1], 0] + w2 * uvf[tri[2], 0]
            v = w0 * uvf[tri[0], 1] + w1 * uvf[tri[1], 1] + w2 * uvf[tri[2], 1]
            ui = np.clip(u.astype(np.int32), 0, tw - 1)
            vi = np.clip(v.astype(np.int32), 0, th - 1)
            col = tex_arr[vi, ui]
            if col.ndim == 3 and col.shape[2] == 4:
                ok = inside & (col[..., 3] >= 100)
                rgb = col[..., :3]
            else:
                ok = inside
                rgb = col[..., :3]
            if not ok.any():
                continue
            sub_z = zbuf[by0:by1 + 1, bx0:bx1 + 1]
            upd = ok & (d > sub_z + 1e-6)
            if not upd.any():
                continue
            sub_z[upd] = d[upd]
            sub_c = cb[by0:by1 + 1, bx0:bx1 + 1]
            sub_c[upd] = rgb.astype(np.float64)[upd] * br
            cov[by0:by1 + 1, bx0:bx1 + 1][upd] = True

    out = np.zeros((H2, W2, 4), dtype=np.float64)
    out[..., :3] = cb
    out[..., 3] = np.where(cov, 255.0, 0.0)
    im = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), 'RGBA')
    if ss != 1:
        im = im.resize((W, H), Image.LANCZOS)
    if bg is not None:
        base = Image.new('RGBA', im.size, bg)
        base.alpha_composite(im)
        im = base
    return im


def render_sprite(layers, tex, W, H, tick=0.0, pad=12, fill=0.86):
    """Compose 2D sprite layers (layer0..N) and scale into WxH transparent canvas."""
    imgs = []
    for key in layers:
        arr = tex.frame(key, tick)
        if arr is None or arr.size == 0:
            continue
        imgs.append(arr)
    if not imgs:
        return None
    mh = max(a.shape[0] for a in imgs)
    mw = max(a.shape[1] for a in imgs)
    acc = np.zeros((mh, mw, 4), dtype=np.float64)
    for a in imgs:
        h, w = a.shape[:2]
        af = a.astype(np.float64)
        al = af[..., 3:4] / 255.0
        dst = acc[:h, :w]
        # normal alpha over (dst under src)
        out_a = al + dst[..., 3:4] / 255.0 * (1 - al)
        out_rgb = af[..., :3] * al + dst[..., :3] * (1 - al)
        dst[..., :3] = out_rgb
        dst[..., 3:4] = out_a * 255.0
    sprite = Image.fromarray(np.clip(acc, 0, 255).astype(np.uint8), 'RGBA')
    # crop transparent margin for consistent sizing
    bbox = sprite.getbbox()
    if bbox:
        sprite = sprite.crop(bbox)
    sw, sh = sprite.size
    box = int(min(W, H) * fill)
    scale = min(box / max(sw, 1), box / max(sh, 1))
    nw, nh = max(1, int(round(sw * scale))), max(1, int(round(sh * scale)))
    # pixel art: keep crisp when enlarging
    if scale >= 1.5:
        res = sprite.resize((nw, nh), Image.NEAREST)
    else:
        res = sprite.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    canvas.alpha_composite(res, ((W - nw) // 2, (H - nh) // 2))
    return canvas
