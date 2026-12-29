# -*- coding: utf-8 -*-
"""Local GUI: a tiny HTTP server on 127.0.0.1 + browser app window (no tkinter needed)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from . import winapi
from .generate import find_vanilla_jars, generate

MIME = {
    '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8', '.png': 'image/png', '.svg': 'image/svg+xml',
    '.zip': 'application/zip', '.jar': 'application/java-archive', '.webp': 'image/webp',
}


def app_root():
    """Directory of the EXE (frozen) or the project root (dev). Output defaults here."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def asset_dir():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets')


def _is_pack_dir(p):
    return (os.path.isfile(os.path.join(p, 'pack.mcmeta'))
            or os.path.isdir(os.path.join(p, 'assets')))


def _looks_like_pack_zip(p):
    try:
        with open(p, 'rb') as f:
            head = f.read(4)
            if head[:4] in (b'PK\x03\x04', b'PK\x05\x06'):
                return True
            f.seek(max(0, os.path.getsize(p) - 66))
            tail = f.read(66)
            return b'PK\x05\x06' in tail
    except Exception:
        return False


def _human(n):
    n = float(n or 0)
    for u in ('B', 'KB', 'MB', 'GB'):
        if n < 1024 or u == 'GB':
            return ('%.1f %s' % (n, u)) if u != 'B' else ('%d B' % n)
        n /= 1024.0
    return ''


