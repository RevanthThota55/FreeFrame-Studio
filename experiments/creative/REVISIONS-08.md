# Experiment 08 · Replace one shot and keep the rest exact

## Plan · 31 December 2026

Start on `blood` at `dc4e879`. Test [roadmap](../../docs/ROADMAP.md) items 92, 104 and 105 using [the prepared timeline workflow](../blood/REVISION.md). An earlier partial render saved time but recompressed four pictures after a cut. In two other tests, full exports changed 19 and 27 pictures outside the edits. The original masters and requested ranges are the controls.

1. Add a separate opt-in mode for an exact replacement. Freeze a trusted timeline and movie together. Require one explicit frame range per changed main shot. Lock every cut, marker time, graphic and audio input. Protect every grade baked into an unchanged shot.
2. Check that the first picture on each side of an edit can decode independently. An H.264 IDR picture allows a decoder to start without earlier pictures. Refuse unsafe boundaries, damaged inputs and unsupported formats. Offer an option to place independent pictures at the cuts during a **new** initial export. Keep existing masters intact.
3. Encode only the changed shots and any overlapping graphics. Copy the original picture packets everywhere else and copy the whole soundtrack. A packet is the compressed data used by the decoder. Leave the protected interval between two edits untouched.
4. Read the result back. Check the source and time of each packet, colour tags, every decoded picture and every decoded sound sample against the original clock. Compare all brightness and colour samples in the original pixel format, with zero tolerance. Save exact changed ranges and counts. Publish a new file only after verification.
5. Test bad ranges, moved cues, changed sound and graphics, incompatible inputs, output collisions, failed verification and a second edit. Recheck both previous failures against their original controls. Test a new travel film with an alternate opener. Record the work done, elapsed time and any limitations. Keep private inputs and reports out of version control.

This covers fixed-duration edits to prepared portrait films. The visual appeal of a new opener, its action timing within the shot and playback in a native editor require separate review.

## Use an existing film

Start with an approved movie and its original prepared timeline. Keep them together. The snapshot records a pairing you trust. It cannot prove which timeline originally made a movie. Use the optional `--delivery` receipt with `blood freeze` when available. Refresh an older snapshot with the **original pair** to include cue times.

In a copy of that timeline, change only the file on the main picture track (V1) for each shot you want to replace. Use a silent prepared select that fits the entire shot. Keep the existing tracks, cut points, marker times and duration. For a first shot covering frames 0 through 51, use `--allow 0 52`. Count from zero and exclude the end. Supply each changed shot separately, even when two shots touch.

Use PowerShell in the checkout. Set the variables to absolute paths. Choose unused names for the snapshot, receipt and movie. For the second edit, freeze the newly approved pair separately.

```powershell
.\vw.cmd blood freeze $originalTimeline $originalMovie --out $snapshot
.\vw.cmd blood revise $snapshot $newTimeline --exact --allow 0 52 --plan-only
.\vw.cmd blood revise $snapshot $newTimeline --exact --allow 0 52 --out $newMovie --report $receipt
```

For two edits at frames 0–51 and 104–152 add `--allow 104 153` on **both** revision calls. The pictures between them remain protected. Exact mode selects Python and uses local FFmpeg, PyAV and NumPy. The native Blood library is optional. Ordinary `blood revise` still permits expanding its encode window and does **not** promise a pixel lock.

## Prepare a new film for later changes

Enable **Prepare for precise revisions** in Director's **New reel** form, add `--independent-cuts` to a `film` export, or render a prepared plan directly.

```powershell
.\vw.cmd cinema render $timeline --independent-cuts --out $newMaster
```

This first export encodes the whole film and checks for independent starts at each main cut. It can change compression and file size. Approve it before freezing it. The checkbox prepares the master. The exact replacement itself uses the command line.

## What the check guarantees

