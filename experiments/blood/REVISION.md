# Experiment 02 · Render only the changed part

This experiment covers [roadmap item 92](../../docs/ROADMAP.md). It is a separate command on the Blood branch. Regular Studio exports still use the full renderer.

## 30 December 2026 · Results

**Decision. Keep partial rendering. Use Python as the simpler implementation for this workload.** Blood is available as the experimental planner. The difference between the two planners was too small to give Blood a time advantage on the complete export.

The test changed the opening of a previously approved 12.5-second, 1080 × 1920, 30 fps film. It had five prepared shots, four light overlays and three sound tracks. The original 75-frame opening ended during a light overlay. The next independently decodable picture was frame 79. The new renderer recomposed 79 frames and copied 296 original video packets and 587 audio packets. The safe boundary came from the actual movie.

| Method | First run | Second | Third | Median |
| --- | ---: | ---: | ---: | ---: |
| Normal full render | 29.757 s | 29.933 s | 29.670 s | 29.757 s |
| Same partial render with Python decisions | 6.993 s | 6.981 s | 6.881 s | 6.981 s |
| Same partial render with Blood decisions | 6.968 s | 7.109 s | 7.028 s | 7.028 s |

Partial rendering with Blood saved 22.73 seconds, or 76.4% of the full render time. The Python version's median was 48 milliseconds lower. The trial ranges overlap. A previous film-specific Python script already used this technique with hard-coded cut points. Here both planners determined the span automatically.

### Where the time went

- In a preliminary profile, the ordinary export took 34.91 s. Composing the same video to a null sink took 6.68 s. Mixing and encoding the audio alone took 0.26 s. These separate timings point to video encoding as the main cost here. They cannot be subtracted to give an exact encoder measurement.
- In the Blood path, median input checks and planning took 0.164 s, encoding 6.413 s, joining 0.106 s and verification 0.338 s. Separate medians can sum to a different total.
- A separate in-memory test fed all 375 compressed packets and prebuilt frame IDs to each planner. It timed packet inspection and span selection with Python call overhead. After two warm-ups and 30 alternating measurements per planner, Blood took 0.207 ms and Python took 0.517 ms. The difference was only 0.31 milliseconds per revision.

### Quality and repeatability

- All six partial results matched the approved revised export's compressed video and audio payloads, timing and codec configuration. The verifier compared the streams independently of file metadata. A separate full decode of one Blood result matched all 375 YUV pictures and both sound channels sample for sample.
- Relative to the earlier approved version, four frames beyond the requested cut were recompressed. The retained 296 pictures remained identical. The original final AAC packet listed 64 samples past the audio track end. The new file uses the declared track end, as the approved revision did.
- An initial trial stopped because repeated full exports did not have identical compressed video. The benchmark now records repeatability separately from successful rendering. All nine timings above come from a new complete run with the same settings. Packet verification for every partial output stayed mandatory.
- The three full re-encodes differed from the approved revision on 267, 270 and 271 decoded pictures. The largest average absolute error on any frame was 1.35 per 8-bit YUV sample. The decoded audio also had small differences. These numbers do not establish a visible or audible quality change.

This measures rendering a revision from prepared material on one Windows machine with two logical processors available to the worker and below-normal priority. No caches were flushed. Capture, transcription, creative choices, original camera preparation, independent review and native editor exports were outside the timer. No claim about an entire editing session or a different computer follows from this result.

## What runs where

- Python loads the prepared timeline. It verifies input file contents with SHA-256 and assigns the same ID to equivalent media at the same source offset. Moving an identical file does not invalidate a shot.
- Blood reads length-prefixed H.264 video packets and identifies independent pictures. It compares input IDs for the main picture, overlays and three audio tracks on every frame. It finds one continuous range covering the edits, extends it to independent picture boundaries and rejects unsafe frame reordering or changed sound.
- FFmpeg composes and encodes the replacement range. PyAV copies the untouched video packets and original audio into a new MP4. Neither the H.264 encoder nor FFmpeg has been rewritten.
- The verifier checks the codec settings and compares every output video packet with its intended source. It checks times and audio payloads, validates the export and rechecks input files. A failed verification leaves the destination unpublished.

The Python control implements the same decision using Python loops. It shares the renderer, file checks and packet assembly with the native version. This separates the effect of changing the algorithm from the effect of changing languages.

## Use a trusted project

Use prepared portrait exports with a matched timeline and master. An approval snapshot is a record of a pairing you trust. The software cannot infer which timeline produced a supplied movie. An optional delivery receipt checks the master and media hashes when supplied. Keep snapshots private. They contain the master path.

Only the native planner and the full benchmark need the [picture library](README.md#build-the-optional-picture-library). These examples use the recommended Python planner. Use PowerShell at the project root with your actual absolute paths, an existing work directory and unused output names. Inspect the planned range before running the last command.

```powershell
$old = 'C:\Edit\approved\Timeline.json'
$master = 'C:\Edit\approved\movie.mp4'
$new = 'C:\Edit\revision\Timeline.json'
$snapshot = 'C:\Edit\work\approved.json'

.\vw.cmd blood freeze $old $master --out $snapshot
.\vw.cmd blood revise $snapshot $new --engine python --plan-only
.\vw.cmd blood revise $snapshot $new --engine python --out 'C:\Edit\work\new-movie.mp4'
```

To audit an approved delivery, add `--delivery` and the path to its original JSON receipt at the freeze step. Without an explicit engine, `revise` requests Blood and stops if it cannot load the native library. Check the result with [the original change allowance](README.md#did-anything-outside-the-new-shot-change). A successful packet audit can still leave changed pixels beyond the requested cut.

### Limits

- The original FreeFrame cinema workflow supplies 30 fps, 1080 × 1920 square-pixel Rec.709 limited-range H.264 with a single 48 kHz stereo AAC track. The experiment requires matching settings and continuous timestamps. It handles prepared full-size clips on V1 and V2. Bake speed, colour, framing and effects into the inputs first.
- Keep the same duration and audio inputs. A changed audio file, incompatible encoder settings, unsupported packet structure or plan requiring the whole movie needs a full render. An unchanged edit needs no new movie.
- An IDR is a picture that starts decoding independently. A cut between IDRs can require a few neighbouring frames to be re-encoded. A distant second edit expands the single continuous window. Multiple disjoint windows are a future improvement.
- Start frames are included. End frames are excluded. Read the planned span before rendering. The command conserves packets outside that span. It cannot guarantee that each recompressed transition pixel is identical to the old version.
- The output directory must support local hard links. A temporary output is verified before it is linked under the requested name. Existing files are never overwritten.
- The packet audit protects placement and identity. Review the new picture and effect boundaries in motion before a real delivery.

## Repeat the comparison

```powershell
.\vw.cmd blood rebench $snapshot $new --runs 3 --out 'C:\Edit\work\trials'
```

Use `--reference` with the path to a separately approved revised MP4 to check stream equality. The benchmark rotates full export, Python reuse and Blood reuse. Its output directory must be new. Each round creates three movies with timing reports. Allow space for all outputs.

The benchmark includes each path's built-in verification. Initial snapshot creation, Python startup and extra cross-run checks are outside the timers. A full export re-encodes audio and video. Its compressed packets can vary from the reference or other runs. Inspect the per-stream match fields in the report and review decoded frames separately. The partial renderer always verifies the untouched packets before publishing its result.
