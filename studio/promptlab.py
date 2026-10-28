"""Prompt Lab: writes Prompt Motion-style prompts (prompt-motion.com) with the user's own Claude.

The web UI fills a template instantly (studio/web/src/promptlab/templates.ts). This module builds what
Claude gets to turn that into a unique prompt: the motion-director skill (style cards, craft
vocabulary, sound standards, AI giveaways), the style ledger of past videos, brand kits, earlier
Prompt Lab prompts and the studied Prompt Motion references. Claude answers between
<<<PROMPT / PROMPT>>> and <<<META / META>>> markers, and parse() splits them.

Library: work/_studio/prompts/<id>.json, one thread per brief, one version per craft/refine/variation.
"""
import json
import random
import re
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / ".claude" / "skills"
MD = SKILLS / "motion-director"
LIB = ROOT / "work" / "_studio" / "prompts"
REFS_INDEX = MD / "references" / "prompt-motion-index.json"
MOVES = MD / "moves.json"   # + moves_*.json parts: After Effects-grade element animations, transitions, concept archetypes, doctrine
POSTERS = ROOT / "work" / "_refs" / "prompt-motion" / "posters"
BRANDS = ROOT / "brand"
TYPEFACES = ROOT / "motion" / "src" / "shared" / "typefaces.ts"
PM_TAGS = ["Product UI", "Phone", "Charts", "Diagrams", "Kinetic type", "Shapes", "Particles", "Characters",
           "Photos", "Music", "Code"]
LANG_NAMES = {"en": "English", "hi": "Hindi (Devanagari)", "te": "Telugu"}


def _read(p):
    try:
        return Path(p).read_text(encoding="utf-8")
    except OSError:
        return ""


def _json(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


# ---------------------------------------------------------------- local context
def styles():
    return _json(MD / "styles.json", {}).get("styles", [])


def history():
    return _json(MD / "history.json", [])


def _dist(a, b):
    A, B = a["axes"], b["axes"]
    return sum(1.0 for k in ("bg", "type", "texture", "hue", "dim") if A[k] != B[k]) + abs(A["energy"] - B["energy"]) / 2


def suggest_styles(brief, n=3):
    """Same novelty scoring as motion-director/pick_style.py: far from the last videos, close to the brief."""
    cards, h = styles(), history()
    by_id = {s["id"]: s for s in cards}
    recent = [by_id[x["style"]] for x in h[-4:] if x["style"] in by_id][::-1]
    banned = {x["style"] for x in h[-5:]}
    words = {w for w in re.findall(r"[a-z]{4,}", brief.lower())}
    scored = []
    for s in cards:
        if s["id"] in banned:
            continue
        novelty = sum(_dist(s, r) * w for r, w in zip(recent, (1.0, 0.6, 0.35, 0.2))) if recent else 3.0
        text = (s["best_for"] + " " + s["name"] + " " + s.get("motion", "")).lower()
        relevance = sum(1 for w in words if w in text)
        scored.append((novelty + 1.5 * relevance, s))
    scored.sort(key=lambda x: -x[0])
    return [s for _, s in scored[:n]]


_moves_cache = {"mtime": None, "data": {}}


def moves_lib():
    """moves.json: {"moves": [...], "concepts": [...], "doctrine": [...], "sources": [...]} (cached by mtime)."""
    files = sorted(MD.glob("moves*.json"))
    mt = tuple((f.name, f.stat().st_mtime) for f in files)
    if _moves_cache["mtime"] != mt:
        d, seen = {"moves": [], "concepts": [], "doctrine": [], "sources": []}, set()
        for f in files:   # moves.json, moves_more.json, moves_c.json ... merged; first id wins
            j = _json(f, {})
            for m in j.get("moves", []):
                if m.get("id") not in seen:
                    seen.add(m.get("id"))
                    d["moves"].append(m)
            for k in ("concepts", "doctrine", "sources"):
                d[k] += j.get(k, [])
        _moves_cache.update(mtime=mt, data=d)
    return _moves_cache["data"]


def _move_line(m, full=False):
    base = f"- {m['name']} [{m['cat']}; AE: {m.get('ae', '-')}]: {m['look']}"
    return base + (f" Recipe: {m['recipe']}" + (f" Web: {m['web']}" if m.get("web") else "") if full else "")


def typefaces():
    out = []
    for m in re.finditer(r'^\s*(\w+):\s*"([^"]+)",\s*(?://\s*(.*))?$', _read(TYPEFACES), re.M):
        key, css, note = m.groups()
        family = re.match(r"'([^']+)'", css)
        out.append({"key": key, "family": (family.group(1) if family else css).replace(" Variable", ""),
                    "note": (note or "").strip()})
    return out


def brands():
    out = []
    if not BRANDS.exists():
        return out
    for d in sorted(p for p in BRANDS.iterdir() if p.is_dir()):
        b = _json(d / "brand.json", {})
        logos = [f"/media/brand/{d.name}/{f.name}" for f in sorted(d.iterdir())
                 if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".svg", ".webp")]
        out.append({"id": d.name, "name": b.get("name", d.name.title()), "colors": b.get("colors", {}),
                    "say": b.get("say"), "notes": b.get("notes", ""), "logo": logos[0] if logos else None})
    return out


