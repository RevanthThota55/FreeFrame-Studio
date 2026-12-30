# FreeFrame Studio changelog

## 0.2.0 · 30 December 2026

The annotated tag `v0.2.0` records the core editor before the Blood experiments.
The default branch is `main`. The experimental branch is `blood`.

### What changed

- Prompt Lab adds the motion prompt writer, the Moves library and live previews.
- The Visual Library indexes camera clips, groups duplicate files, saves notes and searches for usable moments.
- Director adds story planning, shot selection, per-shot adjustments, revision history and export checks to Studio. Its command line can compare directions before rendering.
- The cinema tools map audio cues, plan speed changes, prepare portrait footage and mix separate audio tracks. The quality checks cover picture and sound.
- The renderer adds more caption controls, foreground masks and animated inserts. Reference analysis and sound effects have dedicated commands.
- New project skills cover directing, editing styles, Premiere workflows and Resolve grading.

### Try the core editor

After the main setup, run these commands in PowerShell from the checkout. Put footage you have permission to use in `input` before scanning.

```powershell
.\vw.cmd library scan
.\vw.cmd library search "wide landscape" --json
.\vw.cmd director --help
.\vw.cmd film --help
.\vw.cmd studio
```

For another library, use `.\vw.cmd library --source "C:\Videos" scan` or set `FREEFRAME_LIBRARY_SOURCE`. Keep private defaults in `work/visual-library.local.json`. The command-line path takes priority over the environment, then the settings file, then `input`. Keep a separate index with `--library` when working on unrelated archives.

### Optional tools

- Run `.\setup-visual.ps1` for SigLIP 2 and PySceneDetect. For beat tracking, run `.\envs\main\Scripts\python.exe .\setup-beats.py`. Both setups fetch files. They keep the downloads in the project.
- Premiere handoff requires an installed editor and a compatible local bridge. The worker reads `mcp_servers.premiere_pro` with `command`, `args` and `env` from the private `.codex/config.toml`. The preset paths target Premiere Pro 2027 on Windows.
- Resolve interchange needs a separate import and playback check in Resolve. An interchange file by itself cannot confirm a native project opens correctly.
- Personal media, models, voices, workstation settings and export folders stay outside Git. Back them up separately.

### Check a change

```powershell
.\envs\main\Scripts\python.exe -B -m unittest discover -s pipeline -p "test_*.py"
.\envs\main\Scripts\python.exe -B -m unittest discover -s .agents/skills/freeframe-editing-styles/scripts
npm.cmd --prefix studio/web run build
```

These checks cover code and the production dashboard build. Review real footage, playback, audio sync and native editor projects separately before delivery.

### Switch branches

Save your edits in a commit or stash before switching. Use `git switch main` for core and `git switch blood` for experiments. To work from this exact checkpoint later, use `git switch -c recovery-v0.2.0 v0.2.0` with an unused branch name. Switching branches changes tracked files and leaves local media and installed tools in place.
