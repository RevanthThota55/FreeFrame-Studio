# FreeFrame Director · Three creative improvements

**Plan saved 31 December 2026.** Start on the experimental `blood` branch at `8a4975a`. Keep the stable editor and the earlier opening comparison unchanged. Use copies of authorised footage for local checks. Keep recordings, private prompt details, review answers and measured media reports outside Git.

## What the editor should be able to do

| Job | Question | When it runs | Evidence required |
| --- | --- | --- | --- |
| 05B · Moment selection | Which moment of this recording shows the action clearly? | Check motion on a draft | Compare nearby camera cues with the existing selection. Keep the recording, cut and action timing fixed. Preserve exact pins and manual decisions. Reject unsafe timing. |
| 06 · Sequence planning | Which shots work together as an opening, development and ending? | Create a visual story | Compare with the current Director on the same brief. Preserve chapter order, pins and beat boundaries. Explain each choice and show when the original wins. |
| 07 · Colour continuity | Is a change in brightness or colour distracting at a cut? | Render a fresh export | Compare adjacent shots. Protect deliberate scene changes, manual grades, faces and highlights. Record adjustments and skipped cuts. Check the exported images and sound. |

Each option starts off. The command-line film planner and Studio Director should offer the same choices. Try one at a time before combining them. The planning order is sequence, moment, then colour. Standard exports and earlier projects retain their behaviour when the options are off.

## Try the three options

1. In the built Studio dashboard open **Director → New reel**. Select local audio, enter a brief and turn on **Find scenes in story order**. This requires a current Visual Library and visual index.
2. Under **Optional editing passes**, choose **Shape the story** to compare nearby views, **Check camera timing** to test automatic source cues, or **Balance colour** to check compatible shots at export. The colour option works independently of visual search.
3. Select **Generate three cuts**. Compare the story summaries and select a shot to see its reason. Use **Refine cut → Analyze and save a new draft** for the timing pass. Inspect any unchecked cue before rendering.
4. Choose **Render & check** to run the requested colour pass. Review the summary and per-shot reasons. The single-shot preview has no neighbouring shots to match.

For the command line, use PowerShell from the checkout with `$track` set to the absolute path of authorised local audio inside the music folder. After comparing the plan, add `--execute` for a fresh Studio revision and export.

```powershell
$brief = @('film','--music',$track,'--duration','8','--style','journey','--prompt','wide valley > walking by a river > sunset')
.\vw.cmd @brief
.\vw.cmd @brief --sequence --moments --continuity
```

Use the three flags independently. Only `--sequence` affects the dry run. The executed film receipt stores `sequence_report`, `moment_report` and `continuity_report` for enabled passes. Review the [timing](MOMENTS.md) and [colour](COLOUR.md) limits. Layered exports such as the adaptive every-beat treatment bypass colour matching. Keep any failed export and its original error. If a corrected control is needed for playback, label exactly what changed.

## How to verify

1. Save the baseline plan for a short, authorised travel sequence. Use the same local soundtrack excerpt, prompt, duration and direction for each comparison. Use no new music, generated people or online uploads.
2. Run focused tests for each job, covering a useful change, a reason to keep the original and malformed or unsuitable inputs. Verify the shared controls independently and together.
3. Check the selected assets, chapter order, source cues, timing, locks and explanations against the baseline. Inspect real movement, framing and colour at the affected cuts. Preserve existing review decisions.
4. Test the dashboard production build and command help. Run the combined suite. Review a separate local export and its duration, frame order and audio. Keep the report and comparison in an ignored work folder.
5. Report measured effects, skipped operations and limitations separately. Automatic scores describe the choices. Viewer preference and storytelling quality still require a human comparison.

## Job 06 · Decision rule to test

Start with Director's original sequence. Only consider eligible near-matches for the same slot. Keep the baseline as a candidate at every step, reject repeated recordings and protect other slots' reserved takes. Compare a small number of complete paths. Value a clear setting, readable progression, changes in framing and a closing action or view. Penalise back-to-back near repeats and large drops in match quality. Require a meaningful gain before changing a recording. Preserve all cuts and camera pins. Keep the original if the evidence is weak.

Measure changed slots, repeated neighbouring views, alignment to the query, and retained locks. Test pins inside a longer story, repeated locations, tightly constrained prompts, beat mode and a sequence with no safe alternative. Never turn a generated choice into a saved viewer preference.

### Implementation and limits

Director compares the current choice and up to three suggested alternatives per shot. It measures the closest indexed sample at each actual cue and compares up to 16 partial sequences at each step. The original path remains available. A change must gain 0.35 points under this experimental rule. Pins, reviewed cues and earlier manual choices stay protected. The local visual model's action and framing scores come from stills. Motion needs a separate check.

The [OpenStoryline project](https://github.com/FireRedTeam/FireRed-OpenStoryline) documents language-model planning and review. [Premiere Media Intelligence](https://helpx.adobe.com/premiere/desktop/organize-media/file-organization/search-for-media-using-ai-powered-media-intelligence.html) documents visual media search. We kept Director's local index and storyboard so a comparison can reuse the same library, music and cut times without a new account or model. These are workflow references only. Revisit the choice if sparse samples miss the requested action or meaningful alternatives fail blind review.