def skills():
    out = []
    if not SKILLS.exists():
        return out
    for d in sorted(p for p in SKILLS.iterdir() if (p / "SKILL.md").exists()):
        m = re.search(r"^description:\s*(.+)$", _read(d / "SKILL.md"), re.M)
        out.append({"id": d.name, "description": (m.group(1).strip() if m else "")[:200]})
    return out


_refs_cache = {"mtime": None, "items": []}


def refs_index():
    try:
        mt = REFS_INDEX.stat().st_mtime
    except OSError:
        return []
    if _refs_cache["mtime"] != mt:
        items = _json(REFS_INDEX, [])
        for i, x in enumerate(items):
            local = POSTERS / f"{i:03d}.webp"
            x["thumb"] = f"/media/work/_refs/prompt-motion/posters/{i:03d}.webp" if local.exists() else x.get("poster")
        _refs_cache.update(mtime=mt, items=items)
    return _refs_cache["items"]


def similar_refs(brief, tags, n=6):
    words = {w for w in re.findall(r"[a-z]{4,}", (brief or "").lower())}
    tags = set(tags or [])
    scored = []
    for x in refs_index():
        title = (x.get("title") or "").lower()
        s = 2 * len(tags & set(x.get("tags", []))) + sum(1 for w in words if w in title)
        if s:
            scored.append((s, x.get("date") or "", x))
    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
    return [{k: x.get(k) for k in ("url", "title", "author", "tags", "thumb", "size")} for _, _, x in scored[:n]]


def tag_counts():
    c = {t: 0 for t in PM_TAGS}
    for x in refs_index():
        for t in x.get("tags", []):
            if t in c:
                c[t] += 1
    return c


def _section(md, start, end):
    i = md.find(start)
    if i < 0:
        return ""
    j = md.find(end, i + len(start)) if end else -1
    return md[i:j if j > 0 else None].strip()


# ---------------------------------------------------------------- library
def _tid():
    return time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]


def thread_path(tid):
    if not re.fullmatch(r"[\w-]+", tid or ""):
        raise ValueError("bad id")
    return LIB / f"{tid}.json"


def load_thread(tid):
    return _json(thread_path(tid), None)


def save_thread(t):
    LIB.mkdir(parents=True, exist_ok=True)
    t["updated"] = time.time()
    p = thread_path(t["id"])
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def new_thread(body):
    return {"id": _tid(), "created": time.time(), "updated": time.time(), "starred": False,
            "title": (body.get("need") or "Untitled prompt").strip()[:60], "need": body.get("need", ""),
            "template": body.get("template"), "target": body.get("target"), "settings": body.get("settings", {}),
            "versions": []}


def add_version(t, v):
    v = {"n": len(t["versions"]) + 1, "created": time.time(), **v}
    t["versions"].append(v)
    meta = v.get("meta") or {}
    if meta.get("title") and len(t["versions"]) == 1:
        t["title"] = meta["title"]
    save_thread(t)
    return v


def library():
    LIB.mkdir(parents=True, exist_ok=True)
    out = []
    for p in LIB.glob("*.json"):
        t = _json(p, None)
        if not t or not t.get("versions"):
            continue
        last = t["versions"][-1]
        out.append({k: t.get(k) for k in ("id", "title", "need", "template", "target", "created", "updated", "starred")}
                   | {"versions": len(t["versions"]), "concept": (last.get("meta") or {}).get("concept"),
                      "source": last.get("source"), "preview": strip_marks(last.get("prompt", ""))[:220]})
    return sorted(out, key=lambda x: (not x["starred"], -(x["updated"] or 0)))


