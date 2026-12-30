"""Speech-to-text with word timestamps (faster-whisper on the GPU).

English / Hindi -> Whisper large-v3.
Telugu          -> AI4Bharat-community fine-tune (vasista22/whisper-telugu-large-v2), converted
                   to CTranslate2 by setup.ps1, because vanilla Whisper is poor at Telugu.
"""
import argparse
from pathlib import Path

from common import MODELS, fmt_ts, job_dir, run, save_json

MODEL_FOR_LANG = {
    "en": "large-v3",
    "hi": "large-v3",
    "te": str(MODELS / "whisper-telugu-ct2"),
}


def extract_audio(video, out_wav):
    run(["ffmpeg", "-y", "-i", video, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", out_wav])


def pause_windows(wav, max_len=6.0, min_len=1.0):
    """Split speech into ~max_len windows at natural pauses (silero VAD).

    The Telugu fine-tune silently drops the last 1-2 s of any window longer than ~7 s (tested:
    8 s and 10 s windows lose their final words; 4-6 s windows are complete). Windows are cut at
    pauses so words are never split, and slivers < min_len are merged (tiny windows hallucinate).
    """
    from faster_whisper.audio import decode_audio
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    audio = decode_audio(str(wav), sampling_rate=16000)
    spans = get_speech_timestamps(audio, VadOptions(min_silence_duration_ms=120, speech_pad_ms=80))
    spans = [(s["start"] / 16000, s["end"] / 16000) for s in spans]
    windows = []
    for s, e in spans:
        while e - s > max_len:  # one very long breath: hard split as a last resort
            windows.append([s, s + max_len])
            s += max_len
        if windows and (e - windows[-1][0] <= max_len or (e - s < min_len and e - windows[-1][0] <= max_len + 1)):
            windows[-1][1] = e
        else:
            windows.append([s, e])
    if len(windows) > 1 and windows[-1][1] - windows[-1][0] < min_len:
        windows[-2][1] = windows.pop()[1]
    return [round(t, 3) for w in windows for t in w]


def transcribe(video, lang="en", model_name=None, prompt=None):
    from faster_whisper import WhisperModel

    jd = job_dir(video)
    wav = jd / "audio16k.wav"
    extract_audio(video, wav)

    model_name = model_name or MODEL_FOR_LANG.get(lang, "large-v3")
    if lang == "te" and not Path(model_name).exists():
        print("Telugu model not converted yet; falling back to large-v3 (run setup.ps1 for better Telugu).")
        model_name = "large-v3"
    model = WhisperModel(model_name, device="cuda", compute_type="float16",
                         download_root=str(MODELS / "whisper"))
    opts = dict(language=lang, word_timestamps=True, beam_size=5, initial_prompt=prompt,
                condition_on_previous_text=False)
    if lang in ("te", "hi"):
        opts["clip_timestamps"] = pause_windows(wav)
    else:
        opts.update(vad_filter=True, vad_parameters={"min_silence_duration_ms": 300})
    segments, info = model.transcribe(str(wav), **opts)

    words, segs = [], []
    for seg in segments:
        sw = []
        for w in seg.words or []:
            text = w.word.strip()
            if not text:
                continue
            if sw and len(text) > 1 and text[0] == "-":  # "retention" + "-focused": one hyphenated word
                sw[-1].update(w=sw[-1]["w"] + text, e=round(w.end, 3), p=min(sw[-1]["p"], round(w.probability, 3)))
                continue
            sw.append({"w": text, "s": round(w.start, 3), "e": round(w.end, 3), "p": round(w.probability, 3)})
        if not sw:
            continue
        # Window tails make Whisper hallucinate (e.g. 12 words in 0.1 s). Real speech can't do that.
        span = sw[-1]["e"] - sw[0]["s"]
        if span < 0.3 or len(sw) / max(span, 1e-3) > 7:
            print(f"  dropped hallucinated segment at {fmt_ts(sw[0]['s'])}: {seg.text.strip()[:40]}")
            continue
        segs.append({"id": len(segs), "s": sw[0]["s"], "e": sw[-1]["e"], "text": seg.text.strip(),
                     "w0": len(words), "w1": len(words) + len(sw)})
        words.extend(sw)
        print(f"[{fmt_ts(sw[0]['s'])}] {seg.text.strip()}")

    data = {"source": str(Path(video).resolve()), "lang": lang, "duration": info.duration,
            "segments": segs, "words": words}
    save_json(data, jd / "transcript.json")
    write_readable(data, jd / "transcript.md")
    return data


def write_readable(data, path):
    """Compact, timestamped transcript the editor (Claude) reads to plan cuts and highlights."""
    lines = [f"# Transcript ({data['lang']}, {fmt_ts(data['duration'])})", "",
             "Format: [segment id] start -> end | text   (gaps > 1s marked)", ""]
    prev_end = 0.0
    for s in data["segments"]:
        gap = s["s"] - prev_end
        if gap > 1.0:
            lines.append(f"    ... {gap:.1f}s pause ...")
        lines.append(f"[{s['id']}] {fmt_ts(s['s'])} -> {fmt_ts(s['e'])} | {s['text']}")
        prev_end = s["e"]
    Path(path).write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--lang", default="en", choices=["en", "hi", "te"])
    ap.add_argument("--model")
    ap.add_argument("--prompt", help="names / jargon to bias spelling, e.g. 'ComfyUI, Revanth'")
    a = ap.parse_args()
    transcribe(a.video, a.lang, a.model, a.prompt)
