#!/usr/bin/env python3
"""End-to-end security tests: accounts, per-camera rights, cross-site requests, response filtering.

  python3 tests/security.py <spyglass url> <admin> <password> <mock frigate url>

Every case here was either a weakness found during the 1.x audit or a rule that must never regress."""
import http.cookiejar, json, sys, time, urllib.error, urllib.parse, urllib.request

BASE, ADMIN, PW, MOCK = sys.argv[1:5]
fails = []


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


class Client:
    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar), NoRedirect)

    def __call__(self, path, method='GET', data=None, headers=None):
        h = dict(headers or {})
        if isinstance(data, (dict, list)): data = json.dumps(data); h.setdefault('Content-Type', 'application/json')
        req = urllib.request.Request(BASE + path, data=data.encode() if data is not None else None, method=method, headers=h)
        try: r = self.o.open(req, timeout=30)
        except urllib.error.HTTPError as e: r = e
        self.headers = r.headers
        return r.status if hasattr(r, 'status') else r.code, r.read().decode('utf-8', 'replace')

    def login(self, u, p, headers=None):
        self('/auth/login', 'POST', urllib.parse.urlencode({'user': u, 'password': p}), headers)
        return any(c.name == 'vigie_session' for c in self.jar)


def check(name, ok, info=''):
    print(('  ok   ' if ok else ' FAIL  ') + name + ('' if ok else '  -> ' + str(info)[:300]))
    if not ok: fails.append(name)


def seen():
    return [x['path'] for x in json.loads(urllib.request.urlopen(MOCK + '/__seen').read())]


adm = Client()
check('admin signs in', adm.login(ADMIN, PW))
X = {'X-Vigie': '1'}
api = lambda b: adm('/auth/users', 'POST', b, X)
for n, cams, feats in [('sec.cam', ['entree'], ['live', 'events', 'explore', 'recordings', 'system', 'exports']), ('sec.live', ['entree'], ['live']), ('secXcam', [], ['live'])]:
    api({'action': 'delete', 'name': n})
    c, b = api({'action': 'create', 'name': n, 'password': 'password-' + n, 'role': 'user', 'features': feats, 'cameras': cams})
    check('account created: ' + n, c == 200, b)
u, l = Client(), Client()
check('limited accounts sign in', u.login('sec.cam', 'password-sec.cam') and l.login('sec.live', 'password-sec.live'))
time.sleep(1)

print('Per-camera rights')
check('own camera', u('/api/review?cameras=entree')[0] == 200)
check('other camera refused', u('/api/review?cameras=garage')[0] == 403)
check('no camera given refused', u('/api/review')[0] == 403)
seen()
pad = 'a&' * 1100
for path in ('/api/review', '/api/events'):
    check(path + ': parameter hidden behind 1000 others', u(path + '?cameras=entree&' + pad + 'cameras=garage')[0] == 403)
check('repeated parameter', u('/api/review?cameras=entree&cameras=garage')[0] == 403)
check('encoded parameter', u('/api/review?cameras=entree&c%61meras=garage')[0] == 403)
check('nothing about the other camera reached Frigate', not [p for p in seen() if 'garage' in p])
for f in ('snapshot.jpg', 'thumbnail.webp', 'clip.mp4'):
    check('event of own camera: ' + f, u('/api/events/1700000000.1-aaaaaa/' + f)[0] == 200)
    check('event of another camera: ' + f, u('/api/events/1700000000.2-bbbbbb/' + f)[0] == 403)
check('unknown event', u('/api/events/1700000000.9-zzzzzz/snapshot.jpg')[0] == 403)
check('admin sees every event', adm('/api/events/1700000000.2-bbbbbb/snapshot.jpg')[0] == 200)
check('no events right at all', l('/api/events/1700000000.1-aaaaaa/snapshot.jpg')[0] == 403)
for p in ('/api/entree/../garage/latest.webp', '/api/entree/%2e%2e/garage/latest.webp', '/api//garage/latest.webp', '/api/entree/latest.webp/../../garage/latest.webp', '/api/entree%2f..%2fgarage/latest.webp', '/api/%67arage/latest.webp'):
    c = u(p)[0]
    check('path trick ' + p, c in (400, 403, 404), c)
check('thumbnail of a camera with a dash (admin)', adm('/clips/review/thumb-front-door-1700000000.1-abc123.webp')[0] == 200)

print('What answers reveal')
c, b = u('/api/config'); check('config: only own camera, no stream address or password', 'garage' not in b and 'rtsp' not in b and 'secret' not in b and 'entree' in b, b)
c, b = u('/api/%63onfig'); check('config through an encoded path', 'secret' not in b and 'rtsp' not in b, b)
c, b = u('/api/stats'); check('stats: no command lines, no other camera', 'cmdline' not in b and 'garage' not in b and 'entree' in b, b)
c, b = u('/api/go2rtc/streams/entree'); check('stream info: tracks only', 'audio, recvonly' in b and 'rtsp' not in b and '10.0.0' not in b, b)
c, b = adm('/blur/jobs'); check('blur jobs: no internal address', '"src"' not in b, b)

