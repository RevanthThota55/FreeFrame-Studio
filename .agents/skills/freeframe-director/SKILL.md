---
name: freeframe-director
description: Plan and review personal travel films from FreeFrame's private Visual Library, compare alternative cuts, and remember explicit preferences for footage and pacing. Use for cinematic reels, not transcript-led shorts.
---

# Direct a private travel film

Run examples from the project root. If available, read the matching private notes in `work/local-guides/.agents/skills/freeframe-director/SKILL.md` for local examples and constraints.

Read .\AGENTS.md and the library guide it names. In PowerShell set `$vw='.\vw.cmd'`. Use absolute paths for each argument. Keep all feedback, previews and footage local.

For Premiere edits, VFX, transitions and sound, also use .\.agents\skills\freeframe-premiere\SKILL.md. Check MCP support and preserve the requested beat mode.

## Research before each development phase

- Compare tools at the start of every new phase. Identify the creative goal, current limitation, installed tools, account requirements and capabilities the connected interface can actually control. Check current first-party documentation and compare maintained alternatives before writing custom code. Include the local workflow, a serious independent alternative, and specialist tools when relevant.
- Compare quality, creative control, workflow effort, local privacy, cost, processing load, reversibility and interchange. Test the same camera frames, cues or sound samples whenever possible. Separate measured results from documentation and from visual judgment. Record sources, recommendation, trade-offs and when to revisit the decision. Ask about a purchase, new account or system installation before proceeding.
- Reuse proven tools. Build the missing controls, safeguards or integrations only. Deliver isolated tests, a new project revision and a durable comparison for each phase. Preserve earlier work and keep research knowledge in the project skill.

## Blind opening comparisons

Use the [05A procedure](../../../experiments/creative/README.md) for a controlled test of recording choice. Keep the camera cue, framing, cut, second shot and sound fixed for each shared option. Use the isolated opener reviewer. Preserve agreements, abstentions and the original decision files. Only the viewer can supply a preference. Test different camera moments separately.

For positive comparisons between usable shots, 05A+ has three explicit priorities. Story checks the setup against the beginning of the real follow-up. Action discounts camera movement and activity confined to the edges. Composition checks whether the view stays clear. Test the guard for edge occlusion against intentional foreground movement. Check the subject in motion because tracks can belong to a bystander. Freeze the rule and the fresh list before scoring. Keep selector explanations private until the last response and never treat an algorithmic choice as feedback.

## Select and revise

On `blood` use the [three optional Director passes](../../../experiments/creative/PLAN-05B-07.md) with a current visual index. Compare a fixed direction, prompt and audio excerpt first. `film --sequence` compares neighbouring views at planning time. `--moments` checks camera timestamps during execution or Studio's Refine cut action. `--continuity` checks compatible shots at export. Inspect the saved per-pass reports, protected choices, rejected alternatives and any unchecked cues. Keep the actual error on a failed run. Label any corrected playback control separately and never infer audience preference from the rule's score.

For [experiments 08–10](../../../experiments/creative/PLAN-08-10.md), keep the following choices separate.

- [Story pacing](../../../experiments/creative/PACING.md) measures local movement and checks for head turns in the camera footage. Compare `--pacing anticipate` and `--pacing linger` with the same camera identifiers, prompt, duration, track and encoder settings. Refine cut or `--execute` runs the check. A camera time pin keeps that instant on the same action frame. The cut can move around it. Test every-beat and manual locks separately. Review both sides of a cut in motion. A head turn alone cannot establish an emotion.
- [Camera soundscape](../../../experiments/creative/SOUND-10.md) replaces the timing guide at export. Use an auditioned local profile. Check actual camera cues against the source map, listen to each stem and check the final mix. Use the same picture stream to compare two mixes.
- [Precise revisions](../../../experiments/creative/REVISIONS-08.md) use `--independent-cuts` on a fresh film for a separate replacement later. Freeze the checked master and timeline together. Use `blood revise --exact` with the original allowed range for every replaced shot. Check every protected frame and both audio channels after export. Never widen an allowance to pass a test.

