"""Face tracking for auto-reframing landscape footage into vertical (9:16) crops.

Samples frames, detects the largest face with OpenCV YuNet, and stores normalized face
centers. render.py turns these into one steady crop window per edit segment (each cut
re-centers on the speaker, which is how good reels look; no jittery per-frame panning).
"""
import argparse
import statistics

import cv2

from common import MODELS, job_dir, load_json, save_json

YUNET = MODELS / "opencv" / "face_detection_yunet_2023mar.onnx"


def track_faces(video, sample_fps=4.0, max_side=640):
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    scale = max_side / max(W, H)
    sw, sh = int(W * scale), int(H * scale)
    det = cv2.FaceDetectorYN.create(str(YUNET), "", (sw, sh), score_threshold=0.6)
    step = max(1, round(fps / sample_fps))
    points, idx = [], 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if idx % step == 0:
            ok, frame = cap.retrieve()
            if ok:
                small = cv2.resize(frame, (sw, sh))
                _, faces = det.detect(small)
                if faces is not None and len(faces):
                    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])[:4]
                    points.append({"t": round(idx / fps, 3), "cx": round(float(x + w / 2) / sw, 4),
                                   "cy": round(float(y + h / 2) / sh, 4), "fw": round(float(w) / sw, 4)})
        idx += 1
    cap.release()
    data = {"width": W, "height": H, "points": points}
    save_json(data, job_dir(video) / "faces.json")
    print(f"face samples: {len(points)} over {idx / fps:.1f}s")
    return data


def load_or_track(video):
    p = job_dir(video) / "faces.json"
    return load_json(p) if p.exists() else track_faces(video)


def face_center(track, start, end, fallback=(0.5, 0.4)):
    """Median face center within [start, end]; nearest sample if none inside; else fallback."""
    pts = track["points"]
    inside = [p for p in pts if start <= p["t"] <= end]
    if not inside and pts:
        mid = (start + end) / 2
        inside = sorted(pts, key=lambda p: abs(p["t"] - mid))[:3]
    if not inside:
        return fallback
    return statistics.median(p["cx"] for p in inside), statistics.median(p["cy"] for p in inside)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    track_faces(ap.parse_args().video)