print('Cross-site requests')
ws = {'Upgrade': 'websocket', 'Connection': 'Upgrade'}
check('live stream from another site', u('/live/mse/api/ws?src=entree', headers=dict(ws, **{'Sec-Fetch-Site': 'cross-site'}))[0] == 403)
check('live stream from a sibling domain', u('/live/mse/api/ws?src=entree', headers=dict(ws, **{'Sec-Fetch-Site': 'same-site'}))[0] == 403)
check('live stream from our page', u('/live/mse/api/ws?src=entree', headers=dict(ws, **{'Sec-Fetch-Site': 'same-origin'}))[0] == 200)
check('sign-in form of another site', not Client().login(ADMIN, PW, {'Sec-Fetch-Site': 'cross-site'}))
check('foreign Origin on a write', adm('/api/export/entree/start/1/end/2', 'POST', {}, {'Origin': 'https://evil.example'})[0] == 403)

print('Accounts')
time.sleep(7)
check('a failed sign-in answers 401 (CrowdSec, fail2ban)', Client()('/auth/login', 'POST', 'user=nobody&password=x')[0] == 401); time.sleep(6.5)
for n in ('constructor', '__proto__', 'toString'):
    check('inherited name does not sign in: ' + n, not Client().login(n, 'x'))
    time.sleep(6.5)
forged = Client()
c, b = forged('/auth/me', headers={'Cookie': 'vigie_session=constructor.9999999999.x'})
check('forged session refused', '"user":null' in b or c >= 400, b)
check('forged session gets no data', forged('/api/config', headers={'Cookie': 'vigie_session=__proto__.9999999999.x'})[0] in (401, 500))
c, b = u('/auth/users'); check('account list is for admins', c == 403)
check('a dash of admin is not enough: config change', adm('/api/config/set', 'PUT', {})[0] == 403)

print('Notifications')
sub = lambda ep, k=None: u('/vigie/push/subscribe', 'POST', {'subscription': {'endpoint': ep, 'keys': k or {'p256dh': 'x', 'auth': 'y'}}})
check('unusable keys refused', sub('https://push.example/1')[0] == 400)
check('http address refused', sub('http://192.168.0.1/')[0] == 400)

print('Guests')
c, b = adm('/auth/guests', 'POST', {'action': 'create', 'label': 'sec', 'hours': 1, 'features': ['live'], 'cameras': ['entree']}, X)
g = Client(); d = json.loads(b); g(urllib.parse.urlsplit(d['link']).path)
check('guest session opens', '"role":"guest"' in g('/auth/me')[1])
check('guest cannot tell whether the house is empty', g('/vigie/presence')[0] == 403)
check('guest limited to the camera', g('/api/entree/latest.webp')[0] == 200 and g('/api/garage/latest.webp')[0] == 403)
adm('/auth/guests', 'POST', {'action': 'revoke', 'id': d['id']}, X)
check('revoked guest is out', g('/api/entree/latest.webp')[0] == 401)

print('Backup')
c, b = adm('/vigie/backup'); check('backup is for admins', c == 200 and u('/vigie/backup')[0] == 403)
c, r = adm('/vigie/restore', 'POST', json.loads(b)); check('a backup can be restored', c == 200, r)
check('still signed in after a restore', '"role":"admin"' in adm('/auth/me')[1])
bad = json.loads(b); bad['files']['../../etc/passwd'] = 'x'
check('backup with a foreign path refused', adm('/vigie/restore', 'POST', bad)[0] == 400)
bad = json.loads(b); bad['files']['users.conf'] = '# nobody\n'
check('backup without any admin refused', adm('/vigie/restore', 'POST', bad)[0] == 400)

print('Page')
adm('/'); csp = adm.headers.get('Content-Security-Policy') or ''
script = [x for x in csp.split(';') if 'script-src' in x][0]
check('scripts allowed by hash only', 'sha256-' in script and 'unsafe-inline' not in script and '__' not in script, script)

print('Language')
for lang, want in (('fr-CA,fr;q=0.9', 'lang="fr"'), ('en-US,en', 'lang="en"'), ('de', 'lang="en"')):
    check('page for ' + lang, want in adm('/', headers={'Accept-Language': lang})[1][:200] and want in Client()('/login.html', headers={'Accept-Language': lang})[1][:200])
check('chosen language wins', 'lang="fr"' in Client()('/login.html', headers={'Accept-Language': 'en', 'Cookie': 'spyglass_lang=fr'})[1][:200])
check('odd language cookie', Client()('/login.html', headers={'Cookie': 'spyglass_lang=../../x'})[0] == 200)
check('English page needs a session too', Client()('/en/index.html')[0] == 302)

for n in ('sec.cam', 'sec.live', 'secXcam'): api({'action': 'delete', 'name': n})
print('\n%s' % ('ALL SECURITY TESTS PASSED' if not fails else 'FAILED: ' + ', '.join(fails)))
sys.exit(1 if fails else 0)
