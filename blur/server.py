#!/usr/bin/env python3
"""Spyglass — service local de floutage (écoute uniquement sur 127.0.0.1, derrière nginx et ses contrôles d'accès).

  GET    /jobs              liste des demandes (les plus récentes d'abord)
  POST   /jobs   JSON       { "export": "<id d'export Frigate>", "faces": true, "plates": true }
  DELETE /jobs/<id>         supprime la demande et sa vidéo
  GET    /files/<nom>.mp4   vidéo floutée (lecture avec saut grâce à Range)
  POST   /jobs   JSON       { "export": id, "zones": [...] }  : rendu des zones posées dans l'éditeur (sans détection)
  POST   /detect JSON       { "export": id }  : propositions de zones (tâche de fond) ; GET /detect/<id> pour le résultat
  POST   /track  JSON       { "export": id, "t", "x", "y", "w", "h" }  : suit une zone (réponse directe)
  GET/PUT /montages/<id>    montage de l'éditeur pour un export

Une seule vidéo traitée à la fois ; les fichiers vont dans /config/floutes.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DIR = os.environ.get('VIGIE_BLUR_DIR', '/config/floutes')
DB = os.path.join(DIR, 'jobs.json')
FRIGATE = open('/etc/vigie/frigate-url').read().strip() if os.path.exists('/etc/vigie/frigate-url') else os.environ.get('FRIGATE_URL', '')
HERE = os.path.dirname(os.path.abspath(__file__))
MAX_JOBS = 50
SETTINGS = os.path.join(DIR, 'settings.json')
CORES = os.cpu_count() or 2
# Niveaux d'utilisation du processeur : priorité (nice), cœurs utilisés, préréglage d'encodage
LEVELS = {
    'eco':    {'nice': 19, 'threads': max(1, CORES // 2), 'preset': 'veryfast'},   # moitié des cœurs, après tout le reste
    'normal': {'nice': 10, 'threads': 0,                  'preset': 'veryfast'},   # tous les cœurs, Frigate reste prioritaire
    'max':    {'nice': 0,  'threads': 0,                  'preset': 'superfast'},  # tous les cœurs, même priorité que Frigate
}


def level():
    try:
        with open(SETTINGS) as f:
            lv = json.load(f).get('cpu')
        return lv if lv in LEVELS else 'normal'
    except Exception:
        return 'normal'


def run_env():
    lv = LEVELS[level()]
    env = dict(os.environ, VIGIE_THREADS=str(lv['threads']), VIGIE_PRESET=lv['preset'])
    return ['nice', '-n', str(lv['nice'])], env
lock = threading.Lock()
wake = threading.Event()


def load():
    try:
        with open(DB) as f:
            return json.load(f)
    except Exception:
        return []


def save(jobs):
    tmp = DB + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(jobs, f)
    os.replace(tmp, DB)


def public(job):
    """La demande telle que montrée au navigateur : sans l'adresse interne de Frigate."""
    return {k: v for k, v in job.items() if k != 'src'}


def update(jid, **kw):
    with lock:
        jobs = load()
        for j in jobs:
            if j['id'] == jid:
                j.update(kw)
        save(jobs)


def frigate_exports():
    with urllib.request.urlopen(FRIGATE + '/api/exports', timeout=15) as r:
        return json.loads(r.read())


def export_src(xid):
    """(export, adresse de la vidéo) ou exception avec (code, message)."""
    if not re.match(r'^[A-Za-z0-9_.-]{1,80}$', xid or ''):
        raise LookupError(400, 'Export invalide.')
    try:
        x = next((e for e in frigate_exports() if str(e.get('id')) == xid), None)
    except Exception:
        raise LookupError(502, 'Frigate injoignable.')
    if not x or x.get('in_progress'):
        raise LookupError(404, 'Export introuvable ou pas encore prêt.')
    vp = str(x.get('video_path') or '')
    base = os.path.basename(vp)
    if not vp.startswith('/media/frigate/exports/') or not re.match(r'^[A-Za-z0-9_.-]+\.mp4$', base):
        raise LookupError(400, 'Chemin d’export inattendu.')
    return x, FRIGATE + '/exports/' + base, base