- Run `& $vw director history` to recover explicit choices. Use `& $vw director scan` after a library rebuild. Thumbnail URLs are already upright. For originals apply the display rotation and the library turn once, via cinema_video.geometry.
- For local music use `& $vw director plan $audio --start $seconds --duration $length --prompt $visualKeywords --out $newPlan`. Omit the optional style to honor the last chosen direction. For comparison use `--style memory`, `--style journey` or `--style pulse` with identical sound excerpts. Prompt words bias visual retrieval. Inspect camera descriptions and the alternatives before placing.
- Treat the automatic story as a shortlist. Verify source playback and handles. Choose an event inside the shot, check its camera timestamp, and plan the approach and follow-through around a musical attack. For a cut with real petals, hair or flame preserve real frames. Shorten adjacent shots for energy before speeding up these gestures. If a crop loses scenery, try a wide center panel.
- Construct independent plans and sequences. Keep every approved version and its media intact.
- Run `& $vw qa $video` and `& $vw director review $video $sourceMap --music $isolatedMusic --mix $referenceMix --out $report`. The latter expects a full 30 fps portrait master, the exact prepared V1 media and each shot's ordered camera timestamps. Check every note at the named cut. An intentional shift from sea to sunset is different from a colour error. Confirm audio lag separately from action timing.
- For comparison use `& $vw director compare $manifest --build`. Use the local launcher to record explicit feedback.

## Camera preparation and locked revisions

On `blood` use [FreeFrame performance](../freeframe-performance/SKILL.md) for processing choices and locked picture checks. Director reuses existing tracking pictures and uses single-pass OpenCV for eligible fresh 4K portrait shots. Keep the actual source times and crop record for each shot. Preserve framing, panels and interpolation when the original renderer is needed. Check `camera_engine` and any fallback reason on the prepared shot.

Use `director compare` to judge alternative **edits**. For a locked change compare the actual exported files with `blood compare`. State any extra changed frames, inspect the transition and check the mix separately. A compatible prepared portrait can use `blood revise --engine python --plan-only` to inspect reuse before writing a separate revision. Ordinary Studio renders, native handoffs and GPU trials are separate paths.

## Studio dashboard

For interactive travel edits, start the built dashboard with `.\vw.cmd studio` and open http://127.0.0.1:7878/#/director. Use the next free port if already occupied.

- Plan three directions from a 3–30 second local music excerpt. The timeline initially shows timed library stills. Use Preview shot for muted, reduced-size movement, then inspect the completed film in full motion. Verify the intended action and crop manually.
- Use a draft swap or change a source cue for a one-off edit. Keep permanent preference actions separate.
- Render & check freezes one revision. If the draft changes during export, find the earlier file in Exports. Preserve all prior media, revision folders and review projects. Studio writes portrait MP4s to .\output\director. Optional field sounds add matching location and accent tracks from the owner's recordings. Camera sound stays muted.
- Phase 7 adds Send to Premiere. Use a connected Premiere bridge and a fresh revision. Each delivered revision gets an independent project, bin, prepared clips and markers. Use the source map to recover original camera handles. Roll a cut with End frame, slip an action with Source cue, and restore prior drafts through History. Manual Premiere changes stay independent. Keep the target project active and never replay a previous placement.
- Check the saved project's recovery copy separately from Adobe Auto Save. Studio checks for saved changes every 30 seconds. Verify the native Adobe export before packaging its picture with the Studio mix. Measure each export's actual delay.
- For tests, isolate projects, output and preferences. Run the pipeline suite and verify a real clip in the production build. For any Premiere intervention, inspect all open projects, preserve existing saves and distinguish manual saves from verified auto-save files.

## Finish a film and compare grades

