// Spyglass — authentification et droits (module njs chargé par nginx)
//
// Comptes : /config/users.conf, une ligne par compte :
//   nom:pbkdf2-sha256$<itérations>$<sel hex>$<empreinte hex>[:rôle]
//   rôle : admin (tous les droits, gère les comptes) ou user. Sans rôle (ancien format) : admin.
// Droits des comptes "user" : /config/permissions.json
//   { "nom": { "features": ["live", ...], "cameras": ["entree", ...] } }   cameras vide = toutes
// Session : cookie signé HMAC-SHA256 "nom.expiration.signature". La signature couvre aussi un
// fragment de l'empreinte du compte : changer le mot de passe ou supprimer le compte ferme ses sessions.
//
// Les droits sont appliqués côté serveur : chaque requête vers Frigate passe par check(), et les
// réponses qui listent des caméras (config, exports, stats) sont filtrées par bodyFilter().

import fs from 'fs';
import cr from 'crypto';
import qs from 'querystring';

const USERS = '/config/users.conf';
const PERMS = '/config/permissions.json';
const GUESTS = '/config/guests.json';          // accès temporaires (liens invités)
const JOURNAL = '/config/journal.log';         // journal des connexions (une ligne JSON par événement)
const HISTORY = '/config/camera-history.json'; // état des caméras dans le temps
// Frigate vu par ce module : relais interne de nginx, qui sait joindre un nom défini par Docker (/etc/hosts)
const FRIGATE = 'http://127.0.0.1:8096';
const GUEST_FEATURES = ['live', 'events', 'recordings'];
const COOKIE = 'vigie_session';
const NAME_RE = /^[A-Za-z0-9._-]{1,64}$/;
const FEATURES = ['live', 'events', 'recordings', 'explore', 'exports', 'export_manage', 'system', 'control'];
const DEFAULT_USER_FEATURES = ['live', 'events', 'recordings', 'explore', 'exports'];
// Empreinte factice : on calcule quand même un PBKDF2 pour un compte inconnu (temps constant)
const ITER = 600000;   // recommandation OWASP pour PBKDF2-SHA256 ; les anciennes empreintes sont refaites à la connexion
const DUMMY = { iter: ITER, salt: '00112233445566778899aabbccddeeff', hash: '0'.repeat(64) };

// Lecture d'une entrée par son nom : jamais les propriétés héritées (« constructor », « __proto__ »…)
function own(o, k) { return Object.prototype.hasOwnProperty.call(o, k) ? o[k] : undefined; }

// ---------- stockage ----------
function readUsers() {
  const users = {};
  let txt = '';
  try { txt = fs.readFileSync(USERS, 'utf8'); } catch (e) { return users; }
  txt.split('\n').forEach((line) => {
    line = line.trim();
    if (!line || line[0] === '#') return;
    const parts = line.split(':');
    const name = parts[0], spec = (parts[1] || '').split('$');
    if (!NAME_RE.test(name) || spec.length !== 4 || spec[0] !== 'pbkdf2-sha256') return;
    users[name] = { iter: parseInt(spec[1], 10), salt: spec[2].toLowerCase(), hash: spec[3].toLowerCase(), role: parts[2] === 'user' ? 'user' : 'admin' };
  });
  return users;
}
function writeUsers(users) {
  const head = '# Comptes Spyglass : nom:pbkdf2-sha256$itérations$sel$empreinte:rôle (géré par l’interface et vigie-passwd)\n';
  const body = Object.keys(users).sort().map((n) => {
    const u = users[n];
    return n + ':pbkdf2-sha256$' + u.iter + '$' + u.salt + '$' + u.hash + ':' + u.role;
  }).join('\n');
  fs.writeFileSync(USERS, head + body + '\n');
}
function readPerms() {
  try { const p = JSON.parse(fs.readFileSync(PERMS, 'utf8')); return (p && typeof p === 'object') ? p : {}; } catch (e) { return {}; }
}
function writePerms(p) { fs.writeFileSync(PERMS, JSON.stringify(p, null, 2) + '\n'); }
function readGuests() {
  try { const g = JSON.parse(fs.readFileSync(GUESTS, 'utf8')); return (g && typeof g === 'object') ? g : {}; } catch (e) { return {}; }
}
function writeGuests(g) { fs.writeFileSync(GUESTS, JSON.stringify(g, null, 2) + '\n'); }

// ---------- journal des connexions ----------
// Une ligne JSON par événement ; au-delà de 512 Ko, on ne garde que la moitié la plus récente.
function shortUA(ua) {
  ua = String(ua || '');
  const os = /iPhone/.test(ua) ? 'iPhone' : /iPad/.test(ua) ? 'iPad' : /Android/.test(ua) ? 'Android' : /Windows/.test(ua) ? 'Windows'
    : /Mac OS X|Macintosh/.test(ua) ? 'Mac' : /Linux/.test(ua) ? 'Linux' : /curl|wget|python|Go-http/i.test(ua) ? 'script' : '?';
  const br = /Edg\//.test(ua) ? 'Edge' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : '';
  return br ? br + ' · ' + os : os;
}
function journal(r, ev, user, extra) {
  const line = JSON.stringify(Object.assign({ t: Math.floor(Date.now() / 1000), ev, user: String(user || '').slice(0, 64), ip: r.remoteAddress, ua: shortUA(r.headersIn['User-Agent']) }, extra || {}));
  try {
    fs.appendFileSync(JOURNAL, line + '\n');
    const st = fs.statSync(JOURNAL);
    if (st.size > 512 * 1024) {
      const txt = fs.readFileSync(JOURNAL, 'utf8');
      fs.writeFileSync(JOURNAL, txt.slice(txt.indexOf('\n', txt.length / 2) + 1));
    }
  } catch (e) { r.warn('vigie: journal inaccessible (' + e.message + ')'); }
}

