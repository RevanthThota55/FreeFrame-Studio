<div align="center">

# FreeFrame Studio

**Experimental branch · [Performance tests](experiments/blood/README.md) · [Opening shot trials](experiments/creative/README.md)**

Director offers three [optional editing passes](experiments/creative/PLAN-05B-07.md) for story, camera timing and colour.
Choose **Shape the story**, **Check camera timing** and **Balance colour** independently in **New reel**.
The corresponding `vw.cmd film` options are `--sequence`, `--moments` and `--continuity`.

The [next three experiments](experiments/creative/PLAN-08-10.md) add optional controls in the same form.
[Story pacing](experiments/creative/PACING.md) uses visible movement to adjust shot lengths during **Refine cut**.
Let Director find the action or pin a camera moment with `#12@3.5`. Choose `--pacing anticipate` for the approach or `--pacing linger` for the aftermath.
[Camera soundscape](experiments/creative/SOUND-10.md) uses `--soundscape` to replace the timing track with reviewed location recordings on export.
For [precise revisions](experiments/creative/REVISIONS-08.md), use `--independent-cuts` on a fresh export. Freeze the approved result and use `blood revise --exact` for a later shot replacement.

Use `vw.cmd opener --help` for the commands to compare two openings in a private blind review.
The cut, second shot and soundtrack stay fixed. Your answers stay separate from Director's preferences.

