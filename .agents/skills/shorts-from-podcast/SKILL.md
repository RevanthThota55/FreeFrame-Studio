---
name: shorts-from-podcast
description: "Find 3-5 self-contained moments in a long video and make a Reel plan for each"
---

Use only when explicitly requested. Treat $ARGUMENTS as the user-provided arguments. Follow current Codex permissions and project instructions.

Find the best short-form moments in: $ARGUMENTS

1. Prep if needed, then read the whole transcript.
2. Pick 3-5 self-contained 20-60 s moments with a clear payoff. List them with timestamps and why each works.
3. For each: `envs\main\Scripts\python.exe pipeline\autoedit.py <clip> --format reel --range START END`,
   then refine it into work/<clip>/edit_reel_<n>.json per the Reels rules in CLAUDE.md.
4. Render all of them, run `.\vw.cmd qa` on each plan, fix every FAIL and show me each qa sheet.
