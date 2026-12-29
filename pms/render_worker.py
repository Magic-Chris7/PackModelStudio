# -*- coding: utf-8 -*-
"""Worker-process rendering of one entry (static thumbnail + optional animated loop)."""
import os

from .geometry import build_quads
from .mesh import encode_mesh
from .raster import render_quads, render_sprite
from .sources import make_pack
from .textures import TexStore

_CTX = {}


def init_worker(cfg):
    packs = [make_pack(n, p) for n, p in cfg['sources']]
    tex = TexStore(packs, cfg.get('vanilla') or [])
    _CTX['packs'] = packs
    _CTX['tex'] = tex
    _CTX['cfg'] = cfg
    _CTX['quads'] = {}
    _CTX['mesh_ids'] = cfg.get('mesh_tex_ids') or {}


def _quads(plan):
    """Cached (quads, rot) for a 3D/cube plan; quads is None if nothing renders."""
    key = plan['idx']
    cached = _CTX['quads'].get(key)
    if cached is None:
        quads, rot = build_quads(plan['models'], _CTX['tex'], strict=True)
        cached = (quads or None, plan.get('rot') or rot)
        _CTX['quads'][key] = cached
    return cached


def _render(plan, tick, size, pad):
    tex = _CTX['tex']
    if plan['kind'] == '2d':
        return render_sprite(plan['layers'], tex, size, size, tick=tick, pad=max(6, pad // 2), fill=0.88)
    quads, rot = _quads(plan)
    if not quads:
        return None
    return render_quads(quads, rot, tex, size, size, tick=tick, ss=2, pad=pad)


def work(plan):
    cfg = _CTX['cfg']
    idx = plan['idx']
    temp = cfg['tmpdir']
    sp = os.path.join(temp, 'static', '%d.webp' % idx)
    ap = os.path.join(temp, 'anim', '%d.webp' % idx)
    res = {'idx': idx, 'anim': bool(plan.get('anim')), 'ok': False, 'err': ''}
    try:
        if not os.path.exists(sp):
            im = _render(plan, 0, cfg['static_size'], cfg['static_pad'])
            if im is None:
                res['err'] = 'empty render'
                return res
            im.save(sp, 'WEBP', quality=cfg['static_q'], method=4)
        res['ok'] = os.path.exists(sp)
        if plan.get('anim') and cfg.get('want_anim'):
            if not os.path.exists(ap):
                per = max(1.0, float(plan.get('period') or 1))
                n = int(cfg.get('anim_frames') or 8)
                frames = []
                for i in range(n):
                    t = per * i / n
                    im = _render(plan, t, cfg['anim_size'], cfg['anim_pad'])
                    if im is None:
                        from PIL import Image
                        im = Image.new('RGBA', (cfg['anim_size'], cfg['anim_size']), (0, 0, 0, 0))
                    frames.append(im.convert('RGBA'))
                delay = int(max(40, min(180, round(per * 50 / n))))
                frames[0].save(ap, 'WEBP', save_all=True, append_images=frames[1:], duration=delay, loop=0,
                               quality=cfg['anim_q'], method=4, minimize_size=True)
            res['has_anim'] = os.path.exists(ap)
        if cfg.get('want_mesh') and plan['kind'] != '2d':
            try:
                quads, rot = _quads(plan)
                data = encode_mesh(quads, _CTX['mesh_ids']) if quads else None
                if data:
                    mp = os.path.join(temp, 'mesh', '%d.bin' % idx)
                    with open(mp, 'wb') as f:
                        f.write(data)
                    res['mesh'] = 1
                    res['mtex'] = sorted(set(q['tk'] for q in quads))
                    res['rot'] = [float(x) for x in rot]
            except Exception:
                pass
    except Exception as e:  # noqa
        res['err'] = '%s: %s' % (type(e).__name__, e)
    return res
