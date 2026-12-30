# Experiment 01 · Check a one-shot revision

30 December 2026 · FreeFrame Studio · experimental `blood` branch

**Decision.** Keep the revision check available. Prefer OpenCV for this operation in a future release. It is already installed. Blood also reduced time and memory relative to our current NumPy expression. Its extra build dependency brought no measured advantage over OpenCV here.

## What was measured

Two versions of the same 12.5-second film were compared in portrait and landscape. Each export has 375 frames at 30 fps plus stereo audio. The requested change covered frames 0 through 74. This tests the one-shot repair brief and part of [roadmap item 104](../../docs/ROADMAP.md).

The new command streams the same two exports for each engine. Only the per-frame calculation changes. FreeFrame's existing ungraded review uses the mean absolute difference between colour channels. This experiment runs that calculation at full size as well as checking the usual smaller sampling size separately. The full-size baseline is a new workload.

| Format | Current NumPy calculation | Blood | OpenCV |
| --- | ---: | ---: | ---: |
| Portrait · 1080 × 1920 | 21.53 s | 8.59 s | 8.51 s |
| Landscape · 1920 × 1080 | 20.43 s | 8.30 s | 8.22 s |
| Portrait · comparison work alone | 12.915 s | 0.304 s | 0.113 s |
| Landscape · comparison work alone | 11.834 s | 0.277 s | 0.088 s |
| Portrait · peak worker memory | 213 MiB | 130 MiB | 131 MiB |
| Landscape · peak worker memory | 214 MiB | 131 MiB | 131 MiB |

The first two rows include opening and decoding both movies, converting the pixels, checking frame timing, comparing pictures and checking audio packets. The separate comparison measurements include the Python bridge and any buffer packing. Medians are calculated independently. The sum of two medians can differ from the median total.

### How much would an ordinary edit gain?

FreeFrame's usual ungraded picture review works at 90 × 160. We decoded the two portrait exports at this size and compared five batches of 75 frames. After one warm-up we timed nine rounds with rotating order.

| Work on the same 375 small pictures | Median time |
| --- | ---: |
| Existing NumPy expression | 68.83 ms |
| Blood | 2.20 ms |
| OpenCV | 1.36 ms |

The two decodes together took 5.01 seconds in one separate run. Blood saved about 67 milliseconds of comparison work. The speed of reading and shrinking the video mattered much more.

## Accuracy

- All 18 full-size runs agreed exactly on every frame score. Both formats changed on the 75 allowed pictures and four more, frames 75 through 78. All 296 pictures from frame 79 to frame 374 matched exactly in decoded BGR.
- The largest unexpected mean differences were 0.9844 in portrait and 2.7699 in landscape, on a 0–255 scale. Compression near the edit boundary is a plausible cause. A changed pixel cannot identify its cause.
- The strict guard correctly rejected the portrait revision with the 75-frame allowance. A separate control allowing 79 frames passed. The test kept the original strict result.
- All three methods also agreed on the smaller pictures. At a threshold of zero they found all four extra frames. At the existing review tolerance of six they flagged none. Choosing an exact check is what revealed these changes.
- Both pairs had 587 matching audio packet payloads and start times. The last packet duration differed by 64 samples at 48 kHz beyond the declared track end. Separate audio decoding gave identical samples. The command reports padding separately.
- Tests include lossless toy movies, unequal lengths, changed timestamps, a single changed byte, different row padding and the maximum difference between black and white 4K pictures. The latter sums to 6,345,216,000, requiring more than 32 bits.

## Method and limits

Each format used three rounds in rotating engine order with a fresh Python worker for every trial. Windows file caches were left alone. The workers ran below normal priority with restricted CPU affinity, a single decoder thread per stream and single-threaded OpenCV. Memory is the worker's peak working set. The reported scan excludes Python process startup. JSON reports include process wall time as a separate field.

| Format and engine | Trial 1 | Trial 2 | Trial 3 |
| --- | ---: | ---: | ---: |
| Portrait NumPy | 20.649 s | 21.807 s | 21.529 s |
| Portrait Blood | 8.565 s | 8.727 s | 8.593 s |
| Portrait OpenCV | 8.532 s | 8.507 s | 8.024 s |
| Landscape NumPy | 20.533 s | 20.428 s | 19.869 s |
| Landscape Blood | 9.375 s | 8.299 s | 8.285 s |
| Landscape OpenCV | 8.658 s | 8.108 s | 8.221 s |

The small total time difference between Blood and OpenCV is within ordinary run-to-run variation. The isolated OpenCV calculation was faster in both formats.

The Windows run used Python 3.11.18, NumPy 2.4.6, OpenCV 5.0.0, PyAV 18.1.0 and Blood 0.0.27 with Zig 0.15.2 compiling and linking the Blood-generated LLVM code. The standard Blood library also passed native checks on Ubuntu 24.04 under WSL with Clang 20.1.2. Linux results are correctness checks only.

The timing covers one film on one machine. No export, grading, creative selection, GPU performance or competing editor was timed. The evidence supports a faster full-size comparison. It gives no basis for claiming faster rendering or a better edit.

**Next experiment.** Measure reuse of already verified, unchanged shots during a one-shot revision. Count avoided decoding, total time to a correct preview, stored bytes and any missed changes. Include transition handles, colour settings, source timestamps and audio boundaries when deciding what can safely be reused.

See [build and comparison commands](README.md). Private footage and machine-specific evidence stay outside Git.