def worker():
    while True:
        wake.wait(30)
        wake.clear()
        while True:
            with lock:
                jobs = load()
                job = next((j for j in jobs if j['state'] == 'queued'), None)
                if job:
                    job['state'] = 'running'; job['started'] = int(time.time())
                    save(jobs)
            if not job:
                break
            prog = os.path.join(DIR, job['id'] + '.progress')
            out = os.path.join(DIR, job['file'])
            kind = job.get('kind', 'auto')
            if kind == 'detect':
                out = os.path.join(DIR, job['id'] + '.proposals.json')
                cmd = [sys.executable, os.path.join(HERE, 'blur.py'), job['src'], '--detect', out, '--progress', prog]
            elif kind == 'manual':
                cmd = [sys.executable, os.path.join(HERE, 'blur.py'), job['src'], out, '--zones', os.path.join(DIR, job['id'] + '.zones.json'), '--progress', prog]
            else:
                cmd = [sys.executable, os.path.join(HERE, 'blur.py'), job['src'], out, '--progress', prog]
                if not job.get('faces', True):
                    cmd.append('--no-faces')
                if not job.get('plates', True):
                    cmd.append('--no-plates')
            stop = threading.Event()

            def follow():
                while not stop.wait(2):
                    try:
                        with open(prog) as f:
                            p = json.load(f)
                        update(job['id'], progress=p.get('pct'))
                    except Exception:
                        pass
            t = threading.Thread(target=follow, daemon=True); t.start()
            try:
                # priorité basse : le direct et Frigate passent avant
                errf = os.path.join(DIR, job['id'] + '.err')
                with open(errf, 'w') as ef:
                    pre, env = run_env()
                    r = subprocess.run(pre + cmd, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=6 * 3600, env=env)
                with open(errf, errors='replace') as ef:
                    r.stderr = ef.read()[-2000:]
                os.remove(errf)
                stop.set()
                if r.returncode == 0:
                    info = json.loads((r.stdout.strip().splitlines() or ['{}'])[-1])
                    update(job['id'], state='done', progress=100, finished=int(time.time()), seconds=info.get('seconds'),
                           size=os.path.getsize(out) if os.path.exists(out) else 0)
                else:
                    msg = (r.stderr.strip().splitlines() or ['échec'])[-1][:300]
                    update(job['id'], state='error', error=msg, finished=int(time.time()))
            except Exception as e:
                stop.set()
                update(job['id'], state='error', error=str(e)[:300], finished=int(time.time()))
            try:
                os.remove(prog)
            except OSError:
                pass


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def j(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == '/settings':
            self.j(200, {'cpu': level(), 'cores': CORES, 'levels': {k: {'threads': v['threads'] or CORES, 'nice': v['nice']} for k, v in LEVELS.items()}})
            return
        if self.path.split('?')[0] == '/jobs':
            with lock:
                self.j(200, {'jobs': [public(j) for j in reversed(load()) if j.get('kind') != 'detect']})
            return
        m = re.match(r'^/detect/([a-f0-9]{12})$', self.path)
        if m:
            with lock:
                j = next((x for x in load() if x['id'] == m.group(1) and x.get('kind') == 'detect'), None)
            if not j:
                self.j(404, {'error': 'Introuvable.'}); return
            res = {'state': j['state'], 'progress': j.get('progress'), 'error': j.get('error')}
            if j['state'] == 'done':
                try:
                    with open(os.path.join(DIR, j['id'] + '.proposals.json')) as f:
                        res.update(json.load(f))
                except Exception:
                    res['zones'] = []
            self.j(200, res); return
        m = re.match(r'^/montages/([A-Za-z0-9_.-]{1,80})$', self.path)
        if m:
            try:
                with open(os.path.join(DIR, 'montages', m.group(1) + '.json')) as f:
                    self.j(200, json.load(f))
            except Exception:
                self.j(200, {'zones': []})
            return
        path, _, query = self.path.partition('?')
        m = re.match(r'^/files/([A-Za-z0-9_.-]+\.mp4)$', path)
        if not m:
            self.j(404, {'error': 'Introuvable.'}); return
        p = os.path.join(DIR, m.group(1))
        if '.part.' in m.group(1) or not os.path.isfile(p):
            self.j(404, {'error': 'Fichier introuvable.'}); return
        size = os.path.getsize(p)
        start, end = 0, size - 1
        rng = re.match(r'bytes=(\d*)-(\d*)', self.headers.get('Range', ''))
        if rng and (rng.group(1) or rng.group(2)):
            if rng.group(1):
                start = int(rng.group(1)); end = int(rng.group(2)) if rng.group(2) else size - 1
            else:
                start = max(0, size - int(rng.group(2)))
            end = min(end, size - 1)
            if start > end:
                self.send_response(416); self.send_header('Content-Range', f'bytes */{size}'); self.end_headers(); return
            self.send_response(206); self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        else:
            self.send_response(200)
        self.send_header('Content-Type', 'video/mp4')
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(end - start + 1))
        if 'dl=1' in query.split('&'):
            self.send_header('Content-Disposition', 'attachment; filename="' + m.group(1) + '"')
        self.end_headers()
        with open(p, 'rb') as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(1 << 16, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return
                left -= len(chunk)

    def body(self, limit):
        n = int(self.headers.get('Content-Length') or 0)
        if n > limit:
            raise ValueError('trop gros')
        return json.loads(self.rfile.read(n) or b'{}')

    def do_PUT(self):
        if self.path == '/settings':
            try:
                cpu = self.body(1024).get('cpu')
                assert cpu in LEVELS
            except Exception:
                self.j(400, {'error': 'Réglage invalide.'}); return
            with open(SETTINGS + '.tmp', 'w') as f:
                json.dump({'cpu': cpu}, f)
            os.replace(SETTINGS + '.tmp', SETTINGS)
            self.j(200, {'ok': True, 'cpu': cpu}); return
        m = re.match(r'^/montages/([A-Za-z0-9_.-]{1,80})$', self.path)
        if not m:
            self.j(404, {'error': 'Introuvable.'}); return
        try:
            q = self.body(1 << 20)
            zones = clean_zones(q.get('zones'))
        except Exception:
            self.j(400, {'error': 'Montage invalide.'}); return
        os.makedirs(os.path.join(DIR, 'montages'), exist_ok=True)
        tmp = os.path.join(DIR, 'montages', m.group(1) + '.json.tmp')
        with open(tmp, 'w') as f:
            json.dump({'zones': zones, 'saved': int(time.time())}, f)
        os.replace(tmp, tmp[:-4])
        self.j(200, {'ok': True})

    def do_POST(self):
        if self.path == '/track':
            try:
                q = self.body(4096)
                t, x, y, w, h = (float(q[k]) for k in ('t', 'x', 'y', 'w', 'h'))
                assert 0 <= t < 86400 and 0 <= x <= 1 and 0 <= y <= 1 and 0 < w <= 1 and 0 < h <= 1
                _, src, _ = export_src(str(q.get('export') or ''))
            except LookupError as e:
                self.j(e.args[0], {'error': e.args[1]}); return
            except Exception:
                self.j(400, {'error': 'Requête invalide.'}); return
            pre, env = run_env()
            r = subprocess.run(pre + [sys.executable, os.path.join(HERE, 'blur.py'), src, '--track', f'{t},{x},{y},{w},{h}'],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=120, env=env)
            try:
                self.j(200, json.loads(r.stdout.strip().splitlines()[-1]))
            except Exception:
                self.j(500, {'error': 'Suivi impossible.'})
            return
        if self.path not in ('/jobs', '/detect'):
            self.j(404, {'error': 'Introuvable.'}); return
        try:
            q = self.body(1 << 20)
        except Exception:
            self.j(400, {'error': 'Requête invalide.'}); return
        if self.path == '/detect':
            try:
                x, src, base = export_src(str(q.get('export') or ''))
            except LookupError as e:
                self.j(e.args[0], {'error': e.args[1]}); return
            with lock:
                jobs = load()
                jid = uuid.uuid4().hex[:12]
                job = {'id': jid, 'kind': 'detect', 'export': x['id'], 'name': x.get('name') or base, 'camera': x.get('camera'),
                       'src': src, 'file': '', 'state': 'queued', 'progress': 0, 'created': int(time.time())}
                jobs = [j for j in jobs if not (j.get('kind') == 'detect' and j['state'] in ('done', 'error') and j['created'] < time.time() - 86400)]
                jobs.append(job); save(jobs)
            wake.set()
            self.j(200, {'ok': True, 'id': jid}); return
        xid = str(q.get('export') or '')
        if not re.match(r'^[A-Za-z0-9_.-]{1,80}$', xid):
            self.j(400, {'error': 'Export invalide.'}); return
        faces, plates = bool(q.get('faces', True)), bool(q.get('plates', True))
        manual = q.get('zones') is not None
        if manual:
            try:
                zones = clean_zones(q.get('zones'))
            except Exception:
                self.j(400, {'error': 'Zones invalides.'}); return
            if not zones:
                self.j(400, {'error': 'Aucune zone à flouter.'}); return
        if not manual and not (faces or plates):
            self.j(400, {'error': 'Choisis les visages, les plaques, ou les deux.'}); return
        try:
            x = next((e for e in frigate_exports() if str(e.get('id')) == xid), None)
        except Exception:
            self.j(502, {'error': 'Frigate injoignable.'}); return
        if not x or x.get('in_progress'):
            self.j(404, {'error': 'Export introuvable ou pas encore prêt.'}); return
        vp = str(x.get('video_path') or '')
        base = os.path.basename(vp)
        if not vp.startswith('/media/frigate/exports/') or not re.match(r'^[A-Za-z0-9_.-]+\.mp4$', base):
            self.j(400, {'error': 'Chemin d’export inattendu.'}); return
        with lock:
            jobs = load()
            if any(j['export'] == xid and j['state'] in ('queued', 'running') for j in jobs):
                self.j(409, {'error': 'Cette vidéo est déjà en cours de floutage.'}); return
            jid = uuid.uuid4().hex[:12]
            job = {'id': jid, 'export': xid, 'name': x.get('name') or base, 'camera': x.get('camera'),
                   'src': FRIGATE + '/exports/' + base, 'file': base[:-4] + '_floute_' + jid[:6] + '.mp4',
                   'faces': faces, 'plates': plates, 'state': 'queued', 'progress': 0, 'created': int(time.time())}
            if manual:
                job['kind'] = 'manual'; job['zones'] = len(zones)
                with open(os.path.join(DIR, jid + '.zones.json'), 'w') as f:
                    json.dump({'zones': zones}, f)
            jobs.append(job)
            # au-delà de MAX_JOBS demandes terminées, on efface les plus anciennes
            done = [j for j in jobs if j['state'] in ('done', 'error')]
            for old in done[:max(0, len(done) - MAX_JOBS)]:
                jobs.remove(old)
                try:
                    os.remove(os.path.join(DIR, old['file']))
                except OSError:
                    pass
            save(jobs)
        wake.set()
        self.j(200, {'ok': True, 'job': public(job)})

    def do_DELETE(self):
        m = re.match(r'^/jobs/([a-f0-9]{12})$', self.path)
        if not m:
            self.j(404, {'error': 'Introuvable.'}); return
        with lock:
            jobs = load()
            j = next((x for x in jobs if x['id'] == m.group(1)), None)
            if not j:
                self.j(404, {'error': 'Introuvable.'}); return
            if j['state'] == 'running':
                self.j(409, {'error': 'Floutage en cours : attends la fin.'}); return
            jobs.remove(j); save(jobs)
        for f in (j['file'], j['file'] + '.part.mp4', j['id'] + '.zones.json', j['id'] + '.proposals.json'):
            if not f:
                continue
            try:
                os.remove(os.path.join(DIR, f))
            except OSError:
                pass
        self.j(200, {'ok': True})


def clean_zones(zs):
    """Vérifie et normalise les zones envoyées par l'éditeur."""
    out = []
    for z in (zs or [])[:300]:
        keys = []
        for k in (z.get('keys') or [])[:2000]:
            v = {c: float(k[c]) for c in ('t', 'x', 'y', 'w', 'h')}
            if not (0 <= v['t'] < 86400 and -0.5 <= v['x'] <= 1.5 and -0.5 <= v['y'] <= 1.5 and 0 < v['w'] <= 2 and 0 < v['h'] <= 2):
                raise ValueError('point clé invalide')
            keys.append(v)
        if not keys:
            continue
        keys.sort(key=lambda k: k['t'])
        out.append({'id': str(z.get('id') or len(out))[:24], 'label': str(z.get('label') or '')[:24],
                    'shape': 'ellipse' if z.get('shape') == 'ellipse' else 'rect',
                    't0': float(z.get('t0', keys[0]['t'])), 't1': float(z.get('t1', keys[-1]['t'])), 'keys': keys})
    return out


def main():
    os.makedirs(DIR, exist_ok=True)
    with lock:
        jobs = load()
        for j in jobs:   # redémarrage du conteneur : les traitements interrompus sont relancés
            if j['state'] == 'running':
                j['state'] = 'queued'
        save(jobs)
    threading.Thread(target=worker, daemon=True).start()
    wake.set()
    ThreadingHTTPServer(('127.0.0.1', int(os.environ.get('VIGIE_BLUR_PORT', '8099'))), H).serve_forever()


if __name__ == '__main__':
    main()
