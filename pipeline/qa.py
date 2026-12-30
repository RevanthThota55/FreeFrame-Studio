"""Delivery check for a rendered video: run it after every render, fix every FAIL, look at the sheet.
(The idea and the loudness / SFX-sync / frame-sheet checks come from Edit Kit's qa skill, MIT, Sahil Sharma.)

  vw qa work\\<clip>\\edit_reel.json        checks the plan's rendered output (all checks below)
  vw qa output\\<project>\\video.mp4         file-only checks (format, loudness, keyframes, black frames, sheet)
  vw qa <plan|mp4> --at 3.2,7.5            extra frames on the sheet (output seconds)

Checks (PASS / WARN / FAIL; exit code 1 on any FAIL):
  render     the output exists and is newer than the plan (else re-render first)
  format     resolution and fps match the plan's format, audio present, duration = planned length
  loudness   integrated -14 LUFS +-1.5 (or the plan's "audio.lufs"), true peak <= -1 dBTP
  keyframes  a keyframe at least every 2 s (scrubs cleanly in Resolve / Premiere)
  black      no stretch of pure black >= 0.25 s (a missing insert or broken B-roll renders black)
  cuts       no cut lands inside a word (clipped onsets / tails), from transcript.json word timings
  dead air   no silent gap between words > 0.6 s (reel) / 1.0 s (youtube) unless an insert, B-roll or VO covers it
  sfx sync   every isolated SFX peaks within 1 frame of its moment (reads render_tmp/sfx_bus.wav)
  reel rules 15-60 s, speech starts < 0.8 s, hook/headline by 1.5 s, CTA present, a visual change every <= 8 s
  youtube    a pattern break (callout, chapter, insert, B-roll, push) at least every 60 s; last 20 s clear for
             end screens (videos > 2 min)
  copy       no em/en dashes in on-screen text (overlays, insert props)
  sheet      work/<clip>/qa_<output>.png: frames 0.35 s after every overlay / insert / B-roll entrance, gaps
             filled, first + last frame; red tint (9:16) = where the app UI covers the frame, red box (16:9) =
             title-safe. LOOK at every frame (checklist in CLAUDE.md).
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

from common import FORMATS, ROOT, WORK, fmt_ts, job_dir, load_json, probe, save_json

# Where the platform UI covers the frame (x0, y0, x1, y1), tinted red on the sheet: 9:16 = Reels/Shorts/TikTok
# header, caption + username block and the like/comment/share column; 16:9 / 1:1 = outside the 5% title-safe box.
UI_ZONES = {(1080, 1920): [(0, 0, 1080, 210), (0, 1530, 1080, 1920), (930, 960, 1080, 1530)]}
SAFE = {(1920, 1080): (96, 54, 1824, 1026), (1080, 1080): (54, 54, 1026, 1026)}
DASHES = ("\u2014", "\u2013")


class Report:
    def __init__(self):
        self.rows = []

    def add(self, name, level, msg):
        self.rows.append({"check": name, "level": level, "msg": msg})
        print(f"[{level:4}] {name}: {msg}")

    @property
    def failed(self):
        return any(r["level"] == "FAIL" for r in self.rows)


def resolve(p):
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def ffmpeg_scan(video, hw=True):
    """One decode pass: EBU R128 loudness (integrated + true peak) and black stretches."""
    cmd = ["ffmpeg", "-hide_banner", "-nostats"] + (["-hwaccel", "cuda"] if hw else []) + [
        "-i", str(video), "-af", "ebur128=peak=true",
        "-vf", "scale=320:-2,blackdetect=d=0.25:pic_th=0.98:pix_th=0.04", "-f", "null", "-"]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0 and hw:
        return ffmpeg_scan(video, hw=False)
    err = p.stderr
    out = {"lufs": None, "tp": None, "black": []}
    if "Summary:" in err:
        s = err[err.rindex("Summary:"):]
        m = re.search(r"I:\s+(-?[\d.]+) LUFS", s)
        out["lufs"] = float(m.group(1)) if m else None
        m = re.search(r"True peak:\s+Peak:\s+(-?[\d.]+|-inf)", s)
        out["tp"] = float(m.group(1)) if m and m.group(1) != "-inf" else None
    out["black"] = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err)]
    return out


def keyframe_gap(video, duration):
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-skip_frame", "nokey",
                        "-show_entries", "frame=pts_time", "-of", "csv=p=0", str(video)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    ts = sorted(float(x) for x in re.findall(r"[\d.]+", p.stdout))
    if not ts:
        return None
    return max(np.diff(ts + [duration]).max(initial=0), ts[0])


def strings(x):
    """Every string inside an overlay / insert props tree."""
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)


def merge_spans(spans):
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def covered(a, b, spans, frac=0.6):
    """True when most of [a, b] is covered by the spans (insert / B-roll / voice-over on screen)."""
    hit = sum(max(0.0, min(b, y) - max(a, x)) for x, y in spans)
    return hit >= (b - a) * frac


def check_cuts(rep, segs, words):
    """A cut inside a word: the word starts before a cut-in (clipped onset) or ends well after a cut-out."""
    issues = []
    for i, sg in enumerate(segs):
        joined_before = i > 0 and abs(segs[i - 1]["e"] - sg["s"]) < 0.02
        joined_after = i + 1 < len(segs) and abs(segs[i + 1]["s"] - sg["e"]) < 0.02
        for w in words:
            if not joined_before and w["s"] < sg["s"] - 0.02 and w["e"] > sg["s"] + 0.06:
                issues.append(f"cut-in at {sg['out']:.2f}s (src {sg['s']:.2f}) clips the start of '{w['w']}'")
            if not joined_after and w["s"] < sg["e"] - 0.06 and w["e"] > sg["e"] + 0.15:
                out_t = sg["out"] + sg["e"] - sg["s"]
                issues.append(f"cut-out at {out_t:.2f}s (src {sg['e']:.2f}) clips the end of '{w['w']}'")
    if issues:
        rep.add("cuts", "WARN", f"{len(issues)} cut(s) inside a word (check by ear; ASR edges can be loose): "
                + "; ".join(issues[:6]) + (" ..." if len(issues) > 6 else ""))
    else:
        rep.add("cuts", "PASS", f"{len(segs)} segments, no cut inside a word")


def check_dead_air(rep, out_words, total, fmt, cover):
    limit = 1.0 if fmt == "youtube" else 0.6
    gaps = []
    for a, b in zip(out_words, out_words[1:]):
        g0, g1 = a["e"], b["s"]
        if g1 - g0 > limit and not covered(g0, g1, cover):
            gaps.append((g0, g1))
    if out_words and total - out_words[-1]["e"] > 3.0 and not covered(out_words[-1]["e"], total, cover):
        gaps.append((out_words[-1]["e"], total))
    if gaps:
        rep.add("dead air", "WARN", f"{len(gaps)} silent gap(s) > {limit}s: "
                + ", ".join(f"{fmt_ts(a)}-{fmt_ts(b)} ({b - a:.1f}s)" for a, b in gaps[:8])
                + (" ..." if len(gaps) > 8 else ""))
    else:
        rep.add("dead air", "PASS", f"no gap between words > {limit}s")


def check_sfx_sync(rep, placed, bus, fps):
    import soundfile as sf
    if not placed:
        return
    if not bus.exists():
        rep.add("sfx sync", "WARN", f"{bus.relative_to(ROOT)} missing; re-render to check SFX timing")
        return
    info = sf.info(str(bus))
    sr = info.samplerate
    lib_path = ROOT / "sfx" / "lib" / "library.json"
    lib = {s["id"]: s for s in load_json(lib_path).get("sounds", [])} if lib_path.exists() else {}

    def span(p):
        """Where a placed sound actually plays: library takes put their peak on t, start-aligned ones begin at t."""
        s = lib.get(p["take"], {})
        start = p["t"] if p.get("align") == "start" or p.get("file") else p["t"] - s.get("peak", 0.0)
        return start, (start + p["d"]) if p.get("d") else start + s.get("dur", 1.0)

    spans = [span(p) for p in placed]
    worst, n, bad = 0.0, 0, []
    for i, p in enumerate(placed):
        if p.get("file") or p.get("d") or p.get("align") == "start" or p["t"] < 0.15 or p["take"] not in lib:
            continue
        a, b = p["t"] - 0.15, p["t"] + 0.15
        if any(j != i and x < b and y > a for j, (x, y) in enumerate(spans)):  # overlapping sounds: peak ambiguous
            continue
        i0 = int((p["t"] - 0.15) * sr)
        x, _ = sf.read(str(bus), start=max(i0, 0), stop=int((p["t"] + 0.15) * sr), always_2d=True)
        mono = x.mean(1)
        w = int(0.03 * sr)
        rms = np.sqrt(np.convolve(mono ** 2, np.ones(w) / w, "same"))
        off = (max(i0, 0) + int(np.argmax(rms))) / sr - p["t"]
        n += 1
        worst = max(worst, abs(off))
        if abs(off) > 1 / fps:
            bad.append(f"{p.get('role', p.get('cat'))}@{p['t']:.2f}s {off * 1000:+.0f}ms")
    if not n:
        rep.add("sfx sync", "PASS", f"{len(placed)} sounds, none isolated enough to measure")
    elif bad:
        rep.add("sfx sync", "FAIL", f"{len(bad)}/{n} sounds off by > 1 frame: " + ", ".join(bad[:6]))
    else:
        rep.add("sfx sync", "PASS", f"{n} isolated sounds measured, worst {worst * 1000:.0f} ms (limit {1000 / fps:.0f} ms)")


def frame_times(total, marks, fmt, extra=()):
    """Sheet frames: entrances (+0.35 s, after the animation lands), gap fill, first and last frame."""
    pts = [(0.3, "start")] + [(t + 0.35, lab) for t, lab in marks if 0 <= t < total] + [(t, "--at") for t in extra]
    pts.append((max(total - 0.15, 0), "end"))
    pts.sort()
    gap = 4.0 if fmt != "youtube" else 30.0
    filled = []
    for (a, la), (b, lb) in zip(pts, pts[1:]):
        filled.append((a, la))
        k = int((b - a) // gap)
        filled += [(a + (b - a) * j / (k + 1), "") for j in range(1, k + 1)]
    filled.append(pts[-1])
    weak = ("", "start", "end", "--at")
    kept = []
    for t, lab in filled:
        if kept and t - kept[-1][0] < 0.6:
            if lab not in weak and kept[-1][1] in weak:  # an entrance beats a filler frame
                kept[-1] = (t if kept[-1][1] != "end" else kept[-1][0], lab)
            continue
        kept.append((min(t, total - 0.05), lab))
    cap = 40
    if len(kept) > cap:
        idx = np.linspace(0, len(kept) - 1, cap).round().astype(int)
        kept = [kept[i] for i in sorted(set(idx))]
    return kept


def make_sheet(video, times, W, H, out_png):
    import cv2
    from PIL import Image, ImageDraw, ImageFont
    tw = 270 if H > W else 480 if W > H else 360
    th = int(tw * H / W)
    cols = min(8 if H > W else 4 if W > H else 6, max(len(times), 1))
    strip = 22
    rows = (len(times) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (tw + 6) + 6, rows * (th + strip + 6) + 6), (24, 24, 28))
    try:
        font = ImageFont.truetype(str(ROOT / "fonts" / "Montserrat-SemiBold.ttf"), 13)
    except OSError:
        font = ImageFont.load_default()
    sx, sy = tw / W, th / H
    safe, zones = SAFE.get((W, H)), UI_ZONES.get((W, H))
    cap = cv2.VideoCapture(str(video))
    for i, (t, lab) in enumerate(times):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, fr = cap.read()
        im = (Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)).resize((tw, th)) if ok
              else Image.new("RGB", (tw, th), (60, 0, 0)))
        if zones:
            tint = Image.new("RGBA", im.size, (0, 0, 0, 0))
            dt = ImageDraw.Draw(tint)
            for x0, y0, x1, y1 in zones:
                dt.rectangle([x0 * sx, y0 * sy, x1 * sx, y1 * sy], fill=(255, 40, 40, 70))
            im = Image.alpha_composite(im.convert("RGBA"), tint).convert("RGB")
        elif safe:
            ImageDraw.Draw(im).rectangle([safe[0] * sx, safe[1] * sy, safe[2] * sx, safe[3] * sy],
                                         outline=(255, 60, 60), width=1)
        x, y = 6 + (i % cols) * (tw + 6), 6 + (i // cols) * (th + strip + 6)
        sheet.paste(im, (x, y))
        ImageDraw.Draw(sheet).text((x + 2, y + th + 4), f"{fmt_ts(t)}  {lab}"[:44], fill=(235, 235, 235), font=font)
    cap.release()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_png)
    return out_png


def qa(target, extra=()):
    from render import apply_style, build_timeline, remap_words, to_out_time
    rep = Report()
    target = resolve(target)
    plan = None
    if target.suffix.lower() == ".json":
        plan = apply_style(load_json(target))
        src = resolve(plan["source"])
        fmt = plan.get("format", "reel")
        video = resolve(plan.get("output", f"output/{src.stem}_{fmt}.mp4"))
        jd = job_dir(src)
    else:
        video, fmt, jd = target, None, WORK / "_qa"
    if not video.exists():
        rep.add("render", "FAIL", f"{video} does not exist; render the plan first")
        return rep
    if plan is not None and target.stat().st_mtime > video.stat().st_mtime:
        rep.add("render", "WARN", "the plan was edited after this render; re-render, then QA again")
    info = probe(video)
    W, H = info["width"], info["height"]
    print(f"QA {video.relative_to(ROOT) if video.is_relative_to(ROOT) else video}  "
          f"({W}x{H}, {info['fps']:.2f} fps, {fmt_ts(info['duration'])})")

    # ---- format ----
    total = info["duration"]
    segs, words, overlays, inserts, broll = [], [], [], [], []
    if plan is not None:
        segs, total = build_timeline(plan)
        want = FORMATS[fmt]
        fps = plan.get("fps", 30)
        probs = []
        if (W, H) != want:
            probs.append(f"{W}x{H}, expected {want[0]}x{want[1]}")
        if abs(info["fps"] - fps) > 0.05:
            probs.append(f"{info['fps']:.2f} fps, expected {fps}")
        if not info["has_audio"]:
            probs.append("no audio stream")
        if abs(info["duration"] - total) > 0.15:
            probs.append(f"{info['duration']:.2f}s long, plan is {total:.2f}s")
        rep.add("format", "FAIL" if probs else "PASS",
                "; ".join(probs) if probs else f"{W}x{H} @ {fps} fps, audio, {total:.1f}s as planned")
    else:
        fmt = {v: k for k, v in FORMATS.items()}.get((W, H), "reel" if H > W else "youtube")
        fps = info["fps"]
        rep.add("format", "PASS" if info["has_audio"] else "FAIL",
                f"{W}x{H} @ {fps:.2f} fps, audio={'yes' if info['has_audio'] else 'NO'}")

    # ---- loudness + black frames (one decode) ----
    scan = ffmpeg_scan(video)
    target_lufs = (plan or {}).get("audio", {}).get("lufs", -14)
    if scan["lufs"] is None:
        rep.add("loudness", "FAIL", "could not measure (no audio?)")
    else:
        ok = abs(scan["lufs"] - target_lufs) <= 1.5 and (scan["tp"] is None or scan["tp"] <= -1.0)
        rep.add("loudness", "PASS" if ok else "FAIL",
                f"{scan['lufs']:.1f} LUFS (target {target_lufs}), true peak {scan['tp']} dBTP (limit -1)")
    if scan["black"]:
        rep.add("black", "WARN", "pure black at " + ", ".join(f"{fmt_ts(a)}-{fmt_ts(b)}" for a, b in scan["black"][:6]))
    else:
        rep.add("black", "PASS", "no black stretches")
    kg = keyframe_gap(video, info["duration"])
    if kg is not None:
        rep.add("keyframes", "PASS" if kg <= 2.1 else "WARN", f"longest keyframe gap {kg:.2f}s (want <= 2 s)")

    marks = []
    if plan is not None:
        overlays = [o for o in (to_out_time(o, segs) for o in plan.get("overlays", [])) if o]
        for o in overlays:
            if o["t"] < 0:
                o["t"] = max(total + o["t"], 0)
        inserts = [x for x in (to_out_time(b, segs) for b in plan.get("inserts", [])) if x]
        broll = [x for x in (to_out_time(b, segs) for b in plan.get("broll", [])) if x]
        vos = [x for x in (to_out_time(v, segs) for v in plan.get("voiceover", [])) if x]
        tr = jd / "transcript.json"
        transcript = load_json(tr) if tr.exists() else None
        if transcript:
            words = remap_words(transcript, segs)
            check_cuts(rep, segs, transcript["words"])
        cover = [(b["t"], b["t"] + b.get("d", 2.5)) for b in inserts + broll]
        for v in vos:
            try:
                import soundfile as sf
                cover.append((v["t"], v["t"] + sf.info(str(resolve(v["file"]))).duration))
            except Exception:
                pass
        cover = merge_spans(cover)
        if words:
            check_dead_air(rep, words, total, fmt, cover)

        # ---- sfx sync (only when the saved timeline is this plan's render) ----
        tl_path = jd / "last_render_timeline.json"
        if tl_path.exists():
            tl = load_json(tl_path)
            rel = video.relative_to(ROOT).as_posix() if video.is_relative_to(ROOT) else str(video)
            # the timeline is written right after the encode; a later render of another plan overwrites it
            fresh = 0 <= tl_path.stat().st_mtime - video.stat().st_mtime < 120
            same = fresh and (tl.get("output") == rel if "output" in tl else abs(tl.get("total", -1) - total) < 0.01)
            if same:
                check_sfx_sync(rep, tl.get("sfx", []), jd / "render_tmp" / "sfx_bus.wav", fps)

        # ---- format rules ----
        changes = sorted({sg["out"] for sg in segs[1:]} | {o["t"] for o in overlays}
                         | {b["t"] for b in inserts + broll} | {b["t"] + b.get("d", 2.5) for b in inserts + broll})
        if fmt in ("reel", "square"):
            notes = []
            if not 15 <= total <= 60:
                notes.append(f"length {total:.1f}s (reels: 15-60 s)")
            if words and words[0]["s"] > 0.8:
                notes.append(f"speech starts at {words[0]['s']:.1f}s (hook should be heard at once)")
            if not any(o["type"] in ("hook", "headline") and o["t"] <= 1.5 for o in overlays) and not any(
                    b["t"] <= 0.5 for b in inserts):
                notes.append("no hook/headline on screen by 1.5 s")
            if not any(o["type"] == "cta" for o in overlays):
                notes.append("no CTA at the end")
            pts = [0.0] + changes + [total]
            longest = max(((b - a, a) for a, b in zip(pts, pts[1:])), default=(0, 0))
            if longest[0] > 8:
                notes.append(f"{longest[0]:.1f}s with no cut/overlay/insert from {fmt_ts(longest[1])} (aim <= 4-8 s)")
            rep.add("reel rules", "WARN" if notes else "PASS", "; ".join(notes) if notes else
                    f"{total:.1f}s, hook by 1.5 s, CTA, longest static stretch {longest[0]:.1f}s")
        elif fmt == "youtube" and total > 90:
            notes = []
            breaks = sorted({o["t"] for o in overlays if o["type"] in ("callout", "chapter", "lower_third", "behind")}
                            | {b["t"] for b in inserts + broll} | {sg["out"] for sg in segs if sg.get("push")})
            pts = [0.0] + breaks + [total]
            longest = max(((b - a, a) for a, b in zip(pts, pts[1:])), default=(0, 0))
            if longest[0] > 60:
                notes.append(f"{longest[0]:.0f}s with no pattern break from {fmt_ts(longest[1])} "
                             f"(callout, chapter, insert, B-roll or push every 30-60 s)")
            if total > 120:
                late = [o.get("text") or o.get("title") or o["type"] for o in overlays
                        if o["t"] + o.get("d", 2.5) > total - 20 and o["type"] != "cta"]
                late += [b.get("template", "broll") for b in inserts + broll if b["t"] + b.get("d", 2.5) > total - 20]
                if late:
                    notes.append(f"graphics in the last 20 s (end-screen area): {', '.join(map(str, late[:5]))}")
            rep.add("youtube", "WARN" if notes else "PASS", "; ".join(notes) if notes else
                    f"pattern break at least every {longest[0]:.0f}s, last 20 s clear")

        # ---- on-screen copy ----
        dashed = [s for o in overlays for s in strings({k: v for k, v in o.items() if k != "type"}) if any(d in s for d in DASHES)]
        dashed += [s for b in inserts for s in strings(b.get("props", {})) if any(d in s for d in DASHES)]
        rep.add("copy", "WARN" if dashed else "PASS",
                ("em/en dash on screen (reads as AI-written; use a comma, colon or full stop): "
                 + "; ".join(f"'{s[:40]}'" for s in dashed[:4])) if dashed else "no em/en dashes on screen")

        def label(o):
            txt = o.get("text") or o.get("title") or o.get("label") or o.get("box") or ""
            return f"{o['type']} {txt}".strip()
        marks = ([(o["t"], label(o)) for o in overlays] + [(b["t"], f"insert {b.get('template', '')}") for b in inserts]
                 + [(b["t"], "broll") for b in broll])

    # ---- sheet ----
    sheet = make_sheet(video, frame_times(total, marks, fmt, extra), W, H, jd / f"qa_{video.stem}.png")
    rep.add("sheet", "INFO", f"{sheet.relative_to(ROOT)}  (look at every frame: face clear, no text under the "
            f"red UI zones, captions readable, every visual matches its words, a deliberate last frame)")
    save_json({"video": str(video), "rows": rep.rows}, jd / f"qa_{video.stem}.json")
    return rep


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="vw qa", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="edit plan (work/<clip>/edit_*.json) or a video file")
    ap.add_argument("--at", default="", help="extra sheet frames, output seconds: 3.2,7.5")
    a = ap.parse_args(argv)
    extra = [float(x) for x in a.at.split(",") if x.strip()]
    rep = qa(a.target, extra)
    n = {lv: sum(1 for r in rep.rows if r["level"] == lv) for lv in ("PASS", "WARN", "FAIL")}
    print(f"\n{'FAILED' if rep.failed else 'OK'}: {n['PASS']} pass, {n['WARN']} warn, {n['FAIL']} fail")
    sys.exit(1 if rep.failed else 0)


if __name__ == "__main__":
    main()