class App(object):
    def __init__(self):
        self.lock = threading.RLock()
        self.packs = []          # {name, path, size, is_dir}
        self.output_dir = None
        self.busy = False
        self.job = None
        self.quit_event = threading.Event()
        self.last_ping = 0.0
        self.upload_dir = tempfile.mkdtemp(prefix='pms_up_')
        self.profile_dir = tempfile.mkdtemp(prefix='pms_ui_')
        self.vanilla = find_vanilla_jars()
        self._upl_seq = 0

    # ---------- helpers ----------
    def _default_out(self):
        if self.output_dir:
            return self.output_dir
        # 纯 EXE：默认输出到 EXE 所在目录（上传的资源包在临时目录里，不能拿来当输出位置）
        return app_root()

    def state(self):
        with self.lock:
            out_dir = self._default_out()
            job = None
            if self.job is not None:
                job = dict(self.job)
                job['logs'] = list(self.job.get('logs') or [])
            return {
                'packs': [dict(p) for p in self.packs],
                'output_dir': self.output_dir,
                'default_out': out_dir,
                'vanilla': [os.path.basename(v) for v in self.vanilla],
                'busy': self.busy,
                'job': job,
                'version': '1.0',
            }

    def _add_one(self, path):
        path = os.path.abspath(path)
        key = os.path.normcase(os.path.normpath(path))
        for p in self.packs:
            if os.path.normcase(os.path.normpath(p['path'])) == key:
                return None
        name = os.path.basename(path.rstrip('\\/')) or 'pack'
        is_dir = os.path.isdir(path)
        if not is_dir:
            name = os.path.splitext(name)[0]
            size = os.path.getsize(path)
            is_dir = False
        else:
            size = 0
            try:
                for b, _d, fs in os.walk(path):
                    for f in fs:
                        try:
                            size += os.path.getsize(os.path.join(b, f))
                        except Exception:
                            pass
            except Exception:
                size = 0
        # unique display name
        names = set(p['name'] for p in self.packs)
        base, k = name, 2
        while name in names:
            name = '%s (%d)' % (base, k)
            k += 1
        rec = {'name': name, 'path': path, 'size': int(size), 'is_dir': is_dir}
        self.packs.append(rec)
        return rec

    def add_paths(self, paths):
        added, errors = [], []
        with self.lock:
            for p in paths or []:
                p = str(p).strip().strip('"')
                if not p:
                    continue
                if not os.path.exists(p):
                    errors.append('路径不存在：%s' % p)
                    continue
                if os.path.isdir(p):
                    if _is_pack_dir(p):
                        cands = [p]
                    else:
                        cands = []
                        try:
                            for d in sorted(os.listdir(p)):
                                full = os.path.join(p, d)
                                if os.path.isdir(full) and _is_pack_dir(full):
                                    cands.append(full)
                        except Exception:
                            pass
                        if not cands:
                            errors.append('不是资源包文件夹（找不到 pack.mcmeta 或 assets/）：%s' % os.path.basename(p))
                            continue
                    for c in cands:
                        r = self._add_one(c)
                        if r:
                            added.append(r)
                else:
                    ext = os.path.splitext(p)[1].lower()
                    if ext not in ('.zip', '.jar', '.mcpack'):
                        errors.append('不是资源包文件（需为 .zip / .jar）：%s' % os.path.basename(p))
                        continue
                    if not _looks_like_pack_zip(p):
                        errors.append('文件不是有效的 zip 压缩包：%s' % os.path.basename(p))
                        continue
                    r = self._add_one(p)
                    if r:
                        added.append(r)
        return added, errors

    def save_upload(self, name, data):
        """Save a browser-dropped file to the upload dir; returns path."""
        base = os.path.basename(name or 'pack.zip').strip() or 'pack.zip'
        bad = '\\/:*?"<>|\r\n\t'
        base = ''.join('_' if c in bad else c for c in base)
        if not base.lower().endswith(('.zip', '.jar')):
            return None
        with self.lock:
            self._upl_seq += 1
            folder = os.path.join(self.upload_dir, 'u%d' % self._upl_seq)
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, base)
        with open(path, 'wb') as f:
            f.write(data)
        return path

    def start_job(self, opt):
        with self.lock:
            if self.busy:
                return False, '已有任务正在生成，请稍候'
            if not self.packs:
                return False, '请先放入至少一个资源包'
            srcs = [(p['name'], p['path']) for p in self.packs]
            out_dir = self.output_dir or app_root()
            job = {
                'id': int(time.time() * 1000), 'stage': 'load', 'done': 0, 'total': 1,
                'label': '准备中…', 'logs': [], 'finished': False, 'error': '',
                'result': None, 'started': time.time(),
            }
            self.job = job
            self.busy = True
        options = {
            'anim': bool(opt.get('anim', True)),
            'merge_parts': bool(opt.get('merge_parts', True)),
            'auto_vanilla': True,
        }
        t = threading.Thread(target=self._run_job, args=(srcs, out_dir, options, job), daemon=True)
        t.start()
        return True, ''

    def _run_job(self, srcs, out_dir, options, job):
        lock = self.lock

        def pg(stage, done, total, label=''):
            with lock:
                job['stage'] = stage
                job['done'] = done
                job['total'] = max(1, total)
                job['label'] = label

        def lg(msg):
            with lock:
                logs = job['logs']
                logs.append('[%s] %s' % (time.strftime('%H:%M:%S'), msg))
                if len(logs) > 400:
                    del logs[:len(logs) - 400]

        try:
            stats = generate(srcs, out_dir, None, options, progress=pg, log=lg)
            with lock:
                job['result'] = stats
                job['finished'] = True
                job['stage'] = 'done'
                job['label'] = '生成完成'
        except Exception as e:  # noqa
            with lock:
                job['error'] = str(e) or (type(e).__name__)
                job['finished'] = True
                job['label'] = '生成失败'
                lg('错误：%s' % job['error'])
        finally:
            with lock:
                self.busy = False

    def cleanup(self):
        for d in (self.upload_dir, self.profile_dir):
            try:
                shutil.rmtree(d, ignore_errors=True)
            except Exception:
                pass


