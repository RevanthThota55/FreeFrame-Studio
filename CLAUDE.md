# FreeFrame Studio — editor playbook

Paths below are relative to the project root. Use full absolute paths in user-facing instructions.
If `work/local-guides/CLAUDE.md` exists, read it for this workstation’s private preferences and examples.
Keep personal media, credentials, local research and workstation details out of version control.

## How to explain FreeFrame

- Lead with the honest answer in simple, everyday English. Explain new ideas as if teaching a child, while respecting the reader. Use short sentences, small paragraphs and concrete examples from the user’s footage.
- Keep the technical meaning intact. Explain each necessary technical term when it first appears. Preserve important numbers, units, trade-offs, failures, assumptions, risks and what still needs testing. Use short sections or tables for detail.
- Separate what we tested, what code or other people claim, what we propose and what remains unknown. Say what a test proves and where its evidence ends.

## Master research for FreeFrame Studio

For product strategy, architecture, priorities and competitive comparisons, use the local master when available at
`.\docs\FREEFRAME-COMPETITIVE-RESEARCH-2026-12-30.md`.
Use its feature numbers and benchmark briefs for continuity. Check current code and primary sources before treating a capability as proven. Keep later evidence dated and distinguish proposals from approved work.
The plain-English companion at `.\docs\FREEFRAME-RESEARCH-EXPLAINED-2026-12-30.html` covers each numbered idea and the 30 December checks.

## FreeFrame performance and revisions

For engine choices, locked revisions or benchmark planning, read [FreeFrame performance](.agents/skills/freeframe-performance/SKILL.md) and check the current branch. Use the measured winner for each job. Separate Studio defaults, optional commands and proposed tests. Keep the original allowed edit range and report any extra changes.

## Shared project memory

Use Claude-Mem with the explicit project `AI-Video-Workflow` for continuity with Codex.
Before resuming work, look up relevant prior decisions from both clients and verify the current files.
After meaningful changes, save the outcome, checks, and unfinished work, identify Claude Code
as the source, and read the entry back. Report failed saves. Never include credentials,
private transcripts, or unrelated personal data. Respect requests to skip saving.

Claude is the editor. Local tools do the mechanics; Claude makes the creative decisions by
reading the transcript and writing `edit.json` plans. Local video processing uses both CPU and GPU.
The transcript renderer uses NVIDIA encoding. Director has a separate camera preparation
and export path. The local media steps need no paid API. Supported languages include English (en), Hindi (hi) and Telugu (te).

