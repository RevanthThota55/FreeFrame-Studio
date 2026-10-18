"""Shared paths and helpers for the offline video pipeline."""
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
FONTS = ROOT / "fonts"
WORK = ROOT / "work"
OUTPUT = ROOT / "output"
VOICES = ROOT / "voices"
ENVS = ROOT / "envs"

# Keep every model download inside the project folder (one-time download, then fully offline).
os.environ.setdefault("HF_HOME", str(MODELS / "hf"))

# faster-whisper (CTranslate2) needs cuBLAS/cuDNN DLLs; reuse the ones bundled with PyTorch.
if os.name == "nt":
    import importlib.util
    _spec = importlib.util.find_spec("torch")
    if _spec and _spec.origin:
        _torch_lib = Path(_spec.origin).parent / "lib"
        if _torch_lib.exists():
            os.add_dll_directory(str(_torch_lib))
            os.environ["PATH"] = str(_torch_lib) + os.pathsep + os.environ.get("PATH", "")

FORMATS = {
    "reel": (1080, 1920),      # Instagram Reels / YouTube Shorts / TikTok
    "youtube": (1920, 1080),   # YouTube long-form / podcast
    "square": (1080, 1080),
}

# Caption fonts per language (files live in fonts/, passed to libass via fontsdir).
LANG_FONTS = {
    "en": "Montserrat Black",
    "hi": "Noto Sans Devanagari Black",
    "te": "Noto Sans Telugu Black",
}


def run(cmd, quiet=True):
    """Run a command, raising with the tail of stderr on failure."""
    cmd = [str(c) for c in cmd]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(cmd[:6])} ...\n{p.stderr[-3000:]}")
    if not quiet:
        print(p.stdout)
    return p.stdout


def probe(path):
    out = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path])
    info = json.loads(out)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    fps = 30.0
    if v and v.get("avg_frame_rate", "0/0") != "0/0":
        n, d = v["avg_frame_rate"].split("/")
        fps = float(n) / float(d)
    return {
        "duration": float(info["format"]["duration"]),
        "width": int(v["width"]) if v else 0,
        "height": int(v["height"]) if v else 0,
        "fps": fps,
        "has_audio": a is not None,
    }


def job_dir(video_path):
    """work/<video-stem>/ holds transcript, face track, edit plan for one source video."""
    d = WORK / Path(video_path).stem
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(obj, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def fmt_ts(t):
    m, s = divmod(max(t, 0), 60)
    h, m = divmod(int(m), 60)
    return f"{h:d}:{m:02d}:{s:05.2f}" if h else f"{m:02d}:{s:05.2f}"
