# Prompting playbook: how to write a prompt that makes an epic motion video

Evidence (Prompt Motion gallery analysis, Oct 2026, 230 Claude Opus 5.5 prompts; likes as a rough signal):
- Median prompt: 26 words. The one-line "show what an incredible motion designer you are… go all out" prompt was
  run 33 times: results from 0 to 17,000 likes, median 5. A short prompt is a lottery because every decision is
  left to chance; max effort did not close the gap.
- Directed prompts over 100 words: median 56 likes (vs 5-8). The best ones answer the questions a short prompt
  leaves open: what exactly is on screen, the look, the timing, what to avoid, the ending.
- The #2 most-liked video (12k likes) came from a 474-word prompt whose direction is ONE short paragraph, whose
  structure is ONE chain of states, and whose build is seven specific tricks. Not a spec sheet.
- Banned lists are rare (16 of 230) but sit on 4 of the top 20. They are one line, 5-9 items, and say what to
  do instead.
- Real material wins: inputs blocks that ask for real screenshots, photos, clips, the product's one-line promise,
  a real song with a drop, or a URL to study first.

So: decide what the viewer sees and why it's exciting; leave pixel-level decisions to the builder, who can
render and look. A blind prompt-writer that pre-decides every timestamp, curve and camera value produces a
technically correct, lifeless film.

## Two prompt styles
**Directed** (default, 180-550 words): the anatomy below.
**Freedom** (30-80 words): identity + stakes + subject + format + quality bar + one banned line + review step.
Use it when the person wants Claude's own taste. Still name the subject and the format.

## Anatomy of a directed prompt (word budget)
1. `<inputs>` (optional, 20-60 words). "Ask me for: …" whenever real material would make it better and the
   person hasn't supplied it: logo, 3-5 real screens or UI moments, the one line a user types, photos or clips
   they own, brand hexes, a royalty-free song around N BPM with a clear drop. If they gave it, use it directly.
2. `<direction>` (60-150 words, one or two short paragraphs). Open with what it is and the quality bar
   ("Dribbble-level UI motion", "an Apple keynote reveal", "a Pentagram identity film", "a Vox-style explainer").
   One concept in a few words that gives every shot a reason ("one shape, never cut", "the orange dot connects
   every scene"). What is on screen is REAL: the product's actual screens, copy, photos, data. The look: one
   font (named), light or dark, brand hexes or at most 3 colours. Motion personality in plain words with one
   limit ("springs everywhere, a tiny overshoot at most"). Then one `Banned:` line.
3. `<structure>` (40-140 words). Tempo + bar count + "something happens on every beat". Then the chain of what
   happens, as arrows or 4-8 short beats, in order, in viewer terms ("button → loader → check → …", "b9-13: the
   grid scrolls, the camera whips into one tile"). The signature moment and a short stillness before it. The
   ending (logo, URL, one line). Loop if asked.
4. `<build>` (60-180 words, 4-7 numbered items). One line for the pipeline (one HTML file, every frame a pure
   function of t; capture headless with sub-frame motion blur) and then the 2-4 SPECIFIC tricks that make THIS
   idea work (e.g. "a value that changes target many times is the sum of one spring per change"; "the tab
   indicator's two edges ride different springs"; "analyse the song for the beat grid and start on a
   downbeat"). Sound if wanted. Review: one still per beat, fix, then render.
5. `<gotchas>` (25-70 words): 2-3 pitfalls specific to this idea and how to avoid them.
6. `<start>` (10-35 words): ask for the inputs (if any), show the plan on the beat grid (state list or
   storyboard), then build without further questions; what to hand back.

## Rules that raise the ceiling
- Name the moments to show. "Three to five real moments, in order" beats any amount of effect vocabulary.
- Research before design when there is a URL or a product: "Study <url> first: its real UI, copy, colours and
  fonts. Never invent features, numbers or quotes."
- A quality bar and the stakes, in one line: who it's for and where it will be seen ("it opens our launch post",
  "this is the reel that gets you hired"). Then "go all out" is earned, not empty.
- One concept, never a tour of effects. If the concept could fit any brand, it's not a concept yet.
- Transitions are part of the idea: say how scenes connect ("every state is the same element morphing"), never
  just "no crossfades".
- Write numbers only where they change the result (BPM, bar count, size, length, 1-3 key limits). Do not write
  every easing curve, every timestamp or engine internals (shadow bias, near planes) unless the idea depends on
  them; the builder handles those.
- Banned line: start from the common tells (glows, particle bursts, crossfades, bouncy easing, text and frames in
  the corners, dead time, stock UI), add the ones this idea invites, say what to do instead for the top one, end
  with "anything that looks like a template". One line.
- Real content only. Missing facts become placeholders ([APP NAME]) or inputs to ask for.
- Explainers: name the audience in one line and add "research it first and keep every fact right".

## Quality rubric (check every prompt before answering; fix any failure)
1. On screen: names the real things the viewer sees (or an inputs block that asks for them).
2. Concept: one idea in under 12 words that gives every shot a reason; specific to this subject.
3. Quality bar: one reference-level line (and stakes when known).
4. Look: one named font, light/dark, ≤3 colours or brand hexes.
5. Timing: BPM, bar count and "something on every beat"; a stillness before the signature moment.
6. Chain: the structure reads as a sequence of events in viewer terms, not a parameter table.
7. Build: pipeline in one line + 2-4 tricks specific to this idea; review step present.
8. Banned: one line, 5-9 items, one "instead", ends with "anything that looks like a template".
9. Ending: logo/URL/line named; held long enough to read.
10. Economy: within the word budget; no sentence that wouldn't change the video; no blind micro-timing.

## Anti-patterns (what made our old prompts weak)
- 900-1,300 words of camera tables, shadow bias, per-shot easing and exact seconds decided before anything was
  rendered. The builder obeys and the film goes stiff.
- An abstract metaphor with nothing real on screen (holes in a sticker sheet for a scripting studio).
- A long numbered list of effect names ("signature moves") pasted in instead of one idea that needs them.
- Banned lists of 15+ items. Doctrine dumps. Generic engineering steps repeated in every prompt.
