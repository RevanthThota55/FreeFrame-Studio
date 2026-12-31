# FreeFrame Studio research roadmap

30 December 2026

Use the [release notes](../CHANGELOG.md) for shipped changes. This catalogue collects ideas to test, including improvements to existing tools. The [four local experiments](../.agents/skills/freeframe-performance/SKILL.md) on `blood` cover parts of items 87–92, 97–100 and 104. Comparisons against other editors remain open.

On 31 December 2026 the [05A and 05A+ trials](../experiments/creative/README.md) added a way to test items 3 and 5. They compare opening recordings while keeping the cut and follow-up fixed. A viewer still needs to judge which opening works better.

## Feature catalogue

The following 130 numbered capabilities preserve the full survey backlog. Some exist today and deserve better testing. Others are proposals. The numbers identify features for discussion and do not imply implementation order or delivery commitments.

### A. AI direction and editorial judgement

1. Understand what is happening in real footage and which events belong together.
2. Identify emotional peaks, reactions and quiet moments worth holding.
3. Pick a strong, sharp opening shot and offer credible alternatives.
4. Shape an ordered story from an unorganised camera folder.
5. Evaluate composition, framing, subject placement and background context.
6. Detect repetition, weak moments and unnecessary footage.
7. Understand camera direction, motion and the difference between movement and shake.
8. Find the important action within a shot using its actual time range.
9. Maintain visual continuity across changes of place, direction and movement.
10. Produce distinct creative directions from one brief and the same sources.
11. Explain why a shot, cut, grade or sound was chosen and present alternatives.
12. Learn from explicit accept and reject decisions, with history and reversal.

### B. Intelligent editing

13. Cut on exact frames, including fractional and variable frame rates.
14. Select the strongest complete take when a line is repeated.
15. Trim dead air while protecting pauses that carry emotion or meaning.
16. Hide distracting jump cuts with an appropriate crop, cutaway or reaction.
17. Match cuts on gesture, movement, direction and speed.
18. Match cuts with complementary shapes, composition and colour.
19. Create J-cuts and L-cuts so sound can lead or continue across a picture change.
20. Align multiple cameras and independent audio using waveforms and available timecode.
21. Identify active speakers and decide when a listener reaction works better.
22. Choose relevant B-roll and keep each cutaway tied to its source.
23. Build speed ramps around a meaningful action or sound cue.
24. Interpolate missing frames selectively and detect warped detail.
25. Stabilise unwanted shake while preserving intentional camera movement.
26. Reframe for different aspect ratios without losing the subject or surroundings.
27. Detect continuity problems such as repeated gestures or reversed movement.
28. Extract self-contained highlights with an opening, development and payoff.

### C. Professional colour grading

29. Detect the camera and colour profile, flagging uncertainty for review.
30. Handle D-Log, HLG and other log footage with a verified input transform.
31. Balance white levels and colour temperature.
32. Correct exposure while protecting highlight and shadow detail.
33. Preserve natural skin tone under strong creative looks.
34. Protect wardrobe colours independently of skin and background.
35. Match the mood and palette of a supplied still.
36. Match the look of reference video across different lighting conditions.
37. Maintain continuity when the shot, camera or location changes.
38. Create, export and validate custom colour lookup tables.
39. Emulate film stocks with adjustable contrast, colour and texture.
40. Grade an individual object or region using tracked masks.
41. Separate sky, subject and environment when the creative direction requires it.
42. Convert between HDR and SDR with explicit output settings and metadata.
43. Read waveforms and vectorscopes and flag clipping, casts and saturation issues.
44. Preserve a useful, editable node structure in DaVinci Resolve where supported.

### D. Motion graphics and visual effects

45. Produce programmable motion graphics from reusable parameters.
46. Animate typography with purpose, legibility and rhythm.
47. Synchronise animated captions with individual words.
48. Place text behind subjects using clean occlusion.
49. Track moving objects and attach graphics to them.
50. Remove or replace backgrounds with stable edges.
51. Composite layers at believable depths.
52. Create controlled particle effects.
53. Animate cinematic camera moves with convincing perspective and easing.
54. Render original 3D motion graphics.
55. Build and render editable Blender scenes.
56. Animate maps, routes and locations.
57. Animate products and demonstrations.
58. Create floating video memories from real clips, with softened edges and controlled movement.
59. Apply original shader effects with adjustable controls.
60. Offer a searchable effects library with preview frames, parameters and usage examples.

### E. Sound intelligence