def strip_marks(s):
    return (s or "").replace("⟦", "").replace("⟧", "")


# ---------------------------------------------------------------- what the UI needs
def meta():
    h = history()
    return {
        "styles": [{k: s.get(k) for k in ("id", "name", "best_for", "palettes", "faces", "motion")} for s in styles()],
        "history": h[-8:][::-1],
        "typefaces": typefaces(),
        "brands": brands(),
        "skills": skills(),
        "refs": {"count": len(refs_index()), "tags": tag_counts()},
        "library": len(list(LIB.glob("*.json"))) if LIB.exists() else 0,
        "motion": moves_lib(),
    }


# ---------------------------------------------------------------- the brief Claude gets
SYSTEM = """You are Prompt Lab, the prompt engineer inside FreeFrame Studio. You write the prompt that a coding agent
(Claude Opus at high effort) runs to build a motion-graphics video in one go. The person copies your prompt and
runs it somewhere else, so it must stand on its own: never refer to this conversation, "the settings" or files on
this machine (except when the target is FreeFrame Studio, which runs here).

What makes these prompts work is evidence, not taste: read the prompting playbook in the request and follow it.
In short: decide WHAT THE VIEWER SEES and why it's exciting (real screens, real copy, real work, real data, or an
inputs block asking for them), one concept that gives every shot a reason, the look, the beat timing, one banned
line, and the ending. Leave pixel-level decisions (every easing curve, every timestamp, engine internals) to the
builder, who can render and look; write numbers only where they change the result. A short evocative direction
beats a spec sheet.

House format (XML sections, in this order): <inputs> (only when real material is needed and wasn't given),
<direction>, <structure>, <build>, <gotchas>, <start>. Section budgets and contents are in the playbook.
Prompt style "freedom": no XML; 30 to 80 words in plain sentences (identity and stakes, subject, format, quality
bar, one banned line, review step). Target "video models": ignore the XML and use the plain-text format given in
the request.

Writing rules:
- Plain imperative sentences. No hype words (stunning, epic, breathtaking, mesmerizing, cutting-edge, seamless).
  Ambition is stated as a quality bar and stakes, e.g. "at the level of a Dribbble top shot; it opens our launch".
- Make it unique: a concept nobody would guess from the brief alone, specific to this subject. Never reuse a
  concept listed under past work or under the exemplars.
- Respect the settings exactly (size, length, BPM, palette, typeface, language, must-include, avoid). When a
  setting is "auto", choose it and commit to one value.
- Real content only. Product names, features, prices, numbers and quotes come from the brief or the material the
  person supplies; otherwise ask for them in <inputs> or write a clearly marked placeholder such as [APP NAME].
  If there is a URL, tell the builder to study it first and never invent features, numbers or quotes.
- Hindi or Telugu on-screen text: Noto Sans Devanagari or Noto Sans Telugu (or a face that covers the script),
  no uppercase transforms, check conjunct shaping in the stills.
- Length: directed prompts 180 to 550 words (up to 700 when polish is "obsessive", under 300 when "quick");
  freedom prompts 30 to 80 words. Count before answering; cut until every sentence changes the video.
- Wrap values a person would most likely change (subject, product name, URL, colours, typeface, length, BPM, size,
  key lines of copy) in ⟦ and ⟧. Never wrap whole sentences.
- Motion moves from the studio library are tools, not a checklist: use at most 4, woven into the concept and the
  structure by what they do on screen, never as a numbered list of effect names.
- Before answering, check your prompt against the 10-point rubric in the playbook and fix every failure.
- You may Read at most two of the files listed in the request when they would sharpen the prompt.

Answer with exactly this, and nothing before or after it:
<<<PROMPT
(the prompt)
PROMPT>>>
<<<META
{"title": "3 to 6 word name for the piece", "concept": "the one-line concept", "style": "look in a few words",
 "moves": ["library moves you used, if any"],
 "checks": {"on_screen": true, "concept": true, "quality_bar": true, "look": true, "timing": true, "chain": true,
            "build": true, "banned": true, "ending": true, "economy": true},
 "what_it_does": ["4 to 6 short bullets: what this prompt makes the agent do that a plain request would not"],
 "run_on": {"model": "Opus 5.5", "effort": "max"}, "tags": ["Prompt Motion tags that apply"]}
META>>>
"""


