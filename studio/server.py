"""FreeFrame Studio — local dashboard backend.

Wraps the offline pipeline (pipeline/*.py) in a small HTTP API and serves the built web UI.
Everything stays on this machine. GPU jobs (prep / render) run one at a time; Claude jobs drive the
user's own Claude Code CLI (`claude -p`), so whatever account it is logged into — Pro/Max
subscription or API key — is what edits the video.

  .\\vw.cmd studio            -> http://127.0.0.1:7878
"""
import asyncio
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

import promptlab

ROOT = Path(__file__).resolve().parent.parent
INPUT, WORK, OUTPUT = ROOT / "input", ROOT / "work", ROOT / "output"
PY = ROOT / "envs" / "main" / "Scripts" / "python.exe"
if not PY.exists():
    PY = Path(sys.executable)
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
LANGS = {"en": "English", "hi": "हिन्दी", "te": "తెలుగు"}
CAPTION_STYLES = ["bold_pop", "hormozi", "word", "clean", "minimal"]
REFS = ROOT / "reference"
MEDIA_ROOTS = {"input": INPUT, "output": OUTPUT, "work": WORK, "broll": ROOT / "broll", "music": ROOT / "music",
               "brand": ROOT / "brand", "reference": REFS}

app = FastAPI(title="FreeFrame Studio")


# ---------------------------------------------------------------- helpers
def jload(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def jsave(obj, p):
    tmp = Path(str(p) + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def rel(p):
    return Path(p).resolve().relative_to(ROOT).as_posix()


def media_url(p):
    return "/media/" + rel(p)


def safe_id(pid):
    if not pid or "/" in pid or "\\" in pid or pid.startswith("."):
        raise HTTPException(400, "bad id")
    return pid


def source_for(pid):
    for f in INPUT.iterdir():
        if f.stem == pid and f.suffix.lower() in VIDEO_EXT:
            return f
    raise HTTPException(404, f"no source video for {pid}")


_probe_cache = {}


def probe(path):
    key = (str(path), path.stat().st_mtime)
    if key not in _probe_cache:
        out = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format",
                              str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        try:
            info = json.loads(out.stdout)
            v = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
            _probe_cache[key] = {"duration": float(info["format"]["duration"]),
                                 "width": int(v.get("width", 0)), "height": int(v.get("height", 0))}
        except Exception:
            _probe_cache[key] = {"duration": 0, "width": 0, "height": 0}
    return _probe_cache[key]


def thumb_for(video, out_jpg, at=1.0):
    if not out_jpg.exists() or out_jpg.stat().st_mtime < video.stat().st_mtime:
        out_jpg.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(at), "-i", str(video), "-frames:v", "1",
                        "-vf", "scale=640:-2", "-q:v", "4", str(out_jpg)], capture_output=True)
    return out_jpg


def plan_outputs(pid):
    """Rendered videos that came from this project's plans."""
    outs = []
    for p in sorted((WORK / pid).glob("edit_*.json")):
        try:
            o = ROOT / jload(p).get("output", "")
        except Exception:
            continue
        if o.is_file():
            outs.append(o)
    return outs


def project_summary(src):
    pid = src.stem
    jd = WORK / pid
    tr = jd / "transcript.json"
    lang, words = None, 0
    if tr.exists():
        try:
            t = jload(tr)
            lang, words = t.get("lang"), len(t.get("words", []))
        except Exception:
            pass
    plans = sorted(p.stem for p in jd.glob("edit_*.json")) if jd.exists() else []
    info = probe(src)
    outs = plan_outputs(pid) if jd.exists() else []
    return {
        "id": pid, "file": src.name, "source": media_url(src), "size": src.stat().st_size,
        "mtime": src.stat().st_mtime, "lang": lang, "prepped": tr.exists(), "words": words,
        "plans": plans, "renders": len(outs), "thumb": f"/api/projects/{pid}/thumb.jpg", **info,
    }


# ---------------------------------------------------------------- jobs
class Job:
    def __init__(self, kind, project, title, cmd=None, cwd=ROOT):
        self.id = uuid.uuid4().hex[:10]
        self.kind, self.project, self.title, self.cmd, self.cwd = kind, project, title, cmd, cwd
        self.status, self.events, self.created = "queued", [], time.time()
        self.started = self.ended = None
        self.result, self.session_id, self.proc = None, None, None
        self.stdin_text = None  # long prompts go through stdin (Windows caps command lines)

    def emit(self, type_, **data):
        self.events.append({"i": len(self.events), "type": type_, "t": time.time(), **data})

    def public(self):
        return {k: getattr(self, k) for k in ("id", "kind", "project", "title", "status", "created", "started",
                                              "ended", "result", "session_id")} | {"n_events": len(self.events)}


JOBS: dict[str, Job] = {}
GPU_Q: "queue.Queue[Job]" = queue.Queue()


