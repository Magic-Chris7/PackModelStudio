# -*- coding: utf-8 -*-
"""Build world-space textured quads from Minecraft model elements."""
import math

import numpy as np

NORMALS = {
    'north': (0, 0, -1), 'south': (0, 0, 1),
    'west': (-1, 0, 0), 'east': (1, 0, 0),
    'up': (0, 1, 0), 'down': (0, -1, 0),
}


def rx(a):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=np.float64)


def ry(a):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=np.float64)


def rz(a):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=np.float64)


def axis_rot(axis, deg):
    return {'x': rx, 'y': ry, 'z': rz}.get(axis, ry)(deg)


def face_corners(face, x1, y1, z1, x2, y2, z2):
    if face == 'north':
        return [(x1, y2, z1), (x2, y2, z1), (x2, y1, z1), (x1, y1, z1)]
    if face == 'south':
        return [(x2, y2, z2), (x1, y2, z2), (x1, y1, z2), (x2, y1, z2)]
    if face == 'west':
        return [(x1, y2, z1), (x1, y2, z2), (x1, y1, z2), (x1, y1, z1)]
    if face == 'east':
        return [(x2, y2, z2), (x2, y2, z1), (x2, y1, z1), (x2, y1, z2)]
    if face == 'up':
        return [(x1, y2, z1), (x2, y2, z1), (x2, y2, z2), (x1, y2, z2)]
    if face == 'down':
        return [(x1, y1, z2), (x2, y1, z2), (x2, y1, z1), (x1, y1, z1)]
    raise ValueError(face)


ST = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]


def rotated_st(s, t, deg):
    a = int(round((deg or 0) / 90.0)) % 4
    for _ in range(a):
        s, t = t, 1.0 - s
    return s, t


def resolve_texture_ref(v, ns, texmap):
    seen = 0
    while isinstance(v, str) and v.startswith('#') and seen < 8:
        v = texmap.get(v[1:])
        seen += 1
    if not isinstance(v, str) or v.startswith('#'):
        return None
    return v if ':' in v else (ns + ':' + v)


def _auto_uv(face, x1, x2, y1, y2, z1, z2):
    if face == 'north':
        return x1, x2, 16 - y2, 16 - y1
    if face == 'south':
        return 16 - x2, 16 - x1, 16 - y2, 16 - y1
    if face == 'east':
        return 16 - z2, 16 - z1, 16 - y2, 16 - y1
    if face == 'west':
        return z1, z2, 16 - y2, 16 - y1
    if face == 'up':
        return x1, x2, z1, z2
    return x1, x2, 16 - z2, 16 - z1  # down


