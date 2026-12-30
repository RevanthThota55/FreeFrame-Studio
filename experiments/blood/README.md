# Blood experiments for FreeFrame

Start from the `blood` branch. Studio uses OpenCV for aligned picture checks and eligible
fresh 4K portrait shots. [GPU acceleration](GPU.md) is available separately for testing.
The plain `vw.cmd blood` command uses generated numbers and a tiny colour table.
The optional `compare` and `bench` commands read two local exports. Neither changes the inputs.

The [partial render experiment](REVISION.md) adds `freeze`, `revise` and `rebench`.
For eligible revisions use `revise --engine python`. Without that flag it uses the native Blood planner.
See [FreeFrame performance](../../.agents/skills/freeframe-performance/SKILL.md) for when to use each method.

The [4K camera experiment](PREPARE.md) adds `prepare` and `prepbench`. It compares
FreeFrame with and without existing tracking pictures to single-pass OpenCV and Blood paths.
OpenCV is the default for `prepare`. Rebuild the picture library before using the native
Blood engine or the three-engine benchmarks.

## Did anything outside the new shot change?

Read the [measured results and limitations](RESULTS.md). The checker compares two exports on the same clock. Frame numbers start at zero. An allowed interval includes its start and excludes its end.

Run these examples from the checkout root in PowerShell. Replace the example paths with two local movies. The OpenCV and core modes work without a Blood build.

```powershell
$a = 'C:\Videos\before.mp4'
$b = 'C:\Videos\after.mp4'
.\vw.cmd blood compare $a $b --engine opencv --allow 0 75 --lock-audio
.\vw.cmd blood compare $a $b --engine blood --allow 0 75 --lock-audio --out .\work\new-report.json
.\vw.cmd blood bench $a $b --allow 0 75 --lock-audio --runs 3 --out .\work\new-timings.json
```

- `compare` defaults to OpenCV. Without `--allow`, every frame is locked. A successful result means the locked pictures met the threshold. It cannot tell whether the requested new shot was the right one.
- The default threshold is zero. Any changed decoded 8-bit colour channel counts. `--threshold 6` permits a mean absolute difference of six per frame. A lossy re-encode can change the pixels in a visually identical shot. Examine flagged frames before declaring a creative mistake.
- `--proxy` checks 90 × 160 samples. Scaling and conversion to 8-bit BGR can lose detail. Even full-size BGR equality cannot prove that two HDR originals, high-bit-depth pixels, metadata or compressed files are identical.
- Both movies need one aligned video track. The checker compares frame timestamps, durations, stored sizes, rotations, pixel aspects, pixel formats, colour matrices and ranges. It rejects unequal lengths and unreliable timing. It never stretches a movie to force a match.
- `--lock-audio` additionally requires one audio track. It compares packet payloads, timestamps and basic codec settings. Different final packet padding beyond the shared track end is reported separately. Re-encoding audio can change the packets even if the mix sounds the same. Omit this option for silent inputs.
- `compare` returns 0 for a match, 1 for unexpected changes and 2 when verification cannot be completed. `bench` succeeds when every engine agrees on all scores and timing checks, even if all detect a locked edit violation. Read `passed` in the JSON for the actual verdict. Reports include per-frame scores and require an unused filename.

### Build the optional picture library

Use Blood 0.0.27. The picture package is self-contained. It uses the compiler distribution's standard library. The separate timing and colour examples below also require the upstream Git checkout.

On Windows x86-64-v3 the project can use the compiler and linker in Zig 0.15.2 without a global SDK installation. Use the project Python.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD 'work\blood\uv'
uv pip install --python .\envs\main\Scripts\python.exe --only-binary :all: --target .\envs\blood-native-tools --no-deps ziglang==0.15.2
.\envs\main\Scripts\python.exe -B .\experiments\blood\build_picture.py
.\envs\main\Scripts\python.exe -B -m unittest discover -s pipeline -p 'test_blood*.py'
```

The script runs Blood check, VM tests and lint. Its Windows path builds a scratch copy with signal-safe C entry points, asks Blood for LLVM intermediate code and links the generated functions into a local DLL. No image arithmetic is implemented in Zig. The wrapper requires valid buffers and lengths. This is an experimental build route pinned to the current compiler layout.

With a standard Windows Blood toolchain, add `--standard` to build a normal shared library. On Linux the script uses the standard shared-library build by default. Supply `--compiler` if the executable is elsewhere. The Python wrapper checks Blood's runtime trap status on that path. The build probes the library in a separate process before replacing the local copy. Only use trusted local executables and libraries.

Both libraries live under ignored `work/blood/picture`. Running the benchmark requires a matching native library. A missing library is an error. The command never substitutes another engine.

## What the two original checks prove

| Check | Expected result |
| --- | --- |
| Frame timing at 60000/1001 frames per second | At 1,001 seconds the frame index is 60,000. One nanosecond earlier it is 59,999. Counting starts at zero. |
| A 2 × 2 × 2 colour lookup table | For the red, green and blue values (0.25, 0.50, 0.75), both trilinear and tetrahedral sampling return (0.75, 0.50, 0.25). |

These tests cover two calculations. They do not measure video export speed, GPU use, variable frame rate handling or the quality of a finished grade. Keep camera timestamps for variable frame rate clips.

## Run the original timing and colour examples

Use Git, the project Python and the [Blood 0.0.27 release](https://github.com/anomalyco/blood/releases/tag/v0.0.27). The compiler is pre-alpha. Extract the complete compiler distribution under `envs/blood-0.0.27` in the project, keeping its `bin` and `share` folders together.

For a fresh checkout only, fetch the [pinned source revision](https://github.com/anomalyco/blood/tree/1040d0f8c26e9f0783842ace4a436ffaced83796) from the project root in PowerShell.

```powershell
$repo = '.\work\_research\repos\anomalyco_blood'
git init $repo
git -C $repo fetch --depth=1 https://github.com/anomalyco/blood.git 1040d0f8c26e9f0783842ace4a436ffaced83796
git -C $repo checkout --detach FETCH_HEAD
```

If you already have that revision locally, skip those commands. The runner uses Git to read only the standard library, timeline and colour packages at that revision. Changes in the upstream working tree cannot affect the tests.

```powershell
.\vw.cmd blood
```

For other locations, pass `--source` with the absolute path of the Git repository and `--compiler` with the full executable path. The standalone entry point is `.\envs\main\Scripts\python.exe .\pipeline\blood_check.py`.

The runner uses one worker and a cache in the system temporary directory. It runs the compiler check, both tests in the virtual machine, then lint. A failed step returns a nonzero exit code. Temporary source copies are cleaned up. Running the checks needs no native build toolchain or internet connection once the prerequisites are present.

## Keep the core safe

- Continue experiments on `blood`. The core checkpoint is [v0.2.0](https://github.com/RevanthThota55/FreeFrame-Studio/tree/v0.2.0).
- Save changes in a commit or stash before switching. Use `git switch main` to return to core and `git switch blood` to resume.
- Before changing rendering, compare the same clip and settings on both paths. Verify output frames, timestamps, audio sync, and colour first. Measure cold and repeat runs separately.