def _find_browser():
    cands = []
    for env in ('PROGRAMFILES(X86)', 'PROGRAMFILES', 'LOCALAPPDATA'):
        base = os.environ.get(env)
        if not base:
            continue
        cands += [
            os.path.join(base, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
            os.path.join(base, 'Google', 'Chrome', 'Application', 'chrome.exe'),
            os.path.join(base, 'Chromium', 'Application', 'chrome.exe'),
        ]
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def _open_ui(url, app):
    if os.environ.get('PMS_NO_BROWSER'):
        return
    exe = _find_browser()
    if exe:
        try:
            args = [exe, '--app=' + url, '--window-size=1220,900', '--window-position=80,40',
                    '--user-data-dir=' + app.profile_dir, '--no-first-run', '--no-default-browser-check',
                    '--disable-features=Translate,msEdgeSplitScreen', '--disable-sync']
            flags = 0
            if os.name == 'nt':
                flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
            app.browser = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                           stdin=subprocess.DEVNULL, creationflags=flags or 0)
            return
        except Exception:
            pass
    try:
        webbrowser.open(url)
    except Exception:
        pass


class Handler(BaseHTTPRequestHandler):
    app = None
    server_version = 'PMS/1.0'

    def log_message(self, fmt, *args):  # silence
        pass

    # ---------- response helpers ----------
    def _send(self, code, body, ctype='application/json; charset=utf-8', extra=None):
        if isinstance(body, str):
            body = body.encode('utf-8')
        try:
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
        except Exception:
            pass

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def _body(self):
        try:
            n = int(self.headers.get('Content-Length') or 0)
        except Exception:
            n = 0
        if n <= 0:
            return b''
        return self.rfile.read(n)

    def _jbody(self):
        try:
            return json.loads(self._body().decode('utf-8') or '{}')
        except Exception:
            return {}

    # ---------- GET ----------
    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        app = self.app
        if p in ('/', '/index.html'):
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ui.html'), 'rb') as f:
                    self._send(200, f.read(), 'text/html; charset=utf-8')
            except Exception as e:
                self._send(500, 'ui.html missing: %s' % e, 'text/plain; charset=utf-8')
            return
        if p in ('/favicon.ico', '/icon.png'):
            fn = 'app.ico' if p.endswith('.ico') else 'app.png'
            mt = 'image/x-icon' if p.endswith('.ico') else 'image/png'
            try:
                with open(os.path.join(asset_dir(), fn), 'rb') as f:
                    self._send(200, f.read(), mt)
            except Exception:
                self._send(404, 'not found', 'text/plain; charset=utf-8')
            return
        if p == '/api/state':
            self._json(app.state())
            return
        if p == '/api/ping':
            app.last_ping = time.time()
            self._json({'ok': True})
            return
        if p == '/api/progress':
            with app.lock:
                job = None
                if app.job is not None:
                    job = dict(app.job)
                    job['logs'] = list(app.job.get('logs') or [])
                self._json({'busy': app.busy, 'job': job})
            return
        self._send(404, 'not found', 'text/plain; charset=utf-8')

    # ---------- POST ----------
    def do_POST(self):
        u = urlparse(self.path)
        p = u.path
        qs = parse_qs(u.query)
        app = self.app
        if p == '/api/pick_files':
            initial = None
            if app.packs:
                first = app.packs[0]['path']
                initial = first if os.path.isdir(first) else os.path.dirname(first)
            paths = winapi.pick_files('选择资源包文件（可多选）', initial_dir=initial or None)
            added, errors = app.add_paths(paths)
            st = app.state()
            st['added'] = added
            st['errors'] = errors
            self._json(st)
            return
        if p == '/api/pick_folder':
            initial = None
            if app.packs:
                first = app.packs[0]['path']
                initial = first if os.path.isdir(first) else os.path.dirname(first)
            folder = winapi.pick_folder('选择资源包文件夹（内含 pack.mcmeta / assets）', initial_dir=initial or None)
            added, errors = app.add_paths([folder] if folder else [])
            st = app.state()
            st['added'] = added
            st['errors'] = errors
            self._json(st)
            return
        if p == '/api/add':
            d = self._jbody()
            added, errors = app.add_paths(d.get('paths') or [])
            st = app.state()
            st['added'] = added
            st['errors'] = errors
            self._json(st)
            return
        if p == '/api/upload':
            name = unquote((qs.get('name') or ['pack.zip'])[0])
            data = self._body()
            path = app.save_upload(name, data) if data else None
            added, errors = ([], [])
            if path:
                added, errors = app.add_paths([path])
                if not added and not errors:
                    pass
            elif not errors:
                errors = ['只支持拖入 .zip / .jar 资源包文件：%s' % name]
            st = app.state()
            st['added'] = added
            st['errors'] = errors
            self._json(st)
            return
        if p == '/api/remove':
            d = self._jbody()
            path = d.get('path')
            with app.lock:
                app.packs = [x for x in app.packs if x['path'] != path]
            self._json(app.state())
            return
        if p == '/api/clear':
            with app.lock:
                if not app.busy:
                    app.packs = []
            self._json(app.state())
            return
        if p == '/api/pick_output':
            folder = winapi.pick_folder('选择 HTML 输出目录', initial_dir=app._default_out())
            if folder:
                with app.lock:
                    app.output_dir = folder
            self._json(app.state())
            return
        if p == '/api/generate':
            d = self._jbody()
            ok, err = app.start_job({'anim': d.get('anim', True), 'merge_parts': d.get('merge_parts', True)})
            if not ok:
                self._json({'ok': False, 'error': err}, 200)
            else:
                st = app.state()
                st['ok'] = True
                self._json(st)
            return
        if p == '/api/open':
            d = self._jbody()
            path = d.get('path') or ''
            ok = False
            if path and os.path.isfile(path):
                try:
                    if os.name == 'nt':
                        os.startfile(path)  # noqa
                    else:
                        webbrowser.open('file://' + path)
                    ok = True
                except Exception:
                    ok = False
            self._json({'ok': ok})
            return
        if p == '/api/reveal':
            d = self._jbody()
            path = d.get('path') or ''
            ok = False
            if path and os.path.exists(path):
                try:
                    if os.name == 'nt':
                        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
                        subprocess.Popen(['explorer', '/select,%s' % path] if os.path.isfile(path)
                                         else ['explorer', path], creationflags=flags or 0)
                    ok = True
                except Exception:
                    ok = False
            self._json({'ok': ok})
            return
        if p == '/api/quit':
            self._json({'ok': True})
            threading.Timer(0.15, app.quit_event.set).start()
            return
        self._send(404, 'not found', 'text/plain; charset=utf-8')


