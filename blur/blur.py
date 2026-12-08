#!/usr/bin/env python3
"""Spyglass — floutage des visages et des plaques d'immatriculation dans une vidéo.

Détection (OpenCV, modèles de l'OpenCV Model Zoo, licence Apache 2.0 / MIT) :
  - visages      : YuNet ; en plus, par prudence, le haut de chaque personne repérée par YOLOX
                   (visage de profil, de dos, trop petit ou dans l'ombre)
  - plaques      : zones de texte (PP-OCRv3) trouvées dans les véhicules repérés par YOLOX ;
                   si aucun texte n'est trouvé dans un véhicule assez grand, on floute le bas de sa face
Les détections sont faites une image sur deux ; chaque image reçoit les zones des détections juste avant ET
juste après elle (la vidéo est traitée en différé, on peut regarder « en avance ») : le flou ne prend donc
jamais de retard sur une personne qui bouge, et une détection manquée sur une image est couverte par les voisines.

Utilisation : blur.py ENTREE SORTIE [--no-faces] [--no-plates] [--progress FICHIER]
              blur.py ENTREE SORTIE --zones MONTAGE.json      (zones posées à la main : pas de détection, rapide)
              blur.py ENTREE --detect PROPOSITIONS.json       (zones proposées pour l'éditeur)
              blur.py ENTREE --track T,X,Y,L,H                (suivi d'une zone à partir de l'instant T)
ENTREE peut être une URL (http://…/exports/x.mp4). La piste audio n'est pas reprise (les voix identifient aussi).
"""
import argparse
import json
import math
import os
import subprocess
import sys
import time

import cv2
import numpy as np

MODELS = os.environ.get('VIGIE_MODELS', '/opt/vigie/models')
FACE_MODEL = os.path.join(MODELS, 'face_detection_yunet_2023mar.onnx')
OBJ_MODEL = os.path.join(MODELS, 'object_detection_yolox_2022nov.onnx')
TEXT_MODEL = os.path.join(MODELS, 'text_detection_en_ppocrv3_2023may.onnx')

# Puissance de calcul (réglée dans Spyglass > Système) : nombre de cœurs et préréglage d'encodage
THREADS = int(os.environ.get('VIGIE_THREADS', '0') or 0)          # 0 = tous les cœurs
PRESET = os.environ.get('VIGIE_PRESET', 'veryfast')
if THREADS > 0:
    cv2.setNumThreads(THREADS)
FF_THREADS = ['-threads', str(THREADS)]

PERSON = 0
VEHICLES = {2, 3, 7}             # voiture, moto, camion (COCO) ; pas « bus » : souvent un bâtiment


# ---------------------------------------------------------------- détecteurs
class Yolox:
    """YOLOX-S (640×640), sortie brute (1, 8400, 85) décodée ici."""

    def __init__(self, path, size=640):
        self.net = cv2.dnn.readNet(path)
        self.size = size
        grids, strides = [], []
        for s in (8, 16, 32):
            n = size // s
            yv, xv = np.meshgrid(np.arange(n), np.arange(n), indexing='ij')
            grids.append(np.stack((xv, yv), 2).reshape(-1, 2))
            strides.append(np.full((n * n, 1), s))
        self.grids = np.concatenate(grids).astype(np.float32)
        self.strides = np.concatenate(strides).astype(np.float32)

    def detect(self, img, conf=0.25, nms=0.45):
        h, w = img.shape[:2]
        r = min(self.size / h, self.size / w)
        pad = np.full((self.size, self.size, 3), 114, np.uint8)
        rs = cv2.resize(img, (int(w * r), int(h * r)))
        pad[:rs.shape[0], :rs.shape[1]] = rs
        self.net.setInput(cv2.dnn.blobFromImage(pad))
        out = self.net.forward()[0]
        xy = (out[:, :2] + self.grids) * self.strides
        wh = np.exp(out[:, 2:4]) * self.strides
        scores = out[:, 4:5] * out[:, 5:]
        cls = scores.argmax(1)
        sc = scores[np.arange(len(cls)), cls]
        keep = sc > conf
        xy, wh, cls, sc = xy[keep], wh[keep], cls[keep], sc[keep]
        boxes = np.concatenate([xy - wh / 2, wh], 1) / r
        res = []
        if len(boxes):
            idx = cv2.dnn.NMSBoxesBatched(boxes.tolist(), sc.tolist(), cls.tolist(), conf, nms)
            for i in np.array(idx).flatten():
                x, y, bw, bh = boxes[i]
                res.append((int(cls[i]), float(sc[i]), (x, y, bw, bh)))
        return res


