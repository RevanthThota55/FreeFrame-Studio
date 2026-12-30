"""Render an edit plan (edit.json) into a finished, upload-ready video.

Pass 1: every kept segment is cut frame-accurately from the source, reframed (face-centred
        crop for 9:16), zoomed (jump-cut punch-ins / slow push-ins) and encoded with NVENC.
Pass 2: segments are joined, then captions + motion graphics (ASS), B-roll, voice clean-up,
        loudness normalisation, ducked background music and SFX are applied in one GPU encode.

Edit plan schema (all times in seconds; "src" = source-video time, "t" = output time):
{
  "style": "nick",                      # optional named style: reference/<name>/style.json "preset" is merged
                                        #   under this plan (the plan's own keys win); see `vw style`
  "source": "input/talk.mp4", "format": "reel" | "youtube" | "square", "lang": "en" | "hi" | "te",
  "output": "output/talk_reel.mp4", "fps": 30,
  "segments": [{"s": 12.4, "e": 19.8, "zoom": 1.0, "push": false}],   # + optional "face_y" / "ink": "light"
  "layout": {"face_y": 0.74},           # face height in frame (0.42 default); low = room for cards above the head
                                        #   (missing headroom is filled by extending the wall upward)
  "auto_zoom": true,                    # alternate 1.0x / 1.15x on consecutive jump cuts
  "captions": {"enabled": true, "style": "bold_pop"},   # "word": one word at a time, plus
                                        #   "emphasis": ["free", "AI editor", 31.4] (phrases or src times; numbers
                                        #   are automatic unless "auto_emphasis": false) in an italic serif,
                                        #   "accent": "yellow" or "#2F7BFF", or "auto": the colour opposite the
                                        #   room's light, measured from the footage (neutral room = default);
                                        #   a headline's "color": "auto" works the same way.
                                        #   "reveal": 2-4 word phrases revealed word by word in place, + "ink":
                                        #   "auto"|"dark"|"light", "y", "over_inserts": {"y"} (light ink there)
                                        #   brand fonts: "font", "emph_font", "emph_italic": false, "emph_scale",
                                        #   "emph_bar": "#E2FF3B" (bar under emphasised words), "ink_color"
  "overlays": [
    {"type": "hook", "text": "Stop editing like this", "t": 0, "d": 2.5},
    {"type": "callout", "text": "FREE", "src": 15.2, "d": 1.0, "color": "green"},
    {"type": "lower_third", "title": "Revanth", "subtitle": "Creator", "t": 1.0, "d": 4},
    {"type": "chapter", "step": 2, "of": 4, "label": "Tools", "src": 20.1, "text": "optional typed line"},
                                        #   holds until the next chapter unless "d" is given
    {"type": "headline", "text": "Let Claude Code Use", "box": "A Real Phone", "t": 0, "d": 4},
                                        #   two-line hook title: sans line + italic serif on an accent box
                                        #   ("color" box, "font", "box_font", "box_italic", "box_ink", "ink_color")
    {"type": "behind", "text": "TRUTH", "src": 42.0, "d": 2.5, "color": "red", "bw": true},
                                        #   giant word behind the speaker (person matte), B&W shot by default
    {"type": "cta", "text": "Follow for part 2", "t": -2.5, "d": 2.5}
  ],
  "broll": [{"file": "broll/gpu.jpg", "src": 30.0, "d": 2.5}],
  "inserts": [{"template": "Checklist", "src": 24.0, "d": 6, "props": {"title": "5 free tools", "emph": "free",
               "items": [{"label": "FFmpeg", "src": 25.1}, ...]}}],
                                        #   full-screen Remotion scenes (motion/src/inserts; reel format); any
                                        #   {"src": s} inside props becomes {"at": seconds into the insert}.
                                        #   "props": {"bg": "none"} renders with alpha over the speaker.
                                        #   "Window": screenshot/recording cards, {"layout": "top"|"full", "items":
                                        #   [{"file": "broll/x.png", "at", "chrome", "url", "highlight", "stat"}]};
                                        #   project files in props are staged into motion/public/_media/
  "sfx": [{"cat": "riser", "t": 3.5, "volume": 0.4}, {"id": "hit/ff_hit_04", "src": 21.0}, {"file": "x.wav", "t": 0}],
  "sfx_seed": "my-video",               # optional: platform versions of one video share their sound takes
                                        #   extra sounds: a category (a different take each time; + "tags"), one
                                        #   library take ("id", see `vw sfx list`) or any file; their loudest moment
                                        #   lands on t ("align": "start" to start there); optional "d" cuts to length
  "progress_bar": true,
  "motion": {"drift": 0.06, "punch": 0.10, "grade": true, "auto_sfx": true},   # defaults per format; false = static
                                        #   auto_sfx: sounds keyed to cards, typed lines, callouts, the hook and
                                        #   visible jump cuts; {"volume": 0.8, "cuts": false, "roles": {"insert":
                                        #   "slide", "headline": false}} tunes it (roles: sfx.ROLES)
  "music": {"file": "music/lofi.mp3", "volume": 0.10, "duck": true},
  "audio": {"enhance": true, "lufs": -14},
  "voiceover": [{"file": "work/x/vo.wav", "t": 3.0, "replace": false}]
}
"""
import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from captions import BRAND_KEYS, write_ass, write_behind_ass, write_srt
from common import FORMATS, ROOT, job_dir, load_json, probe, run, save_json
from reframe import face_center, load_or_track
from sfx import auto_events, build_bus, summary as sfx_summary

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


