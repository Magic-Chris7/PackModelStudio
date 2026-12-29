# -*- coding: utf-8 -*-
"""Core generator: resource packs -> classified 3D/2D model gallery HTML (self-contained)."""
import base64
import html as _html
import json
import multiprocessing as mp
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime

from .gather import gather
from .mesh import encode_tex_anim, encode_tex_uri
from .render_worker import init_worker, work
from .sources import SourceError, make_pack
from .taxonomy import CATS as _CATS, CAT_LABEL as _CAT_LABEL
from .textures import TexStore

PACK_COLORS = ['#e2604f', '#5b9cf0', '#3cb8aa', '#b07cff', '#ffc65c',
               '#f06ba8', '#7dd35a', '#e89b4c', '#5ad1e6', '#c084fc']
KIND_NO = {'3d': 0, 'cube': 1, '2d': 2}


def template_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gallery_template.html')


def find_vanilla_jars(extra=None):
    """Best-effort discovery of vanilla client jars used as texture fallback."""
    out = []
    for p in (extra or []):
        if p and os.path.isfile(p) and p not in out:
            out.append(p)
    roots = []
    appdata = os.environ.get('APPDATA', '')
    if appdata:
        roots.append(os.path.join(appdata, '.minecraft', 'versions'))
    home = os.path.expanduser('~')
    roots.append(os.path.join(home, '.minecraft', 'versions'))
    roots.append(os.path.join(home, 'Desktop', '.minecraft', 'versions'))
    roots.append(os.path.join(home, 'Desktop', '我的世界', '.minecraft', 'versions'))
    for r in roots:
        if not os.path.isdir(r):
            continue
        try:
            for ver in sorted(os.listdir(r)):
                jar = os.path.join(r, ver, ver + '.jar')
                if os.path.isfile(jar) and jar not in out:
                    out.append(jar)
        except Exception:
            pass
    return out[:3]


def _b64_file(path):
    with open(path, 'rb') as f:
        return base64.b64encode(f.read()).decode('ascii')


def _safe_name(name):
    bad = '\\/:*?"<>|\r\n\t'
    s = ''.join('_' if c in bad else c for c in name).strip(' .')
    return s or 'gallery'


def _fmt_via(via):
    parts = []
    for it, cmd in via:
        it = it.replace('minecraft:', '')
        if cmd:
            parts.append('%s @ CMD %d' % (it, cmd))
        else:
            parts.append(it)
    return ' · '.join(parts)


def _render_all(plans, cfg, progress, log):
    """Run render workers with stall watchdog; missing items are finished in-process.
    Returns dict idx -> {ok, anim, has_anim, err}."""
    import threading
    results = {}
    total = len(plans)
    rlock = threading.Lock()
    state = {'done': 0, 'last': time.time()}
    stall_limit = float(cfg.get('stall_seconds') or 75)

    def report(res):
        with rlock:
            results[res['idx']] = res
            state['done'] += 1
            state['last'] = time.time()
            d = state['done']
        if progress and (d % 4 == 0 or d == total):
            progress('render', d, total, '渲染缩略图 %d / %d' % (d, total))

    def on_ok(res):
        report(res)

    def on_err(exc):
        with rlock:
            state['last'] = time.time()
        log('渲染进程异常：%r' % (exc,))

    procs = int(cfg.get('workers') or 0) or min(12, os.cpu_count() or 4, max(1, total))
    procs = max(1, min(procs, max(1, total)))
    pool = None
    stalled = False
    try:
        ctx = mp.get_context('spawn')
        pool = ctx.Pool(processes=procs, initializer=init_worker, initargs=(cfg,))
        for plan in plans:
            pool.apply_async(work, (plan,), callback=on_ok, error_callback=on_err)
        while True:
            with rlock:
                done = state['done']
                last = state['last']
            if done >= total:
                break
            if time.time() - last > stall_limit:
                stalled = True
                break
            time.sleep(0.15)
        if stalled:
            with rlock:
                done = state['done']
            log('渲染卡住 %.0f 秒，改用单进程继续剩余 %d 个' % (stall_limit, total - done))
            pool.terminate()
            pool.join()
        else:
            pool.close()
            pool.join()
        pool = None
    except Exception as e:  # noqa
        log('多进程渲染不可用，改用单进程：%s: %s' % (type(e).__name__, e))
        if pool is not None:
            try:
                pool.terminate()
                pool.join()
            except Exception:
                pass
    with rlock:
        missing = [p for p in plans if p['idx'] not in results]
    if missing:
        init_worker(cfg)
        for plan in missing:
            try:
                res = work(plan)
            except Exception as e:  # noqa
                res = {'idx': plan['idx'], 'anim': False, 'ok': False, 'err': '%s: %s' % (type(e).__name__, e)}
            report(res)
    return results