// Droits effectifs d'un compte
function rightsOf(name, role, perms) {
  if (role === 'admin') return { admin: true, features: FEATURES.slice(), cameras: [] };
  if (role === 'guest') {
    const g = own(readGuests(), name.slice(1)) || {};
    return { admin: false, features: (g.features || []).filter((f) => GUEST_FEATURES.includes(f)), cameras: (g.cameras || []).filter((c) => NAME_RE.test(c)) };
  }
  const p = own(perms || readPerms(), name) || {};
  const features = Array.isArray(p.features) ? p.features.filter((f) => FEATURES.includes(f)) : DEFAULT_USER_FEATURES.slice();
  const cameras = Array.isArray(p.cameras) ? p.cameras.filter((c) => NAME_RE.test(c)) : [];
  return { admin: false, features, cameras };
}

// ---------- crypto ----------
function same(a, b) {
  if (a.length !== b.length) return false;
  let x = 0;
  for (let i = 0; i < a.length; i++) x |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return x === 0;
}
async function pbkdf2(pass, saltHex, iter) {
  const key = await crypto.subtle.importKey('raw', Buffer.from(pass, 'utf8'), 'PBKDF2', false, ['deriveBits']);
  const bits = await crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt: Buffer.from(saltHex, 'hex'), iterations: iter }, key, 256);
  return Buffer.from(bits).toString('hex');
}
async function makeHash(pass) {
  const salt = Buffer.from(crypto.getRandomValues(new Uint8Array(16))).toString('hex');
  const iter = ITER;
  const hash = await pbkdf2(pass, salt, iter);
  return { iter, salt, hash };
}
function sign(r, data) { return cr.createHmac('sha256', r.variables.vigie_secret).update(data).digest('base64url'); }
function sleep(ms) { return new Promise((res) => setTimeout(res, ms)); }

// ---------- session ----------
// Renvoie { name, exp, role } si le cookie de session est valide
function session(r) {
  const c = r.headersIn.Cookie || '';
  const m = c.match(/(?:^|;\s*)vigie_session=([^;]+)/);
  if (!m) return null;
  // « nom.expiration.signature », découpé par la fin : un nom de compte peut contenir des points
  const p = m[1].split('.');
  if (p.length < 3) return null;
  const sig = p.pop(), exp = p.pop(), name = p.join('.');
  if (!/^\d{1,12}$/.test(exp) || Number(exp) < Date.now() / 1000) return null;
  if (/^~[a-z0-9]{8}$/.test(name)) {
    // Accès temporaire : valable tant que le lien existe et n'a pas expiré
    const g = own(readGuests(), name.slice(1));
    if (!g || g.exp < Date.now() / 1000) return null;
    if (!same(sig, sign(r, name + '.' + exp + '.' + g.token.slice(0, 16)))) return null;
    return { name, exp: Number(exp), role: 'guest', label: g.label };
  }
  if (!NAME_RE.test(name)) return null;
  const u = own(readUsers(), name);
  if (!u) return null;
  if (!same(sig, sign(r, name + '.' + exp + '.' + u.hash.slice(0, 16)))) return null;
  return { name, exp: Number(exp), role: u.role };
}
function cookieFor(r, name, exp, hash, persistent) {
  const tok = name + '.' + exp + '.' + sign(r, name + '.' + exp + '.' + hash.slice(0, 16));
  const https = r.variables.scheme === 'https' || r.headersIn['X-Forwarded-Proto'] === 'https';
  const maxAge = persistent ? '; Max-Age=' + Math.max(0, exp - Math.floor(Date.now() / 1000)) : '';
  return COOKIE + '=' + tok + '; Path=/; HttpOnly; SameSite=Lax' + maxAge + (https ? '; Secure' : '');
}
function sameOrigin(r) {
  const m = r.variables.request_method || 'GET';
  if (m === 'GET' || m === 'HEAD') return true;
  const o = r.headersIn.Origin;
  if (!o) return true;
  const h = (o.match(/^https?:\/\/([^/]+)$/) || [])[1];
  return !!h && h === (r.headersIn['X-Forwarded-Host'] || r.headersIn.Host);
}
// Demande lancée par la page d'un autre site (ou d'un autre sous-domaine) : le navigateur l'indique lui-même
function foreignPage(r) { const f = r.headersIn['Sec-Fetch-Site']; return f === 'cross-site' || f === 'same-site'; }
function authOff(r) { return r.variables.vigie_auth === 'off'; }

