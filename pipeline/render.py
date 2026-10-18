"""Render an edit plan (edit.json) into a finished, upload-ready video.

Pass 1: every kept segment is cut frame-accurately from the source, reframed (face-centred
        crop for 9:16), zoomed (jump-cut punch-ins / slow push-ins) and encoded with NVENC.
Pass 2: segments are joined, then captions + motion graphics (ASS), B-roll, voice clean-up,
        loudness normalisation, ducked background music and SFX are applied in one GPU encode.

Edit plan schema (all times in seconds; "src" = source-video time, "t" = output time):
{
  "source": "input/talk.mp4", "format": "reel" | "youtube" | "square", "lang": "en" | "hi" | "te",
  "output": "output/talk_reel.mp4", "fps": 30,
  "segments": [{"s": 12.4, "e": 19.8, "zoom": 1.0, "push": false}],
  "auto_zoom": true,                    # alternate 1.0x / 1.15x on consecutive jump cuts
  "captions": {"enabled": true, "style": "bold_pop"},
  "overlays": [
    {"type": "hook", "text": "Stop editing like this", "t": 0, "d": 2.5},
    {"type": "callout", "text": "FREE", "src": 15.2, "d": 1.0, "color": "green"},
    {"type": "lower_third", "title": "Revanth", "subtitle": "Creator", "t": 1.0, "d": 4},
    {"type": "cta", "text": "Follow for part 2", "t": -2.5, "d": 2.5}
  ],
  "broll": [{"file": "broll/gpu.jpg", "src": 30.0, "d": 2.5}],
  "sfx": [{"file": "sfx/whoosh.wav", "t": 0, "volume": 0.6}],
  "progress_bar": true,
  "motion": {"drift": 0.06, "punch": 0.10, "grade": true, "auto_sfx": true},   # defaults per format; false = static
  "music": {"file": "music/lofi.mp3", "volume": 0.10, "duck": true},
  "audio": {"enhance": true, "lufs": -14},
  "voiceover": [{"file": "work/x/vo.wav", "t": 3.0, "replace": false}]
}
"""
import argparse
import shutil
from pathlib import Path

from captions import write_ass, write_srt
from common import FORMATS, ROOT, job_dir, load_json, probe, run, save_json
from reframe import face_center, load_or_track

NVENC_HQ = ["-c:v", "h264_nvenc", "-preset", "p6", "-tune", "hq", "-rc", "vbr", "-cq", "16", "-b:v", "0",
            "-pix_fmt", "yuv420p"]


def resolve(p):
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def src_to_out(t, segs):
    """Map a source timestamp to the output timeline (None if that moment was cut)."""
    for sg in segs:
        if sg["s"] <= t <= sg["e"]:
            return sg["out"] + (t - sg["s"])
    return None


def crop_window(info, W, H, cx, cy, zoom):
    sw, sh = info["width"], info["height"]
    target = W / H
    if sw / sh > target:
        ch, cw = sh, sh * target
    else:
        cw, ch = sw, sw / target
    cw, ch = cw / zoom, ch / zoom
    # Keep the face slightly above centre (headroom) when we are cropping vertically.
    x = min(max(cx * sw - cw / 2, 0), sw - cw)
    y = min(max(cy * sh - ch * 0.42, 0), sh - ch)
    ev = lambda v: int(v) // 2 * 2
    return ev(cw), ev(ch), ev(x), ev(y)


def motion_cfg(plan, W, H):
    """Camera/finish defaults: reels get continuous drift + snap punch-ins, YouTube a gentle drift."""
    m = plan.get("motion", {})
    if m is False:
        return {"drift": 0, "punch": 0, "grade": False, "auto_sfx": False}
    base = ({"drift": 0.06, "punch": 0.10, "grade": True, "auto_sfx": True} if H > W
            else {"drift": 0.025, "punch": 0.0, "grade": True, "auto_sfx": False})
    return {**base, **(m if isinstance(m, dict) else {})}


