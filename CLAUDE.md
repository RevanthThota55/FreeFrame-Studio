# FreeFrame Studio — editor playbook

Claude is the editor. Local tools do the mechanics; Claude makes the creative decisions by
reading the transcript and writing `edit.json` plans. Everything runs offline on the user's
NVIDIA RTX GPU (built on an RTX 5070, 12 GB). No paid APIs, no per-video cost. Languages: English (en), Hindi (hi), Telugu (te).

## Pipeline
```
input/<clip>.mp4
  └─ vw prep input\<clip>.mp4 --lang te   → work/<clip>/transcript.json (words+timestamps)
                                           → work/<clip>/transcript.md  (read this to edit)
                                           → work/<clip>/faces.json     (speaker position)
                                           → work/<clip>/edit_reel.json, edit_youtube.json (auto first cut)
  └─ Claude edits/creates work/<clip>/edit_*.json
  └─ vw render work\<clip>\edit_reel.json  → output/<name>.mp4 (+ .srt)
```
Run from the project root with `.\vw.cmd ...` (PowerShell) — it sets HF_HOME and uses envs\main.

| Job | Tool | Env |
|---|---|---|
| Transcription (en/hi) | faster-whisper large-v3, word timestamps | envs/main |
| Transcription (te) | vasista22/whisper-telugu-large-v2 → models/whisper-telugu-ct2 | envs/main |
| Silence/filler cuts | pipeline/autoedit.py (from word timestamps) | envs/main |
| 9:16 reframe | OpenCV YuNet face track, one steady crop per segment | envs/main |
| Captions + motion graphics | ASS file rendered by libass (ffmpeg `ass` filter), fonts/ | ffmpeg |
| Voice clean-up, loudness, music ducking | ffmpeg (afftdn, compressor, loudnorm −14 LUFS, sidechaincompress) | ffmpeg |
| Encode | h264_nvenc | ffmpeg |
| Cloned voice en/hi | Chatterbox Multilingual (MIT) | envs/tts |
| Cloned voice te | AI4Bharat IndicF5 (MIT, gated HF model — accept terms + `hf auth login`; needs ref transcript) | envs/indicf5 |

## FreeFrame Studio dashboard (studio/)
- `.\vw.cmd studio` → FastAPI (`studio/server.py`) on 127.0.0.1:7878 serving the built React UI (`studio/web/dist`).
- **Create** page (Higgsfield-style): prompt composer + mode (reel/shorts/youtube/ad/voice), language, Claude model
  (`--model`, list in `MODELS` in server.py) and effort (`--effort`). Each prompt starts a chat session saved in
  `work/_studio/sessions/<id>.json`; follow-ups `--resume` the same Claude session. New/changed mp4s in `output/`
  during a turn are attached to it automatically — so always write finished videos to `output/`.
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
3. Write the plan JSON (schema in the docstring at the top of pipeline/render.py).
4. Render, then extract a contact sheet to check visually:
   `ffmpeg -i out.mp4 -vf "fps=1/2,scale=270:480,tile=8x1" -frames:v 1 work\sheet.png`
5. Report what was cut and why; give the YouTube chapters / caption for posting.

### Reels / Shorts (format "reel", 1080x1920, 15–60 s)
- Hook within the first 1.5 s: open on the strongest line (reorder segments if needed) + a `hook` overlay (≤ 6 words).
- Remove every retake, false start, filler, tangent. Keep sentences tight; jump cuts are fine (auto_zoom alternates framing).
- `callout` on key words/numbers every ~4–8 s (1 word, use `src` time of that word).
- `push: true` on the payoff segment. `progress_bar: true`. End with a `cta` (t: -2.5).
- Never static: render.py's `motion` block (on by default) drifts every shot, snap-punches jump cuts, grades colour
  and adds whoosh/pop/impact SFX on cuts, callouts and the hook. Tune with `"motion": {"drift": 0.06, "punch": 0.1,
  "grade": true, "auto_sfx": true}` or `"motion": false` for a locked-off look. Add a music bed (`synth_music.py bed`).
- Caption style `bold_pop` (or `hormozi` for 2-word hype style).
- From a long podcast: pick 3–5 self-contained 20–60 s moments with a clear payoff → one plan each
  (`autoedit.py <video> --format reel --range START END` gives a cleaned starting point).

### YouTube / podcast (format "youtube", 1920x1080)
- Keep the content; remove dead air (> 0.45 s), fillers, obvious mistakes, long off-topic stretches.
- `lower_third` for each speaker the first time they talk. Caption style `clean` (or disable captions and upload the .srt).
- Light `callout`s only for key points; occasional `push` for emphasis. No progress bar.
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
5. Music + SFX: `pipeline/synth_music.py bed --dur <s> --outro-hit <cta s>` and `... sfx` (original, royalty-free).
6. Render muted: `cd motion; npx remotion render src/index.ts <Comp> ..\work\x.mp4 --muted --crf=16`,
   then mix/mux with `motion/mix.py --video .. --vo .. --music .. --sfx whoosh@4.05:0.5 ..` (VO compress → music sidechain-ducked → SFX on beats →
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