// ---------- contrôle d'accès des requêtes vers Frigate ----------
// Liste blanche des chemins utilisés par l'interface, selon les fonctionnalités et les caméras du
// compte (un administrateur a toutes les fonctionnalités et toutes les caméras).
function escRe(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }
function allowedRequest(r, rights) {
  const uri = r.variables.request_uri || '';
  const method = r.variables.request_method || 'GET';
  const qi = uri.indexOf('?');
  let path = qi < 0 ? uri : uri.slice(0, qi);
  try { path = decodeURIComponent(path); } catch (e) { return false; }
  if (path.indexOf('..') >= 0) return false;
  // maxKeys: 0 = tous les paramètres. Avec la limite par défaut (1000), un paramètre « cameras » placé après
  // 1000 autres échappait au contrôle alors que Frigate, lui, le lisait.
  const query = qs.parse(qi < 0 ? '' : uri.slice(qi + 1), '&', '=', { maxKeys: 0 });
  const has = (f) => rights.features.includes(f);
  const restricted = rights.cameras.length > 0;
  const camOk = (c) => !restricted || rights.cameras.includes(c);
  const camsParamOk = () => {
    if (!restricted) return true;
    const list = String(query.cameras || '').split(',').filter((x) => x);
    return list.length > 0 && list.every(camOk);
  };
  const playback = has('events') || has('recordings') || has('explore');
  const guest = !!rights.guest, account = !guest;
  // flux go2rtc d'une caméra : son nom exact ou sa version basse définition (« entree », « entree_sub »).
  // Pas de préfixe libre : « garage_2 » commence par « garage_ » mais c'est une autre caméra.
  const streamOk = (st) => /^[A-Za-z0-9_-]{1,64}$/.test(st) && (!restricted || rights.cameras.some((c) => st === c || st === c + '_sub'));
  let m;

  // Service Spyglass (dispositions, notifications, maison, caméras motorisées, sauvegarde)
  if (path.indexOf('/vigie/') === 0) {
    const notif = account && (has('events') || has('live'));
    if (path === '/vigie/layouts') return account && (method === 'GET' || method === 'PUT');
    if (path === '/vigie/push/key') return notif && method === 'GET';
    if (path === '/vigie/push/subscribe') return notif && (method === 'POST' || method === 'DELETE');
    if (path === '/vigie/push/prefs') return notif && (method === 'GET' || method === 'PUT');
    if (path === '/vigie/push/test') return notif && method === 'POST';
    if (path === '/vigie/presence') return (account && method === 'GET') || (method === 'PUT' && rights.admin);
    if (path === '/vigie/presence/options') return method === 'PUT' && rights.admin;
    if (path === '/vigie/presence/token') return (method === 'GET' || method === 'POST') && rights.admin;
    if ((m = path.match(/^\/vigie\/ptz\/([A-Za-z0-9_-]+)$/))) return method === 'POST' && has('control') && camOk(m[1]);
    if (path === '/vigie/backup') return method === 'GET' && rights.admin;
    if (path === '/vigie/restore') return method === 'POST' && rights.admin;
    return false;
  }

  if (method === 'GET' || method === 'HEAD') {
    if (path === '/api/version' || path === '/api/config' || path === '/api/stats') return true;   // réponses filtrées
    if (path === '/api/recordings/storage') return has('system');
    if (path === '/api/events') return (has('explore') || has('live') || has('events')) && camsParamOk();
    if ((m = path.match(/^\/api\/events\/([A-Za-z0-9._-]+)\/(thumbnail\.webp|snapshot\.jpg|clip\.mp4)$/))) {
      // l'adresse ne dit pas de quelle caméra il s'agit : pour un compte limité, check() le demande à Frigate
      if (!(has('explore') || has('events'))) return false;
      return restricted ? { event: m[1] } : true;
    }
    if (path === '/api/review' || path === '/api/review/summary') return has('events') && camsParamOk();
    if (path === '/api/events/search') return (has('explore') || has('events')) && camsParamOk();
    if ((m = path.match(/^\/api\/([A-Za-z0-9_-]+)\/ptz\/info$/))) return has('live') && camOk(m[1]);
    if ((m = path.match(/^\/api\/go2rtc\/streams\/([A-Za-z0-9_-]+)$/))) return has('live') && streamOk(m[1]);
    if (path === '/live/webrtc/api/ws') return has('control') && streamOk(String(query.src || ''));
    // image en pleine définition d'un flux (go2rtc), pour le bouton HD en mode Images
    // (Frigate expose l'API de go2rtc sous /api/go2rtc/api ; seule cette image est autorisée, en lecture)
    if (path === '/api/go2rtc/api/frame.jpeg') return method === 'GET' && has('live') && streamOk(String(query.src || ''));
    if (path === '/api/exports') return has('exports');
    if ((m = path.match(/^\/api\/([A-Za-z0-9_-]+)\/latest\.(webp|jpg)$/))) return has('live') && camOk(m[1]);
    if ((m = path.match(/^\/api\/([A-Za-z0-9_-]+)\/recordings$/))) return has('recordings') && camOk(m[1]);
    // image enregistrée à un instant précis (aperçu au survol de la frise)
    if ((m = path.match(/^\/api\/([A-Za-z0-9_-]+)\/recordings\/\d{9,11}(\.\d+)?\/snapshot\.jpg$/))) return has('recordings') && camOk(m[1]);
    // aperçus basse définition de Frigate (une vidéo par heure) : liste puis fichiers, caméra par caméra
    if ((m = path.match(/^\/api\/preview\/([A-Za-z0-9_-]+)\/start\/[\d.]+\/end\/[\d.]+$/))) return has('recordings') && camOk(m[1]);
    if ((m = path.match(/^\/clips\/previews\/([A-Za-z0-9_-]+)\/[A-Za-z0-9._-]+\.mp4$/))) return has('recordings') && camOk(m[1]);
    if ((m = path.match(/^\/api\/([A-Za-z0-9_-]+)\/start\/[\d.]+\/end\/[\d.]+\/clip\.mp4$/))) return playback && camOk(m[1]);
    if ((m = path.match(/^\/vod\/([A-Za-z0-9_-]+)\/start\/[\d.]+\/end\/[\d.]+\/[A-Za-z0-9._-]+$/))) return playback && camOk(m[1]);
    if (path === '/live/mse/api/ws') return has('live') && streamOk(String(query.src || ''));
    if ((m = path.match(/^\/clips\/review\/thumb-([A-Za-z0-9_-]+)-\d[\d.]*-[A-Za-z0-9]+\.webp$/))) return has('events') && camOk(m[1]);
    if ((m = path.match(/^\/clips\/export\/([A-Za-z0-9_-]+)\.webp$/))) {
      const f = m[1];
      return has('exports') && (!restricted || rights.cameras.some((c) => new RegExp('^' + escRe(c) + '_[a-z0-9]+$').test(f)));
    }
    if (path === '/blur/jobs') return has('exports') && !restricted;
    if (/^\/blur\/(detect\/[a-f0-9]{12}|montages\/[A-Za-z0-9_.-]{1,80})$/.test(path)) return has('export_manage') && !restricted;
    if (path === '/blur/settings') return rights.admin;
    if ((m = path.match(/^\/blur\/files\/([A-Za-z0-9_.-]+)\.mp4$/))) {
      const f = m[1];
      return has('exports') && (!restricted || rights.cameras.some((c) => new RegExp('^' + escRe(c) + '_\\d{8}_').test(f)));
    }
    if ((m = path.match(/^\/exports\/([A-Za-z0-9_.-]+)\.mp4$/))) {
      const f = m[1];
      return has('exports') && (!restricted || rights.cameras.some((c) => new RegExp('^' + escRe(c) + '_\\d{8}_').test(f)));
    }
    return false;
  }
  if (method === 'POST') {
    if (path === '/api/reviews/viewed') return has('events');
    if ((m = path.match(/^\/api\/export\/([A-Za-z0-9_-]+)\/start\/\d+\/end\/\d+$/))) return has('export_manage') && camOk(m[1]);
    if (path === '/blur/jobs' || path === '/blur/detect' || path === '/blur/track') return has('export_manage') && !restricted;
    return false;
  }
  if (method === 'PUT') {
    if (path === '/blur/settings') return rights.admin;
    if (/^\/blur\/montages\/[A-Za-z0-9_.-]{1,80}$/.test(path)) return has('export_manage') && !restricted;
    return false;
  }
  if (method === 'DELETE') {
    if (path.match(/^\/api\/export\/[A-Za-z0-9_-]+$/)) return has('export_manage') && !restricted;
    if (path.match(/^\/blur\/jobs\/[a-f0-9]{12}$/)) return has('export_manage') && !restricted;
    return false;
  }
  return false;
}