class Faces:
    def __init__(self, path):
        self.det = cv2.FaceDetectorYN.create(path, '', (320, 320), 0.45, 0.3, 5000)
        self.wh = None

    def detect(self, img):
        h, w = img.shape[:2]
        if self.wh != (w, h):
            self.det.setInputSize((w, h)); self.wh = (w, h)
        _, faces = self.det.detect(img)
        return [] if faces is None else [tuple(f[:4]) for f in faces]


class Texts:
    def __init__(self, path, size=(480, 480)):
        m = cv2.dnn_TextDetectionModel_DB(cv2.dnn.readNet(path))
        m.setBinaryThreshold(0.3).setPolygonThreshold(0.5).setMaxCandidates(100).setUnclipRatio(2.0)
        m.setInputParams(1.0 / 255.0, size, (122.67891434, 116.66876762, 104.00698793))
        self.m, self.size = m, size

    def detect(self, crop):
        h, w = crop.shape[:2]
        if h < 12 or w < 24:
            return []
        quads, _ = self.m.detect(crop)
        out = []
        for q in quads:
            q = np.array(q, np.float32)
            x, y = q[:, 0].min(), q[:, 1].min()
            out.append((x, y, q[:, 0].max() - x, q[:, 1].max() - y))
        return out


# ---------------------------------------------------------------- zones à flouter
def grow(b, f, W, H):
    x, y, w, h = b
    cx, cy = x + w / 2, y + h / 2
    w, h = w * f, h * f
    x0, y0 = max(0, int(cx - w / 2)), max(0, int(cy - h / 2))
    x1, y1 = min(W, int(cx + w / 2)), min(H, int(cy + h / 2))
    return (x0, y0, x1, y1) if x1 > x0 and y1 > y0 else None


def plate_zones(frame, vbox, texts):
    """Zones de plaque dans un véhicule : texte trouvé, sinon le bas de la face visible."""
    H, W = frame.shape[:2]
    x, y, w, h = vbox
    x0, y0, x1, y1 = max(0, int(x)), max(0, int(y)), min(W, int(x + w)), min(H, int(y + h))
    if x1 - x0 < 30 or y1 - y0 < 20:
        return []
    # un « véhicule » plus large que la moitié de l'image, ou très allongé, est presque toujours un décor
    if (x1 - x0) > W * 0.5 or (x1 - x0) > (y1 - y0) * 3.5:
        return []
    crop = frame[y0:y1, x0:x1]
    zones = []
    for tx, ty, tw, th in texts.detect(crop) if texts else []:
        # une plaque est plus large que haute, et petite par rapport au véhicule
        if tw < th * 1.2 or tw > (x1 - x0) * 0.7:
            continue
        zones.append((x0 + tx, y0 + ty, tw, th))
    # toujours : la zone où se trouve la plaque (milieu bas de la face visible), même si un texte a été trouvé
    if (x1 - x0) >= 40:
        bw, bh = x1 - x0, y1 - y0
        zones.append((x0 + bw * 0.3, y0 + bh * 0.55, bw * 0.4, bh * 0.3))
    return zones


