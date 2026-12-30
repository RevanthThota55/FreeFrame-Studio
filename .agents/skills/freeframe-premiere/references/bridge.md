# Premiere through MCP

## What was verified on 2026-12-28

The live host reported Premiere 27.0.1 build 7. The local bridge is adobe-premiere-pro-mcp 1.3.0. Two full discovery passes agreed. Treat the saved names as an inventory, and each actual edit as a new test.

| Evidence | Finding | How to use it |
|---|---|---|
| Live discovery | 284 names in 16 categories. The five direct entry points are included. | Use the full live schema for the chosen operation. A listed name can still depend on a particular clip, selection or panel. |
| Live effects lists | 163 video effects, 156 video transitions, 53 audio effects, 3 audio transitions. 367 distinct labels when counted within each list. | Preserve capitalization and medium. The 42 families and 38 workflows are local editorial groupings. |
| Live V14 readback | 1080×1920 at 30 fps. 502 frames, 24 V1 shots, one A1 clip, 24 markers. The expected Basic Correction values matched on all 24 clips. | A structural check leaves visual quality, file contents and mix quality to a separate review. |
| Live component check | The opening clip returned Opacity, Motion and one Lumetri Color component with 130 listed properties. Motion had 11 entries including four crop sides. | Read the named component. The property count includes switches, repeats and values that may be unavailable for writes. |
| Live field mismatch | `get_clip_speed` returned generic clip data without a speed. `get_clip_properties` returned numeric `properties.speed = 1` but `properties.motion.scale = true`. In `list_clip_effects` the actual Motion Scale was 100 and Uniform Scale was true. | Require a numeric speed and named numeric Scale. Reject boolean values in numeric checks. Never derive a zoom from the generic scale field on this build. |
| Earlier Director deliveries | The Studio path has already assembled editable sequences, placed markers and media, set and checked nine Basic controls and exported through Premiere. | Reuse that path for a normal Director handoff. This session only inspected the current film. |
| Installed implementation | Some expanded schemas are empty or only require an ID. Several handlers share a body. | Inspect the branch and its preconditions. Source findings below are candidate workflows, not a test of all writes. |

### Choose the right interface

**Connected Premiere MCP** exposes `verify_premiere_connection`, `list_sequences`, `search_tools`, `get_tool_schema` and `invoke_tool`. Read the connection instructions in the active session. For example, use these requests in order after readiness. Replace all bracketed tokens with IDs read in this session.

```json
[
  {"name":"search_tools","arguments":{"pattern":"^list_clip_effects$","detail":"schema"}},
  {"name":"get_tool_schema","arguments":{"name":"list_clip_effects"}},
  {"name":"invoke_tool","arguments":{"name":"list_clip_effects","arguments":{"clipId":"<timeline clip ID>"}}}
]
```

Unwrap `content[0].text` as JSON when needed. Look at `isError`, `success`, `status`, `available`, `verified`, `changed`, warnings and the requested field. Some responses nest under `data` or `properties`. Reject an absent field, a mismatched clip or an invalid type. Respect a `retry:false` and `userActionRequired:true` result immediately. Relay `nextStep` verbatim and stop editing calls. After a timeout inspect what actually changed before any new operation.

**Studio's Python worker** in `.\pipeline\premiere_bridge.py` has a smaller set of allowed reads and writes. Use the connected MCP for its own tools. Keep the worker's allowlist, identity checks and scoped helpers intact. The catalog scanner only dispatches four fixed list reads, alongside connection and schema discovery. The Director checker has a separate read-only allowlist. The Studio export verification flow writes a new export. Do not run that flow for a read-only audit.

**Adobe application features** can exist without a command in this MCP. Adobe's [UXP API](https://developer.adobe.com/premiere/uxp/ppro-reference/) is a different interface. Verify the installed bridge under `.\envs\premiere-mcp\node_modules\adobe-premiere-pro-mcp\dist\tools`. Check `domains` for typed handlers and `expanded.js` for passthrough operations. The local code and live readback take priority over approximate tool counts in upstream descriptions.

## Practical calls

These are argument shapes for an authorized test on a new version. Recheck each schema. Each line is independent. Do not submit a block as a batch.

