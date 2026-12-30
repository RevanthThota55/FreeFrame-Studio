"""Reference videos and named editing styles ("edit this in nick style").

  vw ref <url> [<url> ...]                    download + analyse into reference/
  vw ref <url> ... --style nick [--lang en]   ...into the style library reference/nick/ (--lang also transcribes
                                              each reel to measure speech pace)
  vw ref                                      (re)analyse references that have no summary yet
  vw ref ... --cookies-from-browser firefox   private / login-walled posts
  vw ref --update                             update yt-dlp (sites change; do this when a download breaks)
  vw style                                    list styles      vw style nick   show one style
  vw style nick --finalize                    lock the playbook once it was written from 5-10 reels

Uses yt-dlp (github.com/yt-dlp/yt-dlp, Unlicense). Each reference becomes <creator>_<id>.mp4 plus:
  .info.json  yt-dlp metadata            .jpg        thumbnail
  _sheet.png  24 frames over the video   _hook.png   the first 6 s at 2 fps (the hook is most of a style)
  .ref.json   url, creator, duration, size, hard cuts, average shot, words per minute (if transcribed)
A style folder also holds style.json (name, label, plan "preset", aggregate "stats") and STYLE.md (the editing
playbook Claude follows). Plans use a style with "style": "<name>"; render.py merges its preset under the plan.
Reference media belongs to its creators: reference/ is gitignored and is for studying technique only.
"""
import argparse
import datetime
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

from common import ROOT, load_json, probe, run, save_json

REF = ROOT / "reference"
VIDEO_EXT = {".mp4", ".mkv", ".webm", ".mov"}


def download(url, dest, cookies=None):
    import yt_dlp

    dest.mkdir(parents=True, exist_ok=True)
    last = [-1]

    def progress(d):
        if d["status"] == "downloading" and d.get("total_bytes"):
            pct = int(100 * d["downloaded_bytes"] / d["total_bytes"]) // 25 * 25
            if pct != last[0]:
                last[0] = pct
                print(f"  downloading {d.get('info_dict', {}).get('id', '')}: {pct}%", flush=True)

    opts = {
        # Best quality up to 1920 px tall (covers 1080x1920 reels and 1080p landscape), merged to mp4.
        "format": "bv*[height<=1920][ext=mp4]+ba[ext=m4a]/bv*[height<=1920]+ba/b[height<=1920]/bv*+ba/b",
        "merge_output_format": "mp4",
        "outtmpl": str(dest / "%(channel,uploader,uploader_id)s_%(id)s.%(ext)s"),
        "restrictfilenames": True, "noplaylist": True, "writeinfojson": True, "writethumbnail": True,
        "postprocessors": [{"key": "FFmpegThumbnailsConvertor", "format": "jpg"}],
        "quiet": True, "no_warnings": True, "noprogress": True, "progress_hooks": [progress],
    }
    if cookies:
        opts["cookiesfrombrowser"] = (cookies,)
    print(f"Fetching {url}", flush=True)
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        path = (info.get("requested_downloads") or [{}])[0].get("filepath") or ydl.prepare_filename(info)
    return Path(path), info


