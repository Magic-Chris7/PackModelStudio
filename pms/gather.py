# -*- coding: utf-8 -*-
"""Gather + classify all models (3D elements / 3D cube blocks / 2D sprites) from packs."""
import json
import re
from collections import Counter, defaultdict

from .geometry import build_quads, cube_model, resolve_texture_ref
from .taxonomy import classify


def _collect_item_refs(node, item, cmd, out):
    if isinstance(node, dict):
        t = node.get('type')
        if t in ('minecraft:model', 'model') and isinstance(node.get('model'), str):
            out.append((item, cmd, node['model']))
            return
        if 'model' in node and isinstance(node['model'], str) and t is None:
            out.append((item, cmd, node['model']))
        if t == 'minecraft:range_dispatch' and node.get('property') == 'minecraft:custom_model_data':
            for e in node.get('entries', []):
                _collect_item_refs(e.get('model'), item, e.get('threshold'), out)
            _collect_item_refs(node.get('fallback'), item, None, out)
            return
        if t == 'minecraft:condition':
            _collect_item_refs(node.get('on_true'), item, cmd, out)
            _collect_item_refs(node.get('on_false'), item, cmd, out)
            return
        if t == 'minecraft:range_dispatch':
            for e in node.get('entries', []):
                _collect_item_refs(e.get('model'), item, cmd, out)
            _collect_item_refs(node.get('fallback'), item, cmd, out)
            return
        if t == 'minecraft:select':
            for e in node.get('entries', []):
                _collect_item_refs(e.get('model'), item, cmd, out)
            _collect_item_refs(node.get('fallback'), item, cmd, out)
            return
        for k, v in node.items():
            if isinstance(v, (list, dict)):
                _collect_item_refs(v, item, cmd, out)
    elif isinstance(node, list):
        for v in node:
            _collect_item_refs(v, item, cmd, out)


def _layer_keys(texmap, ns, tex):
    out = []
    for i in range(0, 8):
        v = texmap.get('layer%d' % i)
        if v is None:
            continue
        k = resolve_texture_ref(v, ns, texmap)
        if k and tex.has(k):
            out.append(k)
        elif i == 0:
            break
    if not out:
        v = texmap.get('texture')
        if isinstance(v, str):
            k = resolve_texture_ref(v, ns, texmap)
            if k and tex.has(k):
                out.append(k)
    return out


