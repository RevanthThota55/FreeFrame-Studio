---
name: freeframe-resolve-color
description: "Grade or critique the user's footage in DaVinci Resolve. Learn from graded examples with CLI measurements and optional independent reviews. Match shots across light and weather changes, separate skin, wardrobe and backgrounds, and verify CinePrint35 or other cinematic looks against real frames."
---

# FreeFrame Resolve Color

Run examples from the project root. If available, read the matching private notes in `work/local-guides/.agents/skills/freeframe-resolve-color/SKILL.md` for local examples and constraints.

Use this for color decisions, native Resolve work and critiques. For a critique, inspect real frames and explain the trade-offs. Make a new cut or grade only when requested. Respect the project's local media, desktop, performance and versioning rules in `.\AGENTS.md`.

## Start with the scene

For a creative grade or review, consult [the user’s colour direction](references/taste.md). Make an independent recommendation based on the footage. Keep confirmed feedback separate from provisional choices.

1. Say what the viewer should notice first, what the light is doing, and which colors must stay credible. the user likes a clearly visible cinematic transformation and dislikes distracting grain and softness. His preference for bold color is established. Approval of a specific stock, palette or skin treatment requires his feedback.
2. Inspect camera metadata, orientation, range, transfer, primaries, timebase and representative motion. Keep the camera original. Compare a neutral display transform, the existing grade when available and a creative candidate at identical moments on the same display path. Use a balanced frame within each lighting setup as the anchor.
3. Review at least one difficult moment as well as the attractive frames. Look for a face turning, backlight, a bright shirt, saturated fabric, a change of light, a moving reflection or a cut between cameras. Use [scene decisions](references/scenes.md) to choose specific tests. Avoid treating a warm or dark scene as a technical error by default.
4. Use one deliberate color path for each camera. Resolve Color Management and explicit transforms are alternative routes. Confirm the working space expected by a creative look and where it produces its display output. Keep technical conversion, exposure, local fixes, look development and finishing separately editable where practical. A combined LUT needs a documented input, output and purpose.
5. Match the people and important objects through time. Track or animate local adjustments when the cast or subject moves. Isolate the effect on a still, then inspect its boundaries in motion at normal speed and at full resolution. Use a vectorscope as a diagnostic. Different complexions, light sources and makeup warrant different results. Avoid forcing skin onto one line or brightness target.
6. Explore genuinely different options when useful. Compare each against the same criteria of emotional fit, focus, skin, wardrobe, depth, texture and continuity. Recommend one and state what it sacrifices. Emulation, grain, halation and sharpening each need a reason. Keep a clean comparison.
7. Check camera-to-timeline mapping, source handles, output tags, actual rendered frames, transitions, representative dark and bright passages, sound and duration. Compare a region of interest across a suspected jump alongside the whole picture. A changing composition can move the average on its own. Distinguish a file check from a calibrated viewing session or an actual phone test.

## Use the right evidence

- For CLI work, feedback, comparative measurements or agent roles, read [learning from real grades](references/learning.md). This is a reference for an optional review process. Obtain the user's go-ahead for the specific team before any delegation. By default do one solo review. Keep a single session responsible for editor changes.
- For two matched SDR exports, [the region comparison script](scripts/compare_regions.py) can test a colour judgement on exact frame pairs. Follow the restrictions in the learning notes. Treat measurements as observations and ask for feedback when a taste decision actually matters.
- For a [FreeFrame GPU comparison](../freeframe-performance/SKILL.md), separate decoding from compression, technical conversion and creative grading. Use the original camera media and accepted timestamps for a Resolve finish. A matching 8-bit preview cannot certify the original 10-bit colour. See [the reference range check](references/learning.md#compression-and-colour-range) before interpreting quality scores.
- Review the [Resolve checks](references/resolve.md) and verify live support before promising a feature. Separate preparation, grading and delivery.
- If useful information is missing, first use the existing local material. A neutral reference under the same light, a camera profile, a favorite frame with a reason, a rejected example, or the intended viewing device can resolve different uncertainties. Ask for the single item that would change the decision most. No need to wait for optional references.
- Save only explicit preferences in project memory. Record scene and time, what to keep, what to change, viewing conditions if known and where to find the comparison. Keep suggestions and tested results distinct. Test a preference on a different scene before generalizing it.
- For a new situation, consult the installed Resolve scripting guide and [Blackmagic's color training](https://www.blackmagicdesign.com/products/davinciresolve/training). Test the idea on a short range before committing to a long export. A conditional technique belongs in the guide once its trade-offs are understood.