def run(initial_paths=None):
    app = App()
    if initial_paths:
        added, errors = app.add_paths(initial_paths)
        for e in errors:
            print('[PMS]', e)
    Handler.app = app
    try:
        want_port = int(os.environ.get('PMS_PORT') or 0)
    except Exception:
        want_port = 0
    srv = None
    if want_port:
        try:
            srv = ThreadingHTTPServer(('127.0.0.1', want_port), Handler)
        except Exception:
            srv = None
    if srv is None:
        srv = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    srv.daemon_threads = True
    port = srv.server_address[1]
    url = 'http://127.0.0.1:%d/' % port
    try:
        print('[PMS] UI: %s' % url, flush=True)
    except Exception:
        pass
    th = threading.Thread(target=srv.serve_forever, kwargs={'poll_interval': 0.3}, daemon=True)
    th.start()

    def janitor():
        while not app.quit_event.wait(2.0):
            lp = app.last_ping
            if lp and (time.time() - lp > 150) and not app.busy:
                app.quit_event.set()
                return

    threading.Thread(target=janitor, daemon=True).start()
    _open_ui(url, app)
    try:
        while not app.quit_event.wait(0.3):
            pass
    except KeyboardInterrupt:
        pass
    br = getattr(app, 'browser', None)
    if br is not None:
        try:
            if br.poll() is None:
                br.terminate()
                try:
                    br.wait(timeout=3)
                except Exception:
                    try:
                        br.kill()
                    except Exception:
                        pass
        except Exception:
            pass
    try:
        srv.shutdown()
    except Exception:
        pass
    app.cleanup()
    return 0