## Pipeline
```
input/<clip>.mp4
  └─ vw prep input\<clip>.mp4 --lang te   → work/<clip>/transcript.json (words+timestamps)
                                           → work/<clip>/transcript.md  (read this to edit)
                                           → work/<clip>/faces.json     (speaker position)
                                           → work/<clip>/edit_reel.json, edit_youtube.json (auto first cut)
  └─ Claude edits/creates work/<clip>/edit_*.json
  └─ vw render work\<clip>\edit_reel.json  → output/<name>.mp4 (+ .srt)
  └─ vw qa work\<clip>\edit_reel.json      → PASS/WARN/FAIL checks + work/<clip>/qa_<name>.png frame sheet
vw ref <url> [<url> ...] [--style nick] [--lang en]
                                           → reference/[<style>/]<creator>_<id>.mp4 + _hook.png (first 6 s) +
                                             _sheet.png + .ref.json (cuts, avg shot, wpm with --lang)
vw style [name]                            → list named editing styles / show one
```
Run from the project root with `.\vw.cmd ...` (PowerShell) — it sets HF_HOME and uses envs\main.
**Styles + references** (`reference/`, gitignored; Studio → References; Create → style picker): reels the user
wants their edits to feel like, downloaded with yt-dlp (`vw ref --update` when a site breaks; Instagram profiles
can't be listed, so paste reel links). A **named style** is `reference/<name>/`: its reels, `style.json` (label,
summary, aggregate stats, `preset` = plan defaults) and `STYLE.md` (the playbook: hook, pacing, captions, graphics,
sound, cover, don'ts). When the user says "edit in <name> style": read STYLE.md + the `_hook.png`/`_sheet.png`
files, put `"style": "<name>"` in the plan (render.py deep-merges the preset under the plan), and follow the playbook.
**A style is what a creator does repeatedly, so it is never built from one video**: each style holds 5–10 of the
creator's reels (enforced: `vw ref` stops at 10, the Studio refuses more). Status: `draft` (<5 reels) → `study`
(5–10 reels, playbook not finalised) → `ready` after `vw style <name> --finalize` (refuses unless 5–10 reels, a
written STYLE.md and a preset) → `stale` if reels change later. render.py refuses `draft`/`study` styles, and the
Create picker only lists ready ones. To study a style: look at `_board.png` (one row per reel: hook + arc) and every
reel's `_hook.png`/`_sheet.png`, compare `.ref.json` stats (shot length, wpm, first-word time), and write STYLE.md
from what recurs in most reels (state how many reels it was based on; ignore one-offs). Set the preset (captions
style/accent, motion drift/punch/grade, progress_bar, auto_zoom, music...), then finalise. If the user asks for a
style that isn't ready, tell them how many more reels it needs instead of guessing it from one video.
Study technique only: never reuse a reference's footage, branding, layouts or text.

| Job | Tool | Env |
|---|---|---|
| Transcription (en/hi) | faster-whisper large-v3, word timestamps | envs/main |
| Transcription (te) | vasista22/whisper-telugu-large-v2 → models/whisper-telugu-ct2 | envs/main |
| Silence/filler cuts | pipeline/autoedit.py (from word timestamps) | envs/main |
| 9:16 reframe | OpenCV YuNet face track, one steady crop per segment | envs/main |
| Captions + motion graphics | ASS file rendered by libass (ffmpeg `ass` filter), fonts/ | ffmpeg |
| Voice clean-up, loudness, music ducking | ffmpeg (afftdn, compressor, loudnorm −14 LUFS, sidechaincompress) | ffmpeg |
| Transcript edit encoding | h264_nvenc | ffmpeg |
| Director shot and master encoding | libx264 by default, separate optional NVENC shot trial on `blood` | ffmpeg |
| Cloned voice en/hi | Chatterbox Multilingual (MIT) | envs/tts |
| Cloned voice te | AI4Bharat IndicF5 (MIT, gated HF model — accept terms + `hf auth login`; needs ref transcript) | envs/indicf5 |

## FreeFrame Studio dashboard (studio/)
- `.\vw.cmd studio` → FastAPI (`studio/server.py`) on 127.0.0.1:7878 serving the built React UI (`studio/web/dist`).
- **Create** page (Higgsfield-style): prompt composer + mode (reel/shorts/youtube/ad/voice), language, Claude model
  (`--model`, list in `MODELS` in server.py) and effort (`--effort`). Each prompt starts a chat session saved in
  `work/_studio/sessions/<id>.json`; follow-ups `--resume` the same Claude session. New/changed mp4s in `output/`
  during a turn are attached to it automatically — so always write finished videos to `output/`, in a project folder:
  `output/<project>/`, superseded cuts in `output/<project>/drafts/`.
  The Studio scans `output/` recursively; never leave files loose at its top level.
- **Prompt Lab** (TopBar button or Alt+P; `studio/promptlab.py` + `studio/web/src/promptlab/`): writes prompts in the
  prompt-motion.com format (`<direction> <structure> <build> <gotchas> <start>`, fields in ⟦ ⟧) for Claude Code/HTML,
  Remotion, three.js, FreeFrame or AI video models. "Instant" fills a template offline (`templates.ts`); "Craft" runs a
  lean `claude -p` (read-only tools, own system prompt, no MCP/plugins, prompt via stdin) fed with the motion-director
  skill, style history, brand kits (`brand/<name>/brand.json`), past prompts and the Prompt Motion index.
  Library: `work/_studio/prompts/<id>.json` (versions per refine/variation).
  Prompt engineering is evidence-based: `.claude/skills/motion-director/prompting.md` (playbook + 10-point rubric, from
  Prompt Motion's analysis of 230 real prompts) and `exemplars/*.md` (our own example prompts, 2 matched per craft).
  Winners say what is ON SCREEN (real material via `<inputs>`), one concept, look, beat timing, one banned line, the
  ending, and 2-4 idea-specific build tricks; they do NOT micromanage timings. Directed 180-550 words, Freedom 30-80.
  The Brief's "Real material" section (URL, promise, moments, assets, pasted reference prompt) is the biggest lever.
  `promptlab.audit()` recounts words server-side (the model's self-check overclaims). prompt-motion.com robots.txt:
  ai-train=no, so never fine-tune on or bulk-feed their prompts; use them as human reference only.
  **Moves** tab: 108 After Effects-grade element animations + seams with live canvas previews
  (`studio/web/src/promptlab/motion/`, data in `.claude/skills/motion-director/moves*.json`: moves, 14 concept
  archetypes, motion doctrine, sources). Picked moves/concept go into the draft and Craft brief; Craft must write
  per-scene seams + layer choreography tables. Add a move = JSON entry + a `draw(g, t)` in `previews/*.ts` (same id).
- GPU jobs (prep/render) run one at a time; Claude jobs spawn `claude -p ... --output-format stream-json`.
  Plans must be saved as `work/<clip>/edit_<name>.json` to show up in the editor.
- UI design system: "Marigold & Peacock" tokens in `studio/web/src/index.css`; motion follows the
  emil-design-eng skill (ease-out curves, <300ms UI motion, transform/opacity only, press scale .97).
- After UI changes: `cd studio/web; npm run build` (the server serves dist/).

## Editing a video (what Claude does)
1. `vw prep` the clip, then read `work/<clip>/transcript.md`.
2. Decide the cut. Segment times are SOURCE seconds; take them from word timestamps in
   transcript.json (`words[].s/e`) so cuts land between words. Pad ~0.06 s before, ~0.12 s after.
   Retakes: the LAST full take of each line wins; drop the earlier attempts and repeated words, but keep real
   ad-libs, and check the script first (an opening repeat like "If I said... If I said..." can be deliberate).
   Edit the whole clip you were given; if part of it can't be used, say so instead of stopping silently.
3. Write the plan JSON (schema in the docstring at the top of pipeline/render.py).
4. Render, then `vw qa work\<clip>\edit_<name>.json`. It checks format, loudness (−14 LUFS, TP ≤ −1), keyframes,
   black frames, cuts inside words, dead air, SFX sync, the reel/YouTube rules below and em/en dashes on screen
   (exit 1 on FAIL). Fix every FAIL and re-render; judge each WARN. Then LOOK at every frame of
   `work/<clip>/qa_<name>.png` (frames just after each overlay/insert lands; red = app UI zones):
   - nothing on the face or mouth, even at the tightest zoom; no text under the red UI zones
   - captions readable on their background; the key word is clearly the hero
   - every visual matches the exact words at that moment (numbers, time of day, what is being shown)
   - frames are varied (no beat looks like the previous one); typography looks human (words never merge,
     no wide-tracked uppercase labels, even gaps between text, icons and cards)
   - the last frame is a deliberate ending (CTA, payoff word or clean hold), not a mid-word cut
   - on-screen language is the one asked for; no invented stats (flag illustrative UI numbers to the user)
   `vw qa <video.mp4>` checks any file (format, loudness, keyframes, black frames, sheet in work/_qa/).
5. Report what was cut and why; give the YouTube chapters / caption for posting.

### Reels / Shorts (format "reel", 1080x1920, 15–60 s)
- Hook within the first 1.5 s: open on the strongest line (reorder segments if needed) + a `hook` overlay (≤ 6 words).
- Remove every retake, false start, filler, tangent. Keep sentences tight; jump cuts are fine (auto_zoom alternates framing).
- `callout` on key words/numbers every ~4–8 s (1 word, use `src` time of that word).
- `push: true` on the payoff segment. `progress_bar: true`. End with a `cta` (t: -2.5).
- Never static: render.py's `motion` block (on by default) drifts every shot, snap-punches jump cuts, grades colour
  and scores the on-screen moments with SFX (see Sound effects below). Tune with `"motion": {"drift": 0.06, "punch": 0.1,
  "grade": true, "auto_sfx": true}` or `"motion": false` for a locked-off look. Add a music bed (`synth_music.py bed`).
- Caption style `bold_pop` (or `hormozi` for 2-word hype style, or `word`: one word at a time, with
  `"emphasis": ["free", "AI editor", 31.4]` phrases/src times switching to an italic serif in `"accent"`; numbers are
  emphasised automatically), or `reveal`: 2–4 word phrases revealed word by word in place, `"ink": "auto"` measures the
  wall behind the caption band and picks dark/light ink, `"y"`, `"over_inserts": {"y": 0.70}` (light ink over
  full-screen inserts and on segments marked `"ink": "light"`). Colours accept names or `#RRGGBB`.
  `"accent": "auto"` (and a headline's `"color": "auto"`) measures the room behind the speaker and picks the colour
  opposite its light (red/orange room → ice cyan, blue/teal → amber or pink, green → violet; deep tones on bright
  walls); a neutral room keeps the default. A brand kit's colours always win over auto.
- Screen-first tool reels (the `nick` style): `"layout": {"face_y": 0.74}` frames the speaker low (the wall is
  extended upward if the footage lacks headroom; per-segment `face_y`/`zoom` for a face-only ending), a `headline`
  overlay (`"text"` line + italic `"box"` line on the accent box, word-by-word build), and `Window` inserts:
  real screenshots/recordings (`"file": "broll/<clip>/x.png"`, staged automatically into motion/public/_media/) as
  floating cards, `layout: "top"` (alpha, above the speaker; drops below a headline automatically) or `"full"` (dark
  blurred backdrop), with `chrome` browser/terminal/phone, `highlight`, `zoom`, `stat` pill and a `side` card.
- Explainer/tutorial reels (the step-by-step look): a `chapter` overlay per section (`"step": 2, "of": 4, "label":
  "Tools"`, optional typed `"text"`; holds until the next chapter), full-screen `inserts` keyed to the words
  (`Checklist`, `Tree`, `Terminal`, `Timeline`; `Stat` = alpha counter card over the speaker; props = the exported
  `*Props` types in `motion/src/inserts/*.tsx`; use `{"src": t}` inside props and render.py turns it into insert-local
  `at`), and one `behind` pattern interrupt (giant word behind the speaker via a MODNet person matte, B&W shot).
  Inserts render through Remotion (~3 s per insert second, cached in work/<clip>/inserts/); keep `behind` off inserts.
  Leave the insert's own `step` prop out when a `chapter` overlay is already on screen.
- From a long podcast: pick 3–5 self-contained 20–60 s moments with a clear payoff → one plan each
  (`autoedit.py <video> --format reel --range START END` gives a cleaned starting point).

### Sound effects (`pipeline/sfx.py`, `vw sfx list|preview|synth|import`)
- Library `sfx/lib/<category>/` + `library.json` (gitignored, rebuilt by `vw sfx synth`): 20 categories (whoosh, swish,
  swipe, slide, page, click, tick, pop, blip, ding, error, glitch, digital, hit, clank, riser, drop, type, shutter,
  coins), many takes each: our own numpy-synth takes (CC0) + CC0 Kenney packs (kenney.nl: Interface Sounds, UI Audio,
  Impact Sounds, Digital Audio, Casino Audio, RPG Audio). Add any pack: `vw sfx import <zip|dir> --source "Name"
  --license CC0` (categories guessed from file names; `--cat` forces one). Only royalty-free packs whose license
  allows use in monetised videos (CC0, Pixabay, Mixkit...); never rip sounds from other creators' videos.
- `auto_sfx` keys sounds to what happens on screen (`sfx.ROLES`): full-screen insert → whoosh, card over the speaker
  → swipe, next Window card → slide, stat lands → ding, typed terminal line → keyboard, checklist row → tick, callout
  → pop, hook → hit, opening headline → soft thump, CTA → ding, jump cut → swish only when the framing visibly changes
  (zoom/face_y/punch; never under a full-screen insert). Each category deals a different take every time (seeded, so
  renders stay deterministic) with a little pitch/gain variation, and a take's loudest moment lands on its moment.
  Never one sound on every cut. Across videos, `sfx/lib/usage.json` logs each video's takes (keyed by output name) and
  a new video draws the takes the last 6 videos didn't use first (re-renders keep their own takes), so no two videos
  share the same sounds; the render summary says how many takes were shared. Tune per plan: `"auto_sfx": {"volume": 0.8, "cuts": false, "roles": {"insert":
  "slide", "headline": false}}`; extra sounds: `"sfx": [{"cat": "riser", "t": 3.5}, {"id": "hit/ff_hit_04", "src": 21}]`.
- What got placed (role, category, take) is in `work/<clip>/last_render_timeline.json` → `sfx`.

### YouTube / podcast (format "youtube", 1920x1080)
- Keep the content; remove dead air (> 0.45 s), fillers, obvious mistakes, long off-topic stretches.
- `lower_third` for each speaker the first time they talk. Caption style `clean` (or disable captions and upload the .srt).
- Light `callout`s only for key points; occasional `push` for emphasis. No progress bar.
- Long-form rhythm: a designed beat every 1–3 sentences, chosen by what the words literally say (key word callout →
  real UI / the user's own screenshot as a `Window` or B-roll → back to the speaker; nothing real fits → stay on the
  speaker). `push` only on impact lines, about 4–6 per minute, never every time text appears. A pattern break
  (chapter, full-screen insert, B-roll, `behind`) every 30–60 s. Prefer real UI over invented cards.
- Leave the last 20 s free of graphics when the video gets YouTube end screens. `vw qa` warns on both.
- Produce chapter timestamps (in OUTPUT time — see work/<clip>/last_render_timeline.json) for the description.

### Language notes
- Telugu & Hindi captions use Noto Sans Telugu/Devanagari Black (no uppercase). English is uppercased in reel styles.
- Code-mixed speech (Hinglish/Tenglish): pick the dominant language for `--lang`; pass names/jargon with `--prompt`.
- Check Indic transcripts for mis-heard words and fix them in transcript.json `words[].w` before rendering.

## Motion-graphics ads (no footage) — Remotion
**Always use the `motion-director` skill first** (`.claude/skills/motion-director/`): run
`pick_style.py history` + `suggest`, pick a style card far from the previous videos, write the big idea + beat map,
render stills before motion, and `pick_style.py log` the result. Type faces: `motion/src/shared/typefaces.ts` (20 offline
OFL fonts; specimen = `TypeSpecimen` composition). Never ship two consecutive videos with the same look or signature moves.
For app/product ads built from a voiceover alone (start from `motion/src/examples/DemoPromo.tsx`):
1. Generate the voiceover (`vw voice say`), copy it into `motion/public/`.
2. Transcribe it (`pipeline/transcribe.py <wav> --lang te`) for word timings; for words the ASR misses,
   re-run small `clip_timestamps` windows around them. Key every animation to those seconds.
3. Build scenes in `motion/src/private/<brand>/` (gitignored; register them in `src/private/registry.tsx`) from `motion/src/shared/` (Background, Wipe transitions,
   SceneShell, Captions, Slam, Ripples, icons). Public examples are registered in `motion/src/Root.tsx`.
   Show captions only where no on-screen headline already repeats the spoken line.
4. Meta/Instagram Reels safe zone: keep text/logos between y=270 and y=1248 (top 14%, bottom 35% are UI).
   Fill the bottom with decorative motion (skyline/road) only.
5. Music: `pipeline/synth_music.py bed --dur <s> --outro-hit <cta s>` (original, royalty-free). SFX come from the
   library (`vw sfx list`; `vw sfx preview whoosh` to audition the takes).
6. Render muted: `cd motion; npx remotion render src/index.ts <Comp> ..\work\x.mp4 --muted --crf=16`,
   then mix/mux with `motion/mix.py --video .. --vo .. --music .. --sfx whoosh@4.05:0.5 hit@5.1 ..` (a category name = a different take each time,
   `hit+soft`/`whoosh+heavy` narrows it to tagged takes; or a take id like `hit/ff_hit_04`; `--seed <name>` makes per-platform
   versions of one video share their sounds) (VO compress → music sidechain-ducked → SFX on beats →
   loudnorm −14 LUFS, TP −2). Check contact sheets; clamp spring overshoot on large translations.
Remotion 4.0.531 (exact version pinned; free for individuals / companies ≤ 3 people).

### Map animations (country → state → city zooms)
- Geodata (one-time, in models/geo): India districts + Telangana (udit-001/india-maps-data, official outline, max lat 37.08),
  city roads/lakes via `pipeline/geo_fetch.py --name <city> --bbox S W N E` (OSM Overpass, credit "© OpenStreetMap contributors").
- `pipeline/geo_build.py <out_dir>` → pre-projected `geo.json` (paths + points + bboxes). Add new cities/points there.
- `motion/src/maps/MapView.tsx` (demo: `motion/src/examples/MapZoom.tsx`): one SVG camera (`zoomCam` = log zoom, target-fixed), non-scaling strokes, Telangana
  fill/districts, radial road reveal, day/night palettes. Labels are HTML placed with `toScreen(cam, x, y)`.
- Brand kits live in `brand/<name>/` (gitignored); rebuild a logo as animatable SVG in `motion/src/private/<brand>/Logo.tsx`
  (compare against the brand file with the `LogoTest` composition before using a rebuilt logo).
- Brand names in TTS: spell phonetically for the voice only (e.g. Rydon → "Ride-on"), keep the real spelling on screen.
- Modern beats: `pipeline/synth_music.py modern --dur D --drops t1 t2 --breaks a b --end-hit t` (drops on logo/key reveals).

## Voice cloning
- `vw voice enroll --name me --file voices\raw\me_te.wav --lang te` (10–15 s clean speech, one per language).
  Check `voices/me/ref_te.txt` matches the audio exactly — IndicF5 depends on it.
- `vw voice say --name me --lang hi --text "..." --out work\vo.wav`, or `--script lines.txt --lines` for batches.
- Add to a plan via `"voiceover": [{"file": "work/vo.wav", "t": 3.0}]`.
- Every VO gets the studio chain: `vw voice say` applies `pipeline/voice_polish.py` (preset `ad`; `--polish narration|podcast|none`).
  For hand-assembled VO (multi-take), resample with `voice_polish.resample_48k` (soxr), fade clip edges, then `polish()`.
  `motion/mix.py` assumes a polished VO (`--vo-raw` to clean up an unprocessed one).
- Only clone the user's own voice (or voices with explicit permission).

## Gotchas
- RTX 5070 = sm_120: only CUDA 12.8+ torch wheels work (`--index-url .../cu128`). Don't let a package downgrade torch;
  use the override files (see setup.ps1).
- faster-whisper finds cuBLAS/cuDNN via torch/lib (handled in pipeline/common.py).
- torchaudio.save needs torchcodec — use soundfile instead.
- ffmpeg filter paths: run from ROOT with relative forward-slash paths (Windows drive colons break the `ass` filter).
- Chatterbox's first call per process warms up (~15 s); batch lines into one `say` call.
- IndicF5: worker builds DiT+vocos directly from model.safetensors (AutoModel breaks: meta-device init under transformers 4.5x). envs/indicf5 pins transformers<5 and datasets<4.
- IndicF5 sizes output by UTF-8 byte ratio ref_text:gen_text. An English reference for Telugu text plans ~3x too long and leaks reference babble at the start: always use an Indic-script reference (voice.py prefers te > hi > en and auto-trims any leak). Brand/new words get rushed: use --speed 0.88-0.92.
- Telugu ASR (vasista22 fine-tune) drops the last 1-2 s of windows longer than ~7 s, and hallucinates on sub-second window tails. transcribe.py uses ~6 s pause-cut windows (clip_timestamps) + drops impossible segments. Still proofread Indic transcripts, especially brand names.
- Renders are deterministic: rerunning `vw render` on an edited plan is cheap (seconds).