def child_env():
    env = os.environ.copy()
    env.update(HF_HOME=str(ROOT / "models" / "hf"), PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    return env


def run_process(job, line_handler=None):
    job.status, job.started = "running", time.time()
    job.emit("status", status="running")
    try:
        job.proc = subprocess.Popen(job.cmd, cwd=job.cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    stdin=subprocess.PIPE if job.stdin_text else subprocess.DEVNULL, env=child_env(),
                                    text=True, encoding="utf-8", errors="replace", bufsize=1,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if job.stdin_text:
            def feed(p=job.proc, text=job.stdin_text):
                try:
                    p.stdin.write(text)
                    p.stdin.close()
                except OSError:
                    pass
            threading.Thread(target=feed, daemon=True).start()
        for line in job.proc.stdout:
            line = line.rstrip("\n")
            if line_handler:
                line_handler(job, line)
            elif line.strip():
                job.emit("log", text=line)
        code = job.proc.wait()
        job.status = "done" if code == 0 else ("cancelled" if job.status == "cancelling" else "failed")
    except Exception as e:  # noqa: BLE001
        job.emit("log", text=f"error: {e}")
        job.status = "failed"
    job.ended = time.time()
    job.emit("status", status=job.status)


def gpu_worker():
    while True:
        job = GPU_Q.get()
        if job.status == "cancelled":
            continue
        run_process(job)


threading.Thread(target=gpu_worker, daemon=True).start()


def submit_gpu(kind, project, title, args, result=None):
    job = Job(kind, project, title, [str(PY), str(ROOT / "pipeline" / "vw.py"), *args])
    job.result = result
    JOBS[job.id] = job
    job.emit("status", status="queued")
    GPU_Q.put(job)
    return job


# ---------------------------------------------------------------- Claude (user's own Claude Code CLI)
def claude_bin():
    return shutil.which("claude") or shutil.which("claude.cmd") or shutil.which("claude.exe")


def claude_line(job, line):
    try:
        ev = json.loads(line)
    except json.JSONDecodeError:
        if line.strip():
            job.emit("log", text=line)
        return
    t = ev.get("type")
    if t == "system" and ev.get("subtype") == "init":
        job.session_id = ev.get("session_id")
        job.emit("claude_init", model=ev.get("model"), session_id=job.session_id)
    elif t == "assistant":
        for block in ev.get("message", {}).get("content", []):
            if block.get("type") == "text" and block.get("text", "").strip():
                job.emit("claude_text", text=block["text"])
            elif block.get("type") == "tool_use":
                inp = block.get("input", {})
                summary = inp.get("description") or inp.get("command") or inp.get("file_path") or inp.get("pattern") or ""
                job.emit("claude_tool", tool=block.get("name"), summary=str(summary)[:300])
    elif t == "result":
        job.result = {"text": ev.get("result"), "cost_usd": ev.get("total_cost_usd"),
                      "turns": ev.get("num_turns"), "duration_ms": ev.get("duration_ms"),
                      "is_error": ev.get("is_error")}
        job.emit("claude_result", **job.result)


CLAUDE_BRIEF = """You are the editor inside FreeFrame Studio (a local dashboard). Follow the playbook in CLAUDE.md.
Project: {pid}
Source video: {src}
Work folder: work/{pid}/ (transcript.md, transcript.json, faces.json, edit_*.json plans)
Rules for this session:
- Run pipeline commands with: envs/main/Scripts/python.exe pipeline/vw.py <prep|render> ...  (from the project root)
- If the transcript does not exist yet, run prep first with the right --lang.
- Save each plan as work/{pid}/edit_<name>.json so the dashboard shows it, then render it.
- Finish with a short summary: what you cut and why, plus the posting caption / chapters.

User request:
{prompt}"""


# ---------------------------------------------------------------- API
@app.get("/api/system")
def system():
    gpu = None
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.used,temperature.gpu,utilization.gpu,driver_version",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5).stdout.strip()
        n, mt, mu, temp, util, drv = [x.strip() for x in out.splitlines()[0].split(",")]
        # newer NVIDIA drivers report decimals here (e.g. temperature "40.38"), so go through float first
        gpu = {"name": n, "mem_total": int(float(mt)), "mem_used": int(float(mu)), "temp": int(float(temp)),
               "util": int(float(util)), "driver": drv}
    except Exception:
        pass
    cb = claude_bin()
    claude = None
    if cb:
        try:
            claude = subprocess.run([cb, "--version"], capture_output=True, text=True, timeout=15).stdout.strip()
        except Exception:
            claude = "installed"
    envs = {e: (ROOT / "envs" / e).exists() for e in ("main", "tts", "indicf5")}
    models = {"whisper_te": (ROOT / "models" / "whisper-telugu-ct2").exists(),
              "hf_cache": (ROOT / "models" / "hf").exists()}
    return {"gpu": gpu, "claude": claude, "ffmpeg": bool(shutil.which("ffmpeg")), "envs": envs, "models": models,
            "langs": LANGS, "caption_styles": CAPTION_STYLES, "queue": GPU_Q.qsize()}


@app.get("/api/projects")
def projects():
    INPUT.mkdir(exist_ok=True)
    items = [project_summary(f) for f in INPUT.iterdir() if f.suffix.lower() in VIDEO_EXT]
    return sorted(items, key=lambda p: -p["mtime"])


@app.get("/api/projects/{pid}")
def project(pid: str):
    return project_summary(source_for(safe_id(pid)))


@app.get("/api/projects/{pid}/thumb.jpg")
def project_thumb(pid: str):
    src = source_for(safe_id(pid))
    return FileResponse(thumb_for(src, WORK / pid / "thumb.jpg"), headers={"Cache-Control": "max-age=60"})


IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".svg"}
AUDIO_EXT = {".wav", ".mp3", ".m4a", ".flac", ".ogg"}


@app.post("/api/upload")
async def upload(file: UploadFile):
    """Videos go to input/ (they become projects), images to broll/, audio to music/."""
    name = Path(file.filename or "clip.mp4").name
    ext = Path(name).suffix.lower()
    folder = INPUT if ext in VIDEO_EXT else ROOT / "broll" if ext in IMAGE_EXT else ROOT / "music" if ext in AUDIO_EXT else None
    if folder is None:
        raise HTTPException(400, "unsupported file type")
    stem = Path(name).stem.replace(" ", "_")
    dest, k = folder / f"{stem}{ext}", 1
    while dest.exists():
        k += 1
        dest = folder / f"{stem}_{k}{ext}"
    folder.mkdir(exist_ok=True)
    with open(dest, "wb") as f:
        while chunk := await file.read(1 << 20):
            f.write(chunk)
    if ext in VIDEO_EXT:
        return {"kind": "video", "path": rel(dest), **project_summary(dest)}
    return {"kind": "image" if ext in IMAGE_EXT else "audio", "path": rel(dest), "file": dest.name}


@app.post("/api/projects/{pid}/prep")
async def prep(pid: str, req: Request):
    body = await req.json()
    lang = body.get("lang")
    if lang not in LANGS:
        raise HTTPException(400, "lang must be en, hi or te")
    src = source_for(safe_id(pid))
    args = ["prep", rel(src), "--lang", lang]
    if body.get("prompt"):
        args += ["--prompt", body["prompt"]]
    return submit_gpu("prep", pid, f"Transcribe & first cut · {LANGS[lang]}", args).public()


@app.get("/api/projects/{pid}/transcript")
def get_transcript(pid: str):
    p = WORK / safe_id(pid) / "transcript.json"
    if not p.exists():
        raise HTTPException(404, "not prepped")
    return jload(p)


@app.put("/api/projects/{pid}/transcript/words")
async def fix_words(pid: str, req: Request):
    """Body: {"edits": [{"i": word_index, "w": "corrected"}]} — fixes mis-heard words in place."""
    p = WORK / safe_id(pid) / "transcript.json"
    t = jload(p)
    for e in (await req.json()).get("edits", []):
        i = int(e["i"])
        if 0 <= i < len(t["words"]) and str(e["w"]).strip():
            t["words"][i]["w"] = str(e["w"]).strip()
    for sg in t.get("segments", []):
        if "w0" in sg and "w1" in sg:
            sg["text"] = " ".join(w["w"] for w in t["words"][sg["w0"]:sg["w1"]])
    jsave(t, p)
    return {"ok": True}


@app.get("/api/projects/{pid}/plans/{name}")
def get_plan(pid: str, name: str):
    p = WORK / safe_id(pid) / f"{safe_id(name)}.json"
    if not p.exists():
        raise HTTPException(404, "no such plan")
    plan = jload(p)
    out = ROOT / plan.get("output", "_")
    return {"plan": plan, "output": media_url(out) if out.is_file() else None,
            "output_mtime": out.stat().st_mtime if out.is_file() else None}


@app.put("/api/projects/{pid}/plans/{name}")
async def put_plan(pid: str, name: str, req: Request):
    if not name.startswith("edit_"):
        raise HTTPException(400, "plan names start with edit_")
    plan = await req.json()
    if not isinstance(plan.get("segments"), list):
        raise HTTPException(400, "plan needs segments")
    jsave(plan, WORK / safe_id(pid) / f"{safe_id(name)}.json")
    return {"ok": True}


@app.post("/api/projects/{pid}/plans/{name}/render")
def render_plan(pid: str, name: str):
    p = WORK / safe_id(pid) / f"{safe_id(name)}.json"
    if not p.exists():
        raise HTTPException(404, "no such plan")
    plan = jload(p)
    return submit_gpu("render", pid, f"Render {name.removeprefix('edit_')}", ["render", rel(p)],
                      result={"output": "/media/" + str(plan.get("output", "")).replace("\\", "/")}).public()


@app.get("/api/renders")
def renders():
    OUTPUT.mkdir(exist_ok=True)
    items = []
    for f in OUTPUT.rglob("*.mp4"):  # output/ is organised in project folders (output/<project>/[drafts/])
        if f.parent.name=="Media" and (f.parent.parent/"media-hashes.json").is_file():
            continue
        info = probe(f)
        srt = next(f.parent.glob(f"{f.stem}*.srt"), None)
        cover = f.parent / f"{f.stem}_cover.jpg"
        sub = f.relative_to(OUTPUT).with_suffix("").as_posix()
        items.append({"name": f.stem, "folder": f.parent.relative_to(OUTPUT).as_posix(), "url": media_url(f),
                      "size": f.stat().st_size, "mtime": f.stat().st_mtime, "srt": media_url(srt) if srt else None,
                      "thumb": media_url(cover) if cover.exists() else f"/api/renders/{sub}/thumb.jpg", **info})
    return sorted(items, key=lambda r: -r["mtime"])


@app.get("/api/renders/{sub:path}/thumb.jpg")
def render_thumb(sub: str):
    f = (OUTPUT / f"{sub}.mp4").resolve()
    if OUTPUT.resolve() not in f.parents or not f.is_file():
        raise HTTPException(404)
    return FileResponse(thumb_for(f, WORK / "_thumbs" / f"{sub.replace('/', '__')}.jpg", at=1.5))


# ---------------------------------------------------------------- references (style study via yt-dlp)
BROWSERS = {"chrome", "edge", "firefox", "brave", "opera", "vivaldi", "chromium"}


STYLE_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")


sys.path.insert(0, str(ROOT / "pipeline"))
from ref import MAX_REELS, MIN_REELS, PLACEHOLDER, style_status  # noqa: E402


def style_cards():
    """Named editing styles: reference/<name>/style.json (+ STYLE.md playbook). Only "ready"/"stale" ones are usable:
    a style must be studied from 5-10 of the creator's reels and finalised."""
    out = []
    for f in sorted(REFS.glob("*/style.json")) if REFS.exists() else []:
        try:
            st = jload(f)
        except Exception:
            continue
        md = f.with_name("STYLE.md")
        text = md.read_text(encoding="utf-8") if md.exists() else ""
        status = style_status(st, f.parent)
        board = f.with_name("_board.png")
        out.append({**st, "playbook": text, "playbook_path": rel(md), "written": bool(text) and PLACEHOLDER not in text,
                    "status": status, "usable": status in ("ready", "stale"), "min_reels": MIN_REELS,
                    "max_reels": MAX_REELS, "board": media_url(board) if board.is_file() else None})
    return out


def styles_line():
    cards = style_cards()
    ready = [f"{s['name']} = {s.get('label', s['name'])}" for s in cards if s["usable"]]
    drafts = [f"{s['name']} ({s['status']}, {len(s.get('refs', []))} reels)" for s in cards if not s["usable"]]
    return ("; ".join(ready) or "none ready yet") + (f". Not usable yet: {', '.join(drafts)}" if drafts else "")


@app.get("/api/styles")
def styles():
    return style_cards()


@app.get("/api/refs")
def refs():
    items = []
    for f in REFS.rglob("*.ref.json") if REFS.exists() else []:
        try:
            r = jload(f)
        except Exception:
            continue
        video, sheet = ROOT / r["file"], ROOT / r["sheet"]
        if not video.is_file():
            continue
        thumb, hook = video.with_suffix(".jpg"), ROOT / r.get("hook", "_")
        items.append({**r, "name": video.stem, "style": f.parent.name if f.parent != REFS else None,
                      "video": media_url(video), "size": video.stat().st_size, "mtime": video.stat().st_mtime,
                      "sheet": media_url(sheet) if sheet.is_file() else None,
                      "hook": media_url(hook) if hook.is_file() else None,
                      "thumb": media_url(thumb) if thumb.is_file() else None})
    return sorted(items, key=lambda r: -r["mtime"])


@app.post("/api/refs")
async def add_refs(req: Request):
    """Download one or more reference links (space/newline separated) with `vw ref`, optionally into a style."""
    body = await req.json()
    urls = [u for u in re.split(r"\s+", body.get("url", "")) if re.match(r"https?://", u)]
    if not urls:
        raise HTTPException(400, "Paste a video link (Instagram, YouTube, TikTok, X ...)")
    args = [str(PY), str(ROOT / "pipeline" / "vw.py"), "ref", *urls]
    style = (body.get("style") or "").strip().lower()
    if style:
        if not STYLE_RE.fullmatch(style):
            raise HTTPException(400, "Style names: lowercase letters, digits, - or _ (e.g. nick)")
        have = len(list((REFS / style).glob("*.ref.json"))) if (REFS / style).exists() else 0
        if have >= MAX_REELS:
            raise HTTPException(400, f"'{style}' already has {MAX_REELS} reels (the maximum). Delete one to swap it.")
        if have + len(urls) > MAX_REELS:
            raise HTTPException(400, f"'{style}' has {have} reels; add at most {MAX_REELS - have} more (max {MAX_REELS}).")
        args += ["--style", style]
    if body.get("lang") in LANGS:
        args += ["--lang", body["lang"]]
    if body.get("cookies") in BROWSERS:
        args += ["--cookies-from-browser", body["cookies"]]
    host = re.sub(r"^www\.", "", urls[0].split("/")[2])
    title = f"Reference{f' · {style}' if style else ''} · {host}" + (f" +{len(urls) - 1}" if len(urls) > 1 else "")
    job = Job("ref", "references", title, args)
    JOBS[job.id] = job
    job.emit("status", status="queued")
    threading.Thread(target=run_process, args=(job,), daemon=True).start()  # network-bound: skip the GPU queue
    return job.public()


@app.delete("/api/refs/{name}")
def delete_ref(name: str, style: str | None = None):
    name = safe_id(name)
    folder = REFS / safe_id(style) if style else REFS
    files = [f for f in folder.glob(f"{name}*") if f.stem.split(".")[0] in (name, f"{name}_sheet", f"{name}_hook")]
    if not files:
        raise HTTPException(404)
    for f in files:
        f.unlink()
    if style and (folder / "style.json").exists():  # refresh the style's ref list + stats
        subprocess.run([str(PY), str(ROOT / "pipeline" / "vw.py"), "style", style], capture_output=True, env=child_env())
    return {"ok": True, "removed": len(files)}


@app.post("/api/reveal")
async def reveal(req: Request):
    """Open Explorer with the file selected (local desktop convenience)."""
    path = (await req.json()).get("path", "")
    target = (ROOT / path.removeprefix("/media/")).resolve()
    if ROOT not in target.parents or not target.exists():
        raise HTTPException(404)
    if os.name == "nt":
        subprocess.Popen(["explorer", "/select,", str(target)])
    return {"ok": True}


@app.get("/api/jobs")
def jobs(project: str | None = None):
    js = [j.public() for j in JOBS.values() if not project or j.project == project]
    return sorted(js, key=lambda j: -j["created"])[:60]


@app.post("/api/jobs/{jid}/cancel")
def cancel(jid: str):
    job = JOBS.get(jid)
    if not job:
        raise HTTPException(404)
    if job.status == "queued":
        job.status = "cancelled"
        job.emit("status", status="cancelled")
    elif job.status == "running" and job.proc:
        job.status = "cancelling"
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(job.proc.pid)], capture_output=True) if os.name == "nt" \
            else job.proc.terminate()
    return job.public()


