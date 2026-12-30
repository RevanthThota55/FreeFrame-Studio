# Resolve grading checks

## Before grading

1. Use the connected Resolve tooling or the installed scripting API. Confirm the live application, project, timeline, clip paths and render state. Keep a new project, timeline or local version and the original media. Respect the user's desktop preference. Do not take over the mouse. For a critique, read the saved material first and avoid changing the live project.
2. Probe source tags, camera settings, levels and available color metadata. Verify with a trusted neutral conversion, scopes and real references. Keep an unknown profile labeled unknown. Resolve an ambiguous log or HDR input before judging its contrast. SDR, HLG, PQ and DJI D-Log M need separate input decisions. Inspect different cameras in a common viewing space.
3. For ordinary grading, use one consistent managed or explicit input and output path. Save a neutral anchor, then match exposure and balance by lighting setup. Separate corrective nodes, local shaping, shared look and finishing to allow independent revisions. Plan nodes around the working space and any stock-specific requirements. Avoid a second display transform after a print emulation that already renders to the target.
4. Check a short motion sample in the intended output. Use waveform for light distribution, RGB parade for channel imbalance or clipping, and vectorscope for hue and saturation. Determine what a scope is measuring before applying thresholds. Use the [official training materials](https://www.blackmagicdesign.com/products/davinciresolve/training) and [Color page tool descriptions](https://www.blackmagicdesign.com/products/davinciresolve/color).

## Local safeguards and capability checks

### Command-line audit with davinci-cli 1.0.2 on 30 December 2026

- On this CLI version the CDL dry run returns the request indices before looking up the clip or testing its parameters. A successful dry run is insufficient. Slope, offset and power use three values per setting. Saturation uses one finite nonnegative number, despite the connector's RGB description. Verify against the installed SetCDL example and [ACES colour transform specification](https://docs.acescentral.com/clf/specification/). Confirm colour space and position in the node tree. Verify the actual result on a fresh local version.
- The installed scripting guide exposes grade application from DRX, node labels, LUTs and toggles, versions, CDL, grade copying and frame export. It does not document arbitrary Color page window drawing, qualifier painting or unrestricted manipulation of every slider. Keyframe controls on a timeline item do not imply that a specific colour operation is scriptable. Check the exact target and installed version.
- Prefer [local versions](https://documents.blackmagicdesign.com/UserManuals/DaVinci-Resolve-20-Colorist-Guide.pdf#page=255) for alternatives. [Remote grades](https://documents.blackmagicdesign.com/UserManuals/DaVinci-Resolve-20-Colorist-Guide.pdf#page=260) may affect other instances of the same source. Do not let multiple reviewers edit Resolve concurrently.

### Before relying on an edit

- Consult `C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting\README.txt` and the current tool descriptions. A Resolve feature might need an operator even when the interface can launch tracking. In this connector, Magic Mask v2 requires initial subject clicks on the Color page. Do not claim an automatic subject mask on the strength of a tracking command. Verify the actual matte. Try a supported tracked window, keyed correction or separately tested matte as appropriate.
- After applying a DRX or switching grades, obtain the timeline item and node graph again before reading nodes or changing settings. Old graph handles have caused a crash here. Match node labels in the actual graph. Verify readback, visual effect, media links and included LUTs. Never run an old assembly script against a new project without reviewing its assumptions.
- Check image motion, channel detail, source offsets, first and last frames, clip boundaries, grade transitions, artifacts, orientation, audio and export metadata. Document viewing conditions and outstanding limits. Preserve earlier files. For release packaging, follow `.\AGENTS.md`.