def crop_window(info, W, H, cx, cy, zoom, face_y=0.42):
    """Crop for the output aspect with the face at face_y of the frame height (0.42 = classic headroom;
    ~0.74 = face low, leaving the top half for cards). Returns (cw, ch, x, y, pad): pad > 0 means the source
    has too little room above the head, so that many rows must be added on top (see wall_fill)."""
    sw, sh = info["width"], info["height"]
    target = W / H
    if sw / sh > target:
        ch, cw = sh, sh * target
    else:
        cw, ch = sw, sw / target
    cw, ch = cw / zoom, ch / zoom
    x = min(max(cx * sw - cw / 2, 0), sw - cw)
    want = cy * sh - ch * face_y
    y = min(max(want, 0), sh - ch)
    ev = lambda v: int(v) // 2 * 2
    pad = ev(min(-want, ch * 0.6)) if want < 0 else 0
    return ev(cw), ev(ch), ev(x), ev(y), pad


def wall_fill(cw, ch, x, pad):
    """Crop that is `pad` rows short on top, extended upward by stretching + blurring the source's top rows,
    so the wall behind the speaker continues above their head (a simple filtergraph: one in, one out)."""
    body = ch - pad
    return (f"crop={cw}:{body}:{x}:0,split[wb][ws];[ws]crop={cw}:6:0:0,scale={cw}:{pad},gblur=sigma=14[wt];"
            f"[wt][wb]vstack")


def deep_merge(base, over):
    out = dict(base)
    for k, v in over.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def apply_style(plan):
    """"style": "<name>" -> the named style's preset (reference/<name>/style.json) under the plan's own keys."""
    name = plan.get("style")
    if not name:
        return plan
    from ref import MIN_REELS, style_status
    path = ROOT / "reference" / name / "style.json"
    if not path.exists():
        raise FileNotFoundError(f"style '{name}' not found ({path.relative_to(ROOT)}); see `vw style`")
    st = load_json(path)
    status = style_status(st, path.parent)
    if status in ("draft", "study"):
        raise ValueError(f"style '{name}' is not ready ({status}: {len(st.get('refs', []))} reel(s)). A style must be "
                         f"studied from {MIN_REELS}-10 of the creator's reels and finalised (`vw style {name} --finalize`)"
                         f" before videos can be edited in it.")
    print(f"Style: {name}" + (" (reels changed since the playbook was finalised: re-study soon)" if status == "stale" else ""))
    return deep_merge(st.get("preset", {}), plan)


