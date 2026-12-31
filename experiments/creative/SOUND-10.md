# Experiment 10 | Let the location carry the cut

## Plan · 31 December 2026

Test whether a continuous, carefully timed location mix helps a short travel film.
Keep a second copy on the same pictures with the original, level-matched timing
track for a fair comparison. A listener decides which version works better.

1. Check original camera sound for intelligible voices, music, wind and handling noise.
   Save only reviewed ranges in a private profile. Keep the old field mixer and the
   default Studio path unchanged.
2. Keep natural stereo across the picture cuts. Bring the next scene in a little
   early, ease down the ambience before one visible event and place a recorded
   accent against that event. Keep every layer independently editable.
3. Print 48 kHz stereo WAV tracks and a reference mix on the exact 30 fps picture
   clock. Measure loudness, peaks, recombination and decoded export alignment.
4. Test invalid or stale source ranges, abrupt edits, short clips, gain and sync.
   Check a real 20–30 second film. Compare the sound alone and the complete edit
   offline. Keep filenames, methods and layer controls hidden until reveal.

This covers research items 69–74. The trial uses location sound only. Dialogue
and music separation, simulated spatial audio and automatic speech clearance
are outside this test. Keep all recordings, profiles and review files private.

## Tool choice

Director already prints stereo WAV tracks, sums them at unity gain and checks
the delivered waveform. Its field mixer starts with music and shapes short sounds
around shot cues. A continuous camera-only mix needs its own timing decisions
and an explicit list of cleared source intervals.

- Reuse the project FFmpeg path. Its [loudness meter](https://ffmpeg.org/ffmpeg-filters.html#ebur128-1)
  can measure true peak. [Audio crossfades](https://ffmpeg.org/ffmpeg-filters.html#acrossfade)
  support different curves and exact lengths. Use local sample arrays to apply
  the same gain to all tracks and preserve their sum. This costs short extra audio
  decodes and memory, with no new plug-in, account or media upload.
- [Audacity](https://manual.audacityteam.org/man/fade_and_crossfade.html)
  explains the equal-power fade used here between unrelated recordings.
  Matching copies can build up at the midpoint. Listen at every join.
- [Fairlight](https://www.blackmagicdesign.com/products/davinciresolve/fairlight)
  gives an editor clip fades, automation and detailed track processing. Use it
  for manual repair or spatial work. A separate editor session and checks are
  needed. This test compares listening choices inside Studio. It measures no
  speed or quality advantage against those editors.

## Turn it on

In a new Director reel choose **Use only the camera soundscape on export**.
The selected local track sets the storyboard timing. The finished film uses
the reviewed camera sounds. Keep **Field sounds** off. That option has its own
music-led mix. Turn the soundscape off for the original workflow.

The checkbox appears when the private default profile is present. From the
checkout, add `--soundscape` to a normal `vw.cmd film` command for that profile,
or `--soundscape $absoluteJsonPath` for another set of reviewed recordings.
The project saves a copy of the settings. A fresh project picks up later
changes. Playback of a single shot cannot demonstrate the completed mix.

### Make a profile

1. Use the private Visual Library to find camera originals. Listen to each full
   proposed interval, including both channels. Check for voices, music, wind
   overload and handling noise. Only include intervals you have cleared.
   The application cannot determine consent or recognise all background music.
2. Save a private UTF-8 JSON document, using the structure below. Replace each
   example ID with the recording's 64-character `id` from the Visual Library.
   These are full file fingerprints. Short display numbers and arbitrary
   paths are unsuitable. Keep the document with the private project.
3. Use the custom path for a trial. For the Studio default, keep a copy at
   `work/director/soundscape.json` under the checkout. Preserve the previous
   profile before changing defaults.

The example assumes two recordings, a long wind take and a shorter water take.
Use the same water ID for the bridge and the accent only if that recording
contains both sounds and appears in the film. All source times are seconds
from the start of the recording. The end time is exclusive.

```json
{
  "version": 1,
  "terms": ["coast", "sea", "waves"],
  "ambience": [
    {"name": "Wind", "asset": "WIND_ID", "start": 1, "end": 27, "auditioned": true}
  ],
  "bridges": [
    {"name": "Water", "asset": "WATER_ID", "start": 2, "end": 5, "lead_frames": 12, "auditioned": true}
  ],
  "accents": [
    {"name": "Splash", "asset": "WATER_ID", "start": 8.1, "end": 9,
     "hit": 8.41, "picture": 8.38, "space_db": 12, "auditioned": true}
  ]
}
```

- **Ambience** is a continuous stereo bed. List one or more intervals in order.
  Consecutive recordings overlap for one second or half the shorter recording,
  whichever is smaller. For a later start, set the top-level `offset` in seconds.
  Provide enough sound for the full edit and offset, including the overlaps.
  The mixer stops on a shortfall. It never loops or fills from unchecked footage.
- **Bridges** are optional. Each uses the first incoming shot of that same
  recording. A 12-frame lead lets viewers hear the next scene 0.4 seconds before
  seeing it. A tail can last up to 12 frames beyond the outgoing cut. The bed
  dips under the bridge.
- **Accents** are optional. Mark the recorded sound at `hit` and the visible
  action at `picture`. The mixer looks up the nearest prepared camera timestamp,
  including speed changes. It skips a missing action. `space_db` reduces the
  other layers by up to 36 dB just before the sound. Some location tone remains.
  Any interval can use `gain_db` from −12 to +6 for a relative level adjustment.
- **Scene terms** are optional. When present, at least one listed word must
  appear in a shot description or name. This is a basic relevance check.
  It cannot decide whether every shot belongs to the same location.

The mixer rejects labelled edits, changed originals and recordings with multiple
audio streams. It reads the actual stream list and verifies each used file's
fingerprint. This costs a full read of each distinct source. The camera-source
filter relies on file names and descriptions. Listen even when it passes.

## Check a new export

Each active layer is a full-length 24-bit stereo WAV at 48 kHz. Set the files
to start at frame zero and keep their faders at unity to recover the reference.
One picture frame at 30 fps equals 1,600 stereo sample pairs. The mixer uses
a shared gain envelope to control peaks without delaying an individual layer.
The target is −14.3 LUFS, a measure of overall loudness. The delivery check
measures true peak again after AAC encoding. Review `soundscape.json` in
the export for source ranges, actual cuts, skipped cues and levels.

Run the dedicated tests from the checkout with the project interpreter.

```powershell
.\envs\main\Scripts\python.exe -B -m unittest discover -s pipeline -p "test_director_soundscape.py"
```

## Real example · 31 December 2026

The 22-second field test used 660 pictures and three independently editable
tracks. All 1,056,000 stereo sample pairs matched the reference after summing
the stored tracks. Wind and two waves began 15, 13 and 17 frames before their
cuts. The ambience dipped by 13 dB around a water entry. The accent's strongest
sample landed one sample after frame 275 began, about 0.021 ms.

The same-picture control used the exact 660 video packets and a steady shore
track. Both compressed mixes measured −14.4 LUFS. True peaks were −2.4 dBTP
on the control and −2.3 dBTP on the layered version. A separate check measured
43 overlapping one-second windows on each channel of each film, including
the first and last seconds. All measured offsets were zero samples. This
checks export timing against the intended waveform. It cannot establish
whether a viewer prefers the treatment or would move the sound cue.
