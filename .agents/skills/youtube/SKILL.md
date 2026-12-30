---
name: youtube
description: "Clean YouTube / podcast edit with lower thirds, chapters and SRT"
---

Use only when explicitly requested. Treat $ARGUMENTS as the user-provided arguments. Follow current Codex permissions and project instructions.

Make a YouTube edit from: $ARGUMENTS

Follow the "YouTube / podcast" section of CLAUDE.md:
1. Prep the clip if needed (`.\vw.cmd prep <clip> --lang <lang>`).
2. Keep the content; cut dead air > 0.45 s, fillers, retakes and obvious mistakes.
3. Lower third for each speaker the first time they talk; `clean` captions; light callouts only.
4. Save as work/<clip>/edit_youtube.json, render, then `.\vw.cmd qa work\<clip>\edit_youtube.json`: fix every FAIL,
   judge the WARNs (pattern breaks, end-screen zone, dead air) and look at every frame of the qa sheet.
5. Give me a title, a description and chapter timestamps in OUTPUT time (work/<clip>/last_render_timeline.json).

When revising, preserve the previous plan, movie, subtitles and timing record. Choose a new `output` and confirm the timing record names that output before updating chapters. The YouTube renderer already uses GPU compression. On `blood` use [the locked edit check](../freeframe-performance/SKILL.md) for aligned versions. If cuts change the duration, check the new chapter and caption times against playback. The portrait-only partial render and silent 4K timing results do not cover long-form edits.
