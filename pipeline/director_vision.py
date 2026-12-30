"""Local visual signals. No face crops, embeddings or identity information are stored."""
import hashlib
import json
import time
from pathlib import Path

import cv2
import numpy as np

import footage

HOME = footage.ROOT / 'work' / 'director'
MODEL = footage.ROOT / 'models/opencv/face_detection_yunet_2023mar.onnx'


class Faces:
    def __init__(self):
        cv2.setNumThreads(1)
        self.net = cv2.FaceDetectorYN.create(str(MODEL), '', (320, 320), score_threshold=.72)

    def __call__(self, bgr):
        h, w = bgr.shape[:2]
        self.net.setInputSize((w, h))
        _, faces = self.net.detect(bgr)
        if faces is None:
            return []
        return [[round(float(a/b), 4) for a, b in zip(row[:4], (w, h, w, h))]
                for row in faces]


def signature(im):
    # Coarse spatial colour plus luminance structure. Not a semantic embedding.
    small = cv2.resize(im, (5, 5), interpolation=cv2.INTER_AREA)
    return (small.astype(float).flatten()/255).round(3).tolist()


def read_rows(lib=footage.LIB):
    with (lib/'library.jsonl').open(encoding='utf8') as f:
        return [row for row in map(json.loads, f) if row.get('samples') and row.get('moments')]


def features(row, lib, faces):
    samples = row['samples']
    wanted = set()
    for m in row['moments']:
        t = (m['start']+m['end'])/2
        k = min(range(len(samples)), key=lambda i: abs(samples[i]['t']-t))
        wanted.update(range(max(0, k-1), min(k+2, len(samples))))
    out = []
    for i in sorted(wanted):
        s = samples[i]
        im = cv2.imdecode(np.frombuffer((lib/s['url']).read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        if im is None:
            raise ValueError(f"Unreadable sample for #{row['num']}")
        # footage.enrich has already applied both rotations to the sample URL.
        h, w = im.shape[:2]
        im = cv2.resize(im, (round(320*w/max(w,h)), round(320*h/max(w,h))))
        gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        boxes = faces(im)
        out.append(dict(t=s['t'], face=max((b[2] for b in boxes), default=0),
                        brightness=round(float(gray.mean()/255), 3),
                        clipped=round(float(np.mean(gray>=250)), 4),
                        detail=round(float(cv2.Laplacian(gray, cv2.CV_32F).var()), 2),
                        signature=signature(im)))
    return out


def scan(lib=footage.LIB, home=HOME):
    start = time.perf_counter()
    path = home/'signals.json'
    old = footage.load(path, {})
    faces = Faces()
    result = {}
    fresh = 0
    for row in read_rows(lib):
        key = row['id']
        fingerprint = hashlib.sha256(json.dumps([3, row['turn'], row['moments'],
            [s['url'] for s in row['samples']]], sort_keys=True).encode()).hexdigest()
        cached = old.get(key, {})
        if cached.get('fingerprint') != fingerprint:
            cached = dict(fingerprint=fingerprint, frames=features(row, lib, faces))
            fresh += 1
        result[key] = cached
    if result != old:
        footage.write(path, result)
    print(len(result), 'assets,', sum(len(r['frames']) for r in result.values()),
          'frames,', fresh, 'new,', round(time.perf_counter()-start, 2), 'seconds', path)


if __name__ == '__main__':
    footage.lower_priority()
    scan()