// Caméra d'un événement, demandée à Frigate (null si inconnue ou si Frigate ne répond pas)
async function eventCamera(id) {
  try {
    const res = await ngx.fetch(FRIGATE + '/api/events/' + encodeURIComponent(id), { method: 'GET', max_response_body_size: 1048576 });
    if (!res.ok) return null;
    const ev = await res.json();
    return String(ev.camera || '') || null;
  } catch (e) { return null; }
}

// auth_request : 204 = autorisé, 401 = pas de session, 403 = droits insuffisants
async function check(r) {
  const off = authOff(r);
  const s = off ? { name: '', role: 'admin' } : session(r);
  if (!s) { r.return(401); return; }
  // Écritures (export, suppression…) : refuser une requête venue d'un autre site
  if (!sameOrigin(r)) { r.return(403); return; }
  // Flux vidéo (WebSocket) : le navigateur n'applique pas la politique de même origine, on le fait ici
  if (r.headersIn.Upgrade && foreignPage(r)) { r.return(403); return; }
  // Administrateurs compris : seules les fonctions de Frigate utilisées par l'interface sont relayées
  // (pas de modification de configuration, de redémarrage, etc. depuis Internet), même sans connexion obligatoire
  const rights = rightsOf(s.name, s.role);
  rights.guest = s.role === 'guest';
  let ok = allowedRequest(r, rights);
  if (ok && ok.event) { const c = await eventCamera(ok.event); ok = !!c && rights.cameras.includes(c); }
  r.return(ok ? 204 : 403);
}

// Identité du compte transmise au service local (js_set, évalué dans la requête elle-même ;
// nginx remplace toujours ces en-têtes, le visiteur ne peut pas les fournir)
function ident(r) {
  if (authOff(r)) return null;
  const s = session(r); if (!s) return null;
  const rights = rightsOf(s.name, s.role);
  return { user: s.name, role: s.role || 'user', cams: rights.cameras.join(','), features: rights.features.join(',') };
}
function identUser(r) { const i = ident(r); return i ? i.user : ''; }
function identRole(r) { const i = ident(r); return i ? i.role : ''; }
function identCams(r) { const i = ident(r); return i ? i.cams : ''; }
function identFeatures(r) { const i = ident(r); return i ? i.features : ''; }

