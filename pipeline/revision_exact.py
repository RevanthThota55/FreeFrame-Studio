"""Exact whole-shot replacements in a prepared 30 fps portrait master."""

from fractions import Fraction
from itertools import zip_longest
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import av
import numpy as np

import blood_revision as rev
from blood_revision import require


def check_boundaries(plan, master, boundaries):
    """Check actual IDR packets and frame reordering, never just container keyframe flags."""
    rev.inspect_export(plan, master)
    n = plan["frames"]
    with av.open(str(master)) as src:
        for s in src.streams:
            require(s.start_time == 0 and s.duration and s.duration * s.time_base == Fraction(n, 30),
                    f"Inexact {s.type} track clock. Keep this master and use a separate full export.")
        require(src.streams.audio[0].layout.name == "stereo", "Expected a stereo soundtrack")
    packets, extra, delay = rev.video_map(master, n, rev.PythonPlanner())
    starts = {n}
    highest_pts = -1
    for index, (idr, pts) in enumerate(rev.PACKET.iter_unpack(packets)):
        if idr:
            require(index == pts and highest_pts < index, "Picture dependencies cross a keyframe")
            starts.add(index)
        highest_pts = max(highest_pts, pts)
    missing = sorted(set(boundaries) - starts)
    require(not missing, f"No independent picture at frame(s) {missing}. Cannot keep the exact edit range. "
            "Preserve this master. For new films use --independent-cuts before approval.")
    return extra, delay


def _video_frames(source, count):
    """Decode only native, upright 4:2:0 frames on the expected presentation clock."""
    stream = source.streams.video[0]
    stream.thread_count = 1
    require(stream.codec_context.name == "h264" and stream.average_rate == 30 and
            stream.sample_aspect_ratio == 1 and stream.frames == count,
            "Expected a prepared H.264 shot at 30 fps with square pixels and the exact frame count")
    seen = 0
    for i, frame in enumerate(source.decode(stream)):
        require(i < count and not frame.is_corrupt and frame.pts is not None and
                frame.pts * frame.time_base == Fraction(i, 30) and
                frame.duration * frame.time_base == Fraction(1, 30), f"Bad picture clock at frame {i}")
        require((frame.width, frame.height, frame.rotation, frame.format.name) == (1080, 1920, 0, "yuv420p") and
                (frame.color_range, frame.color_primaries, frame.color_trc, frame.colorspace) == (1, 1, 1, 1),
                f"Expected upright 1080 × 1920 limited Rec.709 4:2:0 at frame {i}")
        seen += 1
        yield frame
    require(seen == count, "Incomplete video decode")


def _audio_frames(source, presented):
    stream = source.streams.audio[0]
    stream.thread_count = 1
    count = 0
    for frame in source.decode(stream):
        require(not frame.is_corrupt and frame.pts is not None and
                frame.pts * frame.time_base == Fraction(count, 48000) and
                frame.sample_rate == 48000 and frame.layout.name == "stereo" and frame.samples > 0,
                f"Invalid audio at stereo sample {count}")
        count += frame.samples
        yield frame
    # Decode the entire last AAC block, including any samples past the declared track end.
    require(presented <= count < presented + 1024, "Unexpected decoded audio length")


def _ranges(mask):
    """Compact a true/false frame trace into half-open ranges."""
    edges = np.flatnonzero(np.diff(mask, prepend=False, append=False))
    return edges.reshape(-1, 2).tolist()


def compare_decoded(master, result, frames, allowed):
    """Inspect every displayed Y, Cb and Cr sample plus every stereo sample, including AAC padding."""
    changed = np.zeros(frames, dtype=bool)
    protected = np.ones(frames, dtype=bool)
    for left, right in allowed:
        protected[left:right] = False
    with av.open(str(master)) as a, av.open(str(result)) as b:
        for i, (before, after) in enumerate(zip_longest(_video_frames(a, frames), _video_frames(b, frames))):
            require(before is not None and after is not None, "Picture count changed")
            # PyAV strips line padding. With no target format this retains all three native planes.
            changed[i] = not np.array_equal(before.to_ndarray(), after.to_ndarray())
    samples = 0
    with av.open(str(master)) as a, av.open(str(result)) as b:
        streams = (_audio_frames(s, frames*1600) for s in (a, b))
        for before, after in zip_longest(*streams):
            require(before is not None and after is not None and
                    before.format.name == after.format.name and before.samples == after.samples and
                    before.duration * before.time_base == after.duration * after.time_base and
                    before.to_ndarray().tobytes() == after.to_ndarray().tobytes(),
                    f"Decoded audio differs at block starting at stereo sample {samples}")
            samples += before.samples
    return dict(checked_frames=frames, changed_ranges=_ranges(changed),
                changed_frames=int(changed.sum()), protected_frames=int(protected.sum()),
                outside_ranges=_ranges(changed & protected), outside_frames=int((changed & protected).sum()),
                presented_stereo_samples=frames*1600, decoded_stereo_samples=samples,
                audio_samples_identical=True, timing_identical=True, colour="limited Rec.709 yuv420p")


