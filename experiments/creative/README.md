# Opening shot trials 05A and 05A+

Test whether reviewing a whole opening shot and the cut into the next one changes which **recording** a viewer prefers. Use a new private directory under the workspace's ignored work area. The trial requires the local camera library, Director's existing SigLIP 2 index and models, the project Python environment and FFmpeg.

## Freeze the comparison

Use an absolute path to a UTF-8 JSON design. Set `rule` to `05A-2` for the original pilot or `05A-plus-1` for the follow-up. Set `min_openers` to 3 and `audio` to an absolute path to an authorised local track. Give `sections` exactly six scene objects. Optional `reserve` holds ordered replacements for technically ineligible scenes. Put previously used test numbers in `excluded`.

| Scene field | Value |
| --- | --- |
| `purpose` | Neutral one-line brief shown to the viewer |
| `query`, `reveal` | Descriptions of the opening and the second shot |
| `movement` | `quiet`, `action` or `free` |
| `handoff` | `contrast` or `free`. Only the original 05A supports `continue` |
| `focus` | For 05A+ only, declare `story`, `action` or `composition` before scoring, including reserves |
| `pool`, `second` | Three to five distinct library numbers and a separate fixed library number |
| `music` | Start in seconds with five seconds available |

Use unused, upright 4K camera originals with matching rate class and transfer function inside each group. Check prior use manually as well. The library and discovered edit records cannot prove a recording has never been seen. Keep all groups and reserves separate. Never replace a scene because both methods agree.

## Run locally

In PowerShell, set `$root` to the absolute checkout path and `$run` to a new private run directory containing the design. Run each stage separately. Stop on failure and retain the evidence.

```powershell
$vw = Join-Path $root 'vw.cmd'
$design = Join-Path $run 'design.json'
$shots = Join-Path $run 'session'
$choices = Join-Path $run 'decisions'
$review = Join-Path $run 'review'
$trial = Join-Path $review 'trial.json'
& $vw opener prepare $design $shots
if ((Get-Content -Raw -LiteralPath $design | ConvertFrom-Json).rule -eq '05A-plus-1') {
    & $vw opener lock $shots
}
& $vw opener decide $shots $choices
& $vw opener publish $shots $choices $review
& $vw opener review $trial --port 7895
```

1. **Prepare** applies Director's filters, sequence ranking and shared camera cue once. Each scheduled shot must have 75 distinct camera times. The baseline is Director constrained to these eligible recordings and the fixed second shot.
2. **Lock** binds the 05A+ selector, its inputs and the prepared shot list before first scoring. Save the rule signature and development checks before inspecting fresh results. Never overwrite an existing lock.
3. **Decide** samples subject relevance on 15 pictures, checks movement through the shot and compares the two sides of the cut. In 05A a replacement must fix a measured conflict, preserve every passing check and introduce no new conflict or warning. In 05A+ sustained positive evidence can displace a technically good take. Keep the decision files and their randomisation seed.
4. **Publish** writes only local files. It verifies every delivered picture against the prepared shots, and sound against a separate encode of the reference. For each difference, the two five-second movies must match from frame 75 onward and have identical sound throughout. Inspect playback, framing and loudness before review.
5. **Review** serves the verified files on this PC at http://127.0.0.1:7895/. Choose a separate port with `--port` for simultaneous trials. Only differences receive ballots. Watch A and B in order at normal speed, then choose and explain. Restart the same review to resume. Answers stay beside the manifest. Never test votes on the viewer's copy or import them into Director automatically.

Keep agreements, ties, neither and unable to judge separate. In this six-scene pilot, fewer than four decisive preferences is inconclusive. Four or more experimental wins with a lead of at least two and zero lock failures justify testing on fresh material. That alone cannot show improved audience retention or justify changing the default.

## What 05A+ can measure

Story evidence compares the setup with the actual first half-second of the follow-up. An identical image across the cut earns no credit for a reveal. Action evidence looks for groups of points moving together after allowing for camera movement, zoom and rotation. Activity confined to the margins gets no credit. Composition combines a text comparison of clear versus obstructed views with the concentration of visual contrast inside the frame. New technical warnings veto a replacement.

The declared focus changes the weights. A different take needs a combined gain of at least 0.085, an advantage over 0.025 in at least two thirds, and a drop in subject match no larger than 0.030. These are experimental scales. Inspect the individual measurements and look for failures such as foreground objects, moving crowds, deliberate edge compositions or a reveal hidden in silhouette. Distinguish algorithm agreement from viewer approval.

## Tests

Run the focused tests from the checkout with the project interpreter.

```powershell
& (Join-Path $root 'envs\main\Scripts\python.exe') -B -m unittest discover -s (Join-Path $root 'pipeline') -p 'test_opener*.py'
```
