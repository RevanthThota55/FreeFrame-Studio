"""Build a first-cut edit plan automatically from the word-level transcript.

- removes silences/dead air (gaps longer than --max-gap)
- removes filler words (um/uh, Hindi/Telugu hesitations)
- optional --range to restrict to a highlight window (for reels)

The plan is a starting point: Claude (the editor) then reads transcript.md and refines
edit.json: drops retakes and rambles, picks highlights, adds hooks/callouts/B-roll.
"""
import argparse
from pathlib import Path

from common import job_dir, load_json, save_json

FILLERS = {
    "en": {"um", "uh", "uhm", "umm", "erm", "er", "ah", "hmm", "mm"},
    "hi": {"उम", "उम्म", "अं", "अह", "हम्म", "आं", "um", "uh"},
    "te": {"అం", "అహ్", "హ్మ్", "ఉమ్", "um", "uh"},
}


def clean(w):
    return w.lower().strip(".,!?;:\"'।…-")


def build_segments(words, lang, max_gap=0.45, pad_in=0.06, pad_out=0.14, rng=None, min_len=0.25):
    fill = FILLERS.get(lang, set())
    kept = [w for w in words if clean(w["w"]) not in fill]
    if rng:
        kept = [w for w in kept if w["s"] >= rng[0] and w["e"] <= rng[1]]
    segs = []
    for w in kept:
        if segs and w["s"] - segs[-1]["e"] <= max_gap:
            segs[-1]["e"] = w["e"]
        else:
            segs.append({"s": w["s"], "e": w["e"]})
    out = []
    for i, s in enumerate(segs):
        start = max(s["s"] - pad_in, out[-1]["e"] if out else 0)
        end = s["e"] + pad_out
        if i + 1 < len(segs):
            end = min(end, segs[i + 1]["s"] - pad_in)
        if end - start >= min_len:
            out.append({"s": round(start, 3), "e": round(end, 3)})
    return out


def make_plan(video, fmt="reel", rng=None, max_gap=0.45, style=None, out=None):
    jd = job_dir(video)
    tr = load_json(jd / "transcript.json")
    lang = tr["lang"]
    segs = build_segments(tr["words"], lang, max_gap=max_gap, rng=rng)
    removed = tr["duration"] - sum(s["e"] - s["s"] for s in segs)
    plan = {
        "source": str(Path(video).resolve()),
        "format": fmt,
        "lang": lang,
        "output": out or f"output/{Path(video).stem}_{fmt}.mp4",
        "fps": 30,
        "segments": segs,
        "auto_zoom": True,
        "captions": {"enabled": True, "style": style or ("bold_pop" if fmt == "reel" else "clean")},
        "overlays": [],
        "broll": [],
        "sfx": [],
        "progress_bar": fmt == "reel",
        "music": None,
        "audio": {"enhance": True, "lufs": -14},
    }
    name = f"edit_{fmt}.json" if not rng else f"edit_{fmt}_{int(rng[0])}-{int(rng[1])}.json"
    save_json(plan, jd / name)
    print(f"{len(segs)} segments, removed {removed:.1f}s of silence/fillers -> {jd / name}")
    return jd / name


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--format", default="reel", choices=["reel", "youtube", "square"])
    ap.add_argument("--range", nargs=2, type=float, metavar=("START", "END"))
    ap.add_argument("--max-gap", type=float, default=0.45)
    ap.add_argument("--style")
    a = ap.parse_args()
    make_plan(a.video, a.format, a.range, a.max_gap, a.style)
