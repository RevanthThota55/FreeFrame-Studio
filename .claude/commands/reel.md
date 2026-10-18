---
description: Turn a clip into an Instagram Reel / YouTube Short (hook, captions, callouts, CTA) and render it
argument-hint: <input\clip.mp4> <en|hi|te> [extra instructions]
---
Make a Reel from: $ARGUMENTS

Follow the "Reels / Shorts" section of CLAUDE.md exactly:
1. If work/<clip>/transcript.md doesn't exist, run `.\vw.cmd prep <clip> --lang <lang>` (ask me for the language if I didn't give one).
2. Read the transcript, proofread Indic words, pick the strongest line as the opening hook.
3. Write work/<clip>/edit_reel.json (15-60 s, hook overlay <= 6 words, a callout every 4-8 s, push on the payoff, progress bar, CTA at the end).
4. Render with `.\vw.cmd render work\<clip>\edit_reel.json`, make a contact sheet and look at it, fix anything off.
5. Tell me what you cut and why, and give me a posting caption with hashtags.
