# Learning from real grades

## What persists

Use the project [skill](../SKILL.md) for procedure, project memory for explicit decisions, and local comparison files for evidence. A new session can retrieve those materials. A command runs an operation. It does not retrain the underlying model. Consult [Codex customization](https://learn.chatgpt.com/docs/customization/overview) and the [Agent Skills specification](https://agentskills.io/specification). If another CLI uses a different discovery path, give it the absolute guide path or verify its discovery rules. Do not assume clients share memories, permissions or sessions.

For each comparison, keep one short record with the following fields.

- Identify the original, clip and exact frames. Record camera profile, working and display path, light, weather, subject, material, viewing device and edit version. Mark unknown information explicitly.
- State the job in visual terms. Name one element to push and one to protect. Separate the user's words from the proposed technique.
- Compare an anchor and a candidate in the same viewing path. Include motion before and after a switch in light. Change one factor per test where practical. Check the output again after encoding.
- Record what was measured, the judgement it suggests, what would disprove it and whether the user actually chose it. Preserve a rejected result and reason when known. Never promote an agent vote or higher saturation to a user preference.
- On the next job retrieve examples with similar light, subject and camera conditions. A warm skin treatment in an overcast forest is weak evidence for a neon street. Validate on a different shot, preferably a different shoot. Keep exceptions and date any superseded advice.

## What the literature contributes

| Evidence | Practice to test | Limit |
|---|---|---|
| [Bonneel and colleagues, Example-Based Video Color Grading](https://vcg.seas.harvard.edu/publications/20130101-example-based-video-color-grading) | Use representative keyframes and inspect transitions over time. | Matching each frame independently can flicker. Check occlusion and edits manually. |
| [Shin and colleagues, reference-based LUT generation](https://arxiv.org/abs/2508.00548) | Compare reference looks on the same source. A shared transform is useful for a base treatment. | A lookup table only sees the input colour. Two identical RGB values cannot get different results based on which material they belong to. |
| [LumiVideo, research preprint](https://arxiv.org/abs/2604.02409) | Separate image assessment, parameter proposals, execution and feedback. Record CDL values and LUT or PowerGrade identity. | A paper's results do not establish performance on this PC. Never infer subject tracking or lighting continuity from a single global transform. |
| [Adaptive Color Grading, research preprint](https://arxiv.org/abs/2609.21169) | Reuse similar, documented examples to suggest a few tonal decisions, then test them. | The study concerns tonal thresholds. It does not establish a universal personal taste predictor. |

No model or third-party grading code from those papers is installed by this workflow. Before considering training, compare a simple baseline with reference retrieval on held-out shoots. Keep neighboring frames and alternate encodes of the same source together. Randomize A/B names, also allow ties, log the preferred look and reason, and count technical defects separately. A useful measure is how many corrections the user still asks for on previously unseen material. Track reviewer time and usage too.

## Local measurement

Use [compare_regions.py](../scripts/compare_regions.py) for short, aligned Rec.709 SDR exports only. It checks stream properties and video presentation timestamps with ffprobe, then uses [FFmpeg](https://ffmpeg.org/ffmpeg-filters.html) to decode requested frames. It writes JSON to stdout. The command does not connect to Resolve.

```powershell
& '.\envs\main\Scripts\python.exe' '.\.agents\skills\freeframe-resolve-color\scripts\compare_regions.py' '.\work\comparison.json' --nvdec
```

For another pair make a fresh local plan. `a` and `b` are absolute video paths. `grid` is the size of the uncropped preview used to mark rectangles. Each sample has a zero-based video `frame`, an optional `role`, and `boxes` keyed by material. Each rectangle lists left, top, right and bottom, with the last two edges exclusive. Pick the same visible area in A and B at each time. Coordinates may change across time. Check actual alignment visually. Matching timestamps alone cannot establish content identity.

The script accepts matching 8-bit or 10-bit 4:2:0 video-range SDR exports at constant frame rate starting at zero, with no orientation transform. Use the optional NVDEC flag only when available. It decodes to 16-bit RGB and reports mean encoded values on a 0–255 scale. The difference between green and blue for version B minus the same difference for version A measures relative channel movement. A red and green increase relative to blue suggests a yellower balance. Check green against red separately. These are neither perceptual colour distances nor true material colours. Do not use them as skin targets, grade scores, tracking or a substitute for calibrated viewing.

## Compression and colour range

In [FreeFrame experiment 04](../../../../experiments/blood/GPU.md), FFmpeg compared an untagged raw reference with a tagged export and changed the sample range. The measured brightness PSNR for the same CPU export moved from 40.96 to 46.90 dB after the reference was correctly identified as limited-range Rec.709. The latter matched a direct calculation on the brightness samples.

Before comparing encoders, match frame times, dimensions, pixel format, range, primaries, transfer and matrix. Use one uncompressed reference after the same technical transform. Set labels to the actual data. Never relabel log or HDR camera material as Rec.709 to make a check pass. Compare source samples at original precision for decoder tests. For creative grading inspect skin, fabric, fine texture, highlights and motion separately. The experiment measured FreeFrame preparation only.

## Reference matching from a filmed screen

Separate the reference within the demonstration from the creator's matched result and subsequent adjustments. Exclude the screen bezel, operating system, hands, captions and grade controls when sampling. Phone white balance, display response and social compression make the colours approximate. Identify at least two lighting features and a material to protect. Never infer an original LUT or a node recipe from the screenshot alone.

## Generated still as a visual target

For scenery, use a user-supplied concept image when available. If asked to explore new looks, show a few distinct directions on the same representative composition before grading a full sequence. the user and his partner must stay out of generated images. Use only real footage and conventional colour adjustments for their previews.

Compare a second time in the take. Measure sky, foliage, haze, shadows, water and foam by region. Exclude chat UI, player overlays and shaded edges. Treat sky and water separately where the same source brightness needs different contrast. Check the lighting change, movement of the horizon and edges around trees before extending a fixed window to the whole shot. Keep all final motion from the source. Distinguish a desired colour or softness from a regenerated wave, palm or cloud.

## Optional independent reviews

Respect the user's go-ahead rule before using extra agents. Start solo. For a short or routine task a second pass with the same checklist may be sufficient. [Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents) consume more usage and are best suited to independent reading. Use one editor only. A parallel operation on the same project can change the current timeline, version or playhead while another agent is acting.

1. The lead records a provisional decision privately. Prepare a small packet of unlabeled A/B images, times and the brief. For continuity include short motion or consecutive frames plus source timing. Withhold look names and the lead's opinion. Keep the A/B mapping with the lead. Reviewers get no editor tools or file writes where enforceable. A read-only filesystem alone does not prevent calls to an editor service.
2. After explicit approval, one reviewer examines different faces, clothing spill, highlights, texture and occlusion. The other examines changing light, continuity, colour separation, reflections, focus and flicker. If only stills are available, identify what cannot be judged. Each returns at most three actionable findings using [the review schema](reviewer.schema.json). Ask for a specific region, frame, observation, alternative explanation and a reversible test. Allow a tie or an abstention.
3. The lead checks evidence against the source and resolves conflicts. A disagreement about taste gets a short comparison. A disagreement about a technical defect gets a measurement or a motion test. The lead alone applies any authorized edits on a new local version and verifies a render. User preference wins a creative tie. Track which new findings survived verification, time and cost compared with the solo pass. Do not claim benefit from reviewer count alone.
4. A CLI can supply frames as image inputs and use structured results for later checks. See [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode). A valid JSON response establishes format only. Generated parameters, paths and tool instructions require validation against the live project. Never feed a review directly into a write command.