def grade_filter(grade):
    """Finishing grade; a style can tune it with {"contrast", "saturation", "gamma", "sharpen", "vignette"}."""
    g = {"contrast": 1.06, "saturation": 1.14, "gamma": 0.98, "sharpen": 0.45, "vignette": True,
         **(grade if isinstance(grade, dict) else {})}
    f = f"eq=contrast={g['contrast']}:saturation={g['saturation']}:gamma={g['gamma']}"
    if g["sharpen"]:
        f += f",unsharp=5:5:{g['sharpen']}:5:5:0"
    if g["vignette"]:
        f += ",vignette=angle=PI/7"
    return f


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
        sg.get("zoom", 1) != 1 or "face_y" in sg for sg in plan["segments"]) or plan.get("auto_zoom", True) \
        or "face_y" in (plan.get("layout") or {})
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
        sg["zoom_used"] = zoom  # sfx.auto_events: a cut only gets a sound when the framing visibly changes
        prev_end = sg["e"]
        cx, cy = face_center(track, sg["s"], sg["e"])
        face_y = sg.get("face_y", (plan.get("layout") or {}).get("face_y", 0.42))
        cw, ch, x, y, pad = crop_window(info, W, H, cx, cy, zoom, face_y)
        crop = wall_fill(cw, ch, x, pad) if pad else f"crop={cw}:{ch}:{x}:{y}"
        vf = f"{crop},scale={W}:{H}:flags=lanczos,setsar=1,fps={fps}"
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
        # A word straddling a cut is clamped to its kept segment (ASR word edges often spill into the pause):
        # stretched back across the cut, its caption would show over the previous shot (and its ink/position).
        if s is None:
            s = next(sg["out"] for sg in segs if sg["s"] <= w["e"] <= sg["e"])
        if e is None:
            e = next(sg["out"] + sg["e"] - sg["s"] for sg in segs if sg["s"] <= w["s"] <= sg["e"])
        words.append({**w, "s": max(s, 0), "e": max(e, s + 0.05)})
    return words


def to_out_time(item, segs):
    if "src" in item:
        t = src_to_out(item["src"], segs)
        return None if t is None else {**item, "t": t}
    return item


def localize(props, t0, segs):
    """Inside insert props, turn every {"src": source-seconds} into {"at": seconds after the insert starts}."""
    if isinstance(props, list):
        return [localize(p, t0, segs) for p in props]
    if not isinstance(props, dict):
        return props
    out = {k: localize(v, t0, segs) for k, v in props.items() if k != "src"}
    if "src" in props:
        t = src_to_out(props["src"], segs)
        out["at"] = round(max(t - t0, 0), 3) if t is not None else props.get("at", 0)
    return out


def stage_media(props):
    """Copy every {"file": "<project path>"} in insert props into motion/public/_media/ and point the prop at it
    (Remotion only serves files from motion/public)."""
    if isinstance(props, list):
        return [stage_media(p) for p in props]
    if not isinstance(props, dict):
        return props
    out = {k: stage_media(v) for k, v in props.items()}
    f = props.get("file")
    if isinstance(f, str) and not f.startswith("_media/"):
        srcf = resolve(f)
        if not srcf.is_file():
            raise FileNotFoundError(f"insert media not found: {f}")
        st = srcf.stat()
        name = hashlib.sha1(f"{srcf}|{st.st_size}|{st.st_mtime}".encode()).hexdigest()[:12] + srcf.suffix.lower()
        dest = ROOT / "motion" / "public" / "_media" / name
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(srcf, dest)
        out["file"] = f"_media/{name}"
        if "w" not in out:  # highlight/zoom maths need the pixel size; headless Chrome can't always read it
            try:
                pr = probe(srcf)
                out["w"], out["h"] = pr["width"], pr["height"]
            except Exception:  # noqa: BLE001 - e.g. SVG: the template measures it in the browser instead
                pass
    return out


def band_ink(seg_file, y, H, half=0.04):
    """'dark' if the band around y (fraction of height) is bright in the middle frame of a segment, else
    'light': picks caption/headline ink that reads on this footage's wall."""
    import cv2
    cap = cv2.VideoCapture(str(seg_file))
    cap.set(cv2.CAP_PROP_POS_FRAMES, max(int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) // 2, 0))
    ok, frame = cap.read()
    cap.release()
    if not ok:
        return "light"
    h = frame.shape[0]
    band = cv2.cvtColor(frame[int(h * (y - half)):int(h * (y + half))], cv2.COLOR_BGR2GRAY)
    return "dark" if band.mean() > 150 else "light"


# "accent": "auto" candidates (hex -> hue in degrees): light accents read on dark/mid walls, deep ones on bright walls.
ACCENTS_LIGHT = {"#3EE0FF": 189, "#FFB547": 37, "#FF5FA2": 335, "#C6FF3D": 79, "#C084FC": 270}
ACCENTS_DEEP = {"#2F7BFF": 218, "#E8590C": 22, "#D6336C": 340, "#0CA678": 159, "#7048E8": 255}


def _rel_lum(rgb):
    ch = [c / 255 for c in rgb]
    ch = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in ch]
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]


