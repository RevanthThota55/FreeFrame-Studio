# Experiment 09 · Giving a moment time

**Design and usage · 31 December 2026.** A jump can feel different if the viewer sees the breath before take-off or stays to watch the splash settle. This test changes the cut between two shots while keeping the action on its original timeline frame. The aim is an observable difference a viewer can judge.

## Using it

Choose visual story search in Director. Select **Anticipate** or **Linger** for pacing, generate the storyboard and use **Refine cut**. Check the explanation and preview the affected shots before export. Use history to restore an earlier version. Leave pacing off for the ordinary workflow.

In the CLI, add `--pacing anticipate` or `--pacing linger` to a `film` command. The planning command shows the request. Camera checks run with `--execute`. For a fair comparison keep the same prompt, style, track, start, duration and other options. Use separate project revisions.

Let Director choose the recording and action from the prompt, or specify a recording using its library number. For example, `#12@3.5 looking back` fixes the action at 3.5 seconds into recording 12. Use a pin when you have seen the reaction yourself. The optional **Check camera timing** pass refines automatic cues first. Story pacing then checks the images around each chosen cue. It can leave a pin in place while giving the reaction a longer lead or tail.

## How Director decides

- Sample up to 2.3 seconds of each recording around the selected action. Judge movement inside the planned view. Separate broad camera travel from local movement. Look for motion rising from a quiet approach, activity settling after a peak, or a steady, readable view. Require more than one movement sample. A visible turn requires six consecutive observations of a single face, with a change in the relative positions of the eyes and nose.
- **Anticipate** favours earlier entry to a shot where movement builds. **Linger** favours staying after a gesture or giving the next quiet view more time. Move an edge only when there is usable source material and meaningful evidence. Keep a short, readable tail and lead around each action.
- Hold the footage selection, camera cue, output action frame, total duration, speed settings and sound fixed. A recording pin preserves that source. A time pin also keeps its camera second on its original action frame. Either can still gain a little lead or follow-through. Freeze the edges of manually edited or locked shots, layered treatments and the every-beat grid. Check both sides against the camera timestamps, speed curve and transition constraints. Explain skipped cases. Keep the original when the evidence is weak.
- Try moving the cut by 5 to 15 frames. Keep at least 18 frames and roughly two thirds of the original length in the shortened shot. Reject a move if seeking to the new start would select a different camera picture at the cue. Avoid cumulative changes when reviewing again. The draft records the old and new cut frames and reasons in `pacing_report`.

## What the 22-second check showed

On 31 December 2026 we compared two interpretations with the same nine recordings and identical audio. The test used a directed sequence, two time pins and seven automatically chosen camera moments. At 30 fps each film has 660 frames. The pacing check moved three of eight cuts for Anticipate and two for Linger.

| Action | Anticipate | Linger |
| --- | --- | --- |
| Jump | Enter 15 frames earlier to see more of the take-off | Stay 12 frames longer to see the splash settle |
| Head turn | Enter 14 frames earlier and cut to the next view 10 frames earlier | Stay 15 frames longer once the face comes into view |

All nine action markers and all nine underlying camera images at those markers stayed fixed. Two shots lacked enough reliable tracking points. Their cut times stayed fixed. The same automatic finish moved one fade when the neighbouring views changed. The timing comparison therefore includes the effect of Director choosing transitions again. All three exports, including the original control, passed the delivery checks with 0 ms measured delay in all 42 audio windows each.

The first longer take-off failed when FFmpeg parsed a 103-frame selection. Grouping the same individual frame tests fixed the parser limit. A regression test now checks the exact output of an irregular 103-frame selection. To run the pacing and production checks with the project interpreter and local FFmpeg, use

```powershell
.\envs\main\Scripts\python.exe -B -m unittest discover -s pipeline -p "test_director_p*.py"
```

## Limits

This was a development example. We refined the head-turn rule using this footage. A separate comparison on unseen recordings and a viewer judgement are still needed. The test proves the timing choices and their constraints on this example.

An increase in movement can be a person, moving water or an object crossing the frame. Quiet motion can give a visible reaction room to play. It cannot prove what someone feels or who the person is. Review real camera motion and the finished framing. Compare both interpretations with identical sound, allow ties, and keep technical findings separate from viewer reactions.

## Tool choice

Director already tracks local points using [OpenCV optical flow](https://docs.opencv.org/4.x/d4/dee/tutorial_optical_flow.html). Reuse that camera analysis and the installed [YuNet detector](https://docs.opencv.org/4.x/df/d20/classcv_1_1FaceDetectorYN.html) to check for a visible head turn across consecutive frames. Eye and nose positions can support a change in face angle even if the camera pans. Keep only the observation, never a face crop, identity or landmarks.

[MediaPipe Face Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker/python) provides much more detailed face geometry. It needs a separate model and integration. Revisit it if we need subtler gestures on clearly visible faces. [OpenStoryline](https://github.com/FireRedTeam/FireRed-OpenStoryline) documents broader language-guided planning. Revisit that approach when a brief calls for a change of story structure. Moving one cut on an existing, reversible Director timeline needs neither an extra service nor an account. These are documentation comparisons, without a quality or speed benchmark against either alternative.
