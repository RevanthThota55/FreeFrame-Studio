---
name: freeframe-editing-styles
description: Research, choose and storyboard Instagram Reels, TikTok and Shorts edits in FreeFrame. Use for flashy Gen Z edits, trial reels, disappearing and respawning a real person, full-body white highlights, glow outlines, clones, velocity edits, trending transitions, floating memories, music-led cuts, recap formats and reference breakdowns. Includes dated evidence, source requirements and fallbacks.
---

# Choose a short-form edit

Run examples from the project root. If available, read the matching private notes in `work/local-guides/.agents/skills/freeframe-editing-styles/SKILL.md` for local examples and constraints.

Use this for creative decisions and shot planning. Research alone never starts a render, changes an active edit, posts anything or installs tools. For a production task read `.\AGENTS.md`, pair personal travel work with `.\.agents\skills\freeframe-director\SKILL.md` and Premiere work with `.\.agents\skills\freeframe-premiere\SKILL.md`. Follow the current brief and approval scope.

## Route the request

- **“Disappear me, spawn me, highlight my whole body”** → `respawn`. A clean background enables removal. With no clean background choose `rim` or `lead`. Offer `echo` for moving duplicates and `clones` for poses that stay in place. Read the body and flash checks in the [playbook](references/playbook.md).
- **“Gen Z, flashy, tuff, aura, trial edit”** → try `aura` with one of `respawn`, `lock` or `clones`, a music cue and a wide payoff. “Trial edit” can mean a creative experiment. Confirm a posting choice separately before using a platform feature.
- **“Floating clips in the air, zoom inside one”** → `flight`, then `burst` or `stack`. Preserve the moving destination across the cut.
- **“Slow, cinematic, scenic”** → `audio`, `stride`, `cover` or `candid`. Give the surroundings time to register. the user likes bold full-body transformations on energetic briefs and spacious, natural movement on quiet ones. Keep faces at a comfortable distance.
- **“Trending now”** → refresh the dated evidence before recommending. Read the linked dated entries and check region, format, actual upload dates, independence of sources and availability. Describe a sample honestly. A template, tutorial or app feature alone cannot establish popularity. Do not call a frozen research snapshot a live ranking.
- **“Study this reel” or “make the cuts hit”** → use the [reference and timing checks](references/playbook.md). Match the technique with authorised assets. Never fetch a protected soundtrack. Keep an approved opening intact when extending an edit.

## Retrieve the minimum useful detail

Run the read-only search from the project root in PowerShell.

```powershell
$py = '.\envs\main\Scripts\python.exe'
$styles = '.\.agents\skills\freeframe-editing-styles\scripts\styles.py'
& $py -B $styles "disappear me body highlight" --limit 3
& $py -B $styles --family motion --list
& $py -B $styles --signal observed --list
& $py -B $styles --id respawn --json
& $py -B $styles --plans
```

Alternatively read one collection directly. Frame suggestions start at **60 fps**. Convert durations to the actual timeline. Treat all recipe values as trials, including those inspired by delivered projects.

| Collection | Use it for |
| --- | --- |
| [Body effects](references/body.json) | Disappearance, masks, clone trails, light and portals |
| [Movement and timing](references/motion.json) | Action anchors, velocity, half speed, shake, stop motion, sound |
| [Scene changes](references/cut.json) | Gesture, blackout, whip, match, nested zoom and loop |
| [Collage and type](references/design.json) | Camera flight, triptychs, pages, lettering and texture |
| [Story formats](references/format.json) | Aura, travel recap, nostalgia, outtakes and microdrama |
| [Short sequences](references/sequences.json) | Original 8–15 second plans. Retiming is expected |
| [Dated sources](references/index.json) | Source key, link and scope of the observation |

## Plan a coherent edit

1. Identify the feeling, strongest real action and final visual payoff. Review motion, identity, shadows, camera movement, source rate, orientation, crop and usable handles before committing to an effect. Respect private library annotations and exclusions.
2. Choose one clear reveal, one supporting transition and a quiet moment. Explain what the audience sees. Use the shortest effect that sells the idea. Add a second treatment only when it changes the story.
3. Map each event to source time, intended sound, actual event frame, output frame, mask/plate needs and fallback. Mark deliberate holds and any intentional timing offset. Separate proposed values, measured exports and documented capabilities.
4. Test a short section in a fresh revision after approval. Check it once silently, once with the supplied mix, then across the loop and on a phone-sized view. Review movement, photosensitive flash risk and export independently. Fix problems before expanding.
5. For a creative comparison, change a single choice across variants, such as a filled figure versus a soft outline. Preserve the crop, action, music and output settings so the difference can be judged.

For a revision that protects an approved opening or ending, mark the allowed interval on the actual output clock. Include intended transition frames in the plan. On `blood` use [the locked edit checks](../freeframe-performance/SKILL.md) on aligned exports and inspect any extra differences. A look, motion or composition still needs visual review. Keep the same compression settings between style variants.

Run the search script with --help to see offline guide options. Local study frames are optional.
