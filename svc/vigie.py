#!/usr/bin/env python3
"""Spyglass — service local (127.0.0.1 seulement, derrière nginx qui vérifie la session et les droits).

nginx transmet l'identité du compte dans X-Vigie-User / X-Vigie-Role / X-Vigie-Cams / X-Vigie-Features.

  GET/PUT  /layouts               dispositions du direct du compte (pas pour les accès temporaires)
  GET      /push/key              clé publique VAPID (notifications)
  POST     /push/subscribe        { subscription, prefs }   DELETE /push/subscribe { endpoint }
  GET/PUT  /push/prefs            ?endpoint=…  /  { endpoint, prefs }
  POST     /push/test             { endpoint }
  GET      /presence              état de la maison (absent / présent)
  PUT      /presence              { state } (admin)          PUT /presence/options { awayVigil } (admin)
  GET/POST /presence/token        jeton pour Home Assistant (admin ; POST = nouveau jeton)
  POST     /hook/presence         Home Assistant : Authorization: Bearer <jeton>, { "state": "away" | "home" }
  POST     /ptz/<caméra>          { cmd: move_left | … | stop | zoom_in | preset_<nom> }
  GET      /backup  POST /restore sauvegarde / restauration des réglages (admin)

Données : /config/vigie (dispositions, abonnements, clés).
"""
import base64
import datetime
import ipaddress
import json
import os
import re
import secrets
import socket
import ssl
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CONF = os.environ.get('VIGIE_CONF', '/config')
DATA = os.environ.get('VIGIE_DATA', os.path.join(CONF, 'vigie'))
LAYOUTS = os.path.join(DATA, 'layouts')
PUSH = os.path.join(DATA, 'push.json')
PRESENCE = os.path.join(DATA, 'presence.json')
VAPID = os.path.join(DATA, 'vapid.pem')
FRIGATE = (open('/etc/vigie/frigate-url').read().strip() if os.path.exists('/etc/vigie/frigate-url')
           else os.environ.get('FRIGATE_URL', '')).rstrip('/')
CONTACT = os.environ.get('SPYGLASS_PUSH_CONTACT') or os.environ.get('VIGIE_PUSH_CONTACT') or 'mailto:spyglass@example.org'
VERSION = os.environ.get('VIGIE_VERSION', 'dev')
NAME_RE = re.compile(r'^[A-Za-z0-9._-]{1,64}$')
CAM_RE = re.compile(r'^[A-Za-z0-9_-]{1,64}$')
PTZ_RE = re.compile(r'^(move_(left|right|up|down)|zoom_(in|out)|stop|preset_[A-Za-z0-9 _.-]{1,40})$')
lock = threading.Lock()
LABELS_EN = {'license_plate': 'License plate'}
LABELS = {'person': 'Personne', 'car': 'Voiture', 'dog': 'Chien', 'cat': 'Chat', 'bicycle': 'Vélo', 'motorcycle': 'Moto',
          'truck': 'Camion', 'bus': 'Bus', 'bird': 'Oiseau', 'package': 'Colis', 'face': 'Visage', 'license_plate': 'Plaque'}