def generate(sources, output_dir=None, output_name=None, options=None, progress=None, log=None):
    """sources: list of (display_name, path). Returns dict with html path + stats."""
    opt = dict(options or {})
    t0 = time.time()

    def lg(msg):
        if log:
            log(str(msg))

    def pg(stage, done, total, label=''):
        if progress:
            progress(stage, done, total, label)

    if not sources:
        raise SourceError('没有资源包')
    for _, p in sources:
        if not os.path.exists(p):
            raise SourceError('文件不存在：' + p)

    pg('load', 0, 1, '读取资源包…')
    packs = []
    for name, path in sources:
        pk = make_pack(name, path)
        # 只保留真正含资源包结构的包？仍解析以提示空包
        packs.append(pk)
        lg('资源包：%s（%s）文件 %d 个' % (name, '文件夹' if pk.is_dir else '压缩包', len(pk.names)))
    pg('load', 1, 1, '读取资源包完成')

    # ---- textures ----
    vanilla = list(opt.get('vanilla') or [])
    if opt.get('auto_vanilla', True) and not vanilla:
        vanilla = find_vanilla_jars()
    if vanilla:
        lg('原版贴图：%s' % ', '.join(os.path.basename(v) for v in vanilla))
    pg('gather', 0, 1, '索引贴图与解析模型…')
    tex = TexStore(packs, vanilla, on_log=lg)
    lg('贴图 %d 张，动态贴图 %d 张' % (len(tex.tex_index), len(tex.meta)))

    # ---- gather / classify ----
    plans = gather(packs, tex, merge_parts=opt.get('merge_parts', True), log=lg)
    if not plans:
        raise SourceError('未找到任何模型')
    pg('gather', 1, 1, '解析完成：共 %d 个模型' % len(plans))

    # ---- render ----
    tmpdir = tempfile.mkdtemp(prefix='pms_')
    os.makedirs(os.path.join(tmpdir, 'static'), exist_ok=True)
    os.makedirs(os.path.join(tmpdir, 'anim'), exist_ok=True)
    os.makedirs(os.path.join(tmpdir, 'mesh'), exist_ok=True)
    mesh_tex_keys = sorted({k for p in plans if p['kind'] != '2d' for k in (p.get('texs') or [])})
    mesh_tex_ids = {k: i for i, k in enumerate(mesh_tex_keys)}
    cfg = {
        'sources': [[n, p] for n, p in sources],
        'vanilla': vanilla,
        'tmpdir': tmpdir,
        'static_size': int(opt.get('static_size', 160)),
        'static_pad': int(opt.get('static_pad', 10)),
        'static_q': int(opt.get('static_q', 54)),
        'anim_size': int(opt.get('anim_size', 148)),
        'anim_pad': int(opt.get('anim_pad', 8)),
        'anim_q': int(opt.get('anim_q', 48)),
        'anim_frames': int(opt.get('anim_frames', 8)),
        'want_anim': bool(opt.get('anim', True)),
        'want_mesh': True,
        'mesh_tex_ids': mesh_tex_ids,
        'workers': int(opt.get('workers', 0) or 0),
    }
    try:
        pg('render', 0, len(plans), '渲染缩略图 0 / %d' % len(plans))
        results = _render_all(plans, cfg, progress, lg)
        pg('render', len(plans), len(plans), '渲染完成')

        # ---- build data ----
        pg('pack', 0, 1, '封装 HTML…')
        raw_rows = []
        thumbs = [None] * len(plans)
        anims = {}
        mesh_data = {}
        mesh_used = set()
        failed = []
        n_anim_files = 0
        for plan in plans:
            i = plan['idx']
            res = results.get(i)
            if not res or not res.get('ok'):
                failed.append((plan['id'], (res or {}).get('err', 'missing')))
                continue
            sp = os.path.join(tmpdir, 'static', '%d.webp' % i)
            ap = os.path.join(tmpdir, 'anim', '%d.webp' % i)
            if not os.path.exists(sp):
                failed.append((plan['id'], 'no static image'))
                continue
            thumbs[i] = 'data:image/webp;base64,' + _b64_file(sp)
            has_anim = bool(plan.get('anim') and res.get('has_anim') and os.path.exists(ap))
            if has_anim:
                anims[i] = 'data:image/webp;base64,' + _b64_file(ap)
                n_anim_files += 1
            mp = os.path.join(tmpdir, 'mesh', '%d.bin' % i)
            if res.get('mesh') and os.path.exists(mp):
                rot = res.get('rot') or [22.5, 135.0, 0.0]
                mesh_data[str(i)] = [_b64_file(mp), round(float(rot[0]), 2),
                                     round(float(rot[1]), 2), round(float(rot[2]), 2)]
                mesh_used.update(res.get('mtex') or [])
            via = _fmt_via(plan.get('via') or [])
            row = [
                i, plan['pack'], KIND_NO[plan['kind']], plan['name'], plan['id'],
                int(plan.get('elems') or 0), 1 if has_anim else 0,
                int(plan.get('frames') or 1), int(plan.get('period') or 1),
                via,
                '|'.join(plan.get('texs') or []),
                '|'.join(plan.get('files') or []),
                int(plan.get('w') or 0), int(plan.get('h') or 0),
                int(plan.get('merged') or 0), plan.get('folder') or '',
                plan.get('cat') or 'other',
            ]
            raw_rows.append(row)
        if failed:
            lg('渲染失败 %d 个：%s' % (len(failed), '; '.join('%s (%s)' % f for f in failed[:8])))

        if not raw_rows:
            raise SourceError('所有模型渲染失败')

        mesh_tex = {}
        mesh_tex_anim = {}
        for k in sorted(mesh_used, key=lambda x: mesh_tex_ids.get(x, 0)):
            if k not in mesh_tex_ids:
                continue
            tid = str(mesh_tex_ids[k])
            try:
                anim_tex = encode_tex_anim(tex, k) if cfg['want_anim'] else None
                if anim_tex:
                    mesh_tex_anim[tid] = anim_tex
                    continue
                uri = encode_tex_uri(tex, k)
            except Exception:
                uri = None
            if uri:
                mesh_tex[tid] = uri

        pack_meta = []
        for i, pk in enumerate(packs):
            fname = os.path.basename(pk.path.rstrip('/\\')) or pk.name
            pack_meta.append({'no': i + 1, 'title': pk.name, 'file': fname, 'color': PACK_COLORS[i % len(PACK_COLORS)]})

        n3 = sum(1 for r in raw_rows if r[2] == 0)
        nc = sum(1 for r in raw_rows if r[2] == 1)
        n2 = sum(1 for r in raw_rows if r[2] == 2)
        na = len(anims)
        cat_n = {c: 0 for c in _CATS}
        for r in raw_rows:
            c = r[16] if len(r) > 16 else 'other'
            cat_n[c] = cat_n.get(c, 0) + 1
        cat_txt = ' · '.join('%s %d' % (_CAT_LABEL[c], cat_n[c]) for c in _CATS if cat_n.get(c))

        with open(template_path(), 'r', encoding='utf-8') as f:
            tpl = f.read()

        now = datetime.now()
        title = _html.escape('%s · 3D / 2D 模型图鉴' % packs[0].name if len(packs) == 1
                             else '%d 个资源包 · 3D / 2D 模型图鉴' % len(packs))
        subtitle = _html.escape('%d 个模型' % len(raw_rows))
        eyebrow = 'PACK MODEL STUDIO · 自动识别 3D / 2D'
        geninfo = _html.escape('生成于 %s · 来源 %s · 3D %d · 3D 方块 %d · 2D %d · 动态 %d · %s · 用时 %.1fs'
                               % (now.strftime('%Y-%m-%d %H:%M'), '、'.join(p.name for p in packs),
                                  n3, nc, n2, na, cat_txt, time.time() - t0))

        def jd(obj):
            return json.dumps(obj, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')

        out = tpl
        for k, v in (('__TITLE__', title), ('__SUBTITLE__', subtitle), ('__EYEBROW__', eyebrow),
                     ('__GENINFO__', geninfo), ('__PACKS__', jd(pack_meta)), ('__MODELS__', jd(raw_rows)),
                     ('__THUMBS__', jd(thumbs)), ('__ANIMS__', jd(anims)),
                     ('__MESH__', jd(mesh_data)), ('__MESHTEX__', jd(mesh_tex)),
                     ('__MESHTEXANIM__', jd(mesh_tex_anim))):
            out = out.replace(k, v)

        # ---- write output ----
        if output_dir:
            out_dir = output_dir
        elif getattr(sys, 'frozen', False):
            out_dir = os.path.dirname(os.path.abspath(sys.executable))
        else:
            out_dir = os.path.dirname(os.path.abspath(sources[0][1]))
        if os.path.isfile(out_dir):
            out_dir = os.path.dirname(out_dir)
        if not output_name:
            base = packs[0].name if len(packs) == 1 else 'PackGallery'
            stamp = time.strftime('%Y-%m-%d_%H%M')
            output_name = '%s_模型图鉴_%s.html' % (_safe_name(base), stamp)
        elif not output_name.lower().endswith('.html'):
            output_name += '.html'

        def _unique_path(d, name):
            root, ext = os.path.splitext(name)
            cand = os.path.join(d, name)
            n = 2
            while os.path.exists(cand):
                cand = os.path.join(d, '%s_%d%s' % (root, n, ext))
                n += 1
            return cand

        try:
            os.makedirs(out_dir, exist_ok=True)
            out_path = _unique_path(out_dir, output_name)
            with open(out_path, 'w', encoding='utf-8') as f:
                f.write(out)
        except OSError as e:
            # exe 所在目录不可写（如只读盘/系统目录）时退回桌面
            alt = os.path.join(os.path.expanduser('~'), 'Desktop')
            os.makedirs(alt, exist_ok=True)
            out_path = _unique_path(alt, output_name)
            with open(out_path, 'w', encoding='utf-8') as f:
                f.write(out)
            lg('原目录不可写(%s)，已改存到 %s' % (e, out_path))
        pg('pack', 1, 1, 'HTML 已生成')
        elapsed = time.time() - t0
        stats = {
            'total': len(raw_rows), 'n3d': n3, 'ncube': nc, 'n2d': n2, 'anim': na,
            'cats': cat_n,
            'failed': len(failed), 'packs': len(packs), 'bytes': os.path.getsize(out_path),
            'elapsed': round(elapsed, 1), 'out': out_path,
            'per_pack': [
                {'name': packs[i].name, 'total': sum(1 for r in raw_rows if r[1] == i),
                 'k3d': sum(1 for r in raw_rows if r[1] == i and r[2] == 0),
                 'kcube': sum(1 for r in raw_rows if r[1] == i and r[2] == 1),
                 'k2d': sum(1 for r in raw_rows if r[1] == i and r[2] == 2),
                 'cats': {c: sum(1 for r in raw_rows if r[1] == i and (r[16] if len(r) > 16 else 'other') == c) for c in _CATS}}
                for i in range(len(packs))
            ],
        }
        lg('完成：%d 个模型（3D %d / 3D方块 %d / 2D %d / 动态 %d；%s），用时 %.1fs，输出 %s'
           % (len(raw_rows), n3, nc, n2, na, cat_txt, elapsed, out_path))
        pg('done', 1, 1, '生成完成')
        return stats
    finally:
        try:
            shutil.rmtree(tmpdir, ignore_errors=True)
        except Exception:
            pass


if __name__ == '__main__':
    # CLI: python -m pms.generate out.html pack1.zip [pack2.zip ...]
    args = sys.argv[1:]
    if len(args) < 2:
        print('usage: python -m pms.generate <out.html|outdir> <pack.zip|pack_dir> [...]')
        sys.exit(2)
    out = args[0]
    srcs = []
    for a in args[1:]:
        nm = os.path.splitext(os.path.basename(a.rstrip('/\\')))[0]
        srcs.append((nm, a))
    od, on = (out, None) if out.lower().endswith('.html') else (out, None)
    if on is None and out.lower().endswith('.html'):
        od, on = os.path.dirname(os.path.abspath(out)) or '.', os.path.basename(out)

    def _log(m):
        print('[PMS]', m, flush=True)

    def _pg(stage, done, total, label):
        if stage == 'render' and (done == total or done % 12 == 0):
            print('[PMS] %s' % label, flush=True)

    st = generate(srcs, od, on, {}, _pg, _log)
    print(json.dumps(st, ensure_ascii=False, indent=1))
