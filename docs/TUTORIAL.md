# FreeFrame Studio — complete tutorial

From a fresh Windows PC to your first Telugu reel, edited by Claude. About 1 hour the first time
(mostly downloads), then minutes per video.

- [1. Before you start](#1-before-you-start)
- [2. Install (one command)](#2-install-one-command)
- [3. Connect Claude (your Claude subscription)](#3-connect-claude-your-claude-subscription)
- [4. Your first video in the dashboard](#4-your-first-video-in-the-dashboard)
- [5. Editing with Claude inside the dashboard](#5-editing-with-claude-inside-the-dashboard)
- [6. Editing with Claude Code in the terminal](#6-editing-with-claude-code-in-the-terminal)
- [7. Voice cloning](#7-voice-cloning)
- [8. Motion-graphics ads (no footage)](#8-motion-graphics-ads-no-footage)
- [9. Tips for Telugu & Hindi](#9-tips-for-telugu--hindi)
- [10. Troubleshooting](#10-troubleshooting)

---

## 1. Before you start

You need:

- **Windows 10 or 11** with an **NVIDIA RTX GPU** (8 GB VRAM minimum, 12 GB+ recommended).
  Update the driver from [nvidia.com/drivers](https://www.nvidia.com/drivers) — it must support CUDA 12.8.
- **~30 GB free disk**.
- **A Claude account**: a **Claude Pro or Max** subscription (recommended — no per-call billing) *or* an
  Anthropic API key. Claude is the only part that uses the internet after setup.
- *(Optional, for Telugu voice cloning)* a free **Hugging Face** account.

Check your GPU: open PowerShell and run `nvidia-smi`. You should see your card listed.

## 2. Install (one command)

Open **PowerShell** (Start → type "PowerShell" → Enter) and paste:

```powershell
irm https://raw.githubusercontent.com/RevanthThota55/FreeFrame-Studio/main/install.ps1 | iex
```

What happens (you'll see numbered steps):

| Step | What it does |
|---|---|
| 1 | Checks your NVIDIA GPU |
| 2 | Installs Git, uv (Python manager), FFmpeg full build (NVENC + libass), Node.js LTS — only if missing |
| 3 | Creates `envs\main` with CUDA 12.8 PyTorch, faster-whisper, OpenCV, FastAPI |
| 4 | Creates `envs\tts` (Chatterbox, en/hi voices) and `envs\indicf5` (Telugu voice) |
| 5 | Downloads Whisper large-v3, converts the Telugu Whisper model, downloads Chatterbox + IndicF5 |
| 6 | Downloads caption fonts (Montserrat, Noto Sans Telugu/Devanagari) |
| 7 | Generates royalty-free sound effects, downloads map data |
| 8 | Builds the dashboard, installs Remotion |
| 9 | Installs Claude Code |
| 10 | Self-check: confirms PyTorch can see your GPU |

The repo lands in `C:\Users\<you>\FreeFrame-Studio`. Want it elsewhere? Set
`$env:FREEFRAME_DIR = "D:\FreeFrame-Studio"` before running the command.

If a step says *"installed but not on PATH yet"*, close PowerShell, open a new one, `cd` into the folder and
run `powershell -ExecutionPolicy Bypass -File setup.ps1` — it continues where it stopped.

**Saving disk/time:** `setup.ps1 -SkipVoice` skips both voice-cloning engines (~10 GB). Add them later by
re-running without the switch.

## 3. Connect Claude (your Claude subscription)

FreeFrame doesn't store any Claude credentials. It runs **Claude Code**, Anthropic's official CLI, which
you sign into once:

```powershell
cd $env:USERPROFILE\FreeFrame-Studio
claude
```

1. Claude Code opens in the terminal and asks how to log in.
2. Choose **Claude account (Pro / Max)** → a browser window opens → approve. *(Or choose API key / Console
   if you pay per use.)*
3. When it asks whether to trust the folder, say **Yes** — that lets it read `CLAUDE.md`, the editing
   playbook, and the `/reel` `/youtube` commands.
4. Type `/exit`.

That's it. Both the dashboard's **Claude** tab and the terminal now use this login. The **System** page in
the dashboard shows *Claude Code connected* when it's detected.

> **What gets sent to Anthropic?** Only what Claude reads to do the edit: transcript text, plan JSON, small
> contact-sheet images when it checks a render. Your video and audio files never leave your PC.

## 4. Create from a prompt (fastest)

The **Create** page opens first. It works like Higgsfield, but on your own PC:

1. Type what you want: *"Turn my Telugu podcast into 3 punchy reels with bold captions"*.
2. Click 📎 to attach footage (videos become projects), images (B-roll / logos) or audio (music).
3. Pick the **mode** (Reel, Podcast → Shorts, YouTube edit, Motion ad, Voiceover), the **language**, the
   **Claude model** (Opus 5.5 for the best edits, Sonnet 5.5 fast + smart, Haiku 5.5 quickest, Fable 5.1 creative)
   and the **effort** (Fast → Max).
4. Press **Generate**. You land in a chat: Claude's steps stream on the left, the finished video plays on the right.
5. Ask for changes in the same chat — *"shorter hook"*, *"hormozi captions"*, *"add an upbeat music bed"*.
   Every new version appears in the strip under the player.

Presets under the composer (Viral Reel, Podcast → Shorts, Telugu Captions, YouTube Cut, Motion Ad, City Launch
Map, Voiceover) load a ready-made prompt. Your model/effort choice is remembered.

## 4b. Editing by hand in the dashboard

```powershell
cd $env:USERPROFILE\FreeFrame-Studio
.\vw.cmd studio
```

Your browser opens **http://127.0.0.1:7878**. (Keep the PowerShell window open — closing it stops the studio.)

### 4.1 Import

Drag a video file anywhere onto the **Projects** page, or click **Import footage**. It's copied into `input\`.

### 4.2 Prep

The *Prepare* dialog opens. Pick the **spoken language** — English, हिन्दी or తెలుగు — and optionally type
names or jargon the speech model might not know ("Gachibowli, Charminar, your channel name"). Click **Start prep**.

A card in the bottom-right shows progress. Prep transcribes every word, tracks the speaker's face and drafts
two first cuts: a **reel** (9:16) and a **youtube** (16:9) plan. A 5-minute clip takes about 1–2 minutes on
an RTX 4070/5070.

### 4.3 The editor

![Editor](images/editor.png)

**Left — Transcript.** Every word, timed.
- Click a word → the video jumps there.
- Click a word, **Shift-click** another → a toolbar appears: **Cut**, **Keep**, **Hook** (use as the
  opening title), **Callout** (pop that word on screen).
- **Double-click** a word to fix a mis-heard word (common with names in Telugu/Hindi). Dotted underline =
  low-confidence word worth checking.
- Struck-through grey words are cut from the current plan.

**Middle — Preview.**
- *Edit preview* plays your source while **skipping the cut parts**, so you hear the edit instantly without
  rendering. The orange box shows the 9:16 reel framing.
- *Rendered* shows the last rendered video.
- **Space** = play/pause, **Ctrl+Z** = undo.
- The timeline below shows kept parts (orange), push-in zooms (orange→teal), speech (grey) and overlays (diamonds).
  Click or drag to scrub.

**Right — Edit panel.**
- **Final length** — and whether it's a good reel length (15–60 s).
- **Captions** — Bold pop, Hormozi, Clean or Minimal (or Off).
- **Titles** — hook text (first 2.5 s), call to action (last 2.5 s), and your callouts.
- **Motion** — jump-cut punch-ins, progress bar.
- **Cuts** — every kept segment; mark the payoff with **push** for a slow zoom; delete segments.

Switch between **reel** and **youtube** plans with the tabs at the top. Changes save automatically.

### 4.4 Render

Click **Render** (top-right). A 60-second reel takes seconds. The preview switches to *Rendered*. Files go to
`output\` with an `.srt` subtitle file beside them.

### 4.5 Renders page

All finished videos, with hover-to-play, download, captions file and *Show in folder*.

## 5. Editing with Claude inside the dashboard

Open a project → **Claude** tab (right panel).

Type what you want, the way you'd brief a human editor:

- *"Make a punchy 30s reel: strongest line first, hook + callouts + CTA."*
- *"Remove every retake and filler, keep it under 45 seconds."*
- *"Find 3 separate reel-worthy moments and make a plan for each."*
- *"Clean YouTube edit: cut dead air & mistakes, add a lower third for Anil (host), give me chapters."*
- *"Proofread the Telugu transcript and fix mis-heard words, especially names."*

You'll see Claude work live — reading the transcript, writing the plan, rendering, checking a contact
sheet — then a summary of what it cut and why, plus a posting caption / chapters. New plans appear as tabs
(e.g. `reel 2`). Follow-ups continue the same session: *"Make the hook shorter"*, *"Use the hormozi style"*.

You can mix both: let Claude make the first cut, then fine-tune words in the transcript yourself.

## 6. Editing with Claude Code in the terminal

Everything the dashboard does, Claude Code can do from the terminal — useful for batches.

```powershell
cd $env:USERPROFILE\FreeFrame-Studio
claude
```

Built-in slash commands (from `.claude/commands/`):

| Command | Does |
|---|---|
| `/reel input\talk.mp4 te` | Prep (if needed) → reel plan with hook, captions, callouts, CTA → render → check |
| `/youtube input\ep3.mp4 hi speakers: Anil, Priya` | Clean long-form edit + lower thirds + chapters |
| `/shorts-from-podcast input\ep3.mp4 en` | Finds 3–5 moments → a reel for each |
| `/studio` | Starts the dashboard |

Or talk normally:

```
Edit input\launch_vlog.mp4 (Telugu) into a 45 second reel and a full YouTube cut.
Use my cloned voice "me" to add a Hindi intro line: "दोस्तों, आज का वीडियो खास है".
```

Claude follows `CLAUDE.md` — the playbook with the plan schema, reel/YouTube rules, language notes and
GPU gotchas. Edit that file to change your house style (caption style, CTA wording, pacing).

Plans Claude saves as `work\<clip>\edit_<name>.json` show up in the dashboard too.

## 7. Voice cloning

Record **10–15 seconds** of clean speech per language (quiet room, phone mic is fine), save as WAV in
`voices\raw\`, then:

```powershell
.\vw.cmd voice enroll --name me --file voices\raw\me_te.wav --lang te
.\vw.cmd voice say --name me --lang te --text "నమస్కారం, ఈ రోజు..." --out work\vo.wav
```

- English/Hindi use Chatterbox; Telugu uses IndicF5 (needs the Hugging Face step from the README).
- Check `voices\me\ref_te.txt` matches what you actually said — IndicF5 depends on it.
- Add a voiceover to any plan: `"voiceover": [{"file": "work/vo.wav", "t": 3.0}]` — or ask Claude to.

**Only clone your own voice, or a voice whose owner explicitly agreed.**

## 8. Motion-graphics ads (no footage)

`motion/` is a [Remotion](https://www.remotion.dev) project for ads built from a voiceover alone.

```powershell
cd motion
npx remotion studio src/index.ts        # live preview: DemoPromo, MapZoom
npx remotion render src/index.ts DemoPromo ..\work\demo.mp4 --muted --crf=16
cd ..
envs\main\Scripts\python.exe motion\mix.py --video work\demo.mp4 --music music\bed.wav --sfx whoosh@2.0 pop@0.2 --out output\demo.mp4
```

Ask Claude: *"Make a 20-second Telugu ad for my bakery: voiceover in my voice, animated logo from
brand\bakery\logo.png, map zoom to Hyderabad, upbeat music."* It follows the "Motion-graphics ads" section
of `CLAUDE.md` and puts your brand work in `motion/src/private/` (never committed).

Music beds and SFX are synthesised locally (`pipeline\synth_music.py`) — original and royalty-free.
Remotion is free for individuals and companies up to 3 people; bigger companies need a Remotion license.

## 9. Tips for Telugu & Hindi

- Pick the **dominant** language for code-mixed speech (Tenglish → `te`, Hinglish → `hi`).
- Put names, brands and English jargon in the prep "Names & jargon" box.
- Always skim the transcript for mis-heard words (double-click to fix) before rendering captions.
- Telugu/Hindi captions use Noto Sans Black — no uppercase transform, so they stay readable.

## 10. Troubleshooting

| Problem | Fix |
|---|---|
| `CUDA not available to torch` | Update the NVIDIA driver (CUDA 12.8+), reboot, re-run `setup.ps1` |
| `ffmpeg lacks NVENC or libass` | `winget install Gyan.FFmpeg`, make sure it's first on PATH (`where ffmpeg`) |
| Dashboard says *Claude Code not found* | Run `claude` once in a new terminal; restart `.\vw.cmd studio` |
| Claude tab: "not logged in" | Run `claude`, then `/login` |
| Port 7878 busy | `.\vw.cmd studio --port 7879` |
| Telugu voice: "locked" in setup | Accept terms at huggingface.co/ai4bharat/IndicF5, `.\envs\indicf5\Scripts\hf.exe auth login`, re-run setup |
| Out of GPU memory | Close games/other GPU apps; only one prep/render runs at a time anyway |
| Words in captions wrong | Fix them in the transcript (double-click), then Render again |
| Something else | Open an issue with the PowerShell output |

---

Made for creators who'd rather spend their time making videos than editing them.