61. Clean dialogue while preserving the speaker's character.
62. Reduce steady background noise.
63. Isolate voice from competing sounds where useful.
64. Duck background audio smoothly under speech.
65. Detect musical phrases, changes of energy and meaningful rests.
66. Locate beats, accents and sharp sound transients.
67. Align the peak of an action to the intended sound, including when the cut happens earlier.
68. Place effects against visible events with adjustable lead and decay.
69. Blend location ambience across edits.
70. Position sound in stereo or spatially when appropriate.
71. Normalise programme loudness and verify peaks against the export target.
72. Measure audio offset and drift over the entire duration.
73. Design sound bridges, transitions, impacts and intentional silence.
74. Deliver independently editable dialogue, music, ambience and effects stems.

### F. Reference learning and personal style

75. Analyse reference videos with timecoded evidence.
76. Identify recurring structural and editing patterns.
77. Measure transition durations, overlap and timing.
78. Extract colour palettes, contrast and lighting tendencies.
79. Describe typography, hierarchy, placement and animation.
80. Estimate framing, camera motion and shot scale.
81. Identify the role of sound design, voice and ambience.
82. Detect pacing changes across the opening, development and conclusion.
83. Learn consistent style patterns across several references and test on unseen footage.
84. Save reusable creative skills with examples and checks.
85. Compare the finished edit with the intended reference attributes.
86. Develop original signature styles using the creator's own decisions and footage.

### G. Performance and optimisation

87. Benchmark native processing modules for measured CPU bottlenecks.
88. Accelerate suitable work on the GPU and minimise unnecessary transfers.
89. Schedule CPU work with controlled concurrency and memory limits.
90. Provide a low-impact mode for gaming or other demanding foreground work.
91. Reuse analysis results until their inputs or model versions change.
92. Re-render affected shots and their dependencies after a revision.
93. Build background proxies and relink to original footage at export.
94. Process independent clips in parallel within the available resource budget.
95. Resume interrupted jobs from verified completed stages.
96. Recover gracefully after a crash without corrupting the project.
97. Stream frames in bounded batches to limit memory use.
98. Avoid unnecessary re-encoding and intermediate files where quality permits.
99. Detect hardware, available encoders, memory and supported acceleration.
100. Profile time, memory, disk traffic and GPU utilisation for each operation.

### H. Professional workflow and delivery

101. Provide a live editable timeline.
102. Let a human and an AI work on the same timeline with conflict detection.
103. Undo individual AI decisions without losing later approved work.
104. Compare any two revisions, including the changed ranges and reasons.
105. Lock approved shots, timing, sound, graphics and grades independently.
106. Preview a proposed change before committing to a full render.
107. Deliver a native Premiere Pro project with usable tracks and linked media.
108. Deliver a native Resolve project export that reopens with the intended media and grades.
109. Support OpenTimelineIO where practical and disclose unsupported effects.
110. Relink moved media reliably using stable source identifiers.
111. Package portable projects with required assets, versions and verification results.
112. Export multiple resolutions from a checked source timeline.
113. Produce multiple aspect ratios with individually reviewed framing.
114. Translate subtitles with checks for names, language changes and timing.
115. Process a batch of productions and isolate failures between jobs.
116. Apply project-specific style presets without overwriting personal defaults.

### I. Autonomous quality control

117. Detect unexplained black frames or blank sections.
118. Detect unexpected frozen frames while respecting intentional holds.
119. Flag blurry shots, especially openings and hero moments.
120. Distinguish unwanted grain or compression artefacts from intentional texture.
121. Identify colour discontinuities and suspect skin or wardrobe shifts.
122. Check spelling, names, line breaks and language-specific rendering of captions.
123. Detect words and syllables clipped by the edit.
124. Verify audio alignment at the beginning, middle and end.
125. Flag unintended off-beat cuts or actions and allow deliberate exceptions.
126. Trace output frames back to source times and identify interpolated or generated layers.
127. Repair recoverable export problems in a separate version and verify it again.
128. Check delivery specifications for each intended platform.
129. Produce a review report with timestamps, evidence and a suggested fix.
130. Use explicitly reviewed feedback to improve future decisions and track regressions.

## Development roadmap

This is the proposed twelve-phase order from the discussion, with concrete evidence to collect at each phase. Later work can change after benchmarking.

