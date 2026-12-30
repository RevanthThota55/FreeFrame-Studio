---
name: freeframe-performance
description: Choose and verify FreeFrame processing methods for locked revisions, camera preparation, partial rendering and CPU or GPU benchmarks. Use for FreeFrame speed, OpenCV, Blood integration, NVDEC, NVENC and interpreting measured results.
---

# FreeFrame performance and revision checks

Check the current branch, available commands and actual job first. These results apply to the `blood` branch on 30 December 2026. Preserve `main` and the `v0.2.0` recovery point. A question about results needs only the reports. Keep private sources, snapshots, logs and comparisons local.

## Choose the method

The commands below follow `.\vw.cmd` from the project root. Use full paths and new destinations. Read the linked procedure for the relevant job.

| Job | What to use | Evidence and limit |
| --- | --- | --- |
| [Check a locked edit](../../../experiments/blood/RESULTS.md) | `blood compare` defaults to OpenCV. Studio uses it for aligned 8-bit BGR frames. | A full portrait scan took 8.51 s with OpenCV, 8.59 s with Blood and 21.53 s with NumPy. The first two times overlapped across runs. Ordinary small-picture review saved about 67 ms of maths. |
| [Replace one prepared shot](../../../experiments/blood/REVISION.md) | Explicit `blood revise --engine python` when eligible. Normal Studio exports still render fully. | On one 375-frame portrait, reusing 296 frames cut 29.76 s to 6.98 s. Blood took 7.03 s. Reuse mattered more than planner choice. |
| [Prepare a camera shot](../../../experiments/blood/PREPARE.md) | Let Director reuse existing tracking pictures. Eligible fresh shots use OpenCV in one pass. `blood prepare` also defaults to OpenCV. | Three shots totalled 18.69 s on the old fresh path, 13.36 s with OpenCV, 13.89 s with Blood and 12.74 s with tracking already saved. All 1,332 prepared frames matched. |
| [Test NVIDIA decoding](../../../experiments/blood/GPU.md) | `gpu bench` checks CPU versus NVDEC. `gpu prepare` writes one silent shot. Keep the usual x264 encoder for exact comparisons. | 14.14 → 9.86 s, 30.3% less time. All 111 selected 4K source frames and 888 prepared frames across 24 movies matched. Opt-in. |
| Test GPU compression too | Add `--nvenc` for a separate trial. Prefer this experiment for previews where changed pixels are acceptable. | 13.05 → 7.08 s, 45.8% less time. All 444 GPU-encoded frames differed. Similarity fell slightly on one clip and another grew 21.6%. Opt-in. |

These NVIDIA trials used an RTX 5070, a limit of two logical processors, three short clips and four alternating rounds per method. Each pair had its own CPU baseline. Totals add the median times for each shot. Do not add percentages or apply them to a whole edit, native editor, competitor or creative quality.

## Protect approved work

- Compare matched exports on the same clock. `blood compare $before $after --allow 0 75 --lock-audio --out $newReport` permits pictures 0–74 to change. Replace the example interval with the actual instruction. Omit `--allow` to lock every picture. Use `--lock-audio` for one unchanged audio stream. Check decoded sound separately if re-encoded.
- Keep the strict result. The example had four additional changes at 75–78. A tolerance of six missed them. Explain dependencies and inspect both sides of the cut. Never widen the allowance to hide a failure. The [comparison command](../../../experiments/blood/README.md) returns 1 on a violation and 2 if it cannot verify. A successful `blood bench` can still report `passed=false`. Full-size 8-bit comparison cannot certify higher-bit-depth originals. Check those samples directly.
- Reuse needs a trusted timeline/master pair, prepared 1080 × 1920 H.264 at 30 fps, the same duration and unchanged stereo AAC audio at 48 kHz. Use `blood freeze` then `blood revise $snapshot $newPlan --engine python --plan-only`. Check the actual start, exclusive end and reused count. Compression can extend the rebuilt range to an independent frame. Respect locked frames even inside that range.
- If the planned change fits the brief, replace `--plan-only` with `--out $newMovie`. Keep the Python flag on both calls. The command otherwise requests native Blood. For no changes reuse the approved master. For changed sound, a full rebuild range or incompatible media use a fresh full render. Recheck picture, audio, timing and normal delivery QA.

## Distinguish the video paths

- Director's [choice of renderer](../../../pipeline/cinema_video.py) checks 3840 × 2160 or its transpose, at least 48 fps, 1–300 selected frames, 1080 × 1920 output, matching metadata and left-sited, limited-range 4:2:0 colour. Tested combinations are 8-bit Rec.709 and 10-bit HLG. Preserve the existing path for previews, interpolation, subject boxes, panels, wide extensions, cached tracking and unsupported inputs. Inspect `camera_engine` and `camera_reason` where recorded.
- `gpu bench` requires actual CUDA frames and refuses software fallback. The GPU decodes, only selected frames move back to the CPU, OpenCV tracks and crops, and FFmpeg resizes and converts colour. The optional NVENC stage compresses. A GPU test does not enable a Studio setting. Transcript-driven `render` already uses its own NVENC settings.
- For decoder trials require exact source samples and times, framing, output clocks and decoded pictures. For `--nvenc` read `passed` and `exact_outputs` independently. A structural pass can have different pixels. Measure bytes, brightness error (PSNR) and structural similarity (SSIM) against the **same** uncompressed reference with correct colour and range tags. Inspect motion and difficult details. Keep creative approval separate.

## Proposed next test

Follow [roadmap items 88, 90, 99 and 100](../../../docs/ROADMAP.md). Time transfers, resizing, technical colour conversion and encoding separately and together. First repeat NVDEC with the existing encoder on previously unseen footage. Then test one change at a time, starting with the largest measured cost. GPU resizing and colour conversion are candidates. Neither has a measured win here.

Hold every setting except the one under test constant, including the CPU budget. Run short jobs sequentially at low priority. Alternate order and separate fresh and cached runs. Report medians, spread, peak memory, GPU use, temporary storage and failures where measured. Require a repeatable saving including transfers and the agreed picture and sound checks before recommending a new default. Save the result, scope and fallback. Explain it in short plain English.