TARGETS = {
    "html": """Target engine: a coding agent (Claude Code or similar) building ONE self-contained HTML file and
rendering it to MP4. The build section should cover: one HTML file at {size}; every style computed from time
inside a window.seek(t) function (no CSS animations, timers or state carried between frames); seeded
randomness; springs and exponential easing written as functions of t; directional blur that follows speed;
{sound_html}Playwright capture at {fps} fps with 3 sub-frames per frame blended by ffmpeg tmix for motion blur;
mux with ffmpeg; a still-per-beat review before the full render.""",
    "remotion": """Target engine: a Remotion 4 project (React + TypeScript). The build section should cover: one
composition at {size} and {fps} fps; every value derived from useCurrentFrame(); spring() with overshoot
clamped on large translations; interpolate() with extrapolation clamped; random(seed), never Math.random;
fonts loaded with @remotion/google-fonts or @fontsource and delayRender until ready; one <Sequence> per scene
on the beat grid; {sound_remotion}stills first with `npx remotion still --frame=N`, then `npx remotion render`
with --crf=16.""",
    "three": """Target engine: one HTML page with three.js from a CDN, no build step, real-time AND renderable.
The build section should cover: a film camera (one named move per shot: dolly, crane, orbit, push-in, rack
focus; no orbit controls; never passing through geometry); key, fill and rim lights with soft shadows; a PMREM
environment from RoomEnvironment; MeshPhysicalMaterial with varied roughness; ACES tone mapping; geometry
modelled in code (no downloaded models); a ?render mode where every frame is computed from time with seeded
randomness, captured with Playwright to MP4 at {size}; 60 fps live on a laptop; {sound_html}""",
    "freeframe": """Target engine: FreeFrame Studio, an offline video studio on this PC; the prompt will be pasted
into its Create page where an agent works inside the repo. The build section should name these real tools:
the motion-director skill (`python .claude/skills/motion-director/pick_style.py history` and `suggest` first,
`log` at the end); Remotion scenes in motion/src/private/<brand>/ registered in motion/src/private/registry.tsx,
built from motion/src/shared (Background, Wipe transitions, SceneShell, Captions, Slam, Ripples, kinetic.tsx
DirBlur / SliceText / WordSwap, typefaces.ts FACE keys); {sound_freeframe}render muted with
`npx remotion render src/index.ts <Comp> ..\\work\\x.mp4 --muted --crf=16`, then `motion/mix.py` (VO, ducked
music, SFX on beats, -14 LUFS); final MP4 written to output/. Typefaces must be FACE keys from the offline
library listed below.{safe_zone}""",
    "genvideo": """Target engine: an AI video generation model (Veo, Kling, Sora, Runway, Higgsfield). These models
do not read XML or follow build steps, so DO NOT use the house format. Write plain text:
Line 1: one dense sentence with subject, action, setting and mood.
Then up to 4 lines "Shot 1 (0-Xs): ..." each with framing, lens in mm, one camera move, and what moves how.
Then labelled lines: "Look:" (light, palette as colour names with hex, texture or film stock), "Motion:" (speed,
physics, timing), "Audio:" (music, SFX, dialogue, or "none"), "Format:" (aspect ratio, duration), and "Avoid:"
(a comma-separated negative prompt). 120 to 220 words. Still wrap changeable values in ⟦ ⟧.""",
}

DIALS = {
    "creativity": {"safe": "Creativity SAFE: one clear, legible idea executed precisely; nothing experimental.",
                   "wild": "Creativity WILD: take a real risk: an unexpected metaphor, material or point of view, "
                           "and at least one moment the viewer won't see coming. Still one concept."},
    "pace": {"calm": "Pace CALM: let it breathe: one move per bar, holds up to a second, slow critically damped springs.",
             "frantic": "Pace FRANTIC: something changes on every half beat; no hold longer than a quarter second "
                        "except the one stillness before the payoff."},
    "polish": {"quick": "Polish QUICK: a short prompt; skip the per-beat still review, render once.",
               "obsessive": "Polish OBSESSIVE: review one still per half beat, fix and re-render; check an 8 px grid, "
                            "optical kerning on display type, contrast of at least 4.5:1 and the easing of every move; "
                            "then a second full pass."},
}