def render_segments(plan, info, W, H, fps, tmp):
    src = resolve(plan["source"])
    needs_track = info["width"] / max(info["height"], 1) != W / H or any(
        sg.get("zoom", 1) != 1 for sg in plan["segments"]) or plan.get("auto_zoom", True)
    track = load_or_track(src) if needs_track else {"points": []}
    files, prev_end, flip = [], None, False
    mo = motion_cfg(plan, W, H)
    for i, sg in enumerate(plan["segments"]):
        dur = sg["e"] - sg["s"]
        if dur <= 0.05:
            continue
        zoom = sg.get("zoom")
        if zoom is None:
            # Consecutive cut from the same take -> alternate framing so the jump cut feels deliberate.
            jump = prev_end is not None and 0 <= sg["s"] - prev_end < 3.0
            flip = (not flip) if jump else False
            zoom = 1.15 if (flip and plan.get("auto_zoom", True)) else 1.0
        prev_end = sg["e"]
        cx, cy = face_center(track, sg["s"], sg["e"])
        cw, ch, x, y = crop_window(info, W, H, cx, cy, zoom)
        vf = f"crop={cw}:{ch}:{x}:{y},scale={W}:{H}:flags=lanczos,setsar=1,fps={fps}"
        # Camera move: never a dead-static frame. Alternate slow push-in / pull-out per shot, a stronger
        # push on "push" segments, and a quick decaying punch-in when a jump cut lands.
        drift = 0.10 if sg.get("push") else mo["drift"]
        punch = mo["punch"] if i > 0 else 0
        if drift or punch:
            inward = sg.get("push") or i % 2 == 0
            a, b = (0.0, drift / max(dur, 0.5)) if inward else (drift, -drift / max(dur, 0.5))
            z = f"(1+{a:.4f}+{b:.5f}*t+{punch:.3f}*pow(max(0,1-t/0.28),2))"  # quoted below: commas are safe
            vf += (f",scale=w='trunc({W}*{z}/2)*2':h='trunc({H}*{z}/2)*2'"
                   f":eval=frame:flags=bicubic,crop={W}:{H}")
        af = f"afade=t=in:d=0.012,afade=t=out:st={max(dur - 0.012, 0):.3f}:d=0.012"
        out = tmp / f"seg_{i:04d}.mkv"
        cmd = ["ffmpeg", "-y", "-ss", f"{sg['s']:.3f}", "-i", src, "-t", f"{dur:.3f}", "-vf", vf]
        if info["has_audio"]:
            cmd += ["-af", af, "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2"]
        else:
            cmd += ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo", "-map", "0:v",
                    "-map", "1:a", "-c:a", "pcm_s16le"]
        run(cmd + NVENC_HQ + [out])
        files.append(out)
        print(f"  segment {i + 1}/{len(plan['segments'])}: {sg['s']:.2f}-{sg['e']:.2f}s zoom {zoom}")
    return files


def build_timeline(plan):
    out, segs = 0.0, []
    for sg in plan["segments"]:
        d = sg["e"] - sg["s"]
        if d <= 0.05:
            continue
        segs.append({**sg, "out": out})
        out += d
    return segs, out


def remap_words(transcript, segs):
    words = []
    for w in transcript["words"]:
        s, e = src_to_out(w["s"], segs), src_to_out(w["e"], segs)
        if s is None and e is None:
            continue
        if s is None:
            s = e - (w["e"] - w["s"])
        if e is None:
            e = s + (w["e"] - w["s"])
        words.append({**w, "s": max(s, 0), "e": max(e, s + 0.05)})
    return words


def to_out_time(item, segs):
    if "src" in item:
        t = src_to_out(item["src"], segs)
        return None if t is None else {**item, "t": t}
    return item


