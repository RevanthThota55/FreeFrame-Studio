"""Your cloned voice, fully offline.

  enroll : turn a recording of you into a clean reference clip per language
  say    : generate speech in your voice (English/Hindi -> Chatterbox, Telugu -> IndicF5)

Voice profile layout: voices/<name>/ref_<lang>.wav + ref_<lang>.txt (transcript of the clip).
Only clone voices you own or have explicit permission to use.
"""
import argparse
import json
import os
import subprocess
from pathlib import Path

from common import ENVS, ROOT, VOICES, WORK, probe, run

ENGINE = {"en": "chatterbox", "hi": "chatterbox", "te": "indicf5"}
WORKER = {
    "chatterbox": (ENVS / "tts" / "Scripts" / "python.exe", ROOT / "pipeline" / "tts_workers" / "chatterbox_worker.py"),
    "indicf5": (ENVS / "indicf5" / "Scripts" / "python.exe", ROOT / "pipeline" / "tts_workers" / "indicf5_worker.py"),
}


def enroll(name, file, lang, start=None, length=12.0):
    """Cut a clean 8-15 s clip (24 kHz mono, de-noised, normalised) and transcribe it."""
    d = VOICES / name
    d.mkdir(parents=True, exist_ok=True)
    ref = d / f"ref_{lang}.wav"
    dur = probe(file)["duration"]
    ss = start if start is not None else min(2.0, max(dur - length, 0))
    run(["ffmpeg", "-y", "-ss", f"{ss}", "-i", file, "-t", f"{min(length, dur)}", "-vn", "-ac", "1", "-ar", "24000",
         "-af", "highpass=f=70,afftdn=nf=-30,loudnorm=I=-18:TP=-2,silenceremove=start_periods=1:start_threshold=-45dB",
         ref])
    from faster_whisper import WhisperModel
    from transcribe import MODEL_FOR_LANG
    from common import MODELS
    model_name = MODEL_FOR_LANG[lang] if Path(MODEL_FOR_LANG[lang]).exists() or lang != "te" else "large-v3"
    m = WhisperModel(model_name, device="cuda", compute_type="float16", download_root=str(MODELS / "whisper"))
    segs, _ = m.transcribe(str(ref), language=lang, beam_size=5)
    text = " ".join(s.text.strip() for s in segs)
    (d / f"ref_{lang}.txt").write_text(text, encoding="utf-8")
    print(f"Enrolled {name} [{lang}] -> {ref}\nTranscript (fix it by hand if wrong, IndicF5 depends on it):\n  {text}")


def pick_ref(name, lang):
    d = VOICES / name
    # IndicF5 sizes its output from the UTF-8 byte ratio ref_text:gen_text. An English reference
    # (1 byte/char) for Telugu text (3 bytes/char) makes it plan ~3x too long and it fills the start
    # with leaked reference-language babble, so prefer an Indic-script reference for Indic output.
    order = (lang, "hi", "te", "en") if lang in ("te", "hi") else (lang, "en", "hi", "te")
    for l in order:
        if (d / f"ref_{l}.wav").exists():
            return d / f"ref_{l}.wav", l
    raise FileNotFoundError(f"No reference clip for voice '{name}'. Run: voice.py enroll --name {name} ...")