- `planned` checks the inputs, permissions and independent boundaries without writing a movie. A replacement may still prove incompatible when encoded. `verified` means the new file passed all final checks. A refused command returns exit code 2 with a reason. Keep the unmodified master. A full export needs separate review and approval.
- The receipt identifies each changed file by its content hash. It lists the original and output movie hashes, the exact edit spans, how many pictures were encoded or copied, every changed interval and the number of frames checked. Each requested shot must contain at least one decoded picture change. The display time of every picture remains exact. A replacement encoder can change decoding order **inside** a replacement.
- The packet audit checks the intended source, payload, display time, decode time and duration. The separate full decode checks **every** original 8-bit brightness and colour sample outside the allowed shots, including the two subsampled colour planes. There is no scaled image, RGB conversion or error allowance in that comparison. Inside the requested shots normal H.264 compression applies.
- The audio lock checks codec settings, track length, every compressed packet and timestamp, and both decoded channels sample for sample. One AAC packet can include padding after the last presented sample. If needed, FFmpeg copies the original sound again without encoding to retain both the full packet and the shorter presentation time. The receipt distinguishes decoded from presented sample counts.
- Inputs must be flat prepared 1080 × 1920, 30 fps, upright, square-pixel H.264, limited-range 8-bit Rec.709 4:2:0. The approved MP4 needs one 48 kHz stereo AAC track. Timing, colour and framing are baked into the prepared clips. Existing overlays can be recomposed over the new picture. Changes to graphics, cut times, cues, stems and unrequested shots are refused. The destination must allow local hard links for publication without overwriting.
- **Older masters can work.** The tool checks real picture dependencies at both boundaries. If the next protected picture needs an earlier picture to decode, the command refuses. It never widens the allowed range or substitutes a new baseline. Unusual codec settings, very short shots, nonstandard packet clocks and incompatible replacements can also cause refusal.

## Checks on existing masters · 31 December 2026

The same two 8-second controls, 240 frames each, were used before and after this change. Both already had the required independent pictures. The updated plans use the same prepared media as the previous full exports. A third check changed only the second film's opener.

| Edit | Old full export, extra changes | Encoded | Copied | Exact revision, extra changes | One run including verification |
| --- | --- | ---: | ---: | ---: | ---: |
| Second shot [52, 90) | 19 at [33, 52) | 38 | 202 | 0 | 10.88 s |
| Opener [0, 52) and colour change [104, 153) | 27 at [77, 104) | 101 | 139 | 0 | 14.37 s |
| Opener alone [0, 52) | No matching earlier export | 52 | 188 | 0 | 17.46 s |

Each exact output retained all 376 audio packets and all 384,000 stereo sample pairs. All three passed the format, loudness, black-frame and keyframe checks. A separate content check compared each newly encoded picture to every prepared picture in its shot at 270 × 480 using mean absolute brightness error. The closest match was the intended frame on all 191 comparisons, including the cue frames. That is a check on the replacement material. The protected pictures were checked independently at full size.

These timings are single runs under a two-processor limit. They include decoding the full film for verification. They exclude camera preparation and separate review checks. They do not establish a general speedup or viewer preference.

### A 22-second travel film

An initial export with independent cuts used nine prepared shots and three full-length sound layers. Replacing the first 2.20 seconds changed frames 0 through 65. The action cue stayed at frame 35 and the replacement kept the four-frame exit dip. The other 594 pictures matched the first movie exactly. The new opening also passed the separate prepared-picture alignment check on all 66 frames.

All 1,033 AAC packets matched, including the last packet. The 1,056,000 presented stereo pairs and 768 extra decoded padding pairs were identical. All 42 waveform checks against the original mix measured 0 ms delay. Loudness was −14.4 LUFS and true peak was −2.3 dBTP.

The single revision took 26.67 s. Planning took 1.38 s, encoding 6.12 s, joining 0.37 s and verification 18.78 s. Full verification was the largest cost in this run. The alternate select was already prepared.

Run the automated checks with the project interpreter and local FFmpeg.

```powershell
.\envs\main\Scripts\python.exe -B -m unittest discover -s pipeline -p "test_revision_exact.py"
```