def render(plan_path):
    plan = load_json(plan_path)
    src = resolve(plan["source"])
    info = probe(src)
    W, H = FORMATS[plan.get("format", "reel")]
    fps = plan.get("fps", 30)
    lang = plan.get("lang", "en")
    jd = job_dir(src)
    tmp = jd / "render_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    out_path = resolve(plan.get("output", f"output/{src.stem}_{plan.get('format', 'reel')}.mp4"))
    out_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"Pass 1: cutting {len(plan['segments'])} segments -> {W}x{H}@{fps}")
    files = render_segments(plan, info, W, H, fps, tmp)
    (tmp / "list.txt").write_text("".join(f"file '{f.name}'\n" for f in files), encoding="utf-8")

    segs, total = build_timeline(plan)
    tr_path = jd / "transcript.json"
    words = remap_words(load_json(tr_path), segs) if tr_path.exists() else []
    cap = plan.get("captions", {"enabled": True})
    overlays = [o for o in (to_out_time(o, segs) for o in plan.get("overlays", [])) if o]
    ass = tmp / "graphics.ass"
    write_ass(ass, W, H, lang, words, style=cap.get("style", "bold_pop" if H > W else "clean"),
              overlays=overlays, progress_bar=plan.get("progress_bar", False), total=total,
              captions=cap.get("enabled", True) and bool(words))
    if words:
        write_srt(out_path.with_suffix(f".{lang}.srt"), words, lang)

    # ---- Pass 2 filter graph ----
    inputs = ["-f", "concat", "-safe", "0", "-i", tmp / "list.txt"]
    fc, n = [], 1
    vlabel = "[0:v]"
    for b in [x for x in (to_out_time(b, segs) for b in plan.get("broll", [])) if x]:
        f = resolve(b["file"])
        is_img = f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
        inputs += (["-loop", "1", "-t", f"{b.get('d', 2.5)}", "-i", f] if is_img
                   else ["-ss", f"{b.get('ss', 0)}", "-t", f"{b.get('d', 2.5)}", "-i", f])
        t0, t1 = b["t"], b["t"] + b.get("d", 2.5)
        fc.append(f"[{n}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={fps},"
                  f"format=yuva420p,fade=t=in:st=0:d=0.15:alpha=1,setpts=PTS-STARTPTS+{t0:.3f}/TB[b{n}]")
        fc.append(f"{vlabel}[b{n}]overlay=0:0:eof_action=pass:enable='between(t,{t0:.3f},{t1:.3f})'[v{n}]")
        vlabel, n = f"[v{n}]", n + 1
    mo = motion_cfg(plan, W, H)
    if mo["grade"]:
        # Gentle "finished" look: a little contrast + colour, crisp detail, soft vignette.
        fc.append(f"{vlabel}eq=contrast=1.06:saturation=1.14:gamma=0.98,unsharp=5:5:0.45:5:5:0,"
                  f"vignette=angle=PI/7[graded]")
        vlabel = "[graded]"
    ass_rel = ass.relative_to(ROOT).as_posix()
    fc.append(f"{vlabel}ass='{ass_rel}':fontsdir='fonts'[vout]")

    a = plan.get("audio", {"enhance": True, "lufs": -14})
    voice = "[0:a]"
    chain = []
    if a.get("enhance", True):
        chain += ["highpass=f=75", "afftdn=nf=-28:tn=1", "deesser=i=0.3",
                  "acompressor=threshold=-21dB:ratio=3:attack=8:release=120:makeup=2"]
    chain.append("loudnorm=I=-16:TP=-2:LRA=9")
    fc.append(f"{voice}{','.join(chain)},aresample=48000[voice]")
    mix = ["[voice]"]
    for vo in [x for x in (to_out_time(v, segs) for v in plan.get("voiceover", [])) if x]:
        inputs += ["-i", resolve(vo["file"])]
        ms = int(vo["t"] * 1000)
        fc.append(f"[{n}:a]aresample=48000,adelay={ms}|{ms},volume={vo.get('volume', 1.0)}[vo{n}]")
        mix.append(f"[vo{n}]")
        n += 1
    auto_fx = []
    if mo["auto_sfx"]:
        # Sound design that sells the cuts: soft whoosh into each jump cut, pop under callouts, hit on the hook.
        sfx_dir = ROOT / "sfx"
        if (sfx_dir / "whoosh.wav").exists():
            auto_fx += [{"file": "sfx/whoosh.wav", "t": max(sg["out"] - 0.12, 0), "volume": 0.22} for sg in segs[1:]]
        if (sfx_dir / "pop.wav").exists():
            auto_fx += [{"file": "sfx/pop.wav", "t": o["t"], "volume": 0.35} for o in overlays if o["type"] == "callout"]
        if (sfx_dir / "impact.wav").exists():
            auto_fx += [{"file": "sfx/impact.wav", "t": max(o["t"], 0), "volume": 0.3} for o in overlays if o["type"] == "hook"]
    for fx in [x for x in (to_out_time(s, segs) for s in plan.get("sfx", []) + auto_fx) if x]:
        inputs += ["-i", resolve(fx["file"])]
        ms = int(fx["t"] * 1000)
        fc.append(f"[{n}:a]aresample=48000,adelay={ms}|{ms},volume={fx.get('volume', 0.6)}[fx{n}]")
        mix.append(f"[fx{n}]")
        n += 1
    m = plan.get("music")
    if m and m.get("file"):
        inputs += ["-stream_loop", "-1", "-i", resolve(m["file"])]
        fc.append(f"[{n}:a]aresample=48000,volume={m.get('volume', 0.10)},"
                  f"afade=t=out:st={max(total - 2, 0):.2f}:d=2[mus]")
        if m.get("duck", True):
            fc.append("[voice]asplit=2[voicem][vkey]")
            fc.append("[mus][vkey]sidechaincompress=threshold=0.02:ratio=10:attack=20:release=400[mus2]")
            mix[0] = "[voicem]"
            mix.append("[mus2]")
        else:
            mix.append("[mus]")
        n += 1
    if len(mix) > 1:
        fc.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0[mixed]")
    else:
        fc.append("[voice]anull[mixed]")
    # Final loudness target last, after music/SFX are mixed in (-14 LUFS = YouTube/Instagram norm).
    fc.append(f"[mixed]loudnorm=I={a.get('lufs', -14)}:TP=-1.5:LRA=11,alimiter=limit=0.89[aout]")

    fc_path = tmp / "pass2.filter"
    fc_path.write_text(";\n".join(fc), encoding="utf-8")
    print("Pass 2: captions, graphics, audio mix, final encode")
    cmd = (["ffmpeg", "-y"] + inputs +
           ["-/filter_complex", fc_path.relative_to(ROOT).as_posix(), "-map", "[vout]", "-map", "[aout]",
            "-t", f"{total:.3f}",
            "-c:v", "h264_nvenc", "-preset", "p7", "-tune", "hq", "-profile:v", "high", "-rc", "vbr",
            "-cq", "19", "-b:v", "0", "-maxrate", "25M" if H > W else "40M", "-bufsize", "50M",
            "-pix_fmt", "yuv420p", "-r", str(fps), "-g", str(fps * 2),
            "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", out_path])
    import subprocess
    p = subprocess.run([str(c) for c in cmd], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-4000:])
    save_json({"total": total, "segments": segs}, jd / "last_render_timeline.json")
    print(f"Done: {out_path}  ({total:.1f}s)")
    return out_path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("plan", help="path to edit.json")
    render(ap.parse_args().plan)
