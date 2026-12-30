# Third-party components

FreeFrame Studio's own code is MIT. `setup.ps1` downloads the components below onto your machine;
none of them are redistributed in this repository. Each keeps its own license — check them before
commercial use.

| Component | Used for | License | Notes |
|---|---|---|---|
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) + [Systran/faster-whisper-large-v3](https://huggingface.co/Systran/faster-whisper-large-v3) | English / Hindi transcription | MIT | |
| [vasista22/whisper-telugu-large-v2](https://huggingface.co/vasista22/whisper-telugu-large-v2) | Telugu transcription | Apache-2.0 | Converted locally to CTranslate2 |
| [Chatterbox Multilingual](https://github.com/resemble-ai/chatterbox) ([ResembleAI/chatterbox](https://huggingface.co/ResembleAI/chatterbox)) | Voice cloning en/hi | MIT | |
| [AI4Bharat IndicF5](https://huggingface.co/ai4bharat/IndicF5) | Voice cloning te | MIT | **Gated** — each user accepts the terms on Hugging Face and logs in with their own token |
| [OpenCV](https://opencv.org) + [YuNet face detector](https://github.com/opencv/opencv_zoo) | Face tracking for 9:16 reframe | Apache-2.0 / MIT | |
| [MODNet](https://github.com/ZHKKKe/MODNet) ([Xenova/modnet](https://huggingface.co/Xenova/modnet) ONNX) + ONNX Runtime | Person matte for "text behind the speaker" | Apache-2.0 / MIT | Fetched into models/hf on first use |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | `vw ref`: downloads reference videos to study | Unlicense | Downloaded media belongs to its creators; `reference/` is gitignored and for private study only |
| [PyTorch](https://pytorch.org) (CUDA 12.8 wheels) | GPU inference | BSD-3 | |
| [FFmpeg](https://ffmpeg.org) (Gyan.dev full build) | Cutting, captions (libass), audio, NVENC encode | GPL / LGPL | Installed via winget, not bundled |
| [Remotion](https://www.remotion.dev) 4.0.531 | Motion-graphics ads (`motion/`) | **Remotion License** (source-available) | Free for individuals and companies of up to 3 people. Larger companies need a [company license](https://www.remotion.dev/license). |
| React, Vite, Tailwind CSS, Motion, Sonner, Zustand, Lucide, NumberFlow | Dashboard UI (`studio/web`) | MIT / ISC | |
| FastAPI, Uvicorn | Dashboard server | MIT / BSD-3 | |
| Montserrat, Noto Sans Telugu / Devanagari, Instrument Serif, Geist, Bricolage Grotesque | Caption and UI fonts | SIL OFL 1.1 | |
| [Kenney](https://kenney.nl/assets/category:Audio) audio packs (Interface Sounds, UI Audio, Impact Sounds, Digital Audio, Casino Audio, RPG Audio) | Recorded SFX in the sound library (`vw sfx import`) | CC0 | Optional; download from kenney.nl and import. `sfx/lib/` is gitignored, not redistributed. Credit appreciated, not required |
| [udit-001/india-maps-data](https://github.com/udit-001/india-maps-data) | India / Telangana outlines for map animations | see upstream | Downloaded at setup, not redistributed |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) via Overpass API | City roads / lakes for map animations | ODbL | Show "© OpenStreetMap contributors" on screen when used |
| [Emil Kowalski skills](https://github.com/emilkowalski/skills) (`.claude/skills/`) | UI/motion design guidance for Claude | MIT | See `.claude/skills/EMIL-SKILLS-LICENSE` |
| Motion moves library (`.claude/skills/motion-director/moves*.json`) | Technique ideas distilled and rewritten from [heygen-com/hyperframes](https://github.com/heygen-com/hyperframes) (Apache-2.0), [iart-ai/motion-design-skills](https://github.com/iart-ai/motion-design-skills), [iart-ai/motion-skills](https://github.com/iart-ai/motion-skills), [charlie947/motion-graphics-skills](https://github.com/charlie947/motion-graphics-skills), [lottiefiles/motion-design-skill](https://github.com/lottiefiles/motion-design-skill), [echris6/motion-video-kit](https://github.com/echris6/motion-video-kit), [howseen-ai/claude-motion-design](https://github.com/howseen-ai/claude-motion-design), [kylezantos/design-motion-principles](https://github.com/kylezantos/design-motion-principles), [bangtutorial/bang-motion](https://github.com/bangtutorial/bang-motion), [JUNKDOGE-JOE/after-effects-mcp](https://github.com/JUNKDOGE-JOE/after-effects-mcp) (all MIT) | MIT / Apache-2.0 | Recipes are our own wording; no code copied. Ideas only from [feitangyuan/onetake](https://github.com/feitangyuan/onetake) (noncommercial license) |
| Edit Kit (Sahil Sharma, MIT) | Ideas behind `vw qa` (loudness / SFX-sync / frame-sheet checks, delivery checklist), the "opposite the room light" rule for `"accent": "auto"`, long-form YouTube rhythm rules in CLAUDE.md | MIT | Reimplemented in our own code (`pipeline/qa.py`, `render.footage_accent`); the kit itself is not included |
| [Claude Code](https://claude.com/claude-code) | The editor (runs under your own Anthropic account) | Anthropic terms | Not bundled; you install and sign in yourself |

## Blood experiment

The [Blood skill and examples](https://github.com/anomalyco/blood/tree/1040d0f8c26e9f0783842ace4a436ffaced83796/skills/blood)
are included under the [MIT license](.agents/skills/blood/LICENSE), copyright 2026 Anomaly.
The optional compiler and upstream library source are installed separately.

## Voice cloning
Only clone your own voice, or a voice whose owner has given you explicit permission. Do not use
cloned voices to impersonate people or to mislead viewers.
