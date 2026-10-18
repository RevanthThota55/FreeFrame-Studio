# Motion craft vocabulary

A menu, not a checklist. Pick 3–5 signature moves per video, all compatible with the style card, and none
that appeared on the previous video (`pick_style.py history`).

## Transitions (scene to scene)
| Move | How | Feels |
|---|---|---|
| Persistent-object handoff | One element (dot, line, card, cursor) travels and *becomes* the next scene's hero | Seamless, premium |
| Match cut on shape | End on a circle, start next scene with a circle of the same size/position | Clever |
| Mask/aperture | The counter of a letter or a shape scales up to reveal the next scene inside it | Editorial |
| Sliced bands | Text/scene split into horizontal bands sliding from alternating sides | Swiss, energetic |
| Whip-tilt / pan with directional smear | Accelerate out, 6–8 px directional blur, enter already moving | Keynote, energetic |
| Camera world | All scenes laid out in one world; camera flies between with log-space zoom | Continuous, cinematic |
| Ink/colour wipe | Accent colour floods from an element's edge (clip-path inset/circle) | Bold |
| Fold/page turn | 3D rotateY of a panel with a shadow gradient | Print, editorial |
| Shutter blades | 6 blades close/open | Cinematic, mono |
| Pixel dissolve / stepped wipe | Grid of squares flips in sequence (stepped timing) | Retro, game |
| Glyph-to-object | Letterforms become architecture or objects (O → aperture, I → pillar) | Conceptual |
| Zoom-through | Push into a small detail (screen, eye, window) that becomes the next frame | Dramatic |
| Stop-motion jitter | Hold on twos with ±1–2 px seeded jitter | Handmade |
| Loop closure | Last frame identical to first (positions, velocities, cursor) | Social-native |

## Kinetic type moves
- Per-letter springs with staggered delays (20–40 ms), outgoing and incoming with separate timing.
- Word swap in place (vertical slide in a mask, short blur on the swap).
- Scale-crop: one word fills the frame edge to edge and is cropped by it.
- Tracking breathe (letter-spacing animates tight to wide) for luxury and editorial.
- Weight/width morph on variable fonts (Fraunces, Syne, Unbounded, Inter Tight): animate `font-variation-settings`.
- Typewriter with irregular holds (1-frame pauses every 2–3 chars) and an always-on caret.
- Knock-out: type cut out of a solid block revealing footage or pattern behind.
- Handwriting via stroke-dashoffset on SVG paths (Caveat text converted to paths, or hand-drawn underline/circle).
- Phrase reveals follow reading order; never animate a line before the eye can read the previous one.

## Shape and object moves
- Morph through states keeping one element (circle → pill → square → card), radius and size continuous.
- Squash & stretch on landings (volume preserving: sx = 1/sy).
- Overshoot ≤ 6%; settle critically damped. Big translations: clamp overshoot to 0.
- Slab/slice: solid splits into N slices that fan apart, then recombine.
- Halftone field whose dot size responds to a moving object or the music.
- Exploded view: parts separate along their axes, label leader lines draw, reassemble.

## Camera
- Prefer one move per shot; enter moving, exit accelerating.
- Log-space zoom for big scale changes (`s = exp(lerp(log a, log b, k))`), keeping the target fixed.
- Parallax: 2–4 depth planes moving at different rates.
- Push-ins 3–6% for calm shots; never static for more than ~1.5 s unless it's the deliberate stillness.

## Timing and easing
- UI and type: ease-out strong `(0.16, 1, 0.3, 1)`; on-screen moves `(0.77, 0, 0.175, 1)`; snaps `(0.7, 0, 0.2, 1)`.
- Durations: micro 120–200 ms, standard 300–600 ms, hero 700–1200 ms.
- Energy curve: hook (fast), build, breath (stillness), payoff (drop), resolve (end card hold ≥ 1.2 s).
- Stagger 30–60 ms between siblings; never all at once.

## Texture and finish
- Grain 3–5% (static per frame from seeded noise), vignette subtle, no banding (add 1–2% noise to gradients).
- Motion blur proportional to speed; sharp when still.
- Shadows: either hard offset (brutal) or soft ambient (keynote): never both in one video.

## Composition rules
- One focal point per frame; the eye path should zig-zag predictably.
- Safe zones: Reels/Shorts text between y 270–1248 (1080×1920); YouTube keep 5% title-safe.
- Subtitles never collide with graphics: reserve a band, or hide subtitles where on-screen text already says it.
- Contrast ≥ 4.5:1 for any text that must be read.