def footage_accent(seg_files, default=None):
    """"accent": "auto" -> the colour opposite the room's light on the colour wheel (Edit Kit's theme rule, MIT):
    a red/orange room gets ice cyan or blue, a blue/teal room amber, a green room magenta. Samples the wall (the
    frame minus the centre, where the speaker sits) of up to 6 segments; a neutral room returns the default
    (None = each element keeps its own default colour). Returns (colour, reason)."""
    import cv2
    import numpy as np
    files = list(seg_files)[::max(len(seg_files) // 6, 1)][:6]
    hist, coloured, total, means = np.zeros(36), 0, 0, []
    for f in files:
        cap = cv2.VideoCapture(str(f))
        cap.set(cv2.CAP_PROP_POS_FRAMES, max(int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) // 2, 0))
        ok, fr = cap.read()
        cap.release()
        if not ok:
            continue
        fr = cv2.resize(fr, (160, max(int(160 * fr.shape[0] / fr.shape[1]), 1)))
        h, w = fr.shape[:2]
        wall = np.ones((h, w), bool)
        wall[int(h * 0.15):, int(w * 0.25):int(w * 0.75)] = False  # the speaker: centre column below the top band
        hsv = cv2.cvtColor(fr, cv2.COLOR_BGR2HSV)[wall]
        col = (hsv[:, 1] > 60) & (hsv[:, 2] > 50)
        total += int(wall.sum())
        coloured += int(col.sum())
        hist += np.bincount((hsv[col, 0].astype(int) * 2 // 10) % 36, weights=hsv[col, 1].astype(float), minlength=36)
        means.append(fr[wall].mean(0)[::-1])  # BGR -> RGB
    if not total:
        return default, "no frames"
    if coloured / total < 0.08:
        return default, f"neutral room ({coloured / total:.0%} coloured wall)"
    room = int(np.argmax(2 * hist + np.roll(hist, 1) + np.roll(hist, -1))) * 10 + 5
    wall_lum = _rel_lum(np.mean(means, 0))
    cands = ACCENTS_DEEP if wall_lum > 0.35 else ACCENTS_LIGHT  # each set is built to read on that wall
    dist = lambda a, b: min(abs(a - b) % 360, 360 - abs(a - b) % 360)
    best = max(cands, key=lambda c: dist(cands[c], room))
    lum = _rel_lum(bytes.fromhex(best[1:]))
    contrast = (max(lum, wall_lum) + 0.05) / (min(lum, wall_lum) + 0.05)
    return best, (f"room light ~{room} deg on a {'bright' if wall_lum > 0.35 else 'dark/mid'} wall, "
                  f"{contrast:.1f}:1 against it")


def render_inserts(plan, segs, jd, fps, overlays=()):
    """Render the plan's Remotion inserts (cached by content) and return them as b-roll items."""
    items = []
    for ins in plan.get("inserts", []):
        ins = to_out_time(ins, segs)
        if not ins:
            continue
        comp = ins["template"] if ins["template"].startswith("Insert") else "Insert" + ins["template"]
        d = ins.get("d", 5.0)
        props = {**stage_media(localize(ins.get("props", {}), ins["t"], segs)), "duration": d}
        # Overlays on the speaker render with alpha: the stat card, and window cards in the "top" layout.
        overlay = comp == "InsertStat" or (comp == "InsertWindow" and props.get("layout", "top") == "top")
        props.setdefault("bg", "none" if overlay else "scene")
        if comp == "InsertWindow" and props.get("layout", "top") == "top" and any(
                o["type"] == "headline" and o["t"] < ins["t"] + d and ins["t"] < o["t"] + o.get("d", 2.5)
                for o in overlays):
            props.setdefault("top", 0.215)  # drop the card below a two-line headline
        alpha = props["bg"] == "none"
        key = hashlib.sha1(json.dumps([comp, props, fps], sort_keys=True).encode()).hexdigest()[:10]
        f = jd / "inserts" / f"{comp}_{key}.{'mov' if alpha else 'mp4'}"
        if not f.exists():
            f.parent.mkdir(exist_ok=True)
            save_json(props, f.with_suffix(".json"))
            print(f"  insert {comp} ({d:.1f}s) -> Remotion")
            cmd = [shutil.which("npx") or "npx", "remotion", "render", "src/index.ts", comp, str(f),
                   f"--props={f.with_suffix('.json')}", "--muted", "--log=error"]
            cmd += (["--codec=prores", "--prores-profile=4444", "--pixel-format=yuva444p10le", "--image-format=png"]
                    if alpha else ["--crf=16"])
            p = subprocess.run(cmd, cwd=ROOT / "motion", capture_output=True, text=True, encoding="utf-8",
                               errors="replace")
            if p.returncode != 0 or not f.exists():
                raise RuntimeError(f"Remotion insert {comp} failed:\n{(p.stderr or p.stdout)[-3000:]}")
        items.append({"file": str(f), "t": ins["t"], "d": d, "fade_out": True, "alpha": alpha,
                      "template": comp, "props": props})  # template/props: sfx.auto_events keys sounds to its beats
    return items


def render(plan_path):
    plan = apply_style(load_json(plan_path))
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
    for o in overlays:
        if o["t"] < 0:
            o["t"] = max(total + o["t"], 0)
    behind = [o for o in overlays if o["type"] == "behind"]
    emph = cap.get("emphasis", [])
    inserts = render_inserts(plan, segs, jd, fps, overlays)
    # Reveal captions switch to light ink over full-screen inserts and on segments marked "ink": "light".
    light = [(b["t"], b["t"] + b["d"]) for b in inserts if not b["alpha"]]
    light += [(sg["out"], sg["out"] + sg["e"] - sg["s"]) for sg in segs if sg.get("ink") == "light"]
    over = cap.get("over_inserts", {})
    if cap.get("ink", "auto") == "auto" and cap.get("style") == "reveal" and files:
        cap = {**cap, "ink": band_ink(files[0], cap.get("y") or 0.52, H)}
        print(f"  caption ink: {cap['ink']} (measured)")
    for o in overlays:
        if o["type"] == "headline" and o.get("ink", "auto") == "auto" and files:
            o["ink"] = band_ink(files[0], o.get("y", 0.11), H)
    auto_heads = [o for o in overlays if o["type"] == "headline" and o.get("color") == "auto"]
    if cap.get("accent") == "auto" or auto_heads:
        acc, why = footage_accent(files)
        print(f"  accent: {acc or 'style default'} ({why})")
        if cap.get("accent") == "auto":
            cap = {**cap, "accent": acc or "yellow"}
        for o in auto_heads:
            o["color"] = acc or "blue"
    ass = tmp / "graphics.ass"
    write_ass(ass, W, H, lang, words, style=cap.get("style", "bold_pop" if H > W else "clean"),
              overlays=[o for o in overlays if o["type"] != "behind"], progress_bar=plan.get("progress_bar", False),
              total=total, captions=cap.get("enabled", True) and bool(words),
              emphasis=[x for x in emph if isinstance(x, str)], accent=cap.get("accent", "yellow"),
              auto_emphasis=cap.get("auto_emphasis", True),
              emphasis_times=[t for t in (src_to_out(x, segs) for x in emph if not isinstance(x, str)) if t is not None],
              reveal={"ink": cap.get("ink") if cap.get("ink") in ("dark", "light") else "dark", "y": cap.get("y"), "light_spans": light,
                      "light_y": over.get("y"), **{k: cap[k] for k in BRAND_KEYS if k in cap}})
    if words:
        write_srt(out_path.with_suffix(f".{lang}.srt"), words, lang)

    # ---- Pass 2 filter graph ----
    inputs = ["-f", "concat", "-safe", "0", "-i", tmp / "list.txt"]
    fc, n = [], 1
    vlabel = "[0:v]"
    for b in [x for x in (to_out_time(b, segs) for b in plan.get("broll", [])) if x] + inserts:
        f = resolve(b["file"])
        is_img = f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
        d = b.get("d", 2.5)
        inputs += (["-loop", "1", "-t", f"{d}", "-i", f] if is_img
                   else ["-ss", f"{b.get('ss', 0)}", "-t", f"{d}", "-i", f])
        t0, t1 = b["t"], b["t"] + d
        fade_out = f"fade=t=out:st={max(d - 0.12, 0):.3f}:d=0.12:alpha=1," if b.get("fade_out") else ""
        fc.append(f"[{n}:v]scale={W}:{H}:force_original_aspect_ratio=increase:out_range=tv,crop={W}:{H},setsar=1,fps={fps},"
                  f"format=yuva420p,fade=t=in:st=0:d=0.15:alpha=1,{fade_out}setpts=PTS-STARTPTS+{t0:.3f}/TB[b{n}]")
        fc.append(f"{vlabel}[b{n}]overlay=0:0:eof_action=pass:enable='between(t,{t0:.3f},{t1:.3f})'[v{n}]")
        vlabel, n = f"[v{n}]", n + 1
    if behind:
        # Text behind the speaker: (optionally B&W) shot -> giant word -> the person's matted cut-out on top.
        bass = tmp / "behind.ass"
        write_behind_ass(bass, W, H, behind, total)
        span = [(o["t"], min(o["t"] + o.get("d", 2.5), total)) for o in behind]
        fc.append(f"{vlabel}split={len(behind) + 1}[bb]" + "".join(f"[bf{i}]" for i in range(len(behind))))
        bw = "+".join(f"between(t,{a:.3f},{b:.3f})" for (a, b), o in zip(span, behind) if o.get("bw", True))
        grey_shots = f"hue=s=0:enable='{bw}'," if bw else ""
        fc.append(f"[bb]{grey_shots}ass='{bass.relative_to(ROOT).as_posix()}':fontsdir='fonts'[bt]")
        vlabel = "[bt]"
        for i, ((a, b), o) in enumerate(zip(span, behind)):
            from matte import render_matte
            m = tmp / f"matte_{i}.mkv"
            print(f"  person matte {a:.2f}-{b:.2f}s for '{o.get('text', '')}'")
            render_matte(tmp / "list.txt", a, b - a, W, H, fps, m)
            inputs += ["-i", m]
            grey = ",hue=s=0" if o.get("bw", True) else ""
            fc.append(f"[bf{i}]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS{grey}[bw{i}]")
            fc.append(f"[{n}:v]format=gray,setpts=PTS-STARTPTS[bm{i}]")
            fc.append(f"[bw{i}][bm{i}]alphamerge,setpts=PTS+{a:.3f}/TB[bc{i}]")
            fc.append(f"{vlabel}[bc{i}]overlay=0:0:eof_action=pass:enable='between(t,{a:.3f},{b:.3f})'[bo{i}]")
            vlabel, n = f"[bo{i}]", n + 1
    mo = motion_cfg(plan, W, H)
    if mo["grade"]:
        # Gentle "finished" look: a little contrast + colour, crisp detail, soft vignette (styles can tune it).
        fc.append(f"{vlabel}{grade_filter(mo['grade'])}[graded]")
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
    # Sound design: every on-screen moment (card in, next card, typed line, callout, hook, visible jump cut) gets a
    # sound from the matching sfx/lib category, a different take each time, premixed into one stem (see sfx.py).
    events = [x for x in (to_out_time(s, segs) for s in plan.get("sfx", [])) if x]
    if mo["auto_sfx"]:
        events += auto_events(segs, overlays, inserts, mo["auto_sfx"], punch=mo["punch"])
    placed = []
    if events:
        # "sfx_seed": per-platform cuts of one video share their takes (default: the output name)
        placed = build_bus(sorted(events, key=lambda e: e["t"]), total, tmp / "sfx_bus.wav",
                           seed=plan.get("sfx_seed", out_path.stem))
        print(f"  sfx: {len(placed)} sounds: {sfx_summary(placed)}")
        inputs += ["-i", tmp / "sfx_bus.wav"]
        fc.append(f"[{n}:a]aresample=48000[sfx]")
        mix.append("[sfx]")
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
    # Final loudness target last, after music/SFX are mixed in (-14 LUFS = YouTube/Instagram norm). The limiter's
    # auto level (on by default) would scale the output back up to 0 dBFS, undoing both the ceiling and the target.
    fc.append(f"[mixed]loudnorm=I={a.get('lufs', -14)}:TP=-1.5:LRA=11,alimiter=limit=0.79:level=false[aout]")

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
    out_rel = out_path.relative_to(ROOT).as_posix() if out_path.is_relative_to(ROOT) else str(out_path)
    save_json({"output": out_rel, "total": total, "segments": segs, "sfx": placed}, jd / "last_render_timeline.json")
    print(f"Done: {out_path}  ({total:.1f}s)")
    return out_path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("plan", help="path to edit.json")
    render(ap.parse_args().plan)