def detect_zones(frame, yolox, fdet, tdet, faces, plates):
    H, W = frame.shape[:2]
    found = []
    for c, s, b in (yolox.detect(frame) if yolox else []):
        x, y, w, h = b
        if faces and c == PERSON:
            # tête, quel que soit l'angle : haut de la silhouette, large (bras levés, profil, penché)
            found.append(grow((x, y - h * 0.04, w, h * 0.32), 1.3, W, H))
            # visage cherché dans la silhouette agrandie (meilleur sur les personnes proches ou de profil)
            if fdet and w >= 40 and h >= 80:
                x0, y0 = max(0, int(x)), max(0, int(y))
                crop = frame[y0:min(H, int(y + h * 0.5)), x0:min(W, int(x + w))]
                if crop.size:
                    k = max(1.0, 320 / max(1, crop.shape[1]))
                    big = cv2.resize(crop, None, fx=k, fy=k) if k > 1 else crop
                    for fx, fy, fw, fh in fdet.detect(big):
                        found.append(grow((x0 + fx / k, y0 + fy / k, fw / k, fh / k), 1.6, W, H))
        if plates and c in VEHICLES:
            found += [grow(z, 1.4, W, H) for z in plate_zones(frame, b, tdet)]
    if fdet:
        found += [grow(f, 1.6, W, H) for f in fdet.detect(frame)]
    return [z for z in found if z]