def say(name, lang, text, out, exaggeration=0.5, cfg_weight=0.5, speed=1.0, polish="ad"):
    """text may be one string, or a list of strings -> out_01.wav, out_02.wav ... (one model load)."""
    engine = ENGINE[lang]
    ref, ref_lang = pick_ref(name, lang)
    if engine == "indicf5" and ref_lang != "te":
        print("Note: no Telugu reference clip; using", ref_lang, "clip (enroll a Telugu clip for best accent).")
    out = Path(out).resolve()
    if isinstance(text, str):
        items = [{"text": text, "lang": lang, "out": str(out)}]
    else:
        items = [{"text": t, "lang": lang, "out": str(out.with_name(f"{out.stem}_{i:02d}{out.suffix}"))}
                 for i, t in enumerate(text, 1)]
    job = {"ref": str(ref), "items": items,
           "exaggeration": exaggeration, "speed": speed,
           # Reference in a different language than the output -> cfg 0 avoids accent bleed (Chatterbox docs).
           "cfg_weight": cfg_weight if ref_lang == lang else 0.0}
    if engine == "indicf5":
        job["ref_text"] = (ref.with_suffix(".txt")).read_text(encoding="utf-8")
    WORK.mkdir(exist_ok=True)
    job_path = WORK / "tts_job.json"
    job_path.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    py, script = WORKER[engine]
    env = {**os.environ, "HF_HOME": str(ROOT / "models" / "hf"), "PYTHONIOENCODING": "utf-8"}
    p = subprocess.run([str(py), str(script), str(job_path)], env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-3000:])
    if engine == "indicf5":
        for it in items:
            trim_leading_leak(it["out"], it["text"], lang)
    if polish:
        # Studio chain (soxr 48 kHz, EQ, de-ess, air, compression, room, -16 LUFS); raw take kept as *_raw.wav
        from voice_polish import polish as _polish
        for it in items:
            o = Path(it["out"])
            raw = o.with_name(f"{o.stem}_raw{o.suffix}")
            o.replace(raw)
            _polish(raw, o, preset=polish)
    print(f"Saved {out}")
    return out


def trim_leading_leak(wav, text, lang):
    """Cut anything before the script's first words (IndicF5 sometimes starts with reference babble)."""
    import difflib
    import soundfile as sf
    from faster_whisper import WhisperModel
    from common import MODELS
    from transcribe import MODEL_FOR_LANG
    model_name = MODEL_FOR_LANG.get(lang, "large-v3")
    if not Path(model_name).exists() and lang == "te":
        model_name = "large-v3"
    m = WhisperModel(model_name, device="cuda", compute_type="float16", download_root=str(MODELS / "whisper"))
    segs, _ = m.transcribe(str(wav), language=lang, word_timestamps=True, beam_size=5)
    heard = [w for s in segs for w in (s.words or [])][:12]
    norm = lambda s: "".join(ch for ch in s if ch.isalnum())
    first = [norm(w) for w in text.split()[:2]]
    for i, w in enumerate(heard[:8]):
        if difflib.SequenceMatcher(None, norm(w.word), first[0]).ratio() >= 0.6:
            if i > 0 and w.start > 0.25:
                data, sr = sf.read(wav)
                cut = max(int((w.start - 0.08) * sr), 0)
                sf.write(wav, data[cut:], sr)
                print(f"  trimmed {w.start - 0.08:.2f}s of leading leak ({' '.join(x.word for x in heard[:i])})")
            return
    print("  warning: couldn't find the script's first word in the output; listen to check the start")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("enroll")
    e.add_argument("--name", required=True)
    e.add_argument("--file", required=True, help="a recording/video of you talking (clean audio, no music)")
    e.add_argument("--lang", required=True, choices=["en", "hi", "te"])
    e.add_argument("--start", type=float)
    e.add_argument("--length", type=float, default=12.0)
    s = sub.add_parser("say")
    s.add_argument("--name", required=True)
    s.add_argument("--lang", required=True, choices=["en", "hi", "te"])
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--text")
    g.add_argument("--script", help="UTF-8 text file")
    s.add_argument("--out", required=True)
    s.add_argument("--exaggeration", type=float, default=0.5, help="Chatterbox emotion 0.25-1.0")
    s.add_argument("--speed", type=float, default=1.0, help="IndicF5 pace, e.g. 0.9 slower / 1.1 faster")
    s.add_argument("--lines", action="store_true", help="with --script: one output file per non-empty line")
    s.add_argument("--polish", default="ad", choices=["ad", "narration", "podcast", "none"],
                   help="studio polish preset applied to the output (default ad; none = raw TTS)")
    a = ap.parse_args()
    if a.cmd == "enroll":
        enroll(a.name, a.file, a.lang, a.start, a.length)
    else:
        text = a.text or Path(a.script).read_text(encoding="utf-8")
        if a.lines:
            text = [l.strip() for l in text.splitlines() if l.strip()]
        say(a.name, a.lang, text, a.out, a.exaggeration, speed=a.speed, polish=None if a.polish == "none" else a.polish)
