# Experiment 05B · Choose a playable moment

## Plan · 31 December 2026

This opt-in Director pass tests roadmap items 7, 8, 13 and 23. It can move the source cue **within the chosen recording**. The cut, cue frame on the timeline, speed curve, other clips, sound and framing remain fixed. Protect manual choices and explicit camera times. Keep the old workflow when the option is off.

1. Use the existing motion choice as the baseline. Test that the nearest original camera pictures actually advance across the whole shot, including a speed ramp. Handle variable camera intervals without assuming the average rate is exact.
2. Compare nearby playable moments using sustained visible action around the cue. Discount camera movement, jolts and edge distractions. A thumbnail's sharpness alone cannot decide.
3. Report a reason for a switch, hold or inability to verify. Preserve a working choice on weak evidence. Never change an approved trial or cast a preference.

Test exact timestamps, repeated frames, limited handles, explicit locks, camera-only movement, action timing and fallback behaviour. Use a prior timing failure as a regression case and different local recordings for a separate check. Verify chosen moments through the actual preparation path. Keep private evidence outside Git. The technical checks do not establish a viewer preference.

## Use in Studio

In Director, choose **New reel**, enable **Find scenes in story order** and **Check camera timing**. Generate the drafts, choose one and use **Refine cut**. The results appear on that draft. Inspect the preview before rendering. In a command-line film, add `--moments` to an existing `vw.cmd film` command with `--execute`. A planning-only run skips this camera check.

The usual motion search and first finish run first on automatic cues. The report compares 05B with **those proposals**. A kept result can therefore differ from the time on the original storyboard. An unavailable result restores the prior shot. Review these shots manually. A pinned recording alone still allows a search within that recording. Pin an exact camera time to protect the moment. Manual slips, reviewed times, existing tracked layers and panels stay protected.

## How it decides

- Schedule every original picture needed by the speed curve. For a 30 fps half-speed shot this means checking the actual camera pictures around the interpolated ones. Check both camera timestamps and Studio's rounded seek clock. Require increasing timestamps, valid recording handles and a maximum timing difference of 24 ms. A nonzero or unknown camera start is currently unsupported.
- If a proposed moment fails, check times up to 0.70 seconds either side in 1/240 second steps. Keep the closest valid step, preferring the earlier time in a tie. Never contract the speed curve to make a choice fit.
- For a playable action cue, track neighbouring points across three samples at roughly 15 samples per second. Compensate for camera movement and discount jolts, clipped highlights and edge distractions. Score the movement around the cue and only move it on sustained support. An action score of at least 0.35 and an improvement greater than 0.16 plus 0.28 per second moved are experimental thresholds. Quiet shots only receive the timing check.
- The movement check estimates the planned crop before stabilisation. It cannot recognise the intended person, infer emotion, distinguish every bystander or verify a movement's direction. It can miss textureless subjects and fast motion. A valid timestamp sequence cannot prove that every decoded image is distinct. The exported film still needs a playback check.

## Tool choice and verification

Use the local [PyAV camera clock](https://pyav.org/docs/stable/api/container.html) and existing [OpenCV sparse point tracker](https://docs.opencv.org/4.x/dc/d6b/group__video__track.html). They need no new account, model or upload and leave a reversible Studio draft. [Torchvision RAFT](https://docs.pytorch.org/vision/stable/models/raft.html) offers dense motion estimation with additional model weights and inference work. Revisit it if sparse features fail often on low-texture footage. No comparative accuracy or speed claim is made.

From the project checkout, run the focused tests in PowerShell.

```powershell
& .\envs\main\Scripts\python.exe -B -m unittest discover -s pipeline -p 'test_director_moments.py'
```

On 31 December 2026 the local check reproduced a repeated camera picture in a 75-frame shot. Moving the proposed source cue 12.5 ms earlier yielded 75 distinct camera timestamps. A previously playable time and four other proposals stayed unchanged. Two 288 × 512 Studio previews decoded to 75 frames each, with all 75 source pictures verified on each clock and no motion-check errors. Viewer preference remains untested.

On five additional recordings, the same rule moved one cue about 0.65 camera seconds earlier and retained four. Both previews of that change passed the timestamp check on all 75 frames. The revised shot showed a jump from takeoff through the splash, leaving less time for the water to settle. The movement score is a local editing signal. It cannot tell which version a viewer will prefer.
