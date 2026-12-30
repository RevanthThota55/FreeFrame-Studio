# Experiment 03 · From a camera file to a prepared portrait shot

30 December 2026 · [Roadmap items 87, 89, 90 and 97](../../docs/ROADMAP.md)

**A fresh edit benefited from decoding the camera video once. OpenCV had the lowest median of the two single-pass versions in each case.** FreeFrame was already competitive when it could reuse saved tracking pictures. [Experiment 04](GPU.md) enabled OpenCV for eligible fresh Studio shots. Cached shots keep the original path.

## What was expensive?

FreeFrame normally decodes a camera file to make small grey pictures. It follows details from picture to picture to steady the crop. Then it decodes the file again to prepare full-quality video.

For 18 frames of the first shot, making the grey pictures took 1.475 s and motion tracking took 0.097 s. A separate decode and frame selection took 1.297 s. Adding rotation, cropping and resizing brought that run to 1.525 s. Adding the complete colour conversion brought it to 2.049 s. These were separate trials with unencoded output discarded. They point to repeated decoding as a useful target for this workload. They do not give exact individual filter costs.

## Measurements

Each entry is the middle time in seconds from three runs. Shorter is better.

| Input and output frame count | Fresh FreeFrame | Cached FreeFrame | Single pass with OpenCV | Single pass with Blood | Blood time saved vs fresh |
| --- | ---: | ---: | ---: | ---: | ---: |
| A · 10-bit HLG, clockwise · 75 | 11.317 | 8.262 | 8.781 | 9.041 | 20.1% |
| B · 8-bit Rec.709, no turn · 18 | 2.228 | 1.379 | 1.372 | 1.444 | 35.2% |
| C · 10-bit HLG, counterclockwise · 18 | 5.148 | 3.100 | 3.205 | 3.407 | 33.8% |

- The three preparations together took 18.69 s for a fresh edit, 12.74 s with cached tracking pictures, 13.36 s with OpenCV and 13.89 s with Blood. These are sums of medians. Blood saved 25.7% against fresh preparation. It took 4.0% longer than OpenCV on this measure.
- Fresh runs rebuilt tracking pictures in new directories. Cached runs reused the first fresh run's grey pictures and timestamps. Tracking itself ran again. Every single-pass run started without prior analysis. Each round rotated which path ran first. Operating system file caches remained in place.
- The camera files were HEVC videos of coastal scenes, one phone recording and two DJI exports. A and B were stored at 3840 × 2160 and C at 2160 × 3840. The test used the source clips before FreeFrame grading. Each output is a silent 1080 × 1920, 30 fps Rec.709 shot at half speed with real frames, 1.08× zoom and a crop centre at 50% across and 50.8% down. The shots contain 111 distinct source selections in total.
- Timings cover preparation through the checked MP4, including reading, tracking, reframing, resizing, colour conversion, encoding and output format checks. The source probe, command startup and independent full decode are outside the timer. The normal renderer also runs its own output probe. Selection of the story, sound, custom creative grading and final delivery are separate.
- The test used Windows, the local FFmpeg 9.1 build, PyAV 18.1.0, OpenCV 5.0.0 and Blood 0.0.27. The test shell ran below normal priority with two logical processors available. Runs can overlap in time range. Three trials on one machine are limited evidence.

### Isolating the language choice

With the first eight selected pictures from each shot already decoded, both croppers wrote to reusable buffers. After two warm-up passes, ten alternating passes measured 80 calls per path per clip. These times include the Python call and packing all three planes for one frame.

| Crop and rotation only | OpenCV median | Blood median |
| --- | ---: | ---: |
| A · large clockwise crop | 2.864 ms | 15.798 ms |
| B · unrotated crop | 0.180 ms | 0.282 ms |
| C · smaller counterclockwise crop | 0.671 ms | 6.358 ms |

The OpenCV control copies straight rows with NumPy when no rotation is needed. It uses OpenCV's native rotation on a cropped region for other angles. The current Blood implementation combines cropping and rotation in a loop over the original planes. OpenCV's rotation was substantially faster here. The comparison applies to these two implementations on this machine.

## Picture checks