# ---------- fichiers ----------
def rjson(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def wjson(path, obj, mode=0o640):
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(obj, f)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


def b64d(s):
    s = str(s)
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


# ---------- comptes et droits (mêmes fichiers que le module njs) ----------
FEATURES = ['live', 'events', 'recordings', 'explore', 'exports', 'export_manage', 'system', 'control']
DEFAULT_FEATURES = ['live', 'events', 'recordings', 'explore', 'exports']


def account_rights(name):
    """Droits actuels d'un compte (None s'il n'existe plus)."""
    if name == 'local':
        return {'admin': True, 'features': FEATURES, 'cameras': []}
    role = None
    try:
        with open(os.path.join(CONF, 'users.conf')) as f:
            for line in f:
                p = line.strip().split(':')
                if len(p) >= 2 and p[0] == name:
                    role = p[2] if len(p) > 2 and p[2] else 'admin'
    except OSError:
        return None
    if role is None:
        return None
    if role == 'admin':
        return {'admin': True, 'features': FEATURES, 'cameras': []}
    p = rjson(os.path.join(CONF, 'permissions.json'), {}).get(name) or {}
    feats = [f for f in p.get('features', DEFAULT_FEATURES) if f in FEATURES]
    cams = [c for c in p.get('cameras', []) if CAM_RE.match(str(c))]
    return {'admin': False, 'features': feats, 'cameras': cams}


# ---------- présence (absent / présent) ----------
def presence():
    p = rjson(PRESENCE, {})
    changed = False
    if p.get('state') not in ('home', 'away'):
        p['state'] = 'home'; p['since'] = int(time.time()); p['by'] = ''; changed = True
    if not p.get('token'):
        p['token'] = secrets.token_urlsafe(32); changed = True
    p.setdefault('awayVigil', True)
    if changed:
        wjson(PRESENCE, p, 0o600)
    return p


def set_presence(state, by):
    with lock:
        p = presence()
        if p['state'] != state:
            p.update(state=state, since=int(time.time()), by=by)
            wjson(PRESENCE, p, 0o600)
        return p


# ---------- notifications (Web Push, RFC 8030 / 8291 / 8292) ----------
def vapid_key():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    with lock:
        if os.path.exists(VAPID):
            with open(VAPID, 'rb') as f:
                return serialization.load_pem_private_key(f.read(), None)
        k = ec.generate_private_key(ec.SECP256R1())
        pem = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        with open(VAPID + '.tmp', 'wb') as f:
            f.write(pem)
        os.chmod(VAPID + '.tmp', 0o600)
        os.replace(VAPID + '.tmp', VAPID)
        return k


def pub_raw(k):
    from cryptography.hazmat.primitives import serialization
    return k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def vapid_header(endpoint):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    k = vapid_key()
    u = urllib.parse.urlsplit(endpoint)
    head = b64u(json.dumps({'typ': 'JWT', 'alg': 'ES256'}).encode())
    claims = b64u(json.dumps({'aud': u.scheme + '://' + u.netloc, 'exp': int(time.time()) + 12 * 3600, 'sub': CONTACT}).encode())
    r, s = decode_dss_signature(k.sign((head + '.' + claims).encode(), ec.ECDSA(hashes.SHA256())))
    jwt = head + '.' + claims + '.' + b64u(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))
    return 'vapid t=' + jwt + ', k=' + b64u(pub_raw(k))


def encrypt(sub, payload):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    ua_pub = b64d(sub['keys']['p256dh']); auth = b64d(sub['keys']['auth'])
    eph = ec.generate_private_key(ec.SECP256R1())
    as_pub = eph.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    shared = eph.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub))
    ikm = HKDF(hashes.SHA256(), 32, auth, b'WebPush: info\x00' + ua_pub + as_pub).derive(shared)
    salt = os.urandom(16)
    cek = HKDF(hashes.SHA256(), 16, salt, b'Content-Encoding: aes128gcm\x00').derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salt, b'Content-Encoding: nonce\x00').derive(ikm)
    body = AESGCM(cek).encrypt(nonce, payload + b'\x02', None)
    return salt + struct.pack('>IB', 4096, len(as_pub)) + as_pub + body


class NoRedirect(urllib.request.HTTPRedirectHandler):
    # l'adresse d'un abonnement est fournie par le navigateur du visiteur : ne pas la laisser nous renvoyer ailleurs
    def redirect_request(self, *a):
        return None


PUSHER = urllib.request.build_opener(NoRedirect)


def public_https(url):
    """Vrai si l'adresse est en https et mène à Internet (jamais au serveur lui-même ni au réseau local)."""
    try:
        u = urllib.parse.urlsplit(url)
        if u.scheme != 'https' or not u.hostname or u.username or u.password:
            return False
        ips = {a[4][0] for a in socket.getaddrinfo(u.hostname, u.port or 443, type=socket.SOCK_STREAM)}
        return bool(ips) and all(ipaddress.ip_address(i.split('%')[0]).is_global for i in ips)
    except (OSError, ValueError):
        return False


