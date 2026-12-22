#!/usr/bin/env python3
"""Builds the English pages (html/en/) from the French ones and the table in en.py.

  python3 i18n/build.py <html folder>

Fails when a translation is no longer used, or when French text is left in the English pages."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import en

root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'html')
problems = []


def snippets(s, table, where):
    for k in sorted(table, key=len, reverse=True):
        if k not in s: problems.append('%s: not found: %s' % (where, k[:90]))
        s = s.replace(k, table[k])
    return s


def page(s):
    s = snippets(s, en.SNIPPETS, 'SNIPPETS')
    cut = s.index("<script>\n(function(){")
    html, js = s[:cut], s[cut:]
    # script: whole literals only, in one pass, so that a translation is never translated again
    used = set()
    keys = sorted(en.JS, key=len, reverse=True)
    rx = re.compile("'(" + '|'.join(re.escape(k) for k in keys) + ")'")
    def lit(m): used.add(m.group(1)); return "'" + en.JS[m.group(1)].replace("'", "\\'") + "'"
    js = rx.sub(lit, js)
    problems.extend('JS: not found: ' + k[:90] for k in keys if k not in used)
    # page: text between tags, then attributes
    used = set()
    def text(m):
        t = m.group(2).strip()
        if t not in en.HTML: return m.group(0)
        used.add(t); return m.group(1) + m.group(2).replace(t, en.HTML[t]) + m.group(3)
    def attr(m):
        if m.group(2) not in en.HTML: return m.group(0)
        used.add(m.group(2)); return m.group(1) + en.HTML[m.group(2)].replace('"', '&quot;') + '"'
    i = html.index('<body')
    head, body = html[:i], html[i:]
    body = re.sub(r'(>)([^<>]+)(?=(<))', lambda m: text(m) if m.group(2).strip() not in en.HTML else (used.add(m.group(2).strip()) or '>' + m.group(2).replace(m.group(2).strip(), en.HTML[m.group(2).strip()])), body)
    body = re.sub(r'((?:title|aria-label|placeholder|alt)=")([^"]*)"', attr, body)
    problems.extend('HTML: not found: ' + k[:90] for k in en.HTML if k not in used)
    assert 'const SRV = {};' in js
    return head + body + js.replace('const SRV = {};', 'const SRV = ' + json.dumps(en.SERVER, ensure_ascii=False) + ';')


FRENCH = re.compile(r"[éèêàâçùûôîœÉÈÊÀÇ«»]|\b(la|le|les|des|une|pour|avec|dans|sur|est|pas|aucune?|caméras?|toutes?|heures?|jours?)\b")


def leftovers(s, name):
    s = re.sub(r'const SRV = .*', '', s).replace('Passer en français', '').replace('Version française', '').replace('>Français<', '><')
    s = re.sub(r'/\*.*?\*/', '', s, flags=re.S); s = re.sub(r'<!--.*?-->', '', s, flags=re.S)
    for n, line in enumerate(s.split('\n'), 1):
        line = re.sub(r'(^|[\s;{},)])//(?![^\s]*/).*$', '', line)
        for t in re.findall(r"'((?:[^'\\\n]|\\.)*)'|\"([^\"\n]*)\"|>([^<>\n]+)<", line):
            t = next((x for x in t if x), '')
            if FRENCH.search(t) and not re.search(r'[{};=]{2}|=>|\(e\)', t): problems.append('%s:%d: French left: %s' % (name, n, t[:110]))


os.makedirs(os.path.join(root, 'en'), exist_ok=True)
# un style ne doit pas viser un texte traduit
if re.search(r'\[(aria-label|title|placeholder)', open(os.path.join(root, 'index.html'), encoding='utf-8').read().split('</style>')[0]): problems.append('CSS selects on a translated attribute')
for name, fn in (('index.html', page), ('login.html', lambda s: snippets(s, en.LOGIN, 'LOGIN'))):
    src = open(os.path.join(root, name), encoding='utf-8', newline='').read()
    out = fn(src); leftovers(out, name)
    open(os.path.join(root, 'en', name), 'w', encoding='utf-8', newline='').write(out)
# every message the server can send must be in the table
base = os.path.dirname(os.path.abspath(__file__)) + '/..'
for f in ('auth.js', 'svc/vigie.py', 'blur/server.py'):
    if not os.path.exists(os.path.join(base, f)): continue
    for m in re.findall(r"error'?: '([^']+)'|(?:ValueError|LookupError)\((?:\d+, )?'([^']+)'", open(os.path.join(base, f), encoding='utf-8').read()):
        t = m[0] or m[1]
        if t not in en.SERVER and t not in ('Jeton invalide.', 'state doit valoir "away" ou "home".', 'trop gros', 'point clé invalide'): problems.append('%s: not translated: %s' % (f, t))
for p in problems: print('i18n: ' + p)
print('i18n: English pages built' if not problems else 'i18n: %d problem(s)' % len(problems))
sys.exit(1 if problems else 0)