- Use Finish shot to compare looks in a fresh revision. Check matched frames before and after export.
- For supported iPhone material, original retains the previous conversion. Other looks use Reinhard on HLG and skip the HDR conversion on Rec.709. Check unknown color tags first. The technical SDR preparation stays in Studio. Creative color is now editable per clip in Premiere Lumetri. Avoid a second input transform. Compare the checked Adobe export with the Studio base at the same frame. Recheck color settings, frames and sync after changes.
- The current Premiere connection lacks a writable Time Remapping curve. Adjust speed in Director, preserve the source action at its cue and render a new revision. Prepared clips include framing, ramp and any four-frame-per-side dips. Choose high-frame-rate recordings for ramps. Watch petals, hair and fire in motion. Check field sound bridges, music dips and each stem separately.
- Treat DaVinci Resolve as an independent grading workflow. Build Resolve files from the original camera selects and the accepted source timestamp map, before SDR conversion, creative grading and dips. Preserve 10-bit camera color tags, confirm the rate, cuts, markers and stereo channels, and keep the XML with its media. Check the grade sheet before assigning input color spaces. Interpolated half-step shots require high-frame-rate replacements. Local validation cannot certify in-app import. Open and render independently in Resolve when available, then compare against the same approved cut.

## Plan and check a visual story

- For optional SigLIP 2 and scene search, run .\setup-visual.ps1. Use the main project environment. Keep camera originals and derived embeddings private. Run '& $vw director index-moments' in PowerShell after library changes. The cache depends on stable IDs, rotation, sample times, paths and model revision. Do not duplicate a running refresh.
- Start with the Visual Library for specific names. Keep the original keyword search for precise labels. Enable visual matches for a reworded description. On the full archive the mixed top-five search found 13/13 known targets and 8/12 reworded targets. Pure visual similarity missed familiar labels. Verify the result in motion before placing.
- In New reel enable Find scenes in story order. Separate requested scenes with commas, arrows or “then”. Short travel prompts can expand into supporting scenes. For exact control, give one clear scene per desired shot and enough duration. A separate sentence such as “Keep it slow and atmospheric” is a pacing instruction. Consider a local reference for Journey only. Director measures the first minute without reference audio. Treat timing, brightness and movement as guides. Never use reference assets or a previous render as footage.
- Inspect the storyboard for unsupported subjects, nearby repeats, hands, orientation and trim handles. Refine cut reads the camera around the proposed cues and creates a fresh revision. Find moment offers up to three actual camera frames around one cue. The local feature tracker ranks steadiness, light, foreground movement and simple action cues. It cannot guarantee a particular gesture. Check the full speed curve with Preview shot before rendering.
- Save checked exports via the Phase 8 flow. For low-motion horizontal shots a low-resolution freeze flag triggers a second check at the full 1080 × 608 picture size. Confirm both frame changes match the prepared clip. Never clear an actual freeze manually.

## Choose personal moments and cut on every beat

- Review short handles around each action. In Director enable story order and prefix a chapter with a library number to reserve that recording once. Respect identity exclusions. Preserve wide views with real panels when a portrait crop loses the scenery. Verify framing again after a change of source time.
- Enable Change shot on every beat for this style of reel. Use the local Beat This! checkpoint installed with .\setup-beats.py using the project Python. Add a source time like #204@37.98 to hold a particular moment when generating a new storyboard. Compare pulse and phase against independently measured onsets on the same local audio. Check half-time and double-time by ear when uncertain. A beat can be quiet and a loud attack can fall between beats. Revisit the tracker if timing wanders.
- Snap the excerpt to complete beats. Each picture boundary uses the nearest absolute frame from the first beat. Slip the camera cue inside the shot for a readable gesture. Keep hard cuts and beat markers. Verify the actual picture changes and count, compare all frames to selects, and check audio offset throughout the Studio and Premiere deliveries. Report uncertainty separately from frame rounding. A zero waveform offset says nothing about musical phase.
- The checked Premiere MP4 is the delivery copy. Keep the original native encode for comparison and remeasure on every export. The project remains editable. A saved recovery snapshot and an Adobe Auto-Save file are different checks.