def send_push(sub, msg, ttl=3600):
    """Envoie une notification ; renvoie False si l'abonnement n'existe plus (à supprimer)."""
    if not public_https(sub['endpoint']):
        print('spyglass: notification skipped: address not public or not found', flush=True)
        return True
    try:
        data = encrypt(sub, json.dumps(msg).encode())
    except Exception:   # clés inutilisables : abonnement à supprimer, sans gêner les autres
        return False
    req = urllib.request.Request(sub['endpoint'], data=data, method='POST', headers={
        'TTL': str(ttl), 'Content-Encoding': 'aes128gcm', 'Content-Type': 'application/octet-stream',
        'Urgency': 'high', 'Authorization': vapid_header(sub['endpoint'])})
    try:
        PUSHER.open(req, timeout=15).read(65536)
        return True
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return False
        print('spyglass: notification refused (%s) %s' % (e.code, e.read()[:200]), flush=True)
        return True
    except Exception as e:
        print('spyglass: notification failed: %s' % e, flush=True)
        return True


DEFAULT_PREFS = {'cameras': [], 'severity': 'alert', 'from': '00:00', 'to': '00:00', 'onlyAway': False, 'morning': ''}


def clean_prefs(p):
    p = p if isinstance(p, dict) else {}
    hm = lambda v, d: v if isinstance(v, str) and re.match(r'^([01]\d|2[0-3]):[0-5]\d$', v) else d
    return {
        'cameras': [c for c in (p.get('cameras') or []) if isinstance(c, str) and CAM_RE.match(c)][:64],
        'severity': 'all' if p.get('severity') == 'all' else 'alert',
        'from': hm(p.get('from'), '00:00'), 'to': hm(p.get('to'), '00:00'),
        'onlyAway': bool(p.get('onlyAway')),
        'morning': hm(p.get('morning'), '') if p.get('morning') else '',
    }


def in_hours(prefs, now):
    a, b = prefs['from'], prefs['to']
    if a == b:
        return True
    t = now.strftime('%H:%M')
    return a <= t < b if a < b else (t >= a or t < b)


def subs():
    return rjson(PUSH, [])


def save_subs(s):
    wjson(PUSH, s, 0o600)


def frigate(path, timeout=10):
    with urllib.request.urlopen(FRIGATE + path, timeout=timeout) as r:
        return json.loads(r.read())


def review_text(rv, en=False):
    d = rv.get('data') or {}
    objs = [o for o in (d.get('objects') or []) if isinstance(o, str)]
    names = []
    for o in objs:
        n = (LABELS_EN if en else LABELS).get(o.split('-')[0], o.split('-')[0].replace('_', ' ').capitalize())
        if n not in names:
            names.append(n)
    subl = [s for s in (d.get('sub_labels') or []) if isinstance(s, str)]
    what = ', '.join(names) or (('Sound' if en else 'Son') if d.get('audio') else ('Motion' if en else 'Mouvement'))
    if subl:
        what += ' (' + ', '.join(subl[:2]) + ')'
    return what


def watcher():
    """Surveille les nouveaux événements de Frigate et prévient les téléphones abonnés."""
    last = time.time() - 5
    seen = set()
    while True:
        time.sleep(5)
        try:
            if not subs():
                last = time.time() - 5
                continue
            items = frigate('/api/review?limit=30&after=%d' % int(last - 60))
        except Exception:
            continue
        cams_cfg = None
        for rv in sorted(items, key=lambda x: x.get('start_time') or 0):
            rid = str(rv.get('id') or '')
            if not rid or rid in seen or (rv.get('start_time') or 0) < last - 60:
                continue
            seen.add(rid)
            if (rv.get('start_time') or 0) < last:
                continue
            if cams_cfg is None:
                try:
                    cams_cfg = frigate('/api/config').get('cameras', {})
                except Exception:
                    cams_cfg = {}
            try:
                notify_review(rv, cams_cfg)
            except Exception as e:   # un événement inattendu ne doit pas arrêter la surveillance
                print('spyglass: notification: %s' % e, flush=True)
        if items:
            last = max([last] + [x.get('start_time') or 0 for x in items])
        if len(seen) > 2000:
            seen = set(list(seen)[-500:])