// auth_request des pages de l'interface : une session valide suffit
function sessionCheck(r) {
  if (authOff(r) || session(r)) { r.return(204); return; }
  r.return(401);
}

// ---------- filtrage des réponses qui listent des caméras ----------
let BUF = '';
function headerFilter(r) {
  BUF = '';   // selon le moteur, le contexte peut resservir pour une autre requête
  const s = authOff(r) ? null : session(r);
  if (s && s.role !== 'admin') { delete r.headersOut['Content-Length']; delete r.headersOut['ETag']; }
}
function bodyFilter(r, data, flags) {
  const s = authOff(r) ? null : session(r);
  if (!s || s.role === 'admin') { r.sendBuffer(data, flags); return; }
  BUF += data;
  if (!flags.last) return;
  const rights = rightsOf(s.name, s.role);
  const ok = (c) => !rights.cameras.length || rights.cameras.includes(c);
  let out = '{}';
  try {
    const o = JSON.parse(BUF);
    const path = (r.variables.request_uri || '').split('?')[0];
    if (path === '/api/config') {
      // Configuration réduite : jamais d'adresses de flux ni d'identifiants pour les comptes "user"
      const cams = {};
      Object.keys(o.cameras || {}).forEach((id) => {
        if (!ok(id)) return;
        const c = o.cameras[id] || {};
        cams[id] = { enabled: c.enabled, friendly_name: c.friendly_name, objects: { track: (c.objects && c.objects.track) || [] } };
      });
      out = JSON.stringify({ cameras: cams });
    } else if (path === '/api/exports' && Array.isArray(o)) {
      out = JSON.stringify(o.filter((x) => ok(x.camera)));
    } else if (path === '/api/stats') {
      if (!rights.features.includes('system')) {
        out = JSON.stringify({ service: { version: o.service && o.service.version } });
      } else {
        const camsS = {}; Object.keys(o.cameras || {}).forEach((k) => { if (ok(k)) camsS[k] = o.cameras[k]; });
        o.cameras = camsS;
        delete o.cpu_usages;   // lignes de commande : adresses et noms de toutes les caméras
        out = JSON.stringify(o);
      }
    } else if (path.indexOf('/api/go2rtc/streams/') === 0) {
      // seulement la liste des pistes (son, interphone), sans l'adresse des caméras ni celle des spectateurs
      out = JSON.stringify({ producers: (o.producers || []).map((p) => ({ medias: p.medias || [] })) });
    } else if (path === '/api/recordings/storage') {
      const st = {}; Object.keys(o).forEach((k) => { if (ok(k)) st[k] = o[k]; }); out = JSON.stringify(st);
    }
  } catch (e) { out = '{}'; }
  r.sendBuffer(out, { last: true });
}

// ---------- connexion ----------
function safeNext(n) { return (typeof n === 'string' && /^\/(?!\/)[^\s\\]*$/.test(n)) ? n : '/'; }

async function login(r) {
  if (r.method !== 'POST') { r.return(405); return; }
  if (foreignPage(r)) { r.return(403); return; }
  const q = qs.parse(r.requestText || '');
  const name = String(q.user || '').trim();
  const pass = String(q.password || '');
  const next = safeNext(q.next);
  const remember = q.remember === '1';
  const all = readUsers();
  const u = NAME_RE.test(name) ? own(all, name) : null;
  const rec = u || DUMMY;
  let ok = false;
  try {
    const h = await pbkdf2(pass, rec.salt, rec.iter);
    ok = same(h, rec.hash) && !!u && pass.length > 0;
  } catch (e) { ok = false; }
  if (!ok) {
    r.error('vigie: échec de connexion pour "' + name.slice(0, 64).replace(/[^A-Za-z0-9._@ -]/g, '?') + '" depuis ' + r.remoteAddress);
    journal(r, 'login_fail', name);
    await sleep(700);
    // 401 : c'est ce que guettent CrowdSec et fail2ban dans le journal du reverse proxy. La page de connexion
    // affiche l'erreur elle-même ; sans JavaScript, on y retourne tout de suite.
    r.headersOut['Content-Type'] = 'text/html; charset=utf-8';
    r.headersOut['Cache-Control'] = 'no-store';
    r.return(401, '<!doctype html><meta http-equiv="refresh" content="0;url=/login.html?e=1">');
    return;
  }
  const ttl = remember ? 30 * 86400 : 12 * 3600;
  const exp = Math.floor(Date.now() / 1000) + ttl;
  // Empreinte calculée avec un ancien réglage : on la refait plus solide, sans rien demander
  let hash = u.hash;
  if (u.iter < ITER) {
    try { const h = await makeHash(pass); u.iter = h.iter; u.salt = h.salt; u.hash = h.hash; writeUsers(all); hash = h.hash; } catch (e) { hash = rec.hash; }
  }
  r.headersOut['Set-Cookie'] = cookieFor(r, name, exp, hash, remember);
  r.headersOut['Cache-Control'] = 'no-store';
  r.log('vigie: connexion de "' + name + '" depuis ' + r.remoteAddress);
  journal(r, 'login', name, { remember });
  r.return(303, next);
}