def gather(packs, tex, merge_parts=True, log=None):
    def lg(msg):
        if log:
            log(msg)
    n_packs = len(packs)
    viad = defaultdict(list)   # model id -> list[(item, cmd)]
    refs = set()
    reg = {}
    where = {}   # mid -> (pack_idx, archive path)

    for pi, pk in enumerate(packs):
        for n in pk.names:
            if not n.startswith('assets/') or not n.endswith('.json'):
                continue
            if '/items/' in n:
                seg = n.split('/')
                if len(seg) < 4:
                    continue
                ns = seg[1]
                item = 'minecraft:' + seg[-1][:-5] if ns == 'minecraft' else ns + ':' + seg[-1][:-5]
                try:
                    d = json.loads(pk.read(n).decode('utf-8', 'replace'))
                except Exception:
                    continue
                out = []
                _collect_item_refs(d.get('model', d), item, None, out)
                for it, cmd, mid in out:
                    if ':' not in mid:
                        mid = 'minecraft:' + mid
                    viad[mid].append((it, cmd if cmd is not None else 0))
                    refs.add(mid)
            elif '/models/' in n:
                seg = n.split('/')
                if len(seg) < 4:
                    continue
                mid = seg[1] + ':' + '/'.join(seg[3:])[:-5]
                if mid in reg:
                    continue
                try:
                    d = json.loads(pk.read(n).decode('utf-8', 'replace'))
                except Exception:
                    continue
                if isinstance(d, dict):
                    reg[mid] = d
                    where[mid] = (pi, n)

    lg('扫描到模型 JSON %d 个，来自 %d 个资源包' % (len(reg), n_packs))

    res_cache = {}

    def resolve_any(mid, depth=0):
        """Resolve elements/textures/display even when some vanilla parents are not present in packs.
        Returns dict: elements(list|None), textures, display, parents(list of parent ids seen, incl. missing), src"""
        if mid in res_cache:
            return res_cache[mid]
        if depth > 14 or mid not in reg:
            return None
        d = reg[mid]
        if isinstance(d.get('elements'), list):
            r = {'elements': d['elements'], 'textures': dict(d.get('textures') or {}),
                 'display': dict(d.get('display') or {}), 'parents': [], 'src': mid}
            res_cache[mid] = r
            return r
        par = d.get('parent')
        base = None
        parents = []
        if isinstance(par, str) and not par.startswith('builtin/'):
            p2 = par if ':' in par else mid.split(':')[0] + ':' + par
            parents.append(p2)
            base = resolve_any(p2, depth + 1)
        if base is None:
            r = {'elements': None, 'textures': dict(d.get('textures') or {}),
                 'display': dict(d.get('display') or {}), 'parents': parents, 'src': mid}
        else:
            r = {'elements': base['elements'], 'textures': dict(base['textures']),
                 'display': dict(base.get('display') or {}), 'parents': base['parents'] + parents, 'src': base['src']}
            r['textures'].update(d.get('textures') or {})
            if d.get('display'):
                r['display'] = d['display']
        res_cache[mid] = r
        return r

    # raw candidates
    c3d = {}   # mid -> dict
    c2d = {}
    ccube = {}
    kind_of = {}
    children_of = defaultdict(list)
    for mid, d in reg.items():
        par = d.get('parent')
        if isinstance(par, str) and not par.startswith('builtin/'):
            p2 = par if ':' in par else mid.split(':')[0] + ':' + par
            children_of[p2].append(mid)

    for mid, d in reg.items():
        r = resolve_any(mid)
        if r is None:
            continue
        ns = mid.split(':')[0]
        parents = r.get('parents') or []
        if r['elements']:
            # 3D
            used = set()
            for el in r['elements']:
                if not isinstance(el, dict):
                    continue
                for f in (el.get('faces') or {}).values():
                    if not isinstance(f, dict):
                        continue
                    tk = resolve_texture_ref(f.get('texture'), ns, r['textures'])
                    if tk and tex.has(tk):
                        used.add(tk)
            if not used:
                continue
            c3d[mid] = {'kind': '3d', 'used': sorted(used), 'res': r,
                        'has_parent': isinstance(d.get('parent'), str)}
            kind_of[mid] = '3d'
            continue
        # no elements: cube block or 2D sprite
        blk_parent = None
        cand_parents = ([d.get('parent')] if isinstance(d.get('parent'), str) else []) + list(parents)
        for p in cand_parents:
            if isinstance(p, str) and re.match(r'^(minecraft:)?block(/|$)', p):
                blk_parent = p
                break
        if blk_parent:
            cm = cube_model(ns, r['textures'], parent=blk_parent)
            if cm:
                quads, rot = build_quads([dict(cm, display={})], tex, strict=True)
                if quads:
                    used = sorted(set(q['tk'] for q in quads))
                    ccube[mid] = {'kind': 'cube', 'used': used, 'model': cm, 'rot': rot, 'display': {}}
                    kind_of[mid] = 'cube'
                    continue
        layers = _layer_keys(r['textures'], ns, tex)
        if layers:
            c2d[mid] = {'kind': '2d', 'layers': layers, 'used': layers}
            kind_of[mid] = '2d'

    lg('解析出候选：3D 元素模型 %d · 3D 方块模型 %d · 2D 贴图 %d' % (len(c3d), len(ccube), len(c2d)))

    # ---------- skip pure templates ----------
    def has_concrete_child(mid):
        for ch in children_of.get(mid, []):
            if ch in kind_of:
                return True
        return False

    dropped = 0
    for bucket in (c3d, c2d, ccube):
        for mid in list(bucket.keys()):
            if mid not in bucket:
                continue
            if has_concrete_child(mid) and mid not in refs:
                del bucket[mid]
                kind_of.pop(mid, None)
                dropped += 1
    if dropped:
        lg('跳过模板 / 基类模型 %d 个（仅被其它模型 parent 引用）' % dropped)

    # ---------- merge ModelEngine-style part folders ----------
    merged = []   # entries built from merged parts
    if merge_parts and c3d:
        groups = defaultdict(list)
        for mid in c3d:
            if c3d[mid]['has_parent']:
                continue
            if children_of.get(mid):
                continue
            pi, archive = where[mid]
            rel = mid.split(':', 1)[1]
            top = rel.split('/')[0]
            if top in ('item', 'block', 'custom', 'models', 'entity'):
                continue
            groups[(pi, mid.split(':')[0], top)].append(mid)
        for gk, members in groups.items():
            if len(members) < 2:
                continue
            cnt = Counter()
            for m in members:
                for t in c3d[m]['used']:
                    cnt[t] += 1
            dom, cov = cnt.most_common(1)[0]
            if cov < 0.5 * len(members):
                continue
            models = []
            all_used = set()
            files = []
            elems = 0
            rot = None
            display = {}
            for m in members:
                info = c3d[m]
                r = info['res']
                models.append({'ns': m.split(':')[0], 'elements': r['elements'],
                               'textures': r['textures'], 'display': r['display']})
                all_used.update(info['used'])
                files.append(where[m][1])
                elems += len(r['elements'])
                if rot is None:
                    g = (r['display'] or {}).get('gui') or {}
                    if len(g.get('rotation') or []) == 3:
                        rot = list(g['rotation'])
                        display = r['display']
            for m in members:
                del c3d[m]
                kind_of.pop(m, None)
            merged.append({'kind': '3d', 'pi': gk[0], 'ns': gk[1], 'top': gk[2],
                           'models': models, 'used': sorted(all_used), 'files': files,
                           'elems': elems, 'rot': rot or [22.5, 135.0, 0.0],
                           'display': display, 'merged': len(members)})
        if merged:
            lg('合并 ModelEngine 风格部件文件夹 %d 个（%d 个部件 JSON）' % (len(merged), sum(m['merged'] for m in merged)))

    # ---------- build plans ----------
    plans = []

    def anim_of(keys):
        anim = False
        frames = 1
        period = 1
        for k in keys:
            info = tex.anim_info(k)
            if info:
                anim = True
                frames = max(frames, info[0])
                period = max(period, info[1])
        return anim, frames, period

    for mid, info in c3d.items():
        pi, archive = where[mid]
        ns = mid.split(':')[0]
        rel = mid.split(':', 1)[1]
        r = info['res']
        anim, frames, period = anim_of(info['used'])
        quads_ok = build_quads([{'ns': ns, 'elements': r['elements'], 'textures': r['textures'],
                                 'display': r['display']}], tex, strict=True)[0]
        if not quads_ok:
            continue
        plans.append({
            'pack': pi, 'ns': ns, 'rel': rel, 'id': mid, 'kind': '3d',
            'name': rel, 'elems': len(r['elements']), 'layers': [], 'texs': info['used'],
            'anim': anim, 'frames': frames, 'period': period,
            'via': sorted(set((it, int(c)) for it, c in viad.get(mid, []))),
            'files': [archive],
            'models': [{'ns': ns, 'elements': r['elements'], 'textures': r['textures'], 'display': r['display']}],
            'rot': None, 'w': 0, 'h': 0, 'merged': 0, 'folder': rel.rsplit('/', 1)[0] if '/' in rel else '',
        })

    for mid, info in ccube.items():
        pi, archive = where[mid]
        ns = mid.split(':')[0]
        rel = mid.split(':', 1)[1]
        anim, frames, period = anim_of(info['used'])
        plans.append({
            'pack': pi, 'ns': ns, 'rel': rel, 'id': mid, 'kind': 'cube',
            'name': rel, 'elems': len(info['model']['elements']), 'layers': [], 'texs': info['used'],
            'anim': anim, 'frames': frames, 'period': period,
            'via': sorted(set((it, int(c)) for it, c in viad.get(mid, []))),
            'files': [archive], 'models': [dict(info['model'], display={})],
            'rot': info['rot'], 'w': 0, 'h': 0, 'merged': 0, 'folder': rel.rsplit('/', 1)[0] if '/' in rel else '',
        })

    for mid, info in c2d.items():
        pi, archive = where[mid]
        ns = mid.split(':')[0]
        rel = mid.split(':', 1)[1]
        anim, frames, period = anim_of(info['layers'])
        base = tex._raw_img(info['layers'][0])
        h, w = (base.shape[:2] if base is not None else (0, 0))
        plans.append({
            'pack': pi, 'ns': ns, 'rel': rel, 'id': mid, 'kind': '2d',
            'name': rel, 'elems': 0, 'layers': info['layers'], 'texs': info['used'],
            'anim': anim, 'frames': frames, 'period': period,
            'via': sorted(set((it, int(c)) for it, c in viad.get(mid, []))),
            'files': [archive], 'models': [],
            'rot': None, 'w': int(w), 'h': int(h), 'merged': 0, 'folder': rel.rsplit('/', 1)[0] if '/' in rel else '',
        })

    for m in merged:
        mid = m['ns'] + ':' + m['top']
        anim, frames, period = anim_of(m['used'])
        plans.append({
            'pack': m['pi'], 'ns': m['ns'], 'rel': m['top'], 'id': mid, 'kind': '3d',
            'name': m['top'], 'elems': m['elems'], 'layers': [], 'texs': m['used'],
            'anim': anim, 'frames': frames, 'period': period,
            'via': [], 'files': sorted(m['files']), 'models': m['models'],
            'rot': m['rot'], 'w': 0, 'h': 0, 'merged': m['merged'], 'folder': '',
        })

    for p in plans:
        p['cat'] = classify(p.get('rel') or '', p.get('kind') or '3d', p.get('via') or [], p.get('texs') or [])

    order = {'3d': 0, 'cube': 1, '2d': 2}
    plans.sort(key=lambda p: (p['pack'], order[p['kind']], p['rel']))
    for i, p in enumerate(plans):
        p['idx'] = i
    return plans
