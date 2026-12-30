# Experiment 04 · OpenCV and NVIDIA acceleration

30 December 2026 · [Roadmap items 87–90 and 97–100](../../docs/ROADMAP.md)

**OpenCV is active for two Studio features on this branch.** GPU processing is optional. It requires a compatible NVIDIA device and driver, a CUDA-enabled PyAV build with device-owned frames and FFmpeg with the existing shot filters. The optional second stage also needs h264_nvenc. No native Blood build is required for either OpenCV default or the GPU tests.

## What Studio now does

- [Picture comparison](RESULTS.md) uses OpenCV to sum absolute byte differences for each aligned BGR frame. The old NumPy implementation handles other supported shapes and types and remains the benchmark control. A real 375-frame comparison reproduced every prior score, including the four changes just outside the opening and the original audio check.
- [Camera preparation](PREPARE.md) uses single-pass OpenCV for eligible fresh UHD shots that produce a 1080 × 1920 portrait. Studio requires 48 fps or above, 1–300 selected frames, aligned metadata and left-sited colour samples. The tested source profiles are limited-range 8-bit Rec.709 and 10-bit HLG. HLG carries a wider range of brightness.
- Existing tracking pictures, interpolated shots, subject boxes, small previews, stacked panels, wide extensions and unsupported sources keep their prior renderer. A failed single-pass attempt can retry through the original path before publication. Studio records the selected camera engine. The fast path does not put its small tracking pictures in the original cache.
- The Studio source map follows FFmpeg's rounded seek clock for Resolve compatibility. On three real clips, fresh and cached preparations matched all 111 selected pictures and crop positions against the older renderer. Cached tracking files remained unchanged. The largest camera time difference from the existing tracking records was 0.3 microseconds. No editor project was opened.

## Two separate comparisons

Each cell is a median in seconds over four alternating runs per method on one Windows machine. The last row sums the three medians. The series ran separately and timed their own CPU controls. Compare within a pair of columns.

| Prepared shot | CPU | NVDEC | CPU in second series | NVDEC + NVENC |
| --- | ---: | ---: | ---: | ---: |
| A · 75 frames, 10-bit HLG, clockwise | 9.045 | 7.038 | 8.469 | 4.768 |
| B · 18 frames, 8-bit Rec.709, upright | 1.547 | 1.014 | 1.421 | 0.719 |
| C · 18 frames, 10-bit HLG, counterclockwise | 3.550 | 1.808 | 3.163 | 1.591 |
| Total from unrounded medians | 14.141 | 9.860 | 13.053 | 7.078 |

**Reading the footage with NVDEC took 30.3% less time overall for these preparations.** The GPU decoder returned CUDA frames with CPU fallback disabled. Only selected frames were copied to system memory. OpenCV tracked movement and cropped the shots. FFmpeg kept the same Lanczos resize, colour conversion and x264 encoder. This works with a CPU-only OpenCV build.

The audit separately decoded 111 full-resolution camera frames on both devices. All sample hashes and original presentation times matched before cropping. Across 24 prepared movies, all 888 output frames matched the corresponding CPU references. Timing and crops matched as well. New footage, codecs and drivers should be checked independently.

**Using NVENC for compression too saved 45.8% in the second series.** Both runs used OpenCV on the CPU. Both encoders produce lossy video. All 444 GPU-encoded pictures differed from their x264 equivalents, with matching frame placement and crops. Keep this mode optional where exact revision checks matter.

### Quality and size of the second series

Each path was compared with the same uncompressed, resized and graded 8-bit YUV 4:2:0 reference. Each output was checked for format, decoded timing and picture identity. Identical repeated pictures were measured once. File sizes below use decimal MB.

| Shot | CPU → GPU size | CPU → GPU brightness PSNR | CPU → GPU overall SSIM |
| --- | ---: | ---: | ---: |
| A | 12.23 → 12.32 MB | 45.10 → 46.48 dB | 0.994741 → 0.994829 |
| B | 2.09 → 1.89 MB | 46.90 → 47.18 dB | 0.992784 → 0.992553 |
| C | 1.63 → 1.98 MB | 48.19 → 50.62 dB | 0.995629 → 0.997001 |

PSNR measures pixel error, here on the brightness plane. SSIM measures structural similarity across all planes. Higher means closer on each measure. The second shot had slightly lower SSIM with NVENC. The third shot grew 21.6%. Together the files grew 1.5%. These figures do not establish visual preference or predict results on other footage.

The CPU setting was libx264 veryfast CRF 12. An initial NVENC test using the separate renderer’s p6 HQ VBR CQ 16 setting produced a 5.57 MB file for A with 41.36 dB brightness PSNR. We tested constant quantizer settings and selected p6 HQ QP 16 on A to bring its size within 1% of x264. The same setting was used on B and C. The opening was also the tuning example. Both encoders used a keyframe interval of 15 and up to two B-frames. These tests do not establish the best possible encoder configuration.

The quality audit explicitly labels the raw reference as limited-range Rec.709. Without these tags FFmpeg changed the comparison, reporting 40.96 dB for the CPU version of B. The corrected 46.90 dB agrees with direct sample calculations. A regression test uses a known brightness offset.

### Scope

The three inputs were 4K HEVC files, one phone recording and two camera exports. These are the same recipes as experiment 03. Timers include reading, tracking, upright cropping, resize, colour, writing a silent portrait MP4 and basic verification. Probing the source, CLI startup and independent quality checks are outside the timers. Full timeline editing, audio, custom creative grades and publishing are separate.

An RTX 5070 with driver 621.47, PyAV 18.1.0, OpenCV 5.0.0 and FFmpeg 9.1 was used. One preparation ran at a time at below-normal priority with two logical processors available to the worker. The OS file cache stayed enabled. A less restricted CPU can narrow the gap. This is a small workload on one PC.

## Repeat locally

Use a compatible 60 fps recording, new output names and a local filesystem supporting hard links. The examples assume PowerShell at the project root and an existing work directory.

~~~powershell
$src = 'C:\Edit\Camera\coast.mov'
$shot = @($src, '--at', '6.156667', '--frames', '75', '--speed', '0.5', '--zoom', '1.08', '--center', '0.5', '0.508')

.\vw.cmd gpu prepare @shot --out 'C:\Edit\Work\decoded.mp4'
.\vw.cmd gpu prepare @shot --nvenc --out 'C:\Edit\Work\compressed.mp4'
.\vw.cmd gpu bench @shot --runs 4 --out 'C:\Edit\Work\decode-test'
.\vw.cmd gpu bench @shot --nvenc --runs 4 --out 'C:\Edit\Work\encode-test'
~~~

The normal benchmark requires identical pictures. With --nvenc the GPU trial checks exact input decoding, rotation, crop and timing. Output pixel differences are recorded separately under exact_outputs and in each audit. A passing structural check is not a quality approval. Review the reported bytes, luma_psnr_db, ssim and the actual clip. The extra quality pass needs temporary space for the uncompressed reference, about 233 MB for 75 frames. GPU commands stop on missing hardware. Studio can still run its OpenCV defaults without CUDA.
