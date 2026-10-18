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
| [PyTorch](https://pytorch.org) (CUDA 12.8 wheels) | GPU inference | BSD-3 | |
| [FFmpeg](https://ffmpeg.org) (Gyan.dev full build) | Cutting, captions (libass), audio, NVENC encode | GPL / LGPL | Installed via winget, not bundled |
| [Remotion](https://www.remotion.dev) 4.0.531 | Motion-graphics ads (`motion/`) | **Remotion License** (source-available) | Free for individuals and companies of up to 3 people. Larger companies need a [company license](https://www.remotion.dev/license). |
| React, Vite, Tailwind CSS, Motion, Sonner, Zustand, Lucide, NumberFlow | Dashboard UI (`studio/web`) | MIT / ISC | |
| FastAPI, Uvicorn | Dashboard server | MIT / BSD-3 | |
| Montserrat, Noto Sans Telugu / Devanagari, Geist, Bricolage Grotesque | Caption and UI fonts | SIL OFL 1.1 | |
| [udit-001/india-maps-data](https://github.com/udit-001/india-maps-data) | India / Telangana outlines for map animations | see upstream | Downloaded at setup, not redistributed |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) via Overpass API | City roads / lakes for map animations | ODbL | Show "© OpenStreetMap contributors" on screen when used |
| [Emil Kowalski skills](https://github.com/emilkowalski/skills) (`.claude/skills/`) | UI/motion design guidance for Claude | MIT | See `.claude/skills/EMIL-SKILLS-LICENSE` |
| [Claude Code](https://claude.com/claude-code) | The editor (runs under your own Anthropic account) | Anthropic terms | Not bundled; you install and sign in yourself |

## Voice cloning
Only clone your own voice, or a voice whose owner has given you explicit permission. Do not use
cloned voices to impersonate people or to mislead viewers.