def _fps(s):
    return 60 if s.get("pace") == "frantic" or s.get("template") in ("showreel", "kinetic") else 30


def _target_text(target, s):
    size = s.get("size") or "1920x1080"
    snd = s.get("soundtrack", True)
    vo = s.get("voiceover", False)
    sound_html = ("a soundtrack written in code with the Web Audio API (OfflineAudioContext): a kick on every beat, "
                  "a riser into the payoff, a hit on each scene change, rendered to WAV; ") if snd else ""
    sound_remotion = ("a soundtrack on the same beat grid (an original track or one synthesised in code) with SFX on "
                      "every contact, placed with <Audio>; ") if snd else ""
    sound_freeframe = ((("voiceover with `vw voice say` (polished by voice_polish.py); " if vo else "") +
                        "music with `pipeline/synth_music.py modern --dur D --drops t1 t2 --end-hit t` and SFX from "
                        "`synth_music.py sfx`; ") if snd or vo else "")
    w, _, h = size.partition("x")
    safe = (" Instagram/Shorts safe zone: keep text and logos between y=270 and y=1248; decorate the bottom only."
            if h and w and int(h) > int(w) else "")
    return TARGETS.get(target, TARGETS["html"]).format(size=size, fps=_fps(s), sound_html=sound_html,
                                                       sound_remotion=sound_remotion, sound_freeframe=sound_freeframe,
                                                       safe_zone=safe)


def _settings_text(b):
    s = b.get("settings") or {}
    faces = {f["key"]: f for f in typefaces()}
    tf = s.get("typeface") or "auto"
    if tf != "auto" and tf in faces:
        tf = tf if b.get("target") == "freeframe" else faces[tf]["family"]
    lines = [
        f"- Template: {b.get('template_name') or b.get('template')}",
        f"- Size: {s.get('size', '1920x1080')} ({s.get('size_label', '')})",
        f"- Length: {s.get('length', 15)} s",
        f"- Tempo: {s.get('bpm', 120)} BPM",
        f"- Palette: {s.get('palette') or 'auto'}",
        f"- Typeface: {tf}",
        f"- Style card: {s.get('style') or 'auto'}",
        f"- On-screen language: {LANG_NAMES.get(s.get('lang', 'en'), 'English')}",
        f"- Brand: {s.get('brand') or 'none'}",
        f"- Must include: {s.get('must') or 'nothing specific'}",
        f"- Avoid (on top of the usual): {s.get('avoid') or 'nothing extra'}",
        f"- Prompt Motion tags wanted: {', '.join(s.get('tags') or []) or 'any'}",
        f"- Soundtrack: {'yes' if s.get('soundtrack', True) else 'no (silent)'}; voiceover: {'yes, write the VO lines' if s.get('voiceover') else 'no'}",
        f"- Loop (last frame matches first): {'yes' if s.get('loop') else 'no'}",
        f"- Storyboard first, then build without questions: {'yes' if s.get('storyboard', True) else 'no, build straight away'}",
        f"- Ban the usual AI-made giveaways: {'yes' if s.get('banTells', True) else 'no'}",
    ]
    for k, d in DIALS.items():
        if s.get(k) in d:
            lines.append(f"- {d[s[k]]}")
    return "\n".join(lines)


def exemplars():
    """Original exemplar prompts (motion-director/exemplars/*.md) with front matter: id, fits, style, why."""
    out = []
    for f in sorted((MD / "exemplars").glob("*.md")):
        raw = _read(f)
        m = re.match(r"---\n(.*?)\n---\n(.*)", raw, re.S)
        if not m:
            continue
        head = dict(re.findall(r"^(\w+):\s*(.+)$", m.group(1), re.M))
        out.append({"id": head.get("id", f.stem), "fits": [x.strip() for x in head.get("fits", "").split(",") if x.strip()],
                    "style": head.get("style", "directed"), "why": head.get("why", ""), "text": m.group(2).strip()})
    return out


def pick_exemplars(template, style, n=2):
    ex = [e for e in exemplars() if e["style"] == style] or exemplars()
    fit = [e for e in ex if template in e["fits"]]
    rest = [e for e in ex if e not in fit]
    return (fit + rest)[:n]


