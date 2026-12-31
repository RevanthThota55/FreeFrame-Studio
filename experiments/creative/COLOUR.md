# Experiment 07 · Colour continuity across cuts

## Plan · 31 December 2026

The goal is to soften small, distracting shifts between two views of the same scene. Keep a real change of light, a sunset or a move indoors visible. This experiment addresses parts of [roadmap](../../docs/ROADMAP.md) items 31–34, 37 and 43.

1. Measure the existing Studio export path with real prepared travel shots. Use the visible picture, including samples near the cut and farther inside each shot. Keep the original media and soundtrack intact.
2. Compare the incoming shot with the preceding one. Require similar scene colours, consistent light and a small measurable mismatch. Preserve manual locks, style changes, dips, composite layers and unknown colour profiles.
3. Use one bounded adjustment for the whole incoming shot. Preserve deep shadows and bright highlights. Only work on prepared, limited-range Rec.709 material. Avoid any additional camera conversion. Write a new file under the new export.
4. Compare the decoded result with the input and keep the original on a failed quality check. Report the choice and measurements for each shot, including skipped comparisons.
5. Test matching, abstention, timing, repeatability, source preservation and export integration. Check local footage for actual continuity, skin and clothing changes, clipped details and flicker. Distinguish measured improvement from a viewer preference.

The feature is opt-in. Director should produce the previous result when it is off.

## Use in Director

Enable **Balance colour** on a new draft, then render and check the export. The command line accepts `vw.cmd film --continuity` alongside the normal production arguments. A plan or single-shot preview cannot measure the finished cut. The report appears on the export and in `continuity.json` in its private job directory. The timeline and matching source map point to each accepted replacement. The original path remains in `before_continuity`.

The first eligible shot sets the reference. Each following shot is compared to the preceding accepted picture. The check measures mean brightness and two colour components across the three frames on each side of a cut. It compares the full shot as well. A change only at the cut could be caused by movement. In that case it keeps the original. On a single wide shot with blurred padding, only the visible centre band informs the decision.

- The pass checks the frame count, timestamps, orientation and colour tags of each eligible select. It expects silent 1080 × 1920, 30 fps, square-pixel, 8-bit Rec.709 video in limited-range 4:2:0. Unsupported profiles remain unchanged.
- Midtones can move up to six brightness levels. The effect tapers at the dark and bright ends. Each colour channel can move one level when low-colour midtones agree with the change at the cut. These are Y, Cb and Cr levels in the prepared video. They are not exposure stops.
- Different looks, lighting references, manual colour edits, dips, multiple panels and composites are protected. A change to sound or speed alone leaves the automatic colour check available. A deliberate sunset or night scene in the brief is another reason to keep the original. These checks use wording and picture statistics. Two unrelated views can still look similar to the algorithm.
- An accepted shot incurs one extra H.264 encode. A matching test on decoded samples checks the cut, movement and clipping before the file enters the timeline. This is a global adjustment without skin or fabric masks. Check faces and clothing in motion. For an individual object or a stronger correction, use the camera originals and grade separately.

## Measured examples · 31 December 2026

On two consecutive mountain-road selects, the first 21 decoded pictures stayed identical. The incoming 21-frame shot changed. The sampled brightness step fell from 15.45 to 10.28 levels. The blue-difference step fell from 2.99 to 2.01 levels. These measurements describe one cut. A separate sunset held its existing colour.

Across all 43,545,600 brightness samples in the incoming shot, 552 exceeded the nominal white level of 235 before the extra encode, 736 after a neutral encode and 773 after matching. No sample reached 255. The measured spread of bright values increased slightly. For this small difference, inspect the bright cloud on the intended display before deciding whether to keep the change.

For a separate stress check, two portrait shots had different look strengths and were left alone. Applying the road adjustment deliberately to a disposable copy changed average cheek brightness by −5.93 levels and red shirt brightness by −4.67 levels over 20 frames. The measurements used separate hand-selected rectangles. The actual approved media stayed untouched.

Run the isolated plan, adjustment, encode and protection tests with the project interpreter from the checkout.

```powershell
.\envs\main\Scripts\python.exe -B -m unittest discover -s pipeline -p "test_director_continuity.py"
```

## Why this path

[FFmpeg's YUV lookup filter](https://ffmpeg.org/ffmpeg-filters.html#lut_002c-lutrgb_002c-lutyuv) applies a fixed curve locally using the existing encoder. PyAV reads the decoded planes at their actual timestamps. This path adds no service account or plug-in and can reject a failed match before building the timeline. It costs extra decoding and encoding and bakes the small adjustment into the prepared select.

[Premiere Comparison View](https://helpx.adobe.com/premiere/desktop/correct-color/monitor-and-compare-color/about-comparison-view.html) supports reference-based review in the editor. [Resolve Shot Match](https://www.blackmagicdesign.com/products/davinciresolve/color) offers an alternative for interactive finishing. Both need a separate editor session. These are documented alternatives. This test did not compare their grades, speed or cost against Studio.