def pixelate(frame, r):
    x0, y0, x1, y1 = r
    roi = frame[y0:y1, x0:x1]
    h, w = roi.shape[:2]
    if h < 2 or w < 2:
        return
    # gros pavés (3 sur la plus petite dimension) puis flou : illisible, même agrandi
    # (le flou est fait sur l'image réduite : coût négligeable même pour une grande zone en 4K)
    k = max(4, min(w, h) // 3)
    small = cv2.resize(roi, (max(2, w // k), max(2, h // k)), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (3, 3), 0)
    roi[:] = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


# ---------------------------------------------------------------- vidéo
def probe(src):
    out = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                          'stream=width,height,r_frame_rate,nb_frames:format=duration', '-of', 'json', src],
                         capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise RuntimeError('Vidéo illisible : ' + out.stderr.strip()[-200:])
    d = json.loads(out.stdout)
    st = d['streams'][0]
    n, dd = (st.get('r_frame_rate') or '25/1').split('/')
    fps = float(n) / float(dd or 1) if float(dd or 1) else 25.0
    if not (0 < fps < 121):
        fps = 25.0
    dur = float(d.get('format', {}).get('duration') or 0)
    total = int(st.get('nb_frames') or 0) or int(dur * fps)
    return int(st['width']), int(st['height']), fps, total


def run(src, dst, faces=True, plates=True, progress=None, every=2):
    W, H, fps, total = probe(src)
    yolox = Yolox(OBJ_MODEL) if (faces or plates) else None
    fdet = Faces(FACE_MODEL) if faces else None
    tdet = Texts(TEXT_MODEL) if plates else None
    tmp = dst + '.part.mp4'
    dec = subprocess.Popen(['ffmpeg', '-v', 'fatal'] + FF_THREADS + ['-i', src, '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=W * H * 3 * 2)
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}',
                            '-r', f'{fps:.3f}', '-i', '-', '-an', '-c:v', 'libx264', '-preset', PRESET,
                            '-crf', '23', '-pix_fmt', 'yuv420p', '-movflags', '+faststart'] + FF_THREADS + [tmp],
                           stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    size = W * H * 3
    from collections import deque
    pending = deque()          # images lues, pas encore écrites : (index, image)
    dets = deque()             # détections récentes : (index, zones)
    i, out, t0, last = 0, 0, time.time(), 0
    span = every * 1.5         # une image reçoit les détections faites à moins de 1,5 pas d'elle

    def emit(upto):
        nonlocal out, last
        while pending and pending[0][0] <= upto:
            j, fr = pending.popleft()
            for d, zs in dets:
                if abs(d - j) <= span:
                    for z in zs:
                        pixelate(fr, z)
            enc.stdin.write(fr.tobytes())
            out += 1
            if progress and (time.time() - last > 1):
                last = time.time()
                with open(progress, 'w') as f:
                    json.dump({'frame': out, 'total': total, 'pct': round(min(99.0, out / total * 100), 1) if total else None}, f)
        while dets and pending and dets[0][0] < pending[0][0] - span:
            dets.popleft()

    try:
        while True:
            buf = dec.stdout.read(size)
            if len(buf) < size:
                break
            frame = np.frombuffer(buf, np.uint8).reshape(H, W, 3).copy()
            pending.append((i, frame))
            if i % every == 0:
                dets.append((i, detect_zones(frame, yolox, fdet, tdet, faces, plates)))
                emit(i - span)     # tout ce qui précède a maintenant sa détection « d'après »
            i += 1
        emit(float('inf'))
    finally:
        try:
            enc.stdin.close()
        except Exception:
            pass
        dec.stdout.close()
        dec.wait()
        enc.wait()
    if enc.returncode != 0 or out == 0:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise RuntimeError('Encodage impossible (' + str(i) + ' images lues).')
    os.replace(tmp, dst)
    return {'frames': out, 'seconds': round(time.time() - t0, 1), 'width': W, 'height': H}


# ---------------------------------------------------------------- zones posées à la main
def zone_at(z, t):
    """Position d'une zone à l'instant t (coordonnées 0..1), interpolée entre ses points clés."""
    if t < z.get('t0', 0) or t > z.get('t1', 1e9):
        return None
    ks = sorted(z.get('keys') or [], key=lambda k: k['t'])
    if not ks:
        return None
    if t <= ks[0]['t']:
        k = ks[0]; return (k['x'], k['y'], k['w'], k['h'])
    for a, b in zip(ks, ks[1:]):
        if a['t'] <= t <= b['t']:
            f = (t - a['t']) / max(1e-6, b['t'] - a['t'])
            return tuple(a[c] + (b[c] - a[c]) * f for c in ('x', 'y', 'w', 'h'))
    k = ks[-1]; return (k['x'], k['y'], k['w'], k['h'])


def blur_shape(frame, r, ellipse):
    if not ellipse:
        pixelate(frame, r); return
    x0, y0, x1, y1 = r
    roi = frame[y0:y1, x0:x1]
    if roi.shape[0] < 2 or roi.shape[1] < 2:
        return
    keep = roi.copy()
    pixelate(frame, r)
    mask = np.zeros(roi.shape[:2], np.uint8)
    cv2.ellipse(mask, ((roi.shape[1] / 2, roi.shape[0] / 2), (roi.shape[1], roi.shape[0]), 0), 255, -1)
    roi[mask == 0] = keep[mask == 0]


def render_zones(src, dst, zones, progress=None):
    W, H, fps, total = probe(src)
    tmp = dst + '.part.mp4'
    dec = subprocess.Popen(['ffmpeg', '-v', 'fatal'] + FF_THREADS + ['-i', src, '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=W * H * 3 * 2)
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}',
                            '-r', f'{fps:.3f}', '-i', '-', '-an', '-c:v', 'libx264', '-preset', PRESET,
                            '-crf', '23', '-pix_fmt', 'yuv420p', '-movflags', '+faststart'] + FF_THREADS + [tmp],
                           stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    size, i, t0, last = W * H * 3, 0, time.time(), 0
    try:
        while True:
            buf = dec.stdout.read(size)
            if len(buf) < size:
                break
            frame = np.frombuffer(buf, np.uint8).reshape(H, W, 3).copy()
            t = i / fps
            for z in zones:
                b = zone_at(z, t)
                if b:
                    r = (max(0, int(b[0] * W)), max(0, int(b[1] * H)), min(W, int((b[0] + b[2]) * W)), min(H, int((b[1] + b[3]) * H)))
                    if r[2] > r[0] and r[3] > r[1]:
                        blur_shape(frame, r, z.get('shape') == 'ellipse')
            enc.stdin.write(frame.tobytes())
            i += 1
            if progress and (time.time() - last > 1):
                last = time.time()
                with open(progress, 'w') as f:
                    json.dump({'frame': i, 'total': total, 'pct': round(min(99.0, i / total * 100), 1) if total else None}, f)
    finally:
        try:
            enc.stdin.close()
        except Exception:
            pass
        dec.stdout.close(); dec.wait(); enc.wait()
    if enc.returncode != 0 or i == 0:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise RuntimeError('Encodage impossible (' + str(i) + ' images lues).')
    os.replace(tmp, dst)
    return {'frames': i, 'seconds': round(time.time() - t0, 1), 'width': W, 'height': H}


# ---------------------------------------------------------------- propositions pour l'éditeur
def iou(a, b):
    ax1, ay1, bx1, by1 = a[0] + a[2], a[1] + a[3], b[0] + b[2], b[1] + b[3]
    iw, ih = max(0, min(ax1, bx1) - max(a[0], b[0])), max(0, min(ay1, by1) - max(a[1], b[1]))
    inter = iw * ih
    return inter / max(1e-9, a[2] * a[3] + b[2] * b[3] - inter)


def propose(src, out, progress=None, rate=3.0):
    """Analyse 3 images par seconde et regroupe les détections en pistes (zones avec points clés)."""
    W, H, fps, total = probe(src)
    sw = min(W, 1920); sh = int(H * sw / W) // 2 * 2
    yolox, fdet, tdet = Yolox(OBJ_MODEL), Faces(FACE_MODEL), Texts(TEXT_MODEL)
    dec = subprocess.Popen(['ffmpeg', '-v', 'fatal'] + FF_THREADS + ['-i', src, '-vf', f'fps={rate},scale={sw}:{sh}', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = max(1, int((total / fps if fps else 0) * rate))
    tracks, k, size = [], 0, sw * sh * 3
    while True:
        buf = dec.stdout.read(size)
        if len(buf) < size:
            break
        frame = np.frombuffer(buf, np.uint8).reshape(sh, sw, 3).copy()
        t = k / rate
        found = []
        for c, sc, b in yolox.detect(frame):
            x, y, w, h = b
            if c == PERSON:
                found.append(('tete', grow((x, y - h * 0.04, w, h * 0.32), 1.25, sw, sh)))
            elif c in VEHICLES:
                found += [('plaque', grow(z, 1.3, sw, sh)) for z in plate_zones(frame, b, tdet)[-1:]]
        heads = [z for kind, z in found if kind == 'tete' and z]
        for f in fdet.detect(frame):
            g = grow(f, 1.5, sw, sh)
            # un visage déjà couvert par une zone de tête ne fait pas une piste de plus
            if g and not any(g[0] >= hd[0] - 4 and g[1] >= hd[1] - 4 and g[2] <= hd[2] + 4 and g[3] <= hd[3] + 4 for hd in heads):
                found.append(('visage', g))
        for kind, r in found:
            if not r:
                continue
            box = (r[0] / sw, r[1] / sh, (r[2] - r[0]) / sw, (r[3] - r[1]) / sh)
            best, bs = None, 0.1
            for tr in tracks:
                if tr['kind'] != kind or t - tr['last'] > 2.5 / rate:
                    continue
                lb = tr['keys'][-1]
                s_ = iou(box, (lb['x'], lb['y'], lb['w'], lb['h']))
                if s_ > bs:
                    best, bs = tr, s_
            key = {'t': round(t, 2), 'x': round(box[0], 4), 'y': round(box[1], 4), 'w': round(box[2], 4), 'h': round(box[3], 4)}
            if best and best['last'] != t:
                best['keys'].append(key); best['last'] = t
            else:
                tracks.append({'kind': kind, 'keys': [key], 'last': t})
        k += 1
        if progress:
            with open(progress, 'w') as f:
                json.dump({'pct': round(min(99.0, k / n * 100), 1)}, f)
    dec.stdout.close(); dec.wait()
    # recoller les morceaux d'une même piste (véhicule garé, personne manquée quelques images)
    tracks.sort(key=lambda tr: tr['keys'][0]['t'])
    merged = []
    for tr in tracks:
        tgt = None
        for m in merged:
            a, b = m['keys'][-1], tr['keys'][0]
            if m['kind'] == tr['kind'] and 0 <= b['t'] - a['t'] <= 3.0 and iou((a['x'], a['y'], a['w'], a['h']), (b['x'], b['y'], b['w'], b['h'])) > 0.25:
                tgt = m
        if tgt:
            tgt['keys'] += tr['keys']; tgt['last'] = tr['last']
        else:
            merged.append(tr)
    tracks = merged
    zones = []
    for i, tr in enumerate(tracks):
        ks = tr['keys']
        if len(ks) < 2 and tr['kind'] != 'plaque':
            continue          # vue une seule fois : probablement une fausse détection
        zones.append({'id': 'a' + str(i), 'label': tr['kind'], 'shape': 'rect' if tr['kind'] == 'plaque' else 'ellipse', 'auto': True,
                      't0': round(max(0, ks[0]['t'] - 0.4), 2), 't1': round(ks[-1]['t'] + 0.4, 2), 'keys': ks})
    with open(out, 'w') as f:
        json.dump({'zones': zones, 'duration': round(total / fps, 2) if fps else None}, f)
    return {'zones': len(zones)}


# ---------------------------------------------------------------- suivi d'une zone
def track(src, t, box, dur=10.0, step=0.2):
    """Suit une zone à partir de l'instant t (corrélation d'image) ; renvoie des points clés toutes les 0,2 s."""
    W, H, fps, total = probe(src)
    sw = min(W, 960); sh = int(H * sw / W) // 2 * 2
    dec = subprocess.Popen(['ffmpeg', '-v', 'fatal'] + FF_THREADS + ['-ss', f'{t:.3f}', '-i', src, '-t', f'{dur:.2f}', '-vf', f'scale={sw}:{sh}',
                            '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    size = sw * sh
    x, y, w, h = box[0] * sw, box[1] * sh, max(8, box[2] * sw), max(8, box[3] * sh)
    keys, tpl, k, lost, nextk = [], None, 0, None, step
    try:
        while True:
            buf = dec.stdout.read(size)
            if len(buf) < size:
                break
            g = np.frombuffer(buf, np.uint8).reshape(sh, sw)
            tt = k / fps
            if tpl is None:
                x0, y0 = int(max(0, x)), int(max(0, y))
                tpl = g[y0:y0 + int(h), x0:x0 + int(w)].astype(np.float32)
                if tpl.shape[0] < 4 or tpl.shape[1] < 4:
                    break
            else:
                mx, my = w * 0.9 + 8, h * 0.9 + 8
                sx0, sy0 = int(max(0, x - mx)), int(max(0, y - my))
                sx1, sy1 = int(min(sw, x + w + mx)), int(min(sh, y + h + my))
                area = g[sy0:sy1, sx0:sx1].astype(np.float32)
                if area.shape[0] <= tpl.shape[0] or area.shape[1] <= tpl.shape[1]:
                    lost = round(t + tt, 2); break
                res = cv2.matchTemplate(area, tpl, cv2.TM_CCOEFF_NORMED)
                _, score, _, loc = cv2.minMaxLoc(res)
                if score < 0.4:
                    lost = round(t + tt, 2); break
                x, y = sx0 + loc[0], sy0 + loc[1]
                if score > 0.65:          # le modèle évolue doucement (la personne tourne la tête…)
                    cur = g[int(y):int(y) + tpl.shape[0], int(x):int(x) + tpl.shape[1]].astype(np.float32)
                    if cur.shape == tpl.shape:
                        tpl = tpl * 0.85 + cur * 0.15
            if tt + 1e-6 >= nextk or k == 0:
                keys.append({'t': round(t + tt, 2), 'x': round(x / sw, 4), 'y': round(y / sh, 4), 'w': round(w / sw, 4), 'h': round(h / sh, 4)})
                if k:
                    nextk += step
            k += 1
    finally:
        dec.stdout.close(); dec.wait()
    return {'keys': keys, 'lost': lost}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('dst', nargs='?')
    ap.add_argument('--no-faces', action='store_true'); ap.add_argument('--no-plates', action='store_true')
    ap.add_argument('--progress'); ap.add_argument('--zones'); ap.add_argument('--detect'); ap.add_argument('--track')
    a = ap.parse_args()
    try:
        if a.track:
            t, x, y, w, h = [float(v) for v in a.track.split(',')]
            print(json.dumps(track(a.src, t, (x, y, w, h))))
        elif a.detect:
            print(json.dumps(propose(a.src, a.detect, a.progress)))
        elif a.zones:
            with open(a.zones) as f:
                zones = json.load(f).get('zones', [])
            print(json.dumps(render_zones(a.src, a.dst, zones, a.progress)))
        else:
            print(json.dumps(run(a.src, a.dst, not a.no_faces, not a.no_plates, a.progress)))
    except Exception as e:
        print('erreur : ' + str(e), file=sys.stderr)
        sys.exit(1)