def build_quads(models, tex, strict=True):
    """models: list of dicts {ns, elements, textures, display}
    returns (quads, rot) ; skips faces whose texture cannot be resolved.
    If strict, skips faces whose texture key has no png available."""
    quads = []
    rot = None
    for mi in models:
        ns = mi.get('ns', 'minecraft')
        texmap = mi.get('textures') or {}
        elements = mi.get('elements') or []
        disp = mi.get('display') or {}
        g = disp.get('gui') or {}
        r3 = g.get('rotation') or []
        if len(r3) == 3 and rot is None:
            rot = list(r3)
        for el in elements:
            if not isinstance(el, dict):
                continue
            f = el.get('from')
            t = el.get('to')
            if not (isinstance(f, (list, tuple)) and isinstance(t, (list, tuple)) and len(f) == 3 and len(t) == 3):
                continue
            x1, x2 = sorted((float(f[0]), float(t[0])))
            y1, y2 = sorted((float(f[1]), float(t[1])))
            z1, z2 = sorted((float(f[2]), float(t[2])))
            er = el.get('rotation')
            RM = None
            ORG = None
            if isinstance(er, dict):
                RM = axis_rot(er.get('axis', 'y'), er.get('angle', 0) or 0)
                ORG = np.array(er.get('origin', [8, 8, 8]), dtype=np.float64)
            shade_el = el.get('shade', True)
            for fname, face in (el.get('faces') or {}).items():
                if fname not in NORMALS or not isinstance(face, dict):
                    continue
                tv = face.get('texture')
                tk = resolve_texture_ref(tv, ns, texmap)
                if tk is None:
                    continue
                if strict and not tex.has(tk):
                    continue
                if 'uv' in face and isinstance(face['uv'], (list, tuple)) and len(face['uv']) == 4:
                    u1, v1, u2, v2 = [float(x) for x in face['uv']]
                else:
                    u1, u2, v1, v2 = _auto_uv(fname, x1, x2, y1, y2, z1, z2)
                    if fname in ('north', 'south', 'east'):
                        # auto uv above already encoded mirroring; corner mapping still uses TL convention
                        pass
                frot = face.get('rotation', 0) or 0
                P = np.array(face_corners(fname, x1, y1, z1, x2, y2, z2), dtype=np.float64)
                if RM is not None:
                    P = (P - ORG) @ RM.T + ORG
                nrm = np.array(NORMALS[fname], dtype=np.float64)
                if RM is not None:
                    nrm = RM @ nrm
                sts = [rotated_st(s, tt, frot) for s, tt in ST]
                uvs = np.array([((u1 + s * (u2 - u1)) / 16.0, (v1 + tt * (v2 - v1)) / 16.0) for s, tt in sts],
                               dtype=np.float64)
                quads.append({'P': P, 'uv': uvs, 'n': nrm, 'tk': tk, 'shade': bool(shade_el)})
    if rot is None:
        rot = [22.5, 135.0, 0.0]
    return quads, rot


def _first_tex(texmap, names, ns, tex):
    for n in names:
        v = texmap.get(n)
        if isinstance(v, str) and not v.startswith('#'):
            k = v if ':' in v else ns + ':' + v
            return k
    return None


def cube_model(ns, textures, parent='block/cube_all'):
    """Synthesize a full cube / cross element model from vanilla-style block textures."""
    texmap = textures or {}
    par = (parent or '').lower()
    if 'cross' in par:
        # two crossed planes (plants)
        t = _first_tex(texmap, ['cross', 'all', 'side', 'particle', 'texture', 'layer0'], ns, None)
        if not t:
            return None
        els = []
        # plane A along diagonal (0,0)-(16,16)
        els.append({'from': [0.8, 0, 0.8], 'to': [0.8, 16, 15.2], 'rotation': {'angle': 45, 'axis': 'y', 'origin': [8, 8, 8]},
                    'faces': {'south': {'texture': '#t'}, 'north': {'texture': '#t'}}})
        els.append({'from': [0.8, 0, 0.8], 'to': [0.8, 16, 15.2], 'rotation': {'angle': -45, 'axis': 'y', 'origin': [8, 8, 8]},
                    'faces': {'south': {'texture': '#t'}, 'north': {'texture': '#t'}}})
        return {'ns': ns, 'elements': els, 'textures': {'t': t}, 'display': {}}
    side = _first_tex(texmap, ['side', 'all', 'texture', 'particle', 'layer0'], ns, None)
    top = _first_tex(texmap, ['top', 'up', 'end', 'all', 'side', 'texture', 'particle', 'layer0'], ns, None) or side
    bottom = _first_tex(texmap, ['bottom', 'down', 'end', 'all', 'side', 'texture', 'particle', 'layer0'], ns, None) or side
    front = _first_tex(texmap, ['front', 'north', 'side', 'all', 'texture', 'particle', 'layer0'], ns, None) or side
    side = side or front or top
    if not (side or top or front):
        return None
    faces = {}
    m = {'up': top or side, 'down': bottom or side, 'north': front or side, 'south': side, 'east': side, 'west': side}
    tv = {}
    el_faces = {}
    for fname, key in m.items():
        if not key:
            continue
        var = '#f_' + fname
        tv['f_' + fname] = key
        el_faces[fname] = {'texture': var}
    if not el_faces:
        return None
    el = {'from': [0, 0, 0], 'to': [16, 16, 16], 'faces': el_faces}
    return {'ns': ns, 'elements': [el], 'textures': tv, 'display': {}}
