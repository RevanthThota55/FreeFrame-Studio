"""Studio polish for voiceovers (cloned/TTS or recorded), fully offline with ffmpeg.

  python pipeline/voice_polish.py in.wav out.wav [--preset ad|narration|podcast] [--lufs -16]

Chain (in order):
  1. soxr resample to 48 kHz (TTS is 24 kHz; linear interpolation dulls and aliases it)
  2. de-click, high-pass 75 Hz
  3. tone: cut mud (~280 Hz), add presence (~3.2 kHz), de-ess, regenerate "air" above the
     TTS bandwidth with an exciter + gentle high shelf
  4. two-stage compression (smooth levelling, then fast peak control)
  5. a touch of small-room ambience from a synthetic impulse response (so it doesn't sound pasted on)
  6. loudness to a VO stem target (default -16 LUFS; the final mix is mastered to -14) + true-peak limit
"""
import argparse
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
IR = ROOT / "work" / "_studio" / "room_ir.wav"

PRESETS = {
    # punchy, bright, close: ads, promos, hype
    "ad": dict(mud=-2.5, presence=2.4, air=1.6, exciter=1.3, deess=0.40, comp="-22dB:ratio=3.2", room=0.10),
    # warmer, less squash, a little more space: explainers, stories
    "narration": dict(mud=-1.8, presence=1.6, air=1.0, exciter=0.8, deess=0.30, comp="-24dB:ratio=2.4", room=0.14),
    # recorded speech: denoise first, no added room
    "podcast": dict(mud=-2.0, presence=1.8, air=0.8, exciter=0.6, deess=0.35, comp="-24dB:ratio=2.8", room=0.0, denoise=True),
}


def make_ir(path=IR, sr=48000, dur=0.42, seed=7):
    """Small, slightly damped room: a few early reflections + an exponentially decaying noise tail."""
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    n = int(sr * dur)
    t = np.arange(n) / sr
    tail = rng.standard_normal(n) * np.exp(-t / 0.075)
    # darken the tail over time (air absorbs highs): one-pole low-pass with a falling cutoff
    y, out = 0.0, np.zeros(n)
    for i in range(n):
        a = 0.35 + 0.6 * min(t[i] / dur, 1.0)
        y = a * y + (1 - a) * tail[i]
        out[i] = y
    ir = out * 0.6
    for d, g in ((0.0, 1.0), (0.011, 0.45), (0.017, 0.32), (0.026, 0.22), (0.037, 0.15)):
        ir[int(d * sr)] += g
    ir /= np.abs(ir).max()
    sf.write(path, ir.astype(np.float32), sr)
    return path


def polish(src, dst, preset="ad", lufs=-16.0):
    p = PRESETS[preset]
    pre = ["aresample=48000:resampler=soxr:precision=28", "aformat=channel_layouts=mono", "adeclick"]
    if p.get("denoise"):
        pre.append("afftdn=nf=-30:tn=1")
    tone = [
        "highpass=f=75:poles=2",
        f"equalizer=f=280:t=q:w=1.1:g={p['mud']}",
        f"equalizer=f=3200:t=q:w=1.0:g={p['presence']}",
        f"deesser=i={p['deess']}:m=0.5:f=0.5",
        f"aexciter=amount={p['exciter']}:drive=6:freq=6500:blend=0",
        f"highshelf=f=10000:g={p['air']}",
        f"acompressor=threshold={p['comp']}:attack=4:release=90:makeup=2",
        "acompressor=threshold=-9dB:ratio=6:attack=1:release=40",
    ]
    post = [f"loudnorm=I={lufs}:TP=-2:LRA=7", "alimiter=limit=0.84:level=false"]
    if p["room"] > 0:
        make_ir()
        fc = (f"[0:a]{','.join(pre + tone)},asplit=2[dry][wet];"
              f"[wet][1:a]afir=dry=0:wet=1:length=1[rv];"
              f"[dry][rv]amix=inputs=2:weights='1 {p['room']}':normalize=0,{','.join(post)}[out]")
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-i", str(IR), "-filter_complex", fc, "-map", "[out]"]
    else:
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", ",".join(pre + tone + post)]
    cmd += ["-ar", "48000", "-c:a", "pcm_s24le", str(dst)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-2000:])
    return dst


def resample_48k(src, dst):
    """High-quality resample of a TTS take to 48 kHz mono (use instead of numpy interpolation)."""
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", "aresample=48000:resampler=soxr:precision=28",
                    "-ac", "1", "-c:a", "pcm_f32le", str(dst)], check=True)
    return dst


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--preset", default="ad", choices=list(PRESETS))
    ap.add_argument("--lufs", type=float, default=-16.0)
    a = ap.parse_args()
    print("wrote", polish(a.src, a.dst, a.preset, a.lufs))
