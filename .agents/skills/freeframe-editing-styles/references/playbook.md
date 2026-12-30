# Direct an effect around a real moment

Research snapshot from 29 December 2026, India. The linked evidence describes what was seen. The staging, pixel values and timing suggestions are creative starting points. Only the named local precedents have project evidence. No ranking covers every feed, region or creator.

## 1. Decide what sells the illusion

| What the camera gives us | First choice | Simplify when it fails |
| --- | --- | --- |
| Stable camera, clean ground and full body | Empty plate → off-white silhouette → real walker | Trace the jacket instead of removing the person |
| Moving camera, one ground plane | Track the background, composite in that space and restore camera motion | Use a passing foreground edge to hide the splice |
| True parallax, water, waving plants or many people | A live cutout leading the next scene, or a rim | Avoid holding a frozen patch over moving detail |
| Side view of a walk | Two delayed poses or two grounded freeze clones | One fading trail behind the upper body |
| One strong turn in a wide | Partial chest lock, a speed change and a clean release | Keep the original shot and hit only the turn |
| A set of wide landscapes | Stack three views or enter one moving memory | Use one strong full-frame match cut |

For personal footage, follow `.\work\visual-library\README.md`. Retrieve candidates with `.\vw.cmd library search "wide walk clear ground" --json`. Check the action across a range of frames, source rotation, crop, bystanders, audio and identity. Use only actual supplied or authorised footage of the owner and partner. Respect corrected identities. No generated substitutes.

## 2. Build the disappearance

1. **Choose the landing first.** Find a real stride, raised hand or open stance against an uncluttered background. Mark contact and move back far enough to include anticipation. Use the real person’s frames throughout.
2. **Recover the view behind the person.** Prefer a clean frame from the same take after the person moves. Align landmarks and exposure. For a plane, track that plane and align a clean patch to it. For a slope, match the height and tilt of the horizon. Preserve foreground objects separately. If depth changes, apply separate planes or abandon the removal. Never erase a moving crowd with a still rectangle.
3. **Trace the actual shape.** Use a tracked object mask or hand-keyed polygons. Inspect toes, sleeves, hands, gaps between limbs, hair and occlusion changes in both directions. Use sharper edges for fabric and softer detail for hair. Share the position, rotation and crop transform between the plate, footage and mask.
4. **Composite from back to front.** The layers are the clean view, returning contact shadow, live masked person, one soft highlight clipped to that shape, then any real foreground crossing it. Hide the person and shadow together on the way out. Ease both back in on contact. A disappearing figure needs a plausible background. A rim alone needs only the original and its mask.
5. **Keep the timing deliberate.** Try 8–14 empty frames at 60 fps, one local 3-frame off-white hit at the chosen accent and a 5–8 frame reveal. Other options are a stationary contour or a same-brightness colour change. At 30 fps, convert times first, round the absolute event frames and derive durations from the boundaries. Guarantee at least one visible frame per intended event.
6. **Examine the result.** Watch forward at real speed, then inspect single frames over both black and white. Reject duplicate shoes, a second shadow, a swimming hill, visible rectangles or sudden changes in grain. If the footage will not support a plate, choose `rim` or `lead`.

### Flash and motion review

Start with a steady outline or one low-contrast local pulse. Avoid alternating large white, black, negative or saturated red frames. Inspect **any sliding second**, including adjacent cuts and the replay seam. Consider both intensity and affected area at the largest likely display. One flash involves a pair of opposing changes. A local mask can become large during a zoom. The [W3C criterion](https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html) permits at most three flashes in any second unless the defined general and red thresholds are met. Use this as a design guardrail. If uncertain, remove the pulse. Never claim safety from a frame count or a visual skim. For high motion, simplify the camera move and keep the horizon steady.

## 3. Study a reference before copying a rhythm

Use an authorised visual reference, with no third-party music extraction. For an already analysed reference inspect the contact sheet, opening sheet and cut metadata together. Check the actual frames before, during and after an unusual effect at normal speed and frame by frame. A contact sheet alone can miss a blink, mask or speed ramp. Record the following for each important moment.

| Output time | What changes | Why it works | Evidence to check | Original substitute |
| --- | --- | --- | --- | --- |
| First readable frame | Pose or surprise | Establishes the question | Subject scale, look direction, screen text | New local wide with headroom |
| Last frame before the effect | Occluder, anticipation or pause | Hides the join | Foreground edge, speed, camera motion | A passing column or raised hand |
| Impact and exit | Reveal, motion or cut | Pays off an accent | Exact output frame, duration, sound and layer order | A real footfall or body silhouette |
| Last and first frames together | Loop or ending | Closes the story | Repeated frames and audio seam | Adjacent frames from one take |