def notify_review(rv, cams_cfg):
    cam = str(rv.get('camera') or '')
    sev = rv.get('severity') or 'detection'
    now = datetime.datetime.now()
    away = presence()['state'] == 'away'
    cam_name = ((cams_cfg.get(cam) or {}).get('friendly_name') or cam.replace('_', ' ').capitalize())
    thumb = os.path.basename(str(rv.get('thumb_path') or ''))
    def message(en):
        what = {'fr': ('Alerte', 'Détection', ' à '), 'en': ('Alert', 'Detection', ' at ')}['en' if en else 'fr']
        return {'title': review_text(rv, en) + ' · ' + cam_name,
           'body': (what[0] if sev == 'alert' else what[1]) + what[2] + now.strftime('%H:%M'),
           'url': '/#events', 'tag': 'vigie-' + cam,
           'image': ('/clips/review/' + thumb) if re.match(r'^thumb-[A-Za-z0-9_.-]+\.webp$', thumb) else ''}
    with lock:
        all_s = subs()
    gone = []
    for s in all_s:
        p = s.get('prefs') or DEFAULT_PREFS
        rights = account_rights(s.get('user', ''))
        if rights is None:
            gone.append(s['endpoint']); continue
        f = rights['features']
        if not rights['admin'] and not ('events' in f or 'live' in f):
            continue
        if rights['cameras'] and cam not in rights['cameras']:
            continue
        if p['cameras'] and cam not in p['cameras']:
            continue
        if p['severity'] == 'alert' and sev != 'alert':
            continue
        if p['onlyAway'] and not away:
            continue
        if not in_hours(p, now):
            continue
        if not send_push(s, message(s.get('lang') == 'en')):
            gone.append(s['endpoint'])
    if gone:
        with lock:
            save_subs([s for s in subs() if s['endpoint'] not in gone])


def morning():
    """Résumé du matin : à l'heure choisie, ce qui s'est passé depuis 21 h la veille."""
    while True:
        time.sleep(30)
        now = datetime.datetime.now()
        hm, today = now.strftime('%H:%M'), now.strftime('%Y-%m-%d')
        with lock:
            due = [s for s in subs() if (s.get('prefs') or {}).get('morning') and s['prefs']['morning'] <= hm and s.get('morningSent') != today]
        if not due:
            continue
        start = (now - datetime.timedelta(days=1)).replace(hour=21, minute=0, second=0, microsecond=0).timestamp()
        try:
            items = frigate('/api/review?limit=500&after=%d&before=%d' % (int(start), int(now.timestamp())))
        except Exception:
            continue
        for s in due:
            rights = account_rights(s.get('user', ''))
            if rights is None:
                continue
            mine = [x for x in items if not rights['cameras'] or x.get('camera') in rights['cameras']]
            a = sum(1 for x in mine if x.get('severity') == 'alert')
            d = len(mine) - a
            en = s.get('lang') == 'en'
            pl = lambda n: 's' if (n != 1 if en else n > 1) else ''
            body = (('Nothing to report.' if en else 'Rien à signaler.') if not mine else
                    ('%d alert%s and %d detection%s since 9 pm.' if en else '%d alerte%s et %d détection%s depuis 21 h.') % (a, pl(a), d, pl(d)))
            send_push(s, {'title': 'Last night' if en else 'Cette nuit', 'body': body, 'url': '/#events?nuit=1', 'tag': 'vigie-nuit'}, ttl=6 * 3600)
        with lock:
            all_s = subs()
            ids = {s['endpoint'] for s in due}
            for s in all_s:
                if s['endpoint'] in ids:
                    s['morningSent'] = today
            save_subs(all_s)


# ---------- caméras motorisées : commande envoyée sur le websocket de Frigate ----------
def ptz(cam, cmd):
    u = urllib.parse.urlsplit(FRIGATE)
    port = u.port or (443 if u.scheme == 'https' else 80)
    sock = socket.create_connection((u.hostname, port), timeout=5)
    if u.scheme == 'https':
        sock = ssl.create_default_context().wrap_socket(sock, server_hostname=u.hostname)
    try:
        key = base64.b64encode(os.urandom(16)).decode()
        sock.sendall(('GET /ws HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                      'Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n' % (u.netloc, key)).encode())
        resp = b''
        while b'\r\n\r\n' not in resp:
            chunk = sock.recv(1024)
            if not chunk:
                break
            resp += chunk
        if b' 101 ' not in resp.split(b'\r\n', 1)[0]:
            raise OSError('websocket refusé par Frigate')
        data = json.dumps({'topic': cam + '/ptz', 'payload': cmd.upper() if not cmd.startswith('preset_') else cmd}).encode()
        mask = os.urandom(4)
        n = len(data)
        head = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack('>H', n))
        sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))
        sock.sendall(bytes([0x88, 0x80]) + os.urandom(4))
    finally:
        sock.close()


