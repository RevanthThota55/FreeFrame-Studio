---
name: reel
description: "Turn a clip into an Instagram Reel / YouTube Short (hook, captions, callouts, CTA) and render it"
---

Use only when explicitly requested. Treat $ARGUMENTS as the user-provided arguments. Follow current Codex permissions and project instructions.

Make a Reel from: $ARGUMENTS

Follow the "Reels / Shorts" section of CLAUDE.md exactly:
1. If work/<clip>/transcript.md doesn't exist, run `.\vw.cmd prep <clip> --lang <lang>` (ask me for the language if I didn't give one).
2. Read the transcript, proofread Indic words, pick the strongest line as the opening hook. If I mention a reference
   (or reference/ has one I picked), read its `_sheet.png` + `.ref.json` first and match its pacing and devices.
3. Write work/<clip>/edit_reel.json (15-60 s, hook overlay <= 6 words, a callout every 4-8 s, push on the payoff, progress bar, CTA at the end).
4. Render with `.\vw.cmd render work\<clip>\edit_reel.json`, then `.\vw.cmd qa work\<clip>\edit_reel.json`: fix every
   FAIL, judge the WARNs, look at every frame of the qa sheet (checklist in CLAUDE.md step 4) and fix anything off.
5. Tell me what you cut and why, and give me a posting caption with hashtags.

For a revision, keep the approved plan and movie. Give the new plan a distinct `output`. This transcript workflow uses `vw.cmd render` and its existing NVIDIA encoder. For an aligned revision on `blood`, use [the locked edit check](../freeframe-performance/SKILL.md) after QA if the brief protects pictures or sound. Check the first and last protected frames in motion. A silent GPU camera test does not cover captions, speech or the final mix.