| Phase | Objective | Evidence of progress |
|---:|---|---|
| 1 | Research and hands-on competitive baseline | Record versions, settings, comparable input packs, output files and independent ratings. The desk review is available. Hands-on competitor runs remain open. |
| 2 | Unified CLI and editing model | A command-line correction and a manual correction affect one project consistently. An older request cannot overwrite newer work. |
| 3 | Performance and Blood experiments | Compare first and revised renders, measure peak memory and disk traffic, and report correctness alongside speed. |
| 4 | Footage understanding | Evaluate moment search, blur rejection, action bounds, speaker labels and duplicate detection on labelled footage. |
| 5 | Cinematic AI Director | Compare independently chosen openings, story order, reaction shots, movement and pacing in blind reviews. |
| 6 | Professional colour intelligence | Compare reference mood, skin, wardrobe, highlight detail and consistency in motion across multiple scenes. |
| 7 | Motion graphics and VFX | Build a small, tested collection first. Review typography, tracking, occlusion, safe areas and editability. |
| 8 | Sound design | Verify dialogue, ambience, musical phrases, cue timing, loudness, peaks and separate stems. |
| 9 | Human and AI collaboration | Select a moment, request a revision, preview only the affected range, accept or undo, and confirm approved work survives. |
| 10 | Automatic quality control and repair | Use deliberately flawed test exports. Detect defects, repair into a separate version, rerun checks and report unresolved issues. |
| 11 | Professional delivery and portability | Reopen both native projects against packaged media. Check timing, audio tracks, colour treatments and recoverability of effects. |
| 12 | Repeat competitive evaluation | Re-run the same briefs on held-out footage. Publish measured improvements, failures and cases where another editor wins. |

## How to measure progress

### Five proposed test briefs

| Brief | Input and task | What to measure |
|---|---|---|
| Travel film | Turn an authorised folder into a 60-second cinematic travel film with a moody monsoon grade, real movement and location sound. | Opening choice, story, framing, camera motion, action accents, continuity, atmosphere and both native projects. |
| Talking head | Clean up a multilingual recording with false starts, fillers, names and a meaningful pause. | Completeness of words, best takes, pacing, spelling, caption timing and correction count. |
| Two-camera conversation | Align two camera angles and separate audio, including crosstalk and reaction shots. | Source sync, drift, active-speaker accuracy, reaction timing, smooth audio and cuts per minute. |
| Product or explainer | Combine screen capture, face camera, a title and timed diagrams. Revise a label after the first export. | Readability, animation timing, preview fidelity, clip reuse and revision cost. |
| One-shot repair | Replace a soft opener with a wide shot, lock music and remaining shots, and deliver landscape and portrait versions. | Unintended changes, output frame mapping, preserved audio, eligible cache reuse, framing and elapsed time. |

### Fair comparison protocol

- Use the same permitted footage, brief, target duration, output profile and hardware budget where supported. Keep personal footage local unless upload is explicitly approved. Use cleared test assets for hosted products.
- Separate creative selection from exact instruction following. Run one brief with freedom to decide and another with a prescribed sequence.
- Capture tool, model and codec versions, acceleration, resolution, frame rate, colour space and all manual interventions.
- Measure a first run from an empty cache, a repeat run and a small revision. Repeat runs where practical and report the median and spread, including failures.
- Compare preview and final quality at the same resolution. Retain original camera audio and time information for checks. Label interpolated or generated material.
- Show anonymised exports in random order to reviewers. Include a human reference edit and allow ties. Ask reviewers why they preferred the winning version.
- Verify delivered files independently. Check duration, frame cadence, clipping, sync, caption timing, freezes, black frames, crops, visible artefacts and missing media. Reopen editable projects where offered.
- Keep time, cost, technical validity and artistic preference separate. A quick render cannot compensate for a missing shot or broken audio.

### Scorecard for future runs

| Dimension | Record on every comparable run |
|---|---|
| Speed | Time to first useful preview, complete export, one-shot revision and recovery from interruption |
| Resources | Peak RAM, CPU and GPU use, GPU memory, temporary storage and disk bytes written |
| Cost | Model tokens where measurable, API charges, paid credits, subscriptions needed and human editing time |
| Reliability | Crashes, retries, unsupported actions, unresolved errors and intervention count |
| Picture | Source selection, framing, blur, cadence, colour match, skin, wardrobe and shot continuity |
| Sound | Word clipping, loudness, peak level, sync drift and timing of actions relative to intended accents |
| Story | Hook, structure, rhythm, emotional impact, appropriate pauses and memorable moments |
| Control | Time to correct one decision, number of unrelated changes, undo fidelity and preservation of locked work |
| Delivery | Valid MP4, editable layers, available interchange formats, relinking and successful native-project reopening |
| Preference | Blind choice, ties, reasons for rejection and number of correction rounds before approval |