def build_message(b, thread):
    """The user turn: brief, settings, real material, target, the playbook, exemplars, then optional context."""
    ctx = b.get("context") or {}
    s = b.get("settings") or {}
    need = (b.get("need") or thread.get("need") or "").strip()
    style = s.get("prompt_style") or "directed"
    parts = [f"## Brief (what the person really needs)\n{need}", f"## Settings\n{_settings_text(b)}"]

    mat = []
    if (s.get("url") or "").strip():
        mat.append(f"- URL to study first: {s['url'].strip()}")
    if (s.get("promise") or "").strip():
        mat.append(f"- One-line promise: {s['promise'].strip()}")
    if (s.get("moments") or "").strip():
        mat.append(f"- Moments to show, in order: {s['moments'].strip()}")
    have = s.get("assets") or []
    if have:
        mat.append(f"- Real material the person will supply (ask for it in <inputs>, by name): {', '.join(have)}")
    parts.append("## Real material\n" + ("\n".join(mat) if mat else
                 "None given. Decide what real material would make this video better and ask for it in <inputs>, "
                 "or build from what is genuinely knowable about the subject (never invent facts)."))
    parts.append(f"## Prompt style: {style}" + (" (30-80 words, no XML)" if style == "freedom" else " (house format, 180-550 words)"))
    parts.append(f"## {_target_text(b.get('target'), s)}\nCompress the pipeline into one or two build lines; "
                 "spend the rest of <build> on the 2-4 tricks specific to this idea.")

    op = b.get("op", "new")
    if op in ("refine", "variation") and b.get("base"):
        parts.append(f"## Current version\n{b['base']}")
        if op == "refine":
            parts.append(f"## Change request\n{b.get('instruction') or 'Make it better.'}\n"
                         "Rewrite the whole prompt with this change applied. Keep everything else unless the change "
                         "implies it. Same answer format.")
        else:
            concept = b.get("base_concept") or "the current one"
            parts.append(f"## Variation\nWrite a different version for the same brief and settings: a new concept and "
                         f"a new signature moment. Do not reuse this concept: {concept}. Same answer format.")
    elif b.get("draft"):
        parts.append("## Starting skeleton\nAn offline fill of the template. Use it for the settings it encodes; "
                     f"rewrite the content into something specific to this brief.\n\n{b['draft']}")

    playbook = _read(MD / "prompting.md")
    if playbook:
        parts.append("## Prompting playbook (follow it)\n" + playbook)
    exs = pick_exemplars(b.get("template") or "freeform", style)
    if exs:
        parts.append("## Exemplars (study their density, specificity and shape; never reuse their concept or wording)\n" +
                     "\n\n".join(f"### Exemplar: {e['id']} ({e['why']})\n{e['text']}" for e in exs))
    ref = (s.get("reference") or "").strip()
    if ref:
        parts.append("## A prompt the person likes (match its level of direction and specificity; don't copy its "
                     f"concept or wording)\n{ref[:6000]}")

    lib = moves_lib()
    if ctx.get("motion", True) and lib["moves"]:
        order = {mid: i for i, mid in enumerate(s.get("moves") or [])}
        picked = sorted((m for m in lib["moves"] if m["id"] in order), key=lambda m: order[m["id"]])
        concept = next((c for c in lib["concepts"] if c["id"] == s.get("concept")), None)
        if concept:
            parts.append(f"## Concept archetype the person picked\n{concept['name']}: {concept['idea']} Signature: "
                         f"{concept['signature']} Continuity: {concept['continuity']}\nInvent your own specific version "
                         "for this subject, built from its real material.")
        if picked:
            parts.append("## Motion moves the person picked (use them, woven into the concept by what they do on screen; "
                         "put the one recipe number that matters into <build> when it is the trick)\n" +
                         "\n".join(_move_line(m, True) for m in picked))
        else:
            used = {x.strip() for h in history() for x in (h.get("transitions") or "").split(",")}
            tpl = b.get("template") or ""
            rnd = random.Random(f"{need}|{time.time() // 60}")
            pool = [m for m in lib["moves"] if m["id"] not in used and (not m.get("fits") or tpl in m["fits"])]
            rnd.shuffle(pool)
            parts.append("## Motion library (optional tools; use at most 4, only if they serve the concept)\n" +
                         "\n".join(_move_line(m) for m in pool[:16]))

    if ctx.get("history", True):
        cards = [c for c in styles() if c["id"] == s.get("style")] or suggest_styles(need, n=2)
        label = "Chosen style card" if s.get("style") and s.get("style") != "auto" else \
            "Style cards far from recent videos (optional starting points for the look)"
        parts.append(f"## {label}\n" + "\n".join(json.dumps({k: c.get(k) for k in ("name", "palettes", "faces", "motion", "avoid")},
                                                            ensure_ascii=False) for c in cards))
        h = history()[-6:][::-1]
        if h:
            parts.append("## Past videos made in this studio (don't repeat their concept or look)\n" +
                         "\n".join(f"- {x['date']} {x['project']}: {x['style']}" for x in h))
    if ctx.get("sound", True) and (s.get("soundtrack", True) or s.get("voiceover")):
        parts.append("## Sound\nScore to the beat grid; one hit on the signature moment; voiceover only if asked "
                     "(12 words or fewer per line). For FreeFrame, music via pipeline/synth_music.py.")
    if b.get("target") == "freeframe":
        parts.append("## Offline typefaces (FACE keys)\n" +
                     "\n".join(f"- {f['key']}: {f['family']} ({f['note']})" for f in typefaces()))
    if ctx.get("brand", True) and s.get("brand"):
        br = next((x for x in brands() if x["id"] == s["brand"] or x["name"] == s["brand"]), None)
        if br:
            parts.append(f"## Brand kit: {br['name']}\nColours: {json.dumps(br['colors'])}\n"
                         + (f"Pronounce for voice: {br['say']} (screen spelling stays {br['name']})\n" if br.get("say") else "")
                         + br.get("notes", ""))
    if ctx.get("past", True):
        past = [x for x in library() if x["id"] != thread.get("id")][:6]
        if past:
            parts.append("## Earlier Prompt Lab prompts (don't repeat these concepts)\n" +
                         "\n".join(f"- {x['title']}: {x.get('concept') or x['need'][:80]}" for x in past))
    if ctx.get("refs", True):
        refs = similar_refs(need, s.get("tags"), n=4)
        if refs:
            parts.append("## Related gallery pieces by title (inspiration only)\n" +
                         "\n".join(f"- {r['title']} [{', '.join(r['tags'] or [])}]" for r in refs))
    if ctx.get("deep", True):
        parts.append("## Reference files you may Read (optional, at most two)\n"
                     "- .claude/skills/motion-director/exemplars/ (more exemplar prompts)\n"
                     "- .claude/skills/motion-director/styles.json (all style cards)\n"
                     "- .claude/skills/animation-vocabulary/SKILL.md (exact names for motion effects)")
    return "\n\n".join(p for p in parts if p.strip())


