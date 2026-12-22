#!/usr/bin/env python3
"""Fake Frigate for the security tests: answers like the real API and records every request that gets through."""
import json, sys, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SEEN = []
EVENTS = {'1700000000.1-aaaaaa': 'entree', '1700000000.2-bbbbbb': 'garage'}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def out(self, code, body, ctype='application/json'):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code); self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(b))); self.end_headers()
        if self.command != 'HEAD': self.wfile.write(b)

    def go(self):
        n = int(self.headers.get('Content-Length') or 0)
        if n: self.rfile.read(n)
        path, _, q = self.path.partition('?')
        if path == '/__seen':
            s = list(SEEN); SEEN.clear(); return self.out(200, s)
        SEEN.append({'method': self.command, 'path': self.path, 'cookie': self.headers.get('Cookie') or ''})
        if path == '/api/config':
            cam = lambda n: {'enabled': True, 'friendly_name': n, 'objects': {'track': ['person']},
                             'ffmpeg': {'inputs': [{'path': 'rtsp://admin:secret@10.0.0.9/' + n}]}, 'detect': {'width': 640, 'height': 360}}
            return self.out(200, {'cameras': {'entree': cam('entree'), 'garage': cam('garage')}, 'mqtt': {'password': 'secret'}})
        if path == '/api/stats':
            return self.out(200, {'service': {'version': '0.18.4'}, 'cameras': {'entree': {'camera_fps': 5}, 'garage': {'camera_fps': 5}},
                                  'cpu_usages': {'1': {'cpu': '1', 'cmdline': 'ffmpeg -i rtsp://10.0.0.9/garage'}}})
        if path.startswith('/api/go2rtc/streams/'):
            return self.out(200, {'producers': [{'url': 'rtsp://10.0.0.9/stream', 'medias': ['video, recvonly, H264', 'audio, recvonly, AAC']}],
                                  'consumers': [{'remote_addr': '10.0.0.50:1234'}]})
        if path.startswith('/api/events/') and path.count('/') == 3:
            i = path.rsplit('/', 1)[1]
            return self.out(200, {'id': i, 'camera': EVENTS[i]}) if i in EVENTS else self.out(404, {})
        if path in ('/api/review', '/api/events', '/api/exports', '/api/events/search'):
            return self.out(200, [])
        self.out(200, b'ok', 'text/plain')

    do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = go


ThreadingHTTPServer(('0.0.0.0', int(sys.argv[1]) if len(sys.argv) > 1 else 9555), H).serve_forever()