function logout(r) {
  const s = authOff(r) ? null : session(r);
  if (s) journal(r, 'logout', s.role === 'guest' ? 'invité : ' + s.label : s.name);
  r.headersOut['Set-Cookie'] = COOKIE + '=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0';
  r.return(303, '/login.html?out=1');
}

function json(r, code, obj) {
  r.headersOut['Content-Type'] = 'application/json';
  r.headersOut['Cache-Control'] = 'no-store';
  r.return(code, JSON.stringify(obj));
}

function me(r) {
  if (authOff(r)) { json(r, 200, { user: null, role: 'admin', auth: false, features: FEATURES, cameras: [] }); return; }
  const s = session(r);
  if (!s) { json(r, 200, { user: null, auth: true }); return; }
  const rights = rightsOf(s.name, s.role);
  if (s.role === 'guest') { json(r, 200, { user: 'Invité · ' + s.label, role: 'guest', guest: true, until: s.exp, auth: true, features: rights.features, cameras: rights.cameras }); return; }
  json(r, 200, { user: s.name, role: s.role, auth: true, features: rights.features, cameras: rights.cameras });
}

// Pour la page de connexion : y a-t-il au moins un compte ?
function status(r) { json(r, 200, { accounts: Object.keys(readUsers()).length > 0, auth: !authOff(r) }); }

// ---------- gestion des comptes depuis l'interface ----------
// GET  /auth/users          liste des comptes et de leurs droits (administrateurs)
// POST /auth/users  JSON    { action: create | password | role | perms | delete, name, password,
//                             current, role, features, cameras }
// Un compte "user" ne peut que changer son propre mot de passe (mot de passe actuel exigé).
function adminCount(users) { return Object.keys(users).filter((n) => users[n].role === 'admin').length; }
function cleanList(v, allowed) {
  if (!Array.isArray(v)) return [];
  return v.map(String).filter((x, i, a) => (allowed ? allowed.includes(x) : NAME_RE.test(x)) && a.indexOf(x) === i);
}

async function users(r) {
  if (authOff(r)) { json(r, 400, { error: 'La connexion est désactivée (VIGIE_AUTH=off).' }); return; }
  const me_ = session(r);
  if (!me_) { json(r, 401, { error: 'Session expirée.' }); return; }
  const all = readUsers();
  const isAdmin = me_.role === 'admin';

  if (r.method === 'GET') {
    if (!isAdmin) { json(r, 403, { error: 'Réservé aux administrateurs.' }); return; }
    const perms = readPerms();
    json(r, 200, {
      me: me_.name, features: FEATURES,
      users: Object.keys(all).sort().map((n) => Object.assign({ name: n, role: all[n].role }, rightsOf(n, all[n].role, perms)))
    });
    return;
  }
  if (r.method !== 'POST') { json(r, 405, { error: 'Méthode non autorisée.' }); return; }
  // Protection CSRF : en-tête personnalisé, impossible à envoyer depuis un autre site
  if (r.headersIn['X-Vigie'] !== '1') { json(r, 403, { error: 'Requête refusée.' }); return; }
  let q;
  try { q = JSON.parse(r.requestText || '{}'); } catch (e) { json(r, 400, { error: 'Requête invalide.' }); return; }
  const action = String(q.action || ''), name = String(q.name || '').trim();
  const pass = String(q.password || ''), role = q.role === 'user' ? 'user' : 'admin';
  const self = name === me_.name;
  if (!NAME_RE.test(name)) { json(r, 400, { error: 'Nom invalide : lettres, chiffres, . _ - (64 max).' }); return; }
  if (!isAdmin && !(action === 'password' && self)) { json(r, 403, { error: 'Réservé aux administrateurs.' }); return; }

  if (action === 'create') {
    if (own(all, name)) { json(r, 409, { error: 'Ce compte existe déjà.' }); return; }
    if (pass.length < 8) { json(r, 400, { error: 'Mot de passe trop court (8 caractères minimum).' }); return; }
    const h = await makeHash(pass);
    all[name] = { iter: h.iter, salt: h.salt, hash: h.hash, role };
    writeUsers(all);
    if (role === 'user') {
      const perms = readPerms();
      perms[name] = { features: q.features ? cleanList(q.features, FEATURES) : DEFAULT_USER_FEATURES.slice(), cameras: cleanList(q.cameras) };
      writePerms(perms);
    }
    r.log('vigie: compte "' + name + '" (' + role + ') créé par "' + me_.name + '"');
    journal(r, 'user_create', me_.name, { target: name, role });
    json(r, 200, { ok: true });
    return;
  }
  if (!own(all, name)) { json(r, 404, { error: 'Compte introuvable.' }); return; }

  if (action === 'password') {
    if (pass.length < 8) { json(r, 400, { error: 'Mot de passe trop court (8 caractères minimum).' }); return; }
    if (self) {
      const u = all[name];
      const cur = await pbkdf2(String(q.current || ''), u.salt, u.iter);
      if (!same(cur, u.hash)) { await sleep(700); json(r, 403, { error: 'Mot de passe actuel incorrect.' }); return; }
    }
    const h = await makeHash(pass);
    all[name].iter = h.iter; all[name].salt = h.salt; all[name].hash = h.hash;
    writeUsers(all);
    // Sa propre session reste ouverte (nouveau cookie) ; celles des autres appareils sont fermées
    if (self) r.headersOut['Set-Cookie'] = cookieFor(r, name, me_.exp, h.hash, me_.exp - Date.now() / 1000 > 13 * 3600);
    r.log('vigie: mot de passe de "' + name + '" changé par "' + me_.name + '"');
    journal(r, 'password', me_.name, { target: name });
    json(r, 200, { ok: true });
    return;
  }
  if (action === 'role') {
    if (all[name].role === 'admin' && role !== 'admin' && adminCount(all) <= 1) { json(r, 400, { error: 'Il doit rester au moins un administrateur.' }); return; }
    if (self && role !== 'admin') { json(r, 400, { error: 'Tu ne peux pas retirer tes propres droits d’administrateur.' }); return; }
    all[name].role = role; writeUsers(all);
    r.log('vigie: rôle de "' + name + '" -> ' + role + ' par "' + me_.name + '"');
    journal(r, 'user_role', me_.name, { target: name, role });
    json(r, 200, { ok: true });
    return;
  }
  if (action === 'perms') {
    const perms = readPerms();
    perms[name] = { features: cleanList(q.features, FEATURES), cameras: cleanList(q.cameras) };
    writePerms(perms);
    r.log('vigie: droits de "' + name + '" modifiés par "' + me_.name + '"');
    journal(r, 'user_perms', me_.name, { target: name });
    json(r, 200, { ok: true });
    return;
  }
  if (action === 'delete') {
    if (self) { json(r, 400, { error: 'Tu ne peux pas supprimer ton propre compte.' }); return; }
    if (all[name].role === 'admin' && adminCount(all) <= 1) { json(r, 400, { error: 'Il doit rester au moins un administrateur.' }); return; }
    delete all[name]; writeUsers(all);
    const perms = readPerms(); delete perms[name]; writePerms(perms);
    r.log('vigie: compte "' + name + '" supprimé par "' + me_.name + '"');
    journal(r, 'user_delete', me_.name, { target: name });
    json(r, 200, { ok: true });
    return;
  }
  json(r, 400, { error: 'Action inconnue.' });
}