def _changes(frozen, plan, rows, allowed):
    require(frozen.get("marker_frames") is not None,
            "Missing cue times. Freeze the original approved plan and master again.")
    require(frozen["marker_frames"] == [m["frame"] for m in plan["markers"]], "Locked cue times changed")
    before = frozen["clips"]
    require(len(before) == len(rows), "Cannot add or remove clips in exact mode")
    changes = []
    for old, new in zip(before, rows):
        require(all(old[k] == new[k] for k in ("track", "start", "end")), "Locked timeline cuts changed")
        if old["sha256"] == new["sha256"]:
            continue
        require(new["track"] == "V1", f"Locked sound or graphics changed on {new['track']}")
        changes.append(dict(start=new["start"], end=new["end"], reason="Prepared V1 media changed",
                            before_sha256=old["sha256"], after_sha256=new["sha256"]))
    require(changes, "No media changed. Keep the approved master.")
    require(allowed and all(len(r) == 2 and all(type(x) is int for x in r) for r in allowed),
            "Supply --allow START END for each changed shot")
    actual = [(c["start"], c["end"]) for c in changes]
    require(sorted(tuple(r) for r in allowed) == actual,
            f"Allowed ranges must match the changed whole shots exactly. Detected {actual}.")
    require(sum(r-l for l, r in actual) < plan["frames"], "Every shot changed. Use a separate full export.")
    return changes, actual


def _check_result(decoded, spans):
    require(not decoded["outside_ranges"], f"Protected pictures changed at {decoded['outside_ranges']}")
    for left, right in spans:
        require(any(start < right and end > left for start, end in decoded["changed_ranges"]),
                f"No visible picture change in [{left}, {right}). Check the select and overlays.")


def revise(frozen, plan, output, allowed):
    """Publish only a verified result. A dry run checks eligibility without encoding."""
    started = perf_counter()
    require(frozen["snapshot_id"] == rev.snapshot_id(frozen), "Snapshot has changed")
    require(frozen["schema"] == rev.SCHEMA and frozen["frames"] == plan["frames"],
            "Need a matching approval and unchanged duration")
    master = Path(frozen["master"])
    require(rev.digest(master) == frozen["sha256"], "Approved export has changed")
    rows, inputs = rev.inspect_plan(plan)
    changes, spans = _changes(frozen, plan, rows, allowed)
    cuts = {point for span in spans for point in span}
    params = check_boundaries(plan, master, cuts)
    for clip in plan["clips"]:
        if clip["track"] == "V1" and (clip["start"], clip["end"]) in spans:
            with av.open(clip["file"]) as src:
                require(len(src.streams) == 1 and len(src.streams.video) == 1,
                        "The replacement must be one silent prepared shot")
                for _ in _video_frames(src, clip["end"]-clip["start"]):
                    pass
    n = plan["frames"]
    count = sum(r-l for l, r in spans)
    stats = dict(mode="exact", engine="python", status="planned", master_sha256=frozen["sha256"],
                 frames=n, changes=changes, allowed=spans, to_encode=count, to_copy=n-count,
                 plan_seconds=perf_counter()-started)
    if output is None:
        return stats
    target = Path(output).absolute()
    require(target.suffix.lower() == ".mp4", "Expected an MP4 output")
    if os.path.lexists(target):
        raise FileExistsError(target)
    with TemporaryDirectory(dir=target.parent) as scratch:
        result = Path(scratch)/"result.mp4"
        patches = []
        t = perf_counter()
        for left, right in spans:
            patch = Path(scratch)/f"patch-{left}.mp4"
            rev.encode_window(plan, left, right, patch)
            _, extra, delay = rev.video_map(patch, right-left, rev.PythonPlanner())
            require(params == (extra, delay), "Replacement codec or decoder delay differs from the master")
            patches.append((left, right, patch))
        stats["encode_seconds"] = perf_counter()-t
        t = perf_counter()
        padded = rev.join_ranges(master, patches, result, exact=True)
        if padded:
            # Some AAC tracks keep a full last packet but present only part of it.
            # PyAV can extend that track or shorten the packet. Let FFmpeg copy
            # the original track directly and check both durations afterwards.
            fixed = Path(scratch)/"with-original-audio.mp4"
            rev.run(rev.FF + ["-v", "error", "-xerror", "-i", result, "-i", master,
                              "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", "-movie_timescale", "48000",
                              "-movflags", "+faststart+write_colr", "-n", fixed])
            result = fixed
        stats["join_seconds"] = perf_counter()-t
        t = perf_counter()
        require(check_boundaries(plan, result, cuts) == params, "Output decoder configuration changed")
        audio = rev.verify_ranges(master, patches, result, n)
        require(audio["end_padding"] is None, "AAC packet duration changed")
        decoded = compare_decoded(master, result, n, spans)
        _check_result(decoded, spans)
        require(rev.digest(master) == frozen["sha256"] and all(rev.digest(p) == h for p, h in inputs.items()),
                "Inputs changed during revision")
        stats.update(status="verified", encoded=count, reused=n-count, audio_packets=audio["matched"],
                     copied_padded_audio=bool(padded),
                     decoded=decoded, output_sha256=rev.digest(result), check_seconds=perf_counter()-t)
        os.link(result, target)
    stats["seconds"] = perf_counter()-started
    return stats