# ---------- sauvegarde / restauration ----------
BACKUP_FILES = ['users.conf', 'permissions.json', 'guests.json', 'vigie/push.json', 'vigie/presence.json', 'vigie/vapid.pem',
                'floutes/settings.json']


def backup():
    files = {}
    for rel in BACKUP_FILES:
        p = os.path.join(CONF, rel)
        if os.path.isfile(p):
            with open(p) as f:
                files[rel] = f.read()
    if os.path.isdir(LAYOUTS):
        for n in sorted(os.listdir(LAYOUTS)):
            if n.endswith('.json') and NAME_RE.match(n[:-5]):
                with open(os.path.join(LAYOUTS, n)) as f:
                    files['vigie/layouts/' + n] = f.read()
    return {'vigie': 'sauvegarde', 'format': 1, 'version': VERSION, 'created': int(time.time()), 'files': files}


def restore(b):
    if not isinstance(b, dict) or b.get('vigie') != 'sauvegarde' or not isinstance(b.get('files'), dict):
        raise ValueError('Ce fichier n’est pas une sauvegarde de Spyglass.')
    files = b['files']
    ok = {}
    for rel, txt in files.items():
        if not isinstance(txt, str) or len(txt) > 4 << 20:
            raise ValueError('Fichier invalide : ' + str(rel)[:60])
        if rel in BACKUP_FILES:
            ok[rel] = txt
        elif rel.startswith('vigie/layouts/') and rel.endswith('.json') and NAME_RE.match(rel[14:-5]):
            ok[rel] = txt
        else:
            raise ValueError('Fichier inattendu : ' + str(rel)[:60])
    for rel, txt in ok.items():
        if rel.endswith('.json'):
            json.loads(txt)
    if 'users.conf' in ok:
        lines = [l for l in ok['users.conf'].splitlines() if l.strip() and not l.startswith('#')]
        if not lines or not all(re.match(r'^[A-Za-z0-9._-]{1,64}:pbkdf2-sha256\$\d+\$[0-9a-f]+\$[0-9a-f]+(:(admin|user))?$', l) for l in lines):
            raise ValueError('Liste des comptes invalide.')
        if not any(l.endswith(':admin') or l.count(':') == 1 for l in lines):
            raise ValueError('La sauvegarde ne contient aucun administrateur.')
    with lock:
        for rel, txt in ok.items():
            p = os.path.join(CONF, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            tmp = p + '.tmp'
            try:
                with open(tmp, 'w') as f:
                    f.write(txt)
            except PermissionError:   # /config réservé à root (volume Docker) : on réécrit le fichier existant
                with open(p, 'w') as f:
                    f.write(txt)
                continue
            try:
                os.chmod(tmp, os.stat(p).st_mode & 0o777 if os.path.exists(p) else 0o640)
            except OSError:
                pass
            os.replace(tmp, p)
    return sorted(ok)


# ---------- HTTP ----------
class H(BaseHTTPRequestHandler):
    server_version = 'vigie'

    def log_message(self, *a):
        pass

    def j(self, code, obj, extra=None):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Cache-Control', 'no-store')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def body(self, limit=1 << 20):
        n = int(self.headers.get('Content-Length') or 0)
        if n > limit:
            raise ValueError('trop gros')
        return json.loads(self.rfile.read(n) or b'{}')

    def lang(self):
        return 'en' if self.headers.get('X-Vigie-Lang') == 'en' else 'fr'

    def who(self):
        u = self.headers.get('X-Vigie-User') or ''
        role = self.headers.get('X-Vigie-Role') or ''
        if not u:
            # connexion désactivée (SPYGLASS_AUTH=off) : un seul profil partagé ; sinon, identité manquante = refus
            if (self.headers.get('X-Vigie-Auth') or '') == 'off':
                return {'user': 'local', 'role': 'admin', 'guest': False, 'admin': True, 'cams': [], 'features': FEATURES}
            return None
        return {'user': u, 'role': role, 'guest': role == 'guest', 'admin': role == 'admin',
                'cams': [c for c in (self.headers.get('X-Vigie-Cams') or '').split(',') if c],
                'features': [f for f in (self.headers.get('X-Vigie-Features') or '').split(',') if f]}

    def route(self, method):
        path, _, query = self.path.partition('?')
        q = urllib.parse.parse_qs(query)
        try:
            if path == '/hook/presence' and method == 'POST':
                return self.hook()
            w = self.who()
            if w is None:
                return self.j(401, {'error': 'Session inconnue.'})
            if path == '/layouts':
                if w['guest'] or not NAME_RE.match(w['user'].lstrip('~')):
                    return self.j(403, {'error': 'Réservé aux comptes.'})
                os.makedirs(LAYOUTS, exist_ok=True)
                f = os.path.join(LAYOUTS, w['user'] + '.json')
                if method == 'GET':
                    return self.j(200, {'layout': rjson(f, None)})
                if method == 'PUT':
                    b = self.body(512 << 10)
                    if not isinstance(b.get('layout'), dict) or not isinstance(b['layout'].get('views'), dict):
                        return self.j(400, {'error': 'Disposition invalide.'})
                    with lock:
                        wjson(f, b['layout'])
                    return self.j(200, {'ok': True})
            if path.startswith('/push/'):
                if w['guest']:
                    return self.j(403, {'error': 'Réservé aux comptes.'})
                if path == '/push/key' and method == 'GET':
                    return self.j(200, {'key': b64u(pub_raw(vapid_key()))})
                if path == '/push/subscribe' and method == 'POST':
                    b = self.body()
                    sub = b.get('subscription') or {}
                    ep = str(sub.get('endpoint') or '')
                    keys = sub.get('keys') or {}
                    if not ep.startswith('https://') or len(ep) > 1024 or not keys.get('p256dh') or not keys.get('auth'):
                        return self.j(400, {'error': 'Abonnement invalide.'})
                    try:
                        encrypt({'keys': keys}, b'test')
                    except Exception:
                        return self.j(400, {'error': 'Abonnement invalide.'})
                    prefs = clean_prefs(b.get('prefs'))
                    with lock:
                        all_s = [s for s in subs() if s['endpoint'] != ep]
                        # 20 appareils par compte : un compte ne peut pas évincer les abonnements des autres
                        mine = [s for s in all_s if s['user'] == w['user']]
                        old = {s['endpoint'] for s in mine[:max(0, len(mine) - 19)]}
                        all_s = [s for s in all_s if s['endpoint'] not in old]
                        all_s.append({'endpoint': ep, 'keys': {'p256dh': str(keys['p256dh'])[:200], 'auth': str(keys['auth'])[:100]},
                                      'user': w['user'], 'lang': self.lang(), 'prefs': prefs, 'created': int(time.time()),
                                      'device': str(b.get('device') or '')[:80]})
                        save_subs(all_s)
                    return self.j(200, {'ok': True, 'prefs': prefs})
                if path == '/push/subscribe' and method == 'DELETE':
                    ep = str(self.body().get('endpoint') or '')
                    with lock:
                        save_subs([s for s in subs() if not (s['endpoint'] == ep and s['user'] == w['user'])])
                    return self.j(200, {'ok': True})
                if path == '/push/prefs':
                    ep = (q.get('endpoint') or [''])[0] if method == 'GET' else None
                    b = self.body() if method == 'PUT' else {}
                    ep = ep if ep is not None else str(b.get('endpoint') or '')
                    with lock:
                        all_s = subs()
                        s = next((x for x in all_s if x['endpoint'] == ep and x['user'] == w['user']), None)
                        if method == 'GET':
                            mine = [{'device': x.get('device', ''), 'created': x.get('created')} for x in all_s if x['user'] == w['user']]
                            return self.j(200, {'subscribed': bool(s), 'prefs': (s or {}).get('prefs') or DEFAULT_PREFS, 'devices': mine})
                        if method == 'PUT':
                            if not s:
                                return self.j(404, {'error': 'Cet appareil n’est pas abonné.'})
                            s['prefs'] = clean_prefs(b.get('prefs')); s['lang'] = self.lang()
                            save_subs(all_s)
                            return self.j(200, {'ok': True, 'prefs': s['prefs']})
                if path == '/push/test' and method == 'POST':
                    ep = str(self.body().get('endpoint') or '')
                    s = next((x for x in subs() if x['endpoint'] == ep and x['user'] == w['user']), None)
                    if not s:
                        return self.j(404, {'error': 'Cet appareil n’est pas abonné.'})
                    ok = send_push(s, {'title': 'Spyglass', 'body': 'Notifications work on this device.' if self.lang() == 'en' else 'Les notifications fonctionnent sur cet appareil.', 'url': '/', 'tag': 'vigie-test'})
                    return self.j(200 if ok else 410, {'ok': ok})
            if path == '/presence':
                if method == 'GET':
                    p = presence()
                    return self.j(200, {'state': p['state'], 'since': p['since'], 'by': p.get('by', ''), 'awayVigil': p['awayVigil']})
                if method == 'PUT' and w['admin']:
                    st = self.body().get('state')
                    if st not in ('home', 'away'):
                        return self.j(400, {'error': 'État invalide.'})
                    p = set_presence(st, w['user'])
                    return self.j(200, {'state': p['state'], 'since': p['since'], 'by': p['by'], 'awayVigil': p['awayVigil']})
            if path == '/presence/options' and method == 'PUT' and w['admin']:
                b = self.body()
                with lock:
                    p = presence(); p['awayVigil'] = bool(b.get('awayVigil')); wjson(PRESENCE, p, 0o600)
                return self.j(200, {'ok': True})
            if path == '/presence/token' and w['admin']:
                with lock:
                    p = presence()
                    if method == 'POST':
                        p['token'] = secrets.token_urlsafe(32); wjson(PRESENCE, p, 0o600)
                return self.j(200, {'token': p['token']})
            m = re.match(r'^/ptz/([A-Za-z0-9_-]{1,64})$', path)
            if m and method == 'POST':
                cam = m.group(1)
                if not (w['admin'] or 'control' in w['features']) or (w['cams'] and cam not in w['cams']):
                    return self.j(403, {'error': 'Droits insuffisants.'})
                cmd = str(self.body().get('cmd') or '')
                if not PTZ_RE.match(cmd):
                    return self.j(400, {'error': 'Commande invalide.'})
                try:
                    ptz(cam, cmd)
                except Exception:
                    return self.j(502, {'error': 'Frigate injoignable.'})
                return self.j(200, {'ok': True})
            if path == '/backup' and method == 'GET' and w['admin']:
                name = 'vigie-sauvegarde-' + time.strftime('%Y%m%d-%H%M') + '.json'
                return self.j(200, backup(), {'Content-Disposition': 'attachment; filename="%s"' % name})
            if path == '/restore' and method == 'POST' and w['admin']:
                try:
                    done = restore(self.body(8 << 20))
                except ValueError as e:
                    return self.j(400, {'error': str(e)})
                return self.j(200, {'ok': True, 'files': done})
            return self.j(404, {'error': 'Introuvable.'})
        except (ValueError, json.JSONDecodeError):
            return self.j(400, {'error': 'Requête invalide.'})

    def hook(self):
        """Home Assistant : passe la maison en mode absent ou présent."""
        auth = self.headers.get('Authorization') or ''
        tok = auth[7:].strip() if auth.lower().startswith('bearer ') else ''
        p = presence()
        if not tok or not secrets.compare_digest(tok.encode('utf-8', 'replace'), p['token'].encode()):
            return self.j(401, {'error': 'Jeton invalide.'})
        try:
            st = self.body(4096).get('state')
        except Exception:
            st = None
        st = {'absent': 'away', 'present': 'home', 'présent': 'home'}.get(st, st)
        if st not in ('home', 'away'):
            return self.j(400, {'error': 'state doit valoir "away" ou "home".'})
        p = set_presence(st, 'Home Assistant')
        return self.j(200, {'state': p['state']})

    def do_GET(self):
        self.route('GET')

    def do_PUT(self):
        self.route('PUT')

    def do_POST(self):
        self.route('POST')

    def do_DELETE(self):
        self.route('DELETE')


def main():
    os.makedirs(LAYOUTS, exist_ok=True)
    presence()
    try:
        vapid_key()
    except Exception as e:
        print('spyglass: notifications unavailable: %s' % e, flush=True)
    threading.Thread(target=watcher, daemon=True).start()
    threading.Thread(target=morning, daemon=True).start()
    ThreadingHTTPServer(('127.0.0.1', int(os.environ.get('VIGIE_SVC_PORT', '8098'))), H).serve_forever()


if __name__ == '__main__':
    main()