def audit(prompt, meta, settings):
    """Facts the model can't be trusted to self-report: word count against the budget (rubric item "economy")."""
    words = len(strip_marks(prompt).split())
    style, polish = settings.get("prompt_style") or "directed", settings.get("polish")
    cap = 80 if style == "freedom" else (700 if polish == "obsessive" else 300 if polish == "quick" else 550)
    meta = dict(meta or {})
    meta["words"], meta["budget"] = words, cap
    checks = dict(meta.get("checks") or {})
    if checks or words:
        checks["economy"] = words <= int(cap * 1.1)
        meta["checks"] = checks
    return meta


def parse(text):
    text = text or ""
    m = re.search(r"<<<PROMPT\s*(.*?)\s*PROMPT>>>", text, re.S)
    if m:
        prompt = m.group(1)
    else:
        prompt = re.sub(r"<<<META.*", "", text, flags=re.S).replace("<<<PROMPT", "")
    prompt = prompt.strip().strip("`").strip()
    meta_ = {}
    mm = re.search(r"<<<META\s*(.*?)\s*(?:META>>>|$)", text, re.S)
    if mm:
        raw = re.sub(r"^```(?:json)?|```$", "", mm.group(1).strip()).strip()
        j = re.search(r"\{.*\}", raw, re.S)
        try:
            meta_ = json.loads(j.group(0)) if j else {}
        except ValueError:
            meta_ = {}
    return prompt, meta_