def scene_cuts(video, threshold=0.3, merge=0.25):
    """Hard cuts (big frame-to-frame change); detections closer than `merge` s are one cut."""
    p = subprocess.run(["ffmpeg", "-v", "info", "-i", str(video), "-vf", f"select='gt(scene,{threshold})',showinfo",
                        "-an", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    cuts = []
    for t in (float(x) for x in re.findall(r"pts_time:([0-9.]+)", p.stderr)):
        if not cuts or t - cuts[-1] > merge:
            cuts.append(round(t, 2))
    return cuts


def pace(video, lang):
    """Words per minute of speech and the share of the video that is talk (from a word-timed transcript)."""
    from transcribe import transcribe
    words = transcribe(video, lang).get("words", [])
    if len(words) < 5:
        return {}
    talk = sum(float(w["e"]) - float(w["s"]) for w in words)
    gaps = [float(b["s"]) - float(a["e"]) for a, b in zip(words, words[1:])]
    return {"words": len(words), "wpm": round(60 * len(words) / max(float(words[-1]["e"] - words[0]["s"]), 1), 1),
            "first_word_s": round(float(words[0]["s"]), 2), "pauses_over_0_4s": int(sum(g > 0.4 for g in gaps)),
            "talk_ratio": round(talk / probe(video)["duration"], 2)}


def analyse(video, info=None, url=None, lang=None):
    meta = video.with_suffix(".info.json")
    if info is None and meta.exists():
        info = load_json(meta)
    info = info or {}
    pr = probe(video)
    dur = pr["duration"]
    vertical = pr["height"] >= pr["width"]
    size = "180:320" if vertical else "320:180"
    sheet, hook = video.with_name(video.stem + "_sheet.png"), video.with_name(video.stem + "_hook.png")
    run(["ffmpeg", "-y", "-v", "error", "-i", video, "-vf", f"fps=24/{dur:.3f},scale={size},tile=8x3",
         "-frames:v", "1", sheet])
    run(["ffmpeg", "-y", "-v", "error", "-t", "6", "-i", video, "-vf", f"fps=2,scale={size},tile=6x2",
         "-frames:v", "1", hook])
    cuts = scene_cuts(video)
    summary = {
        "url": url or info.get("webpage_url") or info.get("original_url"),
        "file": video.relative_to(ROOT).as_posix(), "sheet": sheet.relative_to(ROOT).as_posix(),
        "hook": hook.relative_to(ROOT).as_posix(),
        "creator": info.get("channel") or info.get("uploader") or info.get("uploader_id"),
        "title": info.get("title"), "description": (info.get("description") or "")[:600],
        "upload_date": info.get("upload_date"), "likes": info.get("like_count"), "comments": info.get("comment_count"),
        "duration": round(dur, 2), "width": pr["width"], "height": pr["height"], "fps": round(pr["fps"], 2),
        "cuts": cuts, "shots": len(cuts) + 1, "avg_shot_s": round(dur / (len(cuts) + 1), 2),
    }
    if lang:
        summary.update(pace(video, lang))
    save_json(summary, video.with_suffix(".ref.json"))
    print(f"  {video.name}: {dur:.1f}s {pr['width']}x{pr['height']}, {len(cuts)} hard cuts "
          f"(avg shot {summary['avg_shot_s']}s){', %s wpm' % summary['wpm'] if 'wpm' in summary else ''}", flush=True)
    return summary


# ---------------------------------------------------------------------------------------------- styles
def style_dir(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", name or ""):
        raise SystemExit(f"bad style name {name!r}: use lowercase letters, digits, - or _")
    return REF / name


# A style is what a creator does REPEATEDLY, so one video is never enough: a style collects 5-10 of their reels,
# and only becomes usable ("ready") once its playbook was written from all of them and finalised.
MIN_REELS, MAX_REELS = 5, 10
PLACEHOLDER = "Not written yet"


def style_status(st, d):
    """draft (collecting reels) -> study (enough reels, playbook not finalised) -> ready; stale = reels changed
    after finalising (still usable, re-study soon)."""
    n = len(st.get("refs", []))
    if n < MIN_REELS:
        return "draft"
    md = d / "STYLE.md"
    studied = st.get("studied") or []
    if len(studied) < MIN_REELS or not md.exists() or PLACEHOLDER in md.read_text(encoding="utf-8"):
        return "study"
    return "ready" if sorted(studied) == sorted(st["refs"]) else "stale"


def board(d, refs):
    """_board.png: one row per reel = its hook (first 6 s at 1 fps) + 6 frames across the rest, so what the
    creator repeats (and what was a one-off) is visible at a glance."""
    rows = []
    for i, r in enumerate(refs):
        video, row = ROOT / r["file"], d / f"_row{i}.png"
        fit = "scale=120:213:force_original_aspect_ratio=decrease,pad=120:213:(ow-iw)/2:(oh-ih)/2:color=black"
        run(["ffmpeg", "-y", "-v", "error", "-i", video, "-filter_complex",
             f"[0:v]split[x][y];[x]trim=0:6,setpts=PTS-STARTPTS,fps=1,{fit},tile=6x1[a];"
             f"[y]fps=6/{r['duration']:.3f},{fit},tile=6x1[b];[a]pad=iw+12:ih[a2];[a2][b]hstack",
             "-frames:v", "1", row])
        rows.append(row)
    if rows:
        ins = [x for row in rows for x in ("-i", row)]
        run(["ffmpeg", "-y", "-v", "error", *ins, "-filter_complex",
             f"vstack=inputs={len(rows)}" if len(rows) > 1 else "null", "-frames:v", "1", d / "_board.png"])
    for row in rows:
        row.unlink()


def update_style(name, make_board=True):
    """Create style.json if missing and refresh its ref list, aggregate stats, status and board."""
    d = style_dir(name)
    d.mkdir(parents=True, exist_ok=True)
    path = d / "style.json"
    st = load_json(path) if path.exists() else {
        "name": name, "label": name.title(), "creator": None, "summary": "", "formats": ["reel"], "preset": {}}
    refs = [load_json(f) for f in sorted(d.glob("*.ref.json"))]
    old = set(st.get("refs", []))
    st["refs"] = [r["file"] for r in refs]
    st["creator"] = st.get("creator") or next((r["creator"] for r in refs if r.get("creator")), None)
    if refs:
        vals = lambda k: [r[k] for r in refs if r.get(k) is not None]
        span = lambda k: [round(min(vals(k)), 2), round(max(vals(k)), 2)] if vals(k) else None
        mean = lambda k: round(statistics.mean(vals(k)), 2) if vals(k) else None
        st["stats"] = {"refs": len(refs), "duration_median": round(statistics.median(vals("duration")), 1),
                       "avg_shot_s": mean("avg_shot_s"), "avg_shot_range": span("avg_shot_s"),
                       "wpm": mean("wpm"), "wpm_range": span("wpm"), "first_word_s": mean("first_word_s"),
                       "cuts_per_min": round(60 * sum(len(r["cuts"]) for r in refs) / sum(vals("duration")), 1)}
    if not (d / "STYLE.md").exists():
        (d / "STYLE.md").write_text(f"# {st['label']} style\n\n{PLACEHOLDER}: collect {MIN_REELS}-{MAX_REELS} reels, "
                                    f"study _board.png and every reel's _hook.png / _sheet.png, then describe what "
                                    f"repeats across them (hook, pacing, captions, graphics, sound, cover) and fill "
                                    f"the preset in style.json. Then run `vw style {name} --finalize`.\n",
                                    encoding="utf-8")
    st["status"] = style_status(st, d)
    st["min_reels"], st["max_reels"] = MIN_REELS, MAX_REELS
    st["updated"] = datetime.date.today().isoformat()
    save_json(st, path)
    if make_board and (set(st["refs"]) != old or not (d / "_board.png").exists()):
        board(d, refs)
    return st


def finalize(name):
    """Lock the playbook to the reels it was written from. Refuses unless 5-10 reels + a written playbook + preset."""
    d = style_dir(name)
    st = update_style(name)
    n, problems = len(st["refs"]), []
    if n < MIN_REELS:
        problems.append(f"only {n} reel(s): a style needs at least {MIN_REELS} of the creator's reels "
                        f"(add {MIN_REELS - n} more with `vw ref <links> --style {name}`)")
    if n > MAX_REELS:
        problems.append(f"{n} reels: keep the {MAX_REELS} most representative and delete the rest")
    md = d / "STYLE.md"
    if not md.exists() or PLACEHOLDER in md.read_text(encoding="utf-8"):
        problems.append("STYLE.md is not written yet (study _board.png + each _hook.png/_sheet.png first)")
    if not st.get("preset"):
        problems.append("style.json has an empty preset")
    if problems:
        raise SystemExit(f"Can't finalise '{name}':\n  - " + "\n  - ".join(problems))
    st["studied"], st["finalized"] = list(st["refs"]), datetime.date.today().isoformat()
    st["status"] = style_status(st, d)
    save_json(st, d / "style.json")
    print(f"Style '{name}' is ready: playbook locked to {n} reels.")


def styles():
    return [load_json(f) for f in sorted(REF.glob("*/style.json"))] if REF.exists() else []


def style_main(argv):
    ap = argparse.ArgumentParser(prog="vw style", description="List styles, show one, or finalise its playbook.")
    ap.add_argument("name", nargs="?")
    ap.add_argument("--finalize", action="store_true",
                    help=f"lock the playbook (needs {MIN_REELS}-{MAX_REELS} reels, a written STYLE.md and a preset)")
    a = ap.parse_args(argv)
    if not a.name:
        for st in styles():
            st = update_style(st["name"], make_board=False)
            s = st.get("stats", {})
            print(f"{st['name']:<12} {st['status']:<6} {len(st['refs'])}/{MIN_REELS}+ reels  {st.get('label', ''):<36} "
                  f"shot {s.get('avg_shot_s')}s, {s.get('wpm')} wpm")
        return
    d = style_dir(a.name)
    if not (d / "style.json").exists():
        raise SystemExit(f"no style '{a.name}' (have: {', '.join(s['name'] for s in styles()) or 'none'})")
    if a.finalize:
        return finalize(a.name)
    st = update_style(a.name)
    print(f"{st['label']} ({st['name']})  creator: {st.get('creator')}  status: {st['status']} "
          f"({len(st['refs'])} reels; needs {MIN_REELS}-{MAX_REELS})\n{st.get('summary', '')}\n"
          f"stats: {st.get('stats')}\npreset: {st.get('preset')}\nplaybook: {(d / 'STYLE.md').relative_to(ROOT)}"
          f"\nboard: {(d / '_board.png').relative_to(ROOT)}")


def update():
    uv = shutil.which("uv")
    cmd = ([uv, "pip", "install", "--python", sys.executable, "-U", "yt-dlp[default]"] if uv
           else [sys.executable, "-m", "pip", "install", "-U", "yt-dlp[default]"])
    subprocess.run(cmd, check=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("urls", nargs="*")
    ap.add_argument("--style", help="save into the style library reference/<style>/")
    ap.add_argument("--lang", choices=["en", "hi", "te"], help="also transcribe to measure speech pace")
    ap.add_argument("--cookies-from-browser", metavar="BROWSER", help="firefox, edge, chrome, brave ...")
    ap.add_argument("--update", action="store_true", help="update yt-dlp first")
    a = ap.parse_args(argv)
    if a.update:
        update()
    dest = style_dir(a.style) if a.style else REF
    failed = 0
    for i, url in enumerate(a.urls):
        have = len(list(dest.glob("*.ref.json"))) if a.style and dest.exists() else 0
        if a.style and have >= MAX_REELS:
            print(f"  skipped {len(a.urls) - i} link(s): style '{a.style}' already has {MAX_REELS} reels "
                  f"(the maximum). Delete one first to swap it.", flush=True)
            break
        try:
            video, info = download(url, dest, a.cookies_from_browser)
            analyse(video, info, url, a.lang)
        except Exception as e:  # noqa: BLE001 - report and keep going with the other URLs
            failed += 1
            print(f"  failed: {str(e).strip().splitlines()[-1][:300]}\n  Sites change often: try `vw ref --update`, "
                  f"or --cookies-from-browser firefox for private/login-walled posts.", flush=True)
    if not a.urls and not a.update:
        todo = [f for f in sorted(dest.rglob("*")) if f.suffix.lower() in VIDEO_EXT
                and not f.with_suffix(".ref.json").exists()] if dest.exists() else []
        for f in todo:
            analyse(f, lang=a.lang)
        print(f"Analysed {len(todo)} reference(s)." if todo else "All references analysed.")
    if a.style:
        st = update_style(a.style)
        n = len(st["refs"])
        print(f"Style '{a.style}': {n} reel(s), status {st['status']}"
              + (f" (needs {MIN_REELS - n} more before it can be studied)" if n < MIN_REELS else ""))
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