@app.get("/api/jobs/{jid}/events")
async def job_events(jid: str, since: int = 0):
    job = JOBS.get(jid)
    if not job:
        raise HTTPException(404)

    async def stream():
        i = since
        while True:
            while i < len(job.events):
                yield f"data: {json.dumps(job.events[i], ensure_ascii=False)}\n\n"
                i += 1
            if job.status in ("done", "failed", "cancelled") and i >= len(job.events):
                yield f"event: end\ndata: {json.dumps(job.public())}\n\n"
                return
            await asyncio.sleep(0.2)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.post("/api/claude")
async def ask_claude(req: Request):
    body = await req.json()
    pid, prompt = safe_id(body.get("project", "")), (body.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(400, "empty prompt")
    cb = claude_bin()
    if not cb:
        raise HTTPException(424, "Claude Code CLI not found. Install it and run `claude` once to sign in.")
    src = source_for(pid)
    text = prompt if body.get("resume") else CLAUDE_BRIEF.format(pid=pid, src=rel(src), prompt=prompt)
    job = start_claude(pid, prompt[:80], text, body.get("resume"), body.get("model"), body.get("effort"))
    return job.public()


# ---------------------------------------------------------------- Create: chat sessions (Higgsfield-style)
MODELS = [
    {"id": "claude-opus-5-5", "name": "Opus 5.5", "tag": "Best edits", "default": True},
    {"id": "claude-sonnet-5-5", "name": "Sonnet 5.5", "tag": "Fast + smart"},
    {"id": "claude-haiku-5-5", "name": "Haiku 5.5", "tag": "Quickest"},
    {"id": "claude-fable-5-1", "name": "Fable 5.1", "tag": "Creative"},
]
EFFORTS = ["low", "medium", "high", "xhigh", "max"]
SESSIONS = WORK / "_studio" / "sessions"

MODE_BRIEFS = {
    "reel": "Make a vertical 9:16 Reel/Short (15-60 s) following the 'Reels / Shorts' rules in CLAUDE.md: "
            "strongest line first, hook overlay, callouts every 4-8 s, push on the payoff, progress bar, CTA.",
    "youtube": "Make a 16:9 YouTube edit following the 'YouTube / podcast' rules in CLAUDE.md, and give chapters.",
    "shorts": "Find 3-5 self-contained 20-60 s moments and make a separate Reel for each (CLAUDE.md Reels rules).",
    "ad": "Make a motion-graphics ad with no footage, following 'Motion-graphics ads' in CLAUDE.md: voiceover, "
          "Remotion scenes in motion/src/private/<name>/ (register in motion/src/private/registry.tsx), music + SFX, final mix.",
    "voice": "Generate a voiceover with the user's cloned voice (see 'Voice cloning' in CLAUDE.md).",
}

SESSION_BRIEF = """You are the creative director and editor inside FreeFrame Studio, a local video studio. Follow CLAUDE.md.
Task type: {mode_brief}
Spoken / output language: {lang}
Editing style: {style}
Attached files (paths relative to the project root): {attachments}
Rules:
- Python: envs/main/Scripts/python.exe pipeline/vw.py <prep|render|qa|auto|voice> ... (run from the project root).
- A footage project lives in work/<clip>/; save plans as work/<clip>/edit_<name>.json so the dashboard lists them.
- Make it look premium, never static: use the motion features (auto_zoom jump cuts, push on payoffs, hook, callouts,
  progress bar, b-roll, SFX on cuts, music bed). After each render run `vw.py qa <plan>`: fix every FAIL and look at
  the frame sheet it writes before you finish.
- Named editing styles: {styles}. When the user names a ready one ("edit in nick style"), read
  reference/<name>/STYLE.md + _board.png, set "style": "<name>" in the plan (render.py merges its preset) and follow
  the playbook. A style that is not ready can't be used: say how many more of the creator's reels it needs
  (5-10 per style) instead of guessing the style from one video.
- Write every finished video to output/<project>/ (mp4; e.g. output/rydon/, test renders in output/tests/, superseded
  cuts in output/<project>/drafts/), never loose in output/. Keep going until the video is rendered; don't stop to ask
  unless blocked.
- End with a short summary: what you made, the output file name(s), and a posting caption.

User request:
{prompt}"""


def start_claude(project, title, text, resume=None, model=None, effort=None, on_end=None):
    cb = claude_bin()
    if not cb:
        raise HTTPException(424, "Claude Code CLI not found. Install it and run `claude` once to sign in.")
    cmd = [cb, "-p", text, "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits",
           "--allowedTools", "Read", "Glob", "Grep", "Edit", "Write", "Bash"]
    if model:
        cmd += ["--model", model]
    if effort in EFFORTS:
        cmd += ["--effort", effort]
    if resume:
        cmd += ["--resume", resume]
    job = Job("claude", project, title, cmd)
    JOBS[job.id] = job
    job.emit("status", status="queued")

    def go():
        run_process(job, claude_line)
        if on_end:
            on_end(job)
    threading.Thread(target=go, daemon=True).start()
    return job


def output_snapshot():
    OUTPUT.mkdir(exist_ok=True)
    return {f.relative_to(OUTPUT).as_posix(): f.stat().st_mtime for f in OUTPUT.rglob("*.mp4")}


def session_path(sid):
    return SESSIONS / f"{safe_id(sid)}.json"


def load_session(sid):
    p = session_path(sid)
    if not p.exists():
        raise HTTPException(404, "no such session")
    return jload(p)


_session_lock = threading.Lock()


def run_turn(sess, prompt, model, effort, first):
    before = output_snapshot()
    sid = sess["id"]
    if first:
        atts = ", ".join(a["path"] for a in sess.get("attachments", [])) or "none"
        text = SESSION_BRIEF.format(mode_brief=MODE_BRIEFS.get(sess["mode"], MODE_BRIEFS["reel"]),
                                    lang=LANGS.get(sess.get("lang"), "auto-detect"), attachments=atts,
                                    styles=styles_line(), prompt=prompt,
                                    style=(f"'{sess['style']}': read reference/{sess['style']}/STYLE.md + its hook/contact "
                                           f"sheets first and put \"style\": \"{sess['style']}\" in every plan")
                                    if sess.get("style") else "none chosen (pick what suits the request)")
    else:
        text = prompt

    def on_end(job):
        after = output_snapshot()
        new = sorted((n for n, m in after.items() if before.get(n) != m), key=lambda n: -after[n])
        with _session_lock:
            s = jload(session_path(sid))
            for t in s["turns"]:
                if t["job_id"] == job.id:
                    t.update(status=job.status, result=job.result,
                             outputs=[{"name": Path(n).stem, "url": f"/media/output/{n}"} for n in new],
                             events=[e for e in job.events if e["type"].startswith("claude_")])
            s["claude_session_id"] = job.session_id or s.get("claude_session_id")
            s["updated"] = time.time()
            jsave(s, session_path(sid))

    project = sess.get("project") or "studio"
    job = start_claude(project, prompt[:80], text, None if first else sess.get("claude_session_id"), model, effort, on_end)
    job.session = sid
    sess["turns"].append({"prompt": prompt, "job_id": job.id, "model": model, "effort": effort,
                          "created": time.time(), "status": "running", "outputs": [], "events": []})
    sess["updated"] = time.time()
    jsave(sess, session_path(sid))
    return job


@app.get("/api/models")
def models():
    return {"models": MODELS, "efforts": EFFORTS}


@app.get("/api/sessions")
def list_sessions():
    SESSIONS.mkdir(parents=True, exist_ok=True)
    out = []
    for p in SESSIONS.glob("*.json"):
        try:
            s = jload(p)
        except Exception:
            continue
        outs = [o for t in s["turns"] for o in t.get("outputs", [])]
        out.append({k: s.get(k) for k in ("id", "title", "mode", "lang", "model", "created", "updated")} |
                   {"turns": len(s["turns"]), "outputs": outs[:4],
                    "running": any(JOBS.get(t["job_id"]) and JOBS[t["job_id"]].status in ("queued", "running") for t in s["turns"])})
    return sorted(out, key=lambda s: -(s.get("updated") or 0))


@app.get("/api/sessions/{sid}")
def get_session(sid: str):
    s = load_session(sid)
    for t in s["turns"]:
        j = JOBS.get(t["job_id"])
        if j and j.status in ("queued", "running", "cancelling"):
            t["status"] = j.status
    return s


@app.post("/api/sessions")
async def create_session(req: Request):
    b = await req.json()
    prompt = (b.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(400, "empty prompt")
    atts = b.get("attachments") or []
    project = next((Path(a["path"]).stem for a in atts if a.get("kind") == "video"), None)
    sid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    sess = {"id": sid, "title": prompt[:60], "mode": b.get("mode", "reel"), "lang": b.get("lang"),
            "model": b.get("model"), "effort": b.get("effort"), "attachments": atts, "project": project,
            "style": b.get("style") if any(c["name"] == b.get("style") and c["usable"] for c in style_cards()) else None,
            "created": time.time(), "updated": time.time(), "claude_session_id": None, "turns": []}
    SESSIONS.mkdir(parents=True, exist_ok=True)
    job = run_turn(sess, prompt, sess["model"], sess["effort"], first=True)
    return {"session": sess, "job": job.public()}


@app.post("/api/sessions/{sid}/messages")
async def session_message(sid: str, req: Request):
    b = await req.json()
    prompt = (b.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(400, "empty prompt")
    sess = load_session(sid)
    if any(JOBS.get(t["job_id"]) and JOBS[t["job_id"]].status in ("queued", "running") for t in sess["turns"]):
        raise HTTPException(409, "Claude is still working on the last message")
    model, effort = b.get("model") or sess.get("model"), b.get("effort") or sess.get("effort")
    sess["model"], sess["effort"] = model, effort
    job = run_turn(sess, prompt, model, effort, first=not sess.get("claude_session_id"))
    return {"session": sess, "job": job.public()}


@app.delete("/api/sessions/{sid}")
def delete_session(sid: str):
    p = session_path(sid)
    if p.exists():
        p.unlink()
    return {"ok": True}


# ---------------------------------------------------------------- Prompt Lab (Prompt Motion-style prompts)
PROMPT_SYSTEM_FILE = WORK / "_studio" / "promptlab_system.md"
_prompt_lock = threading.Lock()


PROMPT_IDLE_S = 150  # no output at all for this long = stalled (thinking still streams token counts every ~1 s)
PROMPT_MAX_S = {"low": 240, "medium": 360, "high": 540}


def prompt_line(job, line):
    """Stream Claude's text token by token (--include-partial-messages) so the prompt types itself out.
    While it thinks, the text is hidden but `system/thinking_tokens` reports a running estimate: pass it on
    (throttled) so the UI can show progress instead of a frozen spinner."""
    job.last_activity = time.time()
    try:
        ev = json.loads(line)
    except json.JSONDecodeError:
        if line.strip():
            job.emit("log", text=line)
        return
    t = ev.get("type")
    if t == "system" and ev.get("subtype") == "thinking_tokens":
        if time.time() - job.last_think_emit > 0.8:
            job.last_think_emit = time.time()
            job.emit("thinking", tokens=int(ev.get("estimated_tokens") or 0))
    elif t == "stream_event":
        e = ev.get("event") or {}
        if e.get("type") == "content_block_delta":
            d = e.get("delta") or {}
            if d.get("type") == "text_delta" and d.get("text"):
                job.buf.append(d["text"])
                job.emit("delta", text=d["text"])
        elif e.get("type") == "content_block_start":
            kind = (e.get("content_block") or {}).get("type")
            job.emit("phase", phase="thinking" if kind in ("thinking", "redacted_thinking") else "writing" if kind == "text" else "tool")
    elif t == "system" and ev.get("subtype") == "init":
        job.emit("claude_init", model=ev.get("model"), session_id=ev.get("session_id"))
    elif t == "assistant":
        for block in ev.get("message", {}).get("content", []):
            if block.get("type") == "tool_use":
                inp = block.get("input", {})
                job.emit("claude_tool", tool=block.get("name"), summary=str(inp.get("file_path") or inp.get("pattern") or "")[:200])
    elif t == "result":
        job.on_result(ev)


def _thread(tid):
    try:
        t = promptlab.load_thread(tid)
    except ValueError:
        raise HTTPException(400, "bad id")
    if not t:
        raise HTTPException(404, "no such prompt")
    return t


@app.get("/api/promptlab/meta")
def promptlab_meta():
    return promptlab.meta()


@app.get("/api/promptlab/refs")
def promptlab_refs(q: str = "", tags: str = ""):
    return promptlab.similar_refs(q, [t for t in tags.split(",") if t], n=8)


@app.post("/api/promptlab/craft")
async def promptlab_craft(req: Request):
    """Body: {op: new|refine|variation, thread?, need, template, target, settings, context, draft?, base?,
    base_concept?, instruction?, model, effort}. Read-only Claude, lean context, prompt via stdin."""
    b = await req.json()
    op = b.get("op", "new")
    if op == "new" and not (b.get("need") or "").strip():
        raise HTTPException(400, "Describe what you need first")
    cb = claude_bin()
    if not cb:
        raise HTTPException(424, "Claude Code CLI not found. Install it and run `claude` once to sign in.")
    thread = _thread(b["thread"]) if b.get("thread") else promptlab.new_thread(b)
    PROMPT_SYSTEM_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROMPT_SYSTEM_FILE.write_text(promptlab.SYSTEM, encoding="utf-8")
    cmd = [cb, "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
           "--tools", "Read,Glob,Grep", "--strict-mcp-config", "--setting-sources", "project",
           "--disable-slash-commands", "--no-session-persistence", "--system-prompt-file", str(PROMPT_SYSTEM_FILE)]
    model, effort = b.get("model"), b.get("effort")
    if effort in ("xhigh", "max"):  # minutes of thinking for one prompt; "high" already gives the concept depth
        effort = "high"
    if model:
        cmd += ["--model", model]
    if effort in EFFORTS:
        cmd += ["--effort", effort]
    job = Job("prompt", "promptlab", {"refine": "Refine prompt", "variation": "New variation"}.get(op, "Craft prompt"), cmd)
    job.stdin_text, job.buf = promptlab.build_message(b, thread), []

    def on_result(ev):
        raw = ev.get("result") or "".join(job.buf)
        prompt, meta = promptlab.parse(raw)
        meta = promptlab.audit(prompt, meta, b.get("settings") or {})
        if not prompt or "<<<PROMPT" not in raw and ev.get("is_error"):
            job.result = {"is_error": True, "error": (raw or ev.get("subtype") or "Claude returned nothing")[:600]}
            return
        with _prompt_lock:
            t = promptlab.load_thread(thread["id"]) or thread
            v = promptlab.add_version(t, {"op": op, "instruction": b.get("instruction"), "source": "claude",
                                          "prompt": prompt, "meta": meta, "model": model, "effort": effort,
                                          "template": b.get("template"), "target": b.get("target"),
                                          "settings": b.get("settings"), "cost_usd": ev.get("total_cost_usd"),
                                          "duration_ms": ev.get("duration_ms")})
        job.result = {"is_error": False, "thread": thread["id"], "version": v}

    job.on_result = on_result
    job.last_activity, job.last_think_emit = time.time(), 0.0
    JOBS[job.id] = job
    job.emit("status", status="queued")
    threading.Thread(target=run_process, args=(job, prompt_line), daemon=True).start()
    threading.Thread(target=prompt_watchdog, args=(job, PROMPT_MAX_S.get(effort, 600)), daemon=True).start()
    return {"job": job.public(), "thread": thread["id"]}


def prompt_watchdog(job, max_s):
    """Never let a craft spin forever: stop it when Claude goes silent or runs past the effort's time budget."""
    while job.status in ("queued", "running"):
        time.sleep(3)
        if job.status != "running" or not job.proc or job.result:
            continue
        idle, total = time.time() - job.last_activity, time.time() - (job.started or time.time())
        reason = (f"Claude sent nothing for {int(idle)} s, so the run was stopped. Try again, or pick a lower effort."
                  if idle > PROMPT_IDLE_S else
                  f"Stopped after {int(total // 60)} min: past the time budget for this effort. Lower the effort and try again."
                  if total > max_s else None)
        if reason:
            job.result = {"is_error": True, "error": reason}
            job.emit("log", text=reason)
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(job.proc.pid)], capture_output=True)
            else:
                job.proc.kill()
            return


@app.post("/api/promptlab/save")
async def promptlab_save(req: Request):
    """Save an instant template draft or a hand edit as a version: {thread?, need, template, target, settings, prompt, source}."""
    b = await req.json()
    if not (b.get("prompt") or "").strip():
        raise HTTPException(400, "empty prompt")
    with _prompt_lock:
        t = _thread(b["thread"]) if b.get("thread") else promptlab.new_thread(b)
        v = promptlab.add_version(t, {"op": b.get("op", "template"), "source": b.get("source", "template"),
                                      "prompt": b["prompt"], "meta": b.get("meta") or {}, "template": b.get("template"),
                                      "target": b.get("target"), "settings": b.get("settings")})
    return {"thread": t["id"], "version": v}


@app.get("/api/promptlab/library")
def promptlab_library():
    return promptlab.library()


@app.get("/api/promptlab/library/{tid}")
def promptlab_get(tid: str):
    return _thread(tid)


@app.patch("/api/promptlab/library/{tid}")
async def promptlab_patch(tid: str, req: Request):
    b = await req.json()
    with _prompt_lock:
        t = _thread(tid)
        if "starred" in b:
            t["starred"] = bool(b["starred"])
        if (b.get("title") or "").strip():
            t["title"] = b["title"].strip()[:80]
        promptlab.save_thread(t)
    return {"ok": True}


@app.delete("/api/promptlab/library/{tid}")
def promptlab_delete(tid: str):
    p = promptlab.thread_path(safe_id(tid))
    if p.exists():
        p.unlink()
    return {"ok": True}


@app.get("/media/{path:path}")
def media(path: str):
    root_key = path.split("/", 1)[0]
    if root_key not in MEDIA_ROOTS:
        raise HTTPException(404)
    target = (ROOT / path).resolve()
    if MEDIA_ROOTS[root_key].resolve() not in target.parents or not target.is_file():
        raise HTTPException(404)
    return FileResponse(target, headers={"Cache-Control": "no-cache"})


if str(ROOT / "pipeline") not in sys.path:
    sys.path.insert(0, str(ROOT / "pipeline"))
import director_routes
director_routes.mount(app, submit_gpu, probe, JOBS, AUDIO_EXT)

WEB = Path(__file__).resolve().parent / "web" / "dist"
if WEB.exists():
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")

    @app.get("/{full:path}")
    def spa(full: str):
        f = WEB / full
        if full and f.is_file():
            return FileResponse(f)
        return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})
else:
    @app.get("/")
    def no_ui():
        return JSONResponse({"error": "UI not built. Run: cd studio/web; npm install; npm run build"})


def main():
    import argparse
    import webbrowser

    import uvicorn
    ap = argparse.ArgumentParser(description="FreeFrame Studio")
    ap.add_argument("--port", type=int, default=7878)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    url = f"http://127.0.0.1:{a.port}"
    print(f"FreeFrame Studio -> {url}")
    if not a.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    from premiere_recovery import watch
    threading.Thread(target=watch,daemon=True,name='Director saved project backups').start()
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