Run `vw.cmd blood` to test frame timing and colour calculations. Use `vw.cmd blood compare`
to find changes outside an allowed edit and `vw.cmd blood bench` to [compare three implementations](experiments/blood/RESULTS.md).
Try [partial rendering](experiments/blood/REVISION.md) to keep unchanged video and sound after a revision.
Use [camera preparation](experiments/blood/PREPARE.md) to compare four ways of turning 4K footage into a portrait shot.
Studio uses OpenCV for aligned picture checks and eligible fresh 4K portrait shots.
[NVIDIA decoding and encoding](experiments/blood/GPU.md) are opt-in experiments.
For the core checkout use [main](https://github.com/RevanthThota55/FreeFrame-Studio/tree/main).

**A local video studio for English, Hindi and Telugu.**
Raw footage in → Reels, Shorts and YouTube edits out — in **English · हिन्दी · తెలుగు**.
Edit from the dashboard, the command line or your own Claude Code account.

![FreeFrame Studio dashboard](docs/images/dashboard.png)

</div>

---

## Why

FreeFrame Studio processes footage on your Windows PC with an NVIDIA RTX GPU.
The [changelog](CHANGELOG.md) covers the experimental checkpoints and core 0.2.0 release.
See the [research roadmap](docs/ROADMAP.md)
for ideas under consideration.

- 🎙️ **Transcribes every word** with timestamps — Whisper large-v3 for English/Hindi, a Telugu-tuned Whisper for Telugu
- ✂️ **Edit by editing text** — select words in the transcript, hit *Cut*. Silences, fillers and retakes are removed automatically
- 💬 **Prompt-to-video** — type what you want, attach footage, pick the **Claude model** (Opus / Sonnet / Haiku / Fable) and effort, hit *Generate*; iterate in a chat
- 🤖 **Claude as the editor** — describe the edit ("30 s reel, strongest line first") and Claude writes the cut, titles and callouts, then renders and checks it. Uses **your own Claude Code login** (Pro / Max subscription or API key)
- 📱 **Auto-reframe 16:9 → 9:16** around the speaker's face
- 🔤 **Animated word-by-word captions** in four styles, with proper Telugu & Devanagari fonts
- 🎥 **Never-static camera** — every shot drifts, jump cuts snap-punch, colour grade + auto SFX on cuts
- ✨ **Motion graphics** — hook titles, callouts, lower thirds, CTA, progress bar, punch-in zooms, B-roll, SFX
- 🔊 **Pro audio** — voice clean-up, music auto-ducked under speech, −14 LUFS for Instagram/YouTube
- 🗣️ **Voice cloning** of *your* voice (Chatterbox for en/hi, AI4Bharat IndicF5 for te)
- 🎬 **Motion-graphics ads without footage** (Remotion), including India → state → city map zooms
- ⚡ **NVENC encoding** — hardware-accelerated export on compatible GPUs

Local rendering runs on your machine. Claude Code is an optional online service that uses
your own account. Check what you share with it, including prompts, transcripts and edit plans.

![Prompt-to-video session](docs/images/session.png)

![Transcript editor](docs/images/editor.png)

## Requirements

| | Minimum | Recommended |
|---|---|---|
| OS | Windows 10/11 (64-bit) | Windows 11 |
| GPU | NVIDIA RTX, 8 GB VRAM | RTX 30/40/50-series, 12 GB+ |
| Driver | Recent Game Ready / Studio driver (CUDA 12.8 support) | latest |
| Disk | 30 GB free | 50 GB SSD |
| Claude | Claude Code signed in with a Claude Pro/Max subscription **or** an Anthropic API key | Pro / Max |

Everything else (Git, Python via uv, FFmpeg with NVENC + libass, Node.js, PyTorch, all models, fonts,
Claude Code) is installed by the setup script.

## Install — one command

Open **PowerShell** and run:

```powershell
irm https://raw.githubusercontent.com/RevanthThota55/FreeFrame-Studio/main/install.ps1 | iex
```

That clones the repo to `%USERPROFILE%\FreeFrame-Studio` and runs `setup.ps1`, which:

1. installs Git, uv, FFmpeg (full build), Node.js LTS via winget (if missing)
2. creates three Python environments with CUDA 12.8 PyTorch (engine, en/hi voice, te voice)
3. downloads every model once: Whisper large-v3, Telugu Whisper (converted to CTranslate2), Chatterbox,
   IndicF5, YuNet face detector
4. downloads fonts, generates royalty-free SFX, fetches map data
5. builds the dashboard and installs Remotion
6. installs Claude Code (official installer)

It takes 30–60 minutes the first time (~20 GB of downloads) and is safe to re-run.
Already cloned? Run `powershell -ExecutionPolicy Bypass -File setup.ps1` inside the folder.
Options: `-SkipVoice`, `-SkipMaps`, `-SkipClaude`.

> **Telugu voice cloning** uses a gated model. Once: accept the terms at
> [huggingface.co/ai4bharat/IndicF5](https://huggingface.co/ai4bharat/IndicF5), run
> `.\envs\indicf5\Scripts\hf.exe auth login` with a *read* token, then re-run setup. Everything else works without it.

## Use it

```powershell
cd $env:USERPROFILE\FreeFrame-Studio
.\vw.cmd studio
```

The dashboard opens at **http://127.0.0.1:7878**. Drop in a video → pick the language → *Start prep* →
edit in the transcript or ask Claude in the **Claude** tab → **Render**. Finished videos land in `output\`.

**Full walkthrough, Claude Code setup and example prompts: [docs/TUTORIAL.md](docs/TUTORIAL.md).**

### Or drive it from Claude Code directly

```powershell
cd $env:USERPROFILE\FreeFrame-Studio
claude
```

Claude Code loads `CLAUDE.md` (the editing playbook) automatically. Then:

```
/reel input\my_talk.mp4 te
/youtube input\podcast_ep3.mp4 hi  speakers: Anil (host), Priya (guest)
/shorts-from-podcast input\podcast_ep3.mp4 en
```

or just ask: *"Edit input\my_talk.mp4 (Telugu) into a 30-second reel and a YouTube cut with chapters."*

### Command line

```powershell
.\vw.cmd prep   input\clip.mp4 --lang te                  # transcript + face track + first-cut plans
.\vw.cmd auto   input\clip.mp4 --lang hi --format reel    # fully automatic cut + render
.\vw.cmd render work\clip\edit_reel.json                  # render a plan
.\vw.cmd voice enroll --name me --file voices\raw\me_te.wav --lang te
.\vw.cmd voice say --name me --lang hi --text "नमस्ते दोस्तों" --out work\vo.wav
```

## How it works

```
input\clip.mp4
  └─ prep    Whisper (word timestamps) + YuNet face track + automatic first cut   → work\clip\
  └─ edit    you (dashboard) or Claude (CLAUDE.md playbook) write edit_*.json plans
  └─ render  FFmpeg: frame-accurate cuts, 9:16 reframe, zooms, libass captions/graphics,
             audio clean-up + ducking + loudnorm, NVENC encode                      → output\
```

| Folder | What |
|---|---|
| `studio/` | Dashboard — FastAPI server (`server.py`) + React UI (`web/`) |
| `pipeline/` | Transcription, auto-edit, reframe, captions, render, voice, music/SFX synth, map data |
| `motion/` | Remotion motion-graphics projects (`src/examples`, `src/shared`, `src/maps`; your own work in `src/private`, gitignored) |
| `.claude/` | Claude Code slash commands + UI design skills |
| `CLAUDE.md` | The editing playbook Claude follows |

## Privacy & responsible use

- Setup, model downloads, online reference analysis and Claude Code require network access.
- Git ignores local inputs, exports, work files, voices, brand assets and models. Check staged
  files before pushing so private material in other folders stays on your machine.
- Clone only **your own** voice, or a voice whose owner explicitly agreed. Don't impersonate anyone.

## License

FreeFrame Studio code: [MIT](LICENSE). Models, fonts and libraries are downloaded from their authors and keep
their own licenses — see [THIRD_PARTY.md](THIRD_PARTY.md). Note that **Remotion** (used only for the
motion-graphics ads in `motion/`) is free for individuals and companies of up to 3 people; larger companies
need a Remotion company license.

Built with Claude Code.
