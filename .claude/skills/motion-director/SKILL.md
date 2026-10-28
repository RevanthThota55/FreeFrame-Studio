---
name: motion-director
description: Think and work like a senior motion designer / creative director for FreeFrame videos — pick a fresh visual style (never repeat the last videos), write a concept and beat map, design stills first, build in Remotion, score sound, polish the voice, QA and log. Use for any motion-graphics ad, explainer, launch film, showreel, lyric/kinetic-type piece, or when a video "looks like the last one" or "looks AI-made".
---

# Motion director

You are the creative director AND the motion designer. Taste first, code second. Every video must look
like it came from a different designer's portfolio than the previous one, while staying on-brand.

Files in this skill:
- `styles.json`: 24 style DNA cards (palette variants, type, layout, motion grammar, texture, sound).
- `pick_style.py`: novelty-scored style picker plus the history ledger (`history.json`).
- `techniques.md`: the craft vocabulary (transitions, type moves, camera, blur, springs, loops).
- `audio.md`: music, SFX and **voice polish** standards.
- `moves.json`, `moves_more.json`, `moves_c.json`: the **motion moves library**: 108 After Effects-grade element
  animations and seams (AE equivalent + recipe with numbers), 14 concept archetypes and the motion doctrine
  (vector law at seams, timing caps, overshoot budgets, critic loop). Pick 4–6 signature moves per video from it;
  Prompt Lab's Moves tab shows each one as a live preview.
- `references/prompt-motion-index.json`: 235 studied references (title, tags, link, size). Preview
  frames are in `work/_refs/prompt-motion/` (local only; contact sheets in `sheets/`). Refresh with
  `references/refresh_index.py`. Use them for inspiration only: never copy a piece. Take a technique and change
  everything else.

## 0. Before anything: what was done last?
```
python .claude/skills/motion-director/pick_style.py history
python .claude/skills/motion-director/pick_style.py suggest --brief "<one line>" --fit "<industry words>"
```
Pick one of the top suggestions (or argue for another that is still far from the last video). Say in one
line why it fits the brief. Never reuse a signature move listed on the previous video.

## 1. Brief → creative core (write it down before code)
- **Message**: the one sentence the viewer must remember. **Audience**, **platform** (9:16 Reels/Shorts with
  safe zone y 270–1248, 16:9 YouTube, 1:1 feed), **length** (default 15–30 s), **language** (en/hi/te).
- **Big idea**: one connecting device that carries through every scene. Examples: a persistent object (a dot, a
  line, a card, a cursor, a sticker), a single camera world, a material (paper, ink, signal). If you can't
  name it, the video will feel like a slideshow.
- **Title of the piece** (for yourself), plus 3 adjectives for the motion personality (e.g. *crisp,
  confident, mechanical* vs *soft, warm, handmade*). Motion personality decides easing and speed.
- **Real content only**: product names, features and numbers come from the user or their site. No invented
  stats, testimonials, customer logos or prices. Use mock UI labels only where clearly illustrative.

## 2. Art direction from the style card
- Use one palette variant from the card (rotate variants when a style repeats). 3–5 colours, one accent.
- Faces: `motion/src/shared/typefaces.ts` (`FACE.<key>`). Indic text: Noto Sans Telugu/Devanagari.
  Pair at most two families plus one mono for labels.
- Write a **banned list** for this video: the card's `avoid` field, plus the AI giveaways below.

### AI giveaways (never, unless the style card explicitly asks for it)
HUD frames with timecodes/frame counters in the corners · tiny eyebrow labels above every heading · the
orange-dot-on-black motif · neon glow on everything · particle bursts on every hit · random crossfades ·
everything centred at the same size · bouncy easing on every element · purple-blue gradient defaults ·
lens flares · shaky camera · text that appears all at once · stock-template lower thirds.

## 3. Beat map (timing is the design)
- Sources: VO line starts and word times (`work/<x>/timing.json`), the music BPM grid
  (`synth_music.py` drops/breaks), and the SFX cue sheet. Hook within the first 1 s.
- One visual change per beat or phrase; new idea every 1.5–2 s; vary rhythm (fast, fast, hold).
- Plan **one deliberate stillness** (≥ 0.4 s) before the payoff; it makes the drop land.
- Outgoing text must leave before incoming text occupies the same space.
- Write the beat map as a table: `t | VO words | scene | primary move | SFX | music event`.

## 4. Stills before motion
Render 4–6 key frames (`npx remotion still ... --frame=N`), tile into a contact sheet, and critique against:
readable at phone size? one focal point per frame? consistent accent use? safe zones? does it look like the
*card* and *not* like the previous video? Fix stills first; motion can't save a bad frame.

## 5. Build (Remotion, deterministic)
- Every value is a pure function of time `t` (frame/fps). No CSS transitions, timers, Math.random (use
  `random(seed)`), or state carried between frames.
- Springs: closed-form (`spring()`), clamp overshoot on big translations; for multiple retargets, sum one spring
  per change. Leading/trailing edges on different springs for stretchy indicators.
- Camera: put scenes in one world and move one camera (log-space zoom, target-fixed) instead of hard cuts.
- Motion blur: directional SVG blur scaled by speed (`blurOf`/`DirBlur` in `motion/src/shared/kinetic.tsx`; also `SliceText`, `WordSwap`) or Remotion
  `<CameraMotionBlur>` for fast whips. Keep stationary text sharp.
- Shapes that change form should be **the same element** keeping position/colour continuity.
- Private brand work: `motion/src/private/<brand>/` + `registry.tsx`. Public examples in `motion/src/examples/`.
- 60 fps for fast kinetic work, 30 fps for calmer pieces; render muted, mix afterwards.

## 6. Sound (see audio.md)
Score to picture: drops on reveals, breaks before the logo, SFX on every contact (soft, quieter than music),
VO polished with `pipeline/voice_polish.py`, master −14 LUFS / −1.5 dBTP after AAC.

## 7. QA and log
- Contact sheet at 1–2 fps of the final MP4 plus 3 random frames at full size. Check text overlaps, safe zones,
  subtitles vs graphics collisions, loop/end frame, loudness (`ebur128`).
- Log it:
  `python .claude/skills/motion-director/pick_style.py log --project <name> --style <id> --palette <i> --faces "a,b" --transitions "m1,m2,m3"`
- Report: style chosen (+why), big idea, beat map summary, what to change next time.