| Intent | Operation and argument shape | Evidence to collect |
|---|---|---|
| Find an instance | `list_sequence_tracks(sequenceId)` then `get_clip_properties(clipId, sequenceId)` | ID, track, sequence, position, in/out, enabled and numeric speed. A project item ID is different from the timeline instance ID. |
| Place a select | `add_to_timeline(sequenceId, projectItemId, trackIndex, time, insertMode, linkAudio, sourceInPoint, sourceOutPoint)` | Check actual timeline and audio placement. Confirm insert mode from the live schema. Track indexes start at zero. |
| Improve a fixed beat | `slip_edit(clipId, deltaSeconds)` | Require source handles. At normal speed +0.1 seconds advances the source by three frames at 30 fps. Check both original timeline edges, both source edges and linked audio. |
| Inspect a stack | `list_clip_effects(clipId)` or `get_effect_properties(clipId)` | Check `data.components[].properties[]`. Both returned full component data here. Resolve by component, instance and property. |
| Add one missing video effect | `apply_effect(clipId, effectName, parameters)` | Compare before and after count, intended component and every requested parameter. First inspect intrinsic Motion and Opacity. |
| Change an existing value | `set_effect_property(clipId, effectName, propertyName, value)` | Check that only the intended value changed. Stop on duplicate property ambiguity. Compare pixels after rendering. |
| Animate one control | `add_keyframe(clipId, componentName, paramName, time, value)` followed by `get_keyframes(clipId, componentName, paramName)` | On a trimmed test item confirm the time origin using a visible sample. Keyframe times are passed directly to the host. Check center and end values. `set_keyframe_interpolation` can create a key. Inspect numeric types before use. |
| Add a video transition | `add_transition(clipId1, clipId2, transitionName, duration)` | This handler addresses a video track. Independently confirm both IDs touch on the same track, source handles and duration in seconds. Verify outgoing and incoming frames. |
| Fade a single edge | `add_transition_to_clip(clipId, transitionName, position, duration)` | Use `start` or `end`. This branch selects audio or video by clip type. For `accepted_unverified` inspect the result or render a small range. Never stack a retry. |
| Shape a sound | `apply_audio_effect(clipId, effectName, parameters)` and `adjust_audio_levels(clipId, level)` | Target the audio instance. Level here is dB. Verify output waveform and listen. `set_clip_volume` can take a different path through static gain. |
| Duck by hand | `add_audio_keyframes(clipId, keyframes)` with `[{"time":2.0,"level":-12},{"time":2.2,"level":-18}]` | Example values only. These times are absolute within the source. For unretimed forward media use source in + sequence time − clip start. Include recovery keys. |
| Reusable duck | `setup_ducking(clipId, baseDb, duckingWindows, fadeSeconds, clipStartTime, clipEndTime)` | Supply actual source bounds and non-overlapping windows with `startTime`, `endTime` and `duckedDb`. This writes a curve. [Essential Sound automatic ducking](https://helpx.adobe.com/premiere/desktop/add-audio-effects/adjust-volume-and-levels/automatically-duck-audio.html) is separate. |
| Add a title | `add_text_overlay(text, sequenceId, trackIndex, startTime, duration, mogrtPath, rollbackOnTextFailure)` | The local template path is operationally required even when optional in schema. Check text injection and the imported asset. A failed write can leave the graphic behind. |
| Sync double-system sound | `sync_clips_by_audio(referenceFile, clipFile)` | Omit `apply` for analysis. The longer reference must contain the shorter sample. Preflight local FFmpeg since the helper can try downloading it. Check offset at both ends before any move. |

## Known limits and alternatives

- **Names and legacy items.** Duplicates in video effects are Transform, Unsharp Mask, Noise (Legacy) and Lens Flare. Video transitions repeat Stretch and the legacy Cross Dissolve, Dip to Black and Dip to White. Prefer current names where supported. Compare [Premiere 27 changes](https://helpx.adobe.com/premiere/desktop/add-video-effects/effects-and-transitions-library/list-of-effects-and-transitions.html), [removed tools](https://helpx.adobe.com/premiere/desktop/add-video-effects/commonly-used-effects/effects-and-transitions-removed-from-adobe-premiere.html) and the [transition library](https://helpx.adobe.com/premiere/desktop/add-video-effects/effects-and-transitions-library/list-of-video-transitions.html). A unique label can still be a source control, intrinsic property, template element or obsolete effect. Never assume a new instance can be added.
- **Color.** Inspect `.\pipeline\cinema_grade.py`. On this build Basic Correction is enabled at property 3. Confirm names at Temperature 14, Tint 15, Saturation 16, Exposure 19, Contrast 20, Highlights 21, Shadows 22, Whites 23, Blacks 24. Require one Lumetri instance. Use the worker's value ranges and 0.002 tolerance. Recheck names and enabled state on updates. `apply_lut` can reuse an existing Lumetri. Verify the actual Input LUT path and the result before applying a further look.
- **Editing.** `roll_edit` selects the previous neighbor where possible and otherwise the next. `slide_edit` calls a single move. It does not explicitly perform both adjacent trims. `nest_clips` can create a sequence from source items. Verify source trims and actual parent placement. `get_clip_links` shares generic clip data with `get_clip_speed`. Use `get_linked_items` when appropriate and inspect both tracks after any change.
- **Motion.** `speed_change` accepts a multiplier such as 0.5. `maintainAudio` controls pitch and linked audio may still retime. `set_time_interpolation` maps to a frame-blend switch on this bridge. Do not use that as proof of Optical Flow or a variable speed ramp. `stabilize_clip` adds Warp Stabilizer and attempts Smoothness. Analysis completion, crop and result need review. For designed ramps use `.\pipeline\cinema.py` and `.\pipeline\cinema_video.py` on real footage.
- **Graphics and composites.** `add_adjustment_layer` needs an existing genuine layer. Specify the confirmed item and an empty upper track. A name-only search can fall back to another item. `set_blend_mode` addresses Opacity. Test actual enumeration and a rendered result. `crop_clip` can search for a Crop effect while this host exposes intrinsic crop values. Inspect the actual stack. Templates require exposed fields, local fonts and a frame check. [Template authoring](https://helpx.adobe.com/after-effects/desktop/motion-graphics/work-with-motion-graphics-templates/creating-motion-graphics-templates.html) can be handled outside the Premiere bridge.
- **Captions.** `create_caption_track` can consume a prepared caption source. `read_sequence_captions` may return no tracks on a sequence with captions. Preserve the timed file and validate by exported text or rendered frames. There is no reliable caption-track deletion path here. Avoid retries that duplicate tracks.
- **Queues and delivery.** `get_render_queue_status` gives guidance, not live progress. Check actual output after [direct export](https://helpx.adobe.com/premiere/desktop/render-and-export/export-files/overview-of-export-settings.html) or [Media Encoder](https://helpx.adobe.com/premiere/desktop/render-and-export/export-files/export-directly-to-adobe-media-encoder.html). Validate dimensions, cadence, count, first and last image, audio channels, waveform offset, drift and visible titles. Retain the raw encode separately. Never assume an old AAC offset applies to a new file.

## Choose a tool for gaps

| Route | Choose it for | Tradeoff and proof |
|---|---|---|
| Native Premiere through MCP | Assembly, markers, editable controls, templates and tested effects | First choice for editable changes. Verify the returned instance, saved sequence and output. |
| Existing FreeFrame with FFmpeg | Reproducible source-time retimes, stems, matte assets and independent checks | Local and repeatable. Keep the recipe and original plates since rendered pixels lose individual Premiere controls. |
| After Effects with [tracking and Mocha AE](https://helpx.adobe.com/after-effects/desktop/animate-in-after-effects/track-motion/tracking-stabilizing-motion-cs5.html) | Difficult planar movement, a screen behind fingers, fine occlusions | Check installation, entitlement, measured track and round-trip time first. Save a layered source and render alpha or a clean insert. |
| DaVinci Resolve with [Fusion](https://www.blackmagicdesign.com/products/davinciresolve/fusion) | A separate finishing pass, planar compositing, masks and node-based effects | Treat it as an independent workflow. Test conform, color, alpha, handles, frame rate and round-trip on one shot. Confirm edition and local access. |

Compare the current tools again at each development phase. Never imply the Premiere MCP also drives other applications. Place a short approved render back into a new version and compare it against the same untouched range before scaling up.
