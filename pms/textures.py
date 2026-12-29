# -*- coding: utf-8 -*-
"""Texture index + frame-aware decoding across packs and optional vanilla jars."""
import io
import json
import os
import zipfile

import numpy as np
from PIL import Image

from .sources import Pack, _RawZip

PLACEHOLDER = np.zeros((8, 8, 4), dtype=np.uint8)
PLACEHOLDER[..., :3] = 120
PLACEHOLDER[..., 3] = 255


class TexStore:
    def __init__(self, packs, vanilla_jars=None, on_log=None):
        self.packs = packs  # list[Pack]
        self.vanilla = []   # list of zip-like with .names/.read
        self.tex_index = {}  # 'ns:path' -> pack order index
        self.meta = {}       # 'ns:path' -> animation dict
        self._raw = {}       # key -> np RGBA full image
        self._none = set()
        self._log = on_log
        self._vset = set()
        for jp in (vanilla_jars or []):
            try:
                if not os.path.exists(jp):
                    continue
                z = None
                try:
                    z = zipfile.ZipFile(jp)
                    if 'assets/minecraft/textures/item/apple.png' not in z.namelist():
                        # still allow, just index whatever is there
                        pass
                except Exception:
                    z = None
                if z is None:
                    z = _RawZip(jp)
                    znames = set(z.names)
                    zread = z.read
                else:
                    znames = set(z.namelist())
                    zread = z.read
                # index only assets/*/textures/*.png
                idx = {}
                for n in znames:
                    if n.startswith('assets/') and '/textures/' in n and n.endswith('.png'):
                        p = n.split('/')
                        key = p[1] + ':' + '/'.join(p[3:])[:-4]
                        if key not in idx:
                            idx[key] = z
                if idx:
                    self.vanilla.append((z, idx))
                for n in znames:
                    if n.endswith('.png.mcmeta') and n.startswith('assets/') and '/textures/' in n:
                        p = n.split('/')
                        key = p[1] + ':' + '/'.join(p[3:])[:-11]
                        if key in self.meta:
                            continue
                        try:
                            d = json.loads(zread(n).decode('utf-8', 'replace'))
                            if 'animation' in d:
                                self.meta[key] = d['animation']
                        except Exception:
                            pass
            except Exception as e:
                if self._log:
                    self._log('vanilla jar skipped: %s (%s)' % (jp, e))
        self._build_index()

    def _build_index(self):
        for pi, pk in enumerate(self.packs):
            for n in pk.names:
                if n.startswith('assets/') and '/textures/' in n and n.endswith('.png'):
                    p = n.split('/')
                    key = p[1] + ':' + '/'.join(p[3:])[:-4]
                    if key not in self.tex_index:
                        self.tex_index[key] = pk
                elif n.endswith('.png.mcmeta') and n.startswith('assets/') and '/textures/' in n:
                    p = n.split('/')
                    key = p[1] + ':' + '/'.join(p[3:])[:-11]
                    if key in self.meta:
                        continue
                    try:
                        d = json.loads(pk.read(n).decode('utf-8', 'replace'))
                        if 'animation' in d:
                            self.meta[key] = d['animation']
                    except Exception:
                        pass

    # ---------- lookup ----------
    def has(self, key):
        if key in self.tex_index:
            return True
        for z, idx in self.vanilla:
            if key in idx:
                return True
        return False

    def read_raw(self, key):
        pk = self.tex_index.get(key)
        if pk is not None:
            ns, path = key.split(':', 1)
            return pk.read('assets/%s/textures/%s.png' % (ns, path))
        if key not in self._none:
            for z, idx in self.vanilla:
                if key in idx:
                    try:
                        return idx[key].read('assets/%s/textures/%s.png' % tuple(key.split(':', 1)))
                    except Exception:
                        pass
            self._none.add(key)
        return None

    def _raw_img(self, key):
        if key in self._raw:
            return self._raw[key]
        raw = self.read_raw(key)
        if raw is None:
            return None
        try:
            arr = np.array(Image.open(io.BytesIO(raw)).convert('RGBA'), dtype=np.uint8)
        except Exception:
            return None
        self._raw[key] = arr
        return arr

    def anim_info(self, key):
        """returns (nframes, period_ticks) or None"""
        a = self.meta.get(key)
        if not a:
            return None
        ft = a.get('frametime', 1)
        frames = a.get('frames')
        if frames:
            n = len(frames)
            period = sum((f.get('time', ft) if isinstance(f, dict) else ft) for f in frames)
            return max(1, n), max(1, period)
        base = self._raw_img(key)
        if base is None:
            return None
        h, w = base.shape[:2]
        n = h // w if (h > w and h % w == 0) else 1
        if n <= 1:
            return None
        return n, n * ft

    def frame(self, key, tick=0):
        """RGBA uint8 array of cropped current frame"""
        base = self._raw_img(key)
        if base is None:
            return PLACEHOLDER
        a = self.meta.get(key)
        if not a:
            return base
        h, w = base.shape[:2]
        n = h // w if (h > w and h % w == 0) else 1
        if n <= 1:
            return base
        ft = a.get('frametime', 1)
        frames = a.get('frames')
        if frames:
            seq = []
            for f in frames:
                if isinstance(f, dict):
                    seq.append((f.get('index', 0), f.get('time', ft)))
                else:
                    seq.append((f, ft))
            period = sum(t for _, t in seq) or 1
            t = tick % period
            acc = 0
            fi = seq[0][0]
            for idx, d in seq:
                acc += d
                if t < acc:
                    fi = idx
                    break
        else:
            period = n * ft
            fi = int((tick % period) // ft) if period else 0
        fi = int(fi) % n
        return base[fi * w:(fi + 1) * w]

    def static_image(self, key):
        """full first frame, uncropped (for 2D sprites)"""
        return self.frame(key, 0)