// ---------- accès temporaires ----------
// GET  /auth/guests          liste (administrateurs)
// POST /auth/guests  JSON    { action: create, label, hours, features, cameras } | { action: revoke, id }
// GET  /g/<jeton>            ouvre une session invité jusqu'à l'expiration du lien
function guestLink(r, g) {
  const proto = r.headersIn['X-Forwarded-Proto'] || r.variables.scheme;
  const host = r.headersIn['X-Forwarded-Host'] || r.headersIn.Host;
  return proto + '://' + host + '/g/' + g.token;
}
function guests(r) {
  if (authOff(r)) { json(r, 400, { error: 'La connexion est désactivée (VIGIE_AUTH=off).' }); return; }
  const me_ = session(r);
  if (!me_) { json(r, 401, { error: 'Session expirée.' }); return; }
  if (me_.role !== 'admin') { json(r, 403, { error: 'Réservé aux administrateurs.' }); return; }
  const all = readGuests(), now = Date.now() / 1000;
  // ménage : liens expirés depuis plus de 7 jours
  let dirty = false;
  Object.keys(all).forEach((id) => { if (all[id].exp < now - 7 * 86400) { delete all[id]; dirty = true; } });
  if (dirty) writeGuests(all);
  if (r.method === 'GET') {
    json(r, 200, { features: GUEST_FEATURES, guests: Object.keys(all).map((id) => {
      const g = all[id];
      return { id, label: g.label, created: g.created, by: g.by, exp: g.exp, features: g.features, cameras: g.cameras, active: g.exp > now, link: g.exp > now ? guestLink(r, g) : null };
    }).sort((a, b) => b.created - a.created) });
    return;
  }
  if (r.method !== 'POST') { json(r, 405, { error: 'Méthode non autorisée.' }); return; }
  if (r.headersIn['X-Vigie'] !== '1') { json(r, 403, { error: 'Requête refusée.' }); return; }
  let q;
  try { q = JSON.parse(r.requestText || '{}'); } catch (e) { json(r, 400, { error: 'Requête invalide.' }); return; }
  if (q.action === 'create') {
    const label = String(q.label || '').replace(/[<>"\u0000-\u001f]/g, '').trim().slice(0, 40);
    const hours = Number(q.hours);
    if (!label) { json(r, 400, { error: 'Donne un nom à cet accès (ex. « Voisin vacances »).' }); return; }
    if (!(hours >= 1 && hours <= 24 * 31)) { json(r, 400, { error: 'Durée invalide (1 h à 31 jours).' }); return; }
    const features = cleanList(q.features, GUEST_FEATURES);
    if (!features.length) { json(r, 400, { error: 'Choisis au moins une fonctionnalité.' }); return; }
    const bytes = crypto.getRandomValues(new Uint8Array(32));
    const token = Buffer.from(bytes).toString('base64url');
    let id = ''; const abc = 'abcdefghijklmnopqrstuvwxyz0123456789';
    crypto.getRandomValues(new Uint8Array(8)).forEach((b) => { id += abc[b % 36]; });
    const g = { label, token, created: Math.floor(now), by: me_.name, exp: Math.floor(now + hours * 3600), features, cameras: cleanList(q.cameras) };
    all[id] = g; writeGuests(all);
    journal(r, 'guest_create', me_.name, { target: label, hours });
    json(r, 200, { ok: true, id, link: guestLink(r, g) });
    return;
  }
  if (q.action === 'revoke') {
    const id = String(q.id || '');
    if (!own(all, id)) { json(r, 404, { error: 'Accès introuvable.' }); return; }
    journal(r, 'guest_revoke', me_.name, { target: all[id].label });
    delete all[id]; writeGuests(all);
    json(r, 200, { ok: true });
    return;
  }
  json(r, 400, { error: 'Action inconnue.' });
}
async function guestOpen(r) {
  const token = (r.uri.match(/^\/g\/([A-Za-z0-9_-]{20,64})$/) || [])[1] || '';
  const all = readGuests(), now = Date.now() / 1000;
  const id = Object.keys(all).find((k) => token && same(all[k].token, token));
  const g = id ? all[id] : null;
  if (!g || g.exp < now) {
    journal(r, 'guest_fail', g ? 'invité : ' + g.label : '', { expired: !!g });
    await sleep(700);
    r.return(302, '/login.html?e=' + (g ? 3 : 2));
    return;
  }
  const name = '~' + id;
  const https = r.variables.scheme === 'https' || r.headersIn['X-Forwarded-Proto'] === 'https';
  const tok = name + '.' + g.exp + '.' + sign(r, name + '.' + g.exp + '.' + g.token.slice(0, 16));
  r.headersOut['Set-Cookie'] = COOKIE + '=' + tok + '; Path=/; HttpOnly; SameSite=Lax; Max-Age=' + Math.max(0, Math.floor(g.exp - now)) + (https ? '; Secure' : '');
  r.headersOut['Cache-Control'] = 'no-store';
  r.headersOut['Referrer-Policy'] = 'no-referrer';
  journal(r, 'guest_open', 'invité : ' + g.label);
  r.return(302, '/');
}

// ---------- journal (administrateurs) ----------
function journalGet(r) {
  const s = authOff(r) ? null : session(r);
  if (!s) { json(r, 401, { error: 'Session expirée.' }); return; }
  if (s.role !== 'admin') { json(r, 403, { error: 'Réservé aux administrateurs.' }); return; }
  let txt = '';
  try { txt = fs.readFileSync(JOURNAL, 'utf8'); } catch (e) { txt = ''; }
  const lines = txt.split('\n').filter((l) => l);
  const out = [];
  for (let i = lines.length - 1; i >= 0 && out.length < 500; i--) { try { out.push(JSON.parse(lines[i])); } catch (e) {} }
  json(r, 200, { entries: out });
}

// ---------- état des caméras dans le temps ----------
// Toutes les minutes (js_periodic), relevé de /api/stats de Frigate. Pour chaque caméra, on garde des
// plages [début, fin, état] : 1 = images reçues, 0 = aucune image, 2 = Frigate injoignable. 8 jours max.
async function sample() {
  let stats = null;
  try {
    const res = await ngx.fetch(FRIGATE + '/api/stats', { method: 'GET', max_response_body_size: 1048576 });
    if (res.ok) stats = await res.json();
  } catch (e) { stats = null; }
  let h = {};
  try { h = JSON.parse(fs.readFileSync(HISTORY, 'utf8')) || {}; } catch (e) { h = {}; }
  if (!h.cams) h.cams = {};
  const now = Math.floor(Date.now() / 1000), STEP = 60, KEEP = 8 * 86400;
  const cams = stats && stats.cameras ? Object.keys(stats.cameras) : Object.keys(h.cams);
  cams.forEach((c) => {
    if (!NAME_RE.test(c)) return;
    const st = !stats ? 2 : (Number(stats.cameras[c].camera_fps) > 0.2 ? 1 : 0);
    const list = h.cams[c] || (h.cams[c] = []);
    const last = list[list.length - 1];
    // même état et relevé précédent récent : on prolonge la plage
    if (last && last[2] === st && now - last[1] <= STEP * 2.5) last[1] = now;
    else list.push([last && now - last[1] <= STEP * 2.5 ? last[1] : now - STEP, now, st]);
    while (list.length && list[0][1] < now - KEEP) list.shift();
  });
  h.updated = now;
  try { fs.writeFileSync(HISTORY, JSON.stringify(h)); } catch (e) { ngx.log(ngx.WARN, 'vigie: historique inaccessible (' + e.message + ')'); }
}
function history(r) {
  const s = authOff(r) ? { name: '', role: 'admin' } : session(r);
  if (!s) { json(r, 401, { error: 'Session expirée.' }); return; }
  const rights = rightsOf(s.name, s.role);
  if (!rights.features.includes('system')) { json(r, 403, { error: 'Accès refusé.' }); return; }
  let h = {};
  try { h = JSON.parse(fs.readFileSync(HISTORY, 'utf8')) || {}; } catch (e) { h = {}; }
  const cams = {};
  Object.keys(h.cams || {}).forEach((c) => { if (!rights.cameras.length || rights.cameras.includes(c)) cams[c] = h.cams[c]; });
  json(r, 200, { updated: h.updated || null, step: 60, cams });
}

export default { check, sessionCheck, identUser, identRole, identCams, identFeatures, login, logout, me, status, users, guests, guestOpen, journalGet, sample, history, headerFilter, bodyFilter };
