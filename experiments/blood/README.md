# Blood experiments for FreeFrame

Start from the `blood` branch. The editor keeps its existing rendering path. Only the optional `vw.cmd blood` command runs Blood. It uses generated numbers and a tiny colour table. It does not open footage or an editor.

## What the checks prove

| Check | Expected result |
| --- | --- |
| Frame timing at 60000/1001 frames per second | At 1,001 seconds the frame index is 60,000. One nanosecond earlier it is 59,999. Counting starts at zero. |
| A 2 × 2 × 2 colour lookup table | For the red, green and blue values (0.25, 0.50, 0.75), both trilinear and tetrahedral sampling return (0.75, 0.50, 0.25). |

These tests cover two calculations. They do not measure video export speed, GPU use, variable frame rate handling or the quality of a finished grade. Keep camera timestamps for variable frame rate clips.

## Run locally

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
