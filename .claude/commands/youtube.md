---
description: Clean YouTube / podcast edit with lower thirds, chapters and SRT
argument-hint: <input\clip.mp4> <en|hi|te> [speaker names]
---
Make a YouTube edit from: $ARGUMENTS

Follow the "YouTube / podcast" section of CLAUDE.md:
1. Prep the clip if needed (`.\vw.cmd prep <clip> --lang <lang>`).
2. Keep the content; cut dead air > 0.45 s, fillers, retakes and obvious mistakes.
3. Lower third for each speaker the first time they talk; `clean` captions; light callouts only.
4. Save as work/<clip>/edit_youtube.json, render, check a contact sheet.
5. Give me a title, a description and chapter timestamps in OUTPUT time (work/<clip>/last_render_timeline.json).
