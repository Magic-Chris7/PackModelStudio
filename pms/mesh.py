# -*- coding: utf-8 -*-
"""Compact binary export of 3D quads for the in-browser WebGL rotate viewer."""
import base64
import io
import math
import struct

from PIL import Image

POS_SCALE = 16.0
UV_MAX = 65535
VERT = struct.Struct('<hhhHHbbbB')  # 14 bytes: pos int16*3, uv uint16*2, normal int8*3, shade uint8
GROUP = struct.Struct('<HI')        # tex id uint16, quad count uint32
HEAD = struct.Struct('<H')          # group count uint16


def encode_mesh(quads, tex_id_map):
    """Pack quads into little-endian binary grouped by texture id. Returns bytes or None."""
    by_tid = {}
    for q in quads:
        tid = tex_id_map.get(q.get('tk'))
        if tid is None:
            continue
        by_tid.setdefault(tid, []).append(q)
    if not by_tid:
        return None
    # split huge groups so the JS Uint16 index buffer (4 verts/quad) cannot overflow
    groups = []
    for tid, qs in by_tid.items():
        for i in range(0, len(qs), 16000):
            groups.append((tid, qs[i:i + 16000]))
    out = bytearray(HEAD.pack(len(groups)))
    for tid, qs in groups:
        out += GROUP.pack(tid, len(qs))
        for q in qs:
            P = q['P']
            UV = q['uv']
            n = q['n']
            ln = math.sqrt(float(n[0]) ** 2 + float(n[1]) ** 2 + float(n[2]) ** 2)
            if ln < 1e-9:
                nx, ny, nz = 0, 0, 127
            else:
                nx = max(-127, min(127, int(round(float(n[0]) / ln * 127))))
                ny = max(-127, min(127, int(round(float(n[1]) / ln * 127))))
                nz = max(-127, min(127, int(round(float(n[2]) / ln * 127))))
            sh = 1 if q.get('shade') else 0
            for i in range(4):
                x, y, z = float(P[i][0]), float(P[i][1]), float(P[i][2])
                u, v = float(UV[i][0]), float(UV[i][1])
                xi = max(-32768, min(32767, int(round(x * POS_SCALE))))
                yi = max(-32768, min(32767, int(round(y * POS_SCALE))))
                zi = max(-32768, min(32767, int(round(z * POS_SCALE))))
                ui = int(round(min(1.0, max(0.0, u)) * UV_MAX))
                vi = int(round(min(1.0, max(0.0, v)) * UV_MAX))
                out += VERT.pack(xi, yi, zi, ui, vi, nx, ny, nz, sh)
    return bytes(out)


def encode_tex_uri(tex, key, max_size=512, tick=0):
    """Decode a texture key (at the given tick) to a WebP data URI, capped at max_size px."""
    arr = tex.frame(key, tick)
    if arr is None or getattr(arr, 'size', 0) == 0:
        return None
    im = Image.fromarray(arr, 'RGBA')
    w, h = im.size
    m = max(w, h)
    if m > max_size:
        s = max_size / float(m)
        im = im.resize((max(1, int(round(w * s))), max(1, int(round(h * s)))), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, 'WEBP', lossless=True, method=4)
    if b.tell() > 300 * 1024:
        b2 = io.BytesIO()
        im.save(b2, 'WEBP', quality=90, method=4)
        if b2.tell() < b.tell():
            b = b2
    return 'data:image/webp;base64,' + base64.b64encode(b.getvalue()).decode('ascii')


def encode_tex_anim(tex, key, max_frames=8, max_size=512):
    """Animated texture -> {'p': period ticks, 'f': [WebP data URIs...]}; None if not animated."""
    info = tex.anim_info(key)
    if not info:
        return None
    n_native, period = info
    n = max(2, min(int(max_frames), int(n_native)))
    frames = []
    for i in range(n):
        tick = period * i / float(n)
        uri = encode_tex_uri(tex, key, max_size=max_size, tick=tick)
        if not uri:
            return None
        frames.append(uri)
    return {'p': int(period), 'f': frames}