## Directed visual effects and sound

- For an effects pass, preserve V1, place full-duration rendered inserts on V2 and verify the visible layer in both Studio and the Adobe export. Keep the original source timing and record any adjacent handles. Keep Music, Location and Accents on separate tracks. Listen to raw field recordings for dialogue or unrelated music before mixing.
- Review shot timing separately from cut timing. A gesture may fall between audible attacks while all picture edges land on beats. Keep checking the actual decoded edge and waveform against the original recording.

## Adaptive edits from approved footage

- Pass a verified Studio project ID and export ID to the director studio-direct command. Supply a new title, one --group per interchangeable set of one-based interior shot positions, and optionally --palette with the full path to an auditioned sound list. All ungrouped shots stay fixed. Protect personal takes, event order, linked reveals and gesture pairs. Use the new IDs printed by that command for director studio-export. Only hand off the checked result to a new Premiere project.
- Compare the cut with the original at the same time. Verify both edges of every selected transition, V2 off and on, grades, visible cuts, camera times and the waveform. Bright rectangles, moving flecks and warm lights are cues for an editor to inspect. Reject an effect that crosses a foreground edge. Energy suggestions are estimates. Check the action within each beat separately from the cut.
- Audition the original source ranges without music before mixing field sound.

## Tracked VFX and a separate Resolve finish

- For a gesture that carries across cuts, review the arrival, occlusion and exit of one visual motif before adding more. Keep the clean base shot, protect skin and highlights, and check the effect against the previous movie at identical frame positions. Verify both the transparent plates and the final decoded export.
- Keep Blender geometry, animation, plate timing, straight-alpha sequences and the project media together. A change to the scene needs fresh plates, composites and a checked new movie. The After Effects helper was tested against a mock host. Verify it on the installed host before relying on it.
- For separate Resolve work read .\.agents\skills\freeframe-premiere\references\bridge.md. Compare every decoded row and both audio channels on each new export.

## Feedback

Use only explicit decisions. Viewing, inclusion in an edit, render checks and the assistant's recommendation cast no votes. Clip decisions apply to a whole recording and all its aliases. For one-off trim requests, edit the sequence only. Use `& $vw director vote keep $num`, `vote avoid $num`, or `vote replace $oldNum $newNum` when the preference is lasting. A replacement avoids the old recording and favours the new one. A direction vote changes the default style without approving every shot. Verify with history. Undo by decision ID. Keep non-travel work in a separate scope.

## Phases 14–16 | Local production

Use the project launcher with a track from the local music folder and a current visual index. List optional local IDs with & $vw film --guides. Start with & $vw film --music $absoluteTrack --duration 15 --prompt 'coast > hills > sunset' --scope travel. Add --guide $id for Journey, or --style memory, journey or pulse. Without either, prefer the latest valid scoped style, then rank valid candidates. Review score, rejected styles, traits and unmatched cuts. Planning may cache guide statistics. It creates no Studio project.

- 14. One reference supplies only timing, movement, light, colour and dip hints. Never treat it as a creator preset. Keep five to ten examples for named styles. Check locked grids before interpreting timing loss. Colour choices produce native Lumetri instructions.
- 15. Use scoped history and undo. Two distinct actively voted recordings can teach a framing, face-size or capture-rate tendency. Read the evidence counts. Never infer identity, consent or permanent exclusions from visual resemblance.
- 16. Only for an authorized production add --execute. For locked cuts add --every-beat. Use --field for the standard curated library or --palette $absoluteAuditionedJson for adaptive beat sound. Inspect the new production receipt, verification and timeline before handoff. Never retry a failed run in place. Use the Premiere skill separately for a native project.