Translate the structure and supply new imagery, words and authorised sound. One reference can inform one experiment. A named FreeFrame creator profile needs 5–10 examples by the same creator. This library contains planning recipes, separate from the existing creator profiles.

## 4. Land the music and the action together

Use the supplied local recording. `.\vw.cmd cinema cues` takes a local audio path and `--out` with a new map path. Preserve existing cue maps. Inspect drum attacks, note changes and phrase boundaries separately. Listen across tempo changes and the transition between slow and rapid passages. Set an anchor for each chosen event. Do not force a cut on every beat.

- For constant speed, `event frame = round((source cue seconds − song in seconds + timeline start seconds + chosen offset seconds) × fps)`. If a planned action peaks 9 output frames into the shot and should hit frame 480, start at 471. For a ramp, solve from the actual source-to-output time map. Use inclusive starts and exclusive ends.
- **Check audio.** Compare multiple windows in each channel against the supplied excerpt to find a fixed delay or drift. Account for a deliberate fade or mix. Measure each new export. Never apply a historical AAC correction blindly.
- **Check cuts.** Detect or inspect the actual first changed frames in the finished file. Compare against the chosen attacks and record signed error, absolute median, worst error and count within one output frame. Separate gradual transitions, deliberate offsets and holds.
- **Check movement.** Inspect when the hand opens, foot lands, silhouette peaks or moving tile fills the screen. Those events can occur well after a cut. Audition the clean mix in real time and compare the alternative. Keep diagnostic clicks out of the delivery.

## 5. Make the moving collage feel three-dimensional

Use real moving clips on planes at different depths. Move one perspective camera. Near cards cross the screen faster. Leave an open path towards the destination and keep supporting cards softer. Compose any floating shadow or rim in the same space. Avoid static thumbnails where motion matters.

## 6. Choose an implementation and review the delivery

| Approach | Good fit | Trade-off and required check |
| --- | --- | --- |
| Existing offline FreeFrame scripts and local mask data | Reproducible geometry, matched frames, timing tests | New shots need new geometry. Work in a copy, keep masks and the cue map editable. |
| Premiere object masks and time remapping | Fast editorial adjustments when available | Verify the installed host, connected interface and actual output separately. A help page documents the interface a person sees. |
| After Effects roto and echo | Hair, longer occlusion changes or layered trails | Extra rendering and project handoff. Use only if accessible. Preserve an editable comp and a local intermediate. |
| Simple matched gesture or foreground cut | Limited tracking, no clean plate or low-resource preview | Needs compatible movement. Often worth testing before the heavier options. |

Keep testing local and lightweight. Use independent revisions. Check `.\.agents\skills\freeframe-premiere\references\bridge.md` for measured host behaviour.

1. **Editor** — inspect identity, edge quality, changes in scale, hidden frames, motion, colour continuity, sync, loop and alternate fallback. Confirm any approved opening still matches. For longer cuts, add distinct actions or scenes before stretching shots.
2. **Viewer** — on a small muted preview, identify the subject, action and payoff. Then play with sound. Remove any effect that competes with the important moment. Slow down if the location cannot be recognised.
3. **Publisher** — check actual dimensions, orientation, frame cadence, colour tags, audio peaks, playback and the cover crop. Keep the original master and a separate upload copy when needed. Choose resolution from the finished timeline and real available detail. Check current native-app options separately from [API publishing requirements](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media#reel-specifications). Verify transfer with SHA-256 on both copies. File size alone is inconclusive.
4. **When requested** — offer a short caption, relevant tags, verified location and five different Story angles. Use edit craft, gratitude, a quick recap, a favourite place and an invitation. Treat a request to hide like and share counts as specific to that post. Confirm names, audience and rights before sharing. A posting guide grants no permission to publish.

## Maintain the research

Record observation dates and context next to linked sources. `observed` means a recent Reels example in the dated sample. `social` means a different platform, older example or adjacent design signal. `technique` means a method, demonstration or project precedent. `idea` means an original combination to test. A `local` field identifies which part has a prior example. No label implies guaranteed reach, live software support or a fully automated effect.

For current requests, look up new dated examples and one independent check where possible. Check India-specific evidence before a regional claim. Record when a tracker cites another article and avoid counting it twice. Move older formats to historical context when refreshing. Keep the project notes and this snapshot versioned. Validate the records with `.\envs\main\Scripts\python.exe -B .\.agents\skills\freeframe-editing-styles\scripts\test_styles.py`. Rebuild a new offline guide with `.\envs\main\Scripts\python.exe -B .\.agents\skills\freeframe-editing-styles\scripts\styles.py --guide "C:\full\path\to\new-guide.html"` using an unused output path inside the project. Verify the page and the local images.