All 36 prepared movies matched the first fresh result for their source. All 1,332 output frames were decoded. The checker compares the SHA-256 digest of every decoded YUV picture, the crop size, every crop position and the 30 fps display times. Maximum reported source timestamp difference was 0.001 ms, consistent with rounding in FFmpeg's log. A picture or crop difference fails the benchmark. A source time difference over 0.1 ms also fails.

As an independent check, the unmodified renderer from commit `de7dc67` prepared all three inputs again. FFmpeg's framehash output matched all 111 pictures and their timing against the first OpenCV and Blood runs. The comparison is with the original preparation recipe. It does not establish that a final creative grade or an entire reel is unchanged.

An early prototype dropped the original chroma location when sending raw pixels to FFmpeg. That tag describes where colour samples sit relative to brightness samples. Restoring it fixed the measured colour differences. The final path carries the original range, primaries, transfer function, matrix and chroma location into the shared resize and colour filters.

The small grey tracking pictures from PyAV can differ slightly from the FFmpeg CLI's scaler. All tested final positions matched. Other subjects or motion may lead to different tracking decisions. Recheck the benchmark on each new class of footage.

A separate test using a generated pattern produced a different first frame once with normal encoding. The cause remains unresolved. In 42 immediate follow-up preparations, all 21 normal outputs matched within their group and all 21 lossless outputs matched within theirs. The automated pattern test uses one encoder thread and lossless mode to isolate pixel processing. The camera benchmark retains ordinary encoding and exact decoded checks.

## What runs where

1. PyAV decodes an original once. FreeFrame picks frames by camera presentation time, checks for duplicate selections and rejects a timing error over 24 ms.
2. A small grey picture feeds the existing OpenCV motion tracker. It keeps the prior motion estimate and waits for 16 future frames so the current smoothing calculation is complete. The queue releases batches of eight and checks that earlier crop positions stay fixed.
3. Blood or OpenCV extracts the upright crop directly from each source plane. Blood handles padded rows, all four right-angle orientations, 8-bit pixels and 10-bit samples in 16-bit storage. No full-size rotated copy is needed. For 4:2:0 video, each colour plane has half the width and height of the brightness plane.
4. FFmpeg performs the same Lanczos resize, HDR conversion when needed, grade and H.264 encoding as the normal renderer. The camera decoder, scaler, colour conversion and encoder remain existing native libraries.
5. A temporary output is checked and linked under the new name. Original media and existing outputs are left alone. Full picture comparison is part of the benchmark.

The pending queue holds up to 24 selected pictures. At UHD 10-bit that is about 570 MiB of visible samples. Decoder references, padding, FFmpeg, the tracker and output buffer require more memory. The queue limit covers only the pending pictures.

## Run locally

Only the native Blood engine and the full comparison need [the picture library](README.md#build-the-optional-picture-library). Use an existing output parent and unused names on a local filesystem supporting hard links. The following example uses PowerShell at the project root and a compatible 60 fps recording.

```powershell
$src = 'C:\Edit\Camera\coast.mov'
.\vw.cmd blood prepare $src --at 6.156667 --frames 75 --speed 0.5 --zoom 1.08 --center 0.5 0.508 --out 'C:\Edit\Work\shot.mp4'
.\vw.cmd blood prepbench $src --at 6.156667 --frames 75 --speed 0.5 --zoom 1.08 --center 0.5 0.508 --runs 3 --out 'C:\Edit\Work\trials'
```

- `--at` is the first requested time in camera seconds. The end of the shot must fit in the source. `--turn` adds counterclockwise degrees after the stored display rotation.
- `prepare` defaults to OpenCV. Use `--engine blood` for the experimental cropper or `--engine core` for the original renderer. A missing native build is an error when Blood is requested.
- `prepbench` creates a new directory with four movies per round, receipts and a summary report. A mismatch returns exit code 1. Preparation errors return 2.
- Use one progressive, square-pixel 16:9 or 9:16 video stream with a zero start time, known chroma location, limited range and tagged Rec.709 or HLG 4:2:0. The input ceiling is UHD, the output length is 1–300 frames and the command produces a silent shot. Use the normal editor for frame interpolation, other colour profiles and full edits.
