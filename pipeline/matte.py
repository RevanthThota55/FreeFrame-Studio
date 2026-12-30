"""Person matte for "text behind the speaker" shots.

MODNet portrait matting (Apache-2.0) as ONNX on CPU, ~0.2 s per 1080x1920 frame. The ~25 MB model
(Xenova/modnet on Hugging Face) is fetched into models/hf on first use; after that it runs offline.
"""
import subprocess

import numpy as np

_SESS = None


def session():
    global _SESS
    if _SESS is None:
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        _SESS = ort.InferenceSession(hf_hub_download("Xenova/modnet", "onnx/model.onnx"),
                                     providers=["CPUExecutionProvider"])
    return _SESS


def matte(rgb):
    """HxWx3 uint8 RGB frame -> HxW float32 alpha (1 = person)."""
    import cv2
    H, W = rgb.shape[:2]
    s = 512 / min(H, W)  # MODNet works at a 512 px short edge, sides divisible by 32
    h, w = max(32, round(H * s / 32) * 32), max(32, round(W * s / 32) * 32)
    x = cv2.resize(rgb, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 127.5 - 1
    sess = session()
    m = sess.run(None, {sess.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0][0, 0]
    return cv2.resize(m, (W, H), interpolation=cv2.INTER_LINEAR)


def render_matte(concat_list, t0, dur, W, H, fps, out):
    """Grayscale matte video (ffv1) of the joined timeline from t0 to t0+dur (output seconds)."""
    reader = subprocess.Popen(["ffmpeg", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_list),
                               "-ss", f"{t0:.3f}", "-t", f"{dur:.3f}", "-an", "-vf", f"fps={fps}",
                               "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    writer = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "gray",
                               "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "ffv1", str(out)],
                              stdin=subprocess.PIPE)
    prev, n, size = None, 0, W * H * 3
    while len(buf := reader.stdout.read(size)) == size:
        m = np.clip((matte(np.frombuffer(buf, np.uint8).reshape(H, W, 3)) - 0.06) / 0.88, 0, 1)  # drop haze
        if prev is not None:
            m = 0.7 * m + 0.3 * prev  # light temporal smoothing against edge flicker
        prev = m
        writer.stdin.write((m * 255 + 0.5).astype(np.uint8).tobytes())
        n += 1
    reader.wait()
    writer.stdin.close()
    if writer.wait() != 0 or n == 0:
        raise RuntimeError(f"matte failed for {t0:.2f}-{t0 + dur:.2f}s ({n} frames)")
    return n
