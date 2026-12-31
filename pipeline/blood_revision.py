"""Reuse closed H.264 groups when revising a prepared FreeFrame portrait timeline."""

import argparse
from contextlib import closing
import ctypes as c
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import struct
import statistics
import sys
import tempfile
from time import perf_counter

import av

from blood_picture import LIBRARY
import cinema_timeline as timeline
from cinema_video import FF, COLOR, run


MAX = (1 << 64) - 1
TRACKS = ("V1", "V2", "A1", "A2", "A3")
PACKET = struct.Struct(">BI")
SCHEMA = "freeframe-prepared-30-v1"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def snapshot_id(snapshot):
    data = {k: v for k, v in snapshot.items() if k != "snapshot_id"}
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def inspect_plan(plan):
    """Only accept the flat, baked inputs used by cinema_timeline.render."""
    require(type(plan["frames"]) is int and 0 < plan["frames"] < (1 << 32) - 1, "Invalid frame count")
    tracks = timeline.validate(plan)
    fingerprints = {}
    rows = []
    for track in TRACKS:
        for clip in tracks.get(track, []):
            require(set(clip) == {"file", "track", "start", "end"},
                    "Only prepared clips with baked-in framing and grades are supported")
            source = Path(clip["file"])
            require(source.is_absolute() and source.is_file(), "Need existing absolute media paths")
            if source not in fingerprints:
                fingerprints[source] = digest(source)
            rows.append(dict(track=track, start=clip["start"], end=clip["end"], sha256=fingerprints[source]))
    return rows, fingerprints


def inspect_export(plan, movie):
    streams = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", movie])[0])["streams"]
    timeline.check_render(plan, streams)
    video = streams[0]
    require(video["pix_fmt"] == "yuv420p" and video["color_range"] == "tv"
            and all(video.get(key) == "bt709" for key in ("color_space", "color_transfer", "color_primaries"))
            and video.get("sample_aspect_ratio") == "1:1"
            and not any(s.get("rotation") for s in video.get("side_data_list", [])),
            "Expected upright, square-pixel Rec.709 limited-range 4:2:0")


def freeze(plan, master, delivery=None):
    """Record a trusted approval once. The caller supplies the approved plan/master pairing."""
    master = Path(master).resolve()
    rows, sources = inspect_plan(plan)
    inspect_export(plan, master)
    fingerprint = digest(master)
    if delivery is not None:
        require(delivery["sha256"] == fingerprint and
                all(delivery["assets"].get(str(k)) == v for k, v in sources.items()),
                "Approval receipt does not match the master or its media")
    result = dict(schema=SCHEMA, frames=plan["frames"], master=str(master), sha256=fingerprint, clips=rows,
                  marker_frames=[m["frame"] for m in plan["markers"]])
    return dict(result, snapshot_id=snapshot_id(result))


def records(frames, old, new):
    """Give identical media at identical source offsets the same ID across both edits."""
    ids = {}

    def encode(rows):
        data = bytearray(frames * 20)
        for clip in rows:
            start, end = clip["start"], clip["end"]
            require(0 <= start < end <= frames, "Invalid snapshot range")
            track = TRACKS.index(clip["track"])
            key = clip["sha256"], start
            value = ids.setdefault(key, len(ids) + 1)
            for frame in range(start, end):
                struct.pack_into(">I", data, frame * 20 + 4 * track, value)
        return bytes(data)
    return encode(old), encode(new)


class PythonPlanner:
    """An independent control using the same packets, frame IDs and renderer."""

    @staticmethod
    def idr(data):
        offset, types = 0, set()
        while offset < len(data):
            size = int.from_bytes(data[offset:offset + 4], "big")
            offset += 4
            if size == 0 or offset + size > len(data) or data[offset] >= 128:
                return MAX
            types.add(data[offset] & 31)
            offset += size
        if types - {1, 5, 6, 9, 12} or len(types & {1, 5}) != 1:
            return MAX
        return int(5 in types)

    @staticmethod
    def span(old, new, packets):
        n = len(old) // 20
        if not n or len(old) != n * 20 or len(old) != len(new) or len(packets) != n * 5 or packets[0] != 1:
            return MAX
        first, end = n, 0
        for i in range(n):
            k = i * 20
            if old[k+8:k+20] != new[k+8:k+20]:
                return MAX-1
            if old[k:k+8] != new[k:k+8]:
                first, end = min(first, i), i + 1
        points, high = [n], -1
        for i, (idr, pts) in enumerate(PACKET.iter_unpack(packets)):
            if idr > 1 or pts >= n or (idr and (i != pts or high >= i)):
                return MAX
            if idr:
                points.append(i)
            high = max(high, pts)
        if not end:
            return 0
        return (max(x for x in points if x <= first) << 32) | min(x for x in points if x >= end)


class BloodPlanner:
    def __init__(self, library=LIBRARY):
        self.lib = c.CDLL(str(Path(library).resolve()))
        standard = hasattr(self.lib, "ff_revision_span")
        suffix = "" if standard else "_direct"
        self._idr = getattr(self.lib, "ff_revision_idr" + suffix)
        self._span = getattr(self.lib, "ff_revision_span" + suffix)
        self._idr.argtypes = [c.c_char_p, c.c_size_t]
        self._span.argtypes = self._idr.argtypes * 3
        self._idr.restype = self._span.restype = c.c_uint64
        self.trap = self.lib.blood_last_trap_code if standard else None
        if self.trap:
            self.trap.argtypes = []
            self.trap.restype = c.c_int32

    def checked(self, result):
        if self.trap and self.trap():
            raise RuntimeError("Blood trapped while checking packet boundaries")
        return result

    def idr(self, data):
        return self.checked(self._idr(data, len(data)))

    def span(self, old, new, packets):
        return self.checked(self._span(old, len(old), new, len(new), packets, len(packets)))


def frame_index(ticks, base):
    require(ticks is not None, "Missing picture timestamp")
    frames = ticks * base * 30
    require(frames.denominator == 1, "Video timestamp is off the 30 fps grid")
    return int(frames)


def video_map(path, n, planner):
    """Accept one AVC access unit per frame, continuous DTS and a permutation of PTS."""
    seen = bytearray(n)
    packets = bytearray()
    with av.open(str(path)) as source:
        stream = source.streams.video[0]
        extra = stream.codec_context.extradata
        require(stream.codec_context.name == "h264" and extra and len(extra) >= 5
                and extra[0] == 1 and extra[4] & 3 == 3, "Expected length-prefixed AVC")
        initial = None
        for packet in source.demux(stream):
            if not packet.size:
                continue
            require(not packet.is_corrupt and frame_index(packet.duration, packet.time_base) == 1,
                    "Damaged or nonconstant-rate picture")
            pts = frame_index(packet.pts, packet.time_base)
            dts = frame_index(packet.dts, packet.time_base)
            require(0 <= pts < n and not seen[pts], "Missing or duplicate display time")
            seen[pts] = 1
            if initial is None:
                initial = dts
            require(dts == initial + len(packets)//5, "Discontinuous decode times")
            independent = planner.idr(bytes(packet))
            require(independent == int(packet.is_keyframe), "Unsafe AVC slice or incorrect keyframe flag")
            packets.extend(PACKET.pack(independent, pts))
        require(len(packets) == 5*n and packets[0] == 1, "Invalid frame count or first picture")
        return bytes(packets), extra, initial


def plan_range(frozen, revised, planner):
    require(frozen["snapshot_id"] == snapshot_id(frozen), "Snapshot has changed. Verify the approved inputs again.")
    require(frozen["schema"] == SCHEMA and frozen["frames"] == revised["frames"],
            "Need a matching snapshot and unchanged duration")
    master = Path(frozen["master"])
    require(digest(master) == frozen["sha256"], "Approved export has changed")
    rows, inputs = inspect_plan(revised)
    old, new = records(revised["frames"], frozen["clips"], rows)
    packets, extra, initial = video_map(master, revised["frames"], planner)
    packed = planner.span(old, new, packets)
    require(packed != MAX - 1, "Locked audio inputs changed. Use a full render.")
    require(packed != MAX, "Unsafe packet order or unsupported timeline")
    left, right = packed >> 32, packed & 0xffffffff
    require(0 <= left <= right <= revised["frames"], "Invalid render window")
    # Never accept a span that leaves an actual changed frame outside the replacement.
    require(old[:left*20] == new[:left*20] and old[right*20:] == new[right*20:],
            "Uncovered input change")
    return master, inputs, (left, right), extra, initial


def encode_window(plan, left, right, target):
    """Rebuild only the selected V1 frames and the overlapping portion of every V2 clip."""
    cmd = FF + ["-v", "error", "-xerror"]
    graph, base, overlays = [], [], []
    for track in ("V1", "V2"):
        for clip in plan["clips"]:
            a, b = max(left, clip["start"]), min(right, clip["end"])
            if clip["track"] != track or a >= b:
                continue
            with av.open(clip["file"]) as source:
                stream = source.streams.video[0]
                require([stream.width, stream.height] == plan["size"] and stream.average_rate == plan["fps"]
                        and stream.frames >= b-clip["start"], "Expected prepared full-size 30 fps media")
            index = len(base) + len(overlays)
            cmd += ["-threads", "1", "-i", clip["file"]]
            trim = f"trim=start_frame={a-clip['start']}:end_frame={b-clip['start']}"
            if track == "V1":
                graph.append(f"[{index}:v]{trim},format=yuv420p,setsar=1,settb=1/30,setpts=N[p{index}]")
                base.append(f"[p{index}]")
            else:
                overlays.append((index, trim, a-left, b-left))
    graph.append("".join(base)+f"concat=n={len(base)}:v=1:a=0,settb=1/30,setpts=N[v0]")
    for j, (index, trim, start, end) in enumerate(overlays, 1):
        graph.append(f"[{index}:v]{trim},settb=1/30,setpts=N+{start}[t{j}]")
        graph.append(f"[v{j-1}][t{j}]overlay=eof_action=pass:repeatlast=0:enable='between(n,{start},{end-1})'[v{j}]")
    run(cmd + ["-filter_complex", ";".join(graph), "-map", f"[v{len(overlays)}]", "-frames:v", right-left,
               "-an", "-map_metadata", "-1", "-c:v", "libx264", "-preset", "fast", "-threads", "2",
               "-profile:v", "high", "-level", "4.2", "-pix_fmt", "yuv420p", "-crf", "15",
               "-maxrate", "23M", "-bufsize", "32M", "-g", "30", "-r", "30", "-fps_mode", "cfr",
               *COLOR, "-movflags", "+faststart+write_colr", "-n", target])


def movie_packets(source):
    for p in source.demux():
        if p.size:
            require(not p.is_corrupt and p.pts is not None and p.dts is not None, "Damaged packet")
            yield p


def _replacements(inserts, time_base):
    """Open only one patch at a time. Place its decode and display clocks on the master."""
    for left, right, insert in inserts:
        with av.open(str(insert)) as patch:
            require(len(patch.streams) == 1 and patch.streams.video[0].time_base == time_base,
                    "Packet time bases differ")
            offset = Fraction(left, 30) / time_base
            require(offset.denominator == 1, "Cannot place patch on the master clock")
            count = left
            for packet in movie_packets(patch):
                packet.dts += int(offset)
                packet.pts += int(offset)
                require(count < right and left <= frame_index(packet.pts, time_base) < right,
                        "Patch picture outside its interval")
                yield count, left, right, packet
                count += 1
            require(count == right, "Patch length mismatch")


def join_ranges(master, inserts, destination, *, exact=False):
    """Copy the approved audio and all protected pictures in one pass, including gaps between edits."""
    options = {"movflags": "+faststart+write_colr", "movie_timescale": "48000"}
    padded = False
    with av.open(str(master)) as source, av.open(str(destination), "w", options=options) as out, \
            closing(_replacements(inserts, source.streams.video[0].time_base)) as patches:
        streams = {s.index: out.add_stream_from_template(s) for s in source.streams}
        next_patch = next(patches, None)
        count = 0
        for p in movie_packets(source):
            index = p.stream.index
            replacing = False
            if p.stream.type == "video":
                if next_patch is not None and next_patch[0] == count:
                    _, left, right, new = next_patch
                    require(left <= frame_index(p.pts, p.time_base) < right, "Frame depends on another group")
                    require(new.dts == p.dts and new.duration == p.duration,
                            "Patch clock does not match the approved export")
                    p = new
                    replacing = True
                count += 1
            else:
                require(p.stream.type == "audio" and p.stream.start_time == 0
                        and p.stream.duration is not None, "Unsupported audio stream")
                padded |= p.pts + p.duration > p.stream.duration
                if not exact:
                    p.duration = min(p.duration, p.stream.duration - p.pts)
                require(p.duration > 0, "Invalid audio duration")
            p.stream = streams[index]
            out.mux(p)
            if replacing:
                next_patch = next(patches, None)
        require(next_patch is None, "Patch length mismatch")
    return padded


def join(master, insert, left, right, destination):
    join_ranges(master, [(left, right, insert)], destination)


def verify_ranges(master, inserts, rendered, expected):
    """Read back every compressed packet and verify its origin, display time and decode time."""
    from itertools import zip_longest
    def items(source):
        for p in source.demux(video=0):
            if p.size:
                yield (p.pts*p.time_base, p.dts*p.time_base, p.duration*p.time_base, bytes(p))

    def expected_parts():
        for left, right, path in inserts:
            with av.open(str(path)) as patch:
                delta = Fraction(left, 30)
                count = left
                for part in items(patch):
                    require(count < right, "Long patch")
                    yield count, (part[0]+delta, part[1]+delta, *part[2:])
                    count += 1
                require(count == right, "Short patch")

    with av.open(str(master)) as a, av.open(str(rendered)) as b, closing(expected_parts()) as parts:
        part = next(parts, None)
        count = 0
        for i, (original, actual) in enumerate(zip_longest(items(a), items(b))):
            require(original is not None and actual is not None, "Output frame count differs")
            if part is not None and i == part[0]:
                original = part[1]
                part = next(parts, None)
            require(actual == original, f"Wrong picture packet at decode index {i}")
            count += 1
        require(count == expected and part is None, "Incomplete packet check")
    from blood_picture import audio_packets
    audio = audio_packets(master, rendered)
    require(audio["passed"], "Audio packet bytes or timing changed")
    return audio


def verify_packets(master, insert, rendered, left, right, expected):
    return verify_ranges(master, [(left, right, insert)], rendered, expected)


def revise(frozen, plan, output, engine="blood"):
    started = perf_counter()
    require(engine in ("blood", "python"), "Unknown planner")
    planner = BloodPlanner() if engine == "blood" else PythonPlanner()
    master, inputs, (left, right), extra, initial = plan_range(frozen, plan, planner)
    n = plan["frames"]
    stats = dict(engine=engine, start=left, end=right, encoded=right-left, reused=n-(right-left),
                 frames=n, plan_seconds=perf_counter()-started)
    if output is None:
        return stats
    target = Path(output).resolve()
    require(target.suffix.lower() == ".mp4", "Expected an MP4 output")
    if target.exists():
        raise FileExistsError(target)
    require(left < right, "No media changed. Reuse the approved master.")
    require(right-left < n, "All groups are affected. Use a full render.")
    with tempfile.TemporaryDirectory(dir=target.parent) as scratch:
        patch, result = Path(scratch)/"patch.mp4", Path(scratch)/"result.mp4"
        t = perf_counter()
        encode_window(plan, left, right, patch)
        stats["encode_seconds"] = perf_counter()-t
        t = perf_counter()
        _, params, clock = video_map(patch, right-left, planner)
        require((extra, initial) == (params, clock), "Codec parameters or decode delay changed. Use a full render.")
        join(master, patch, left, right, result)
        stats["join_seconds"] = perf_counter()-t
        t = perf_counter()
        inspect_export(plan, result)
        stats["audio"] = verify_packets(master, patch, result, left, right, n)
        require(digest(master) == frozen["sha256"] and all(digest(p) == h for p, h in inputs.items()),
                "Inputs changed while rendering")
        stats["check_seconds"] = perf_counter()-t
        os.link(result, target)  # Publish atomically on the same filesystem. Never overwrite an existing file.
    stats["seconds"] = perf_counter()-started
    return stats


def stream_ids(path):
    """Compare compressed payloads and clocks independently of container metadata."""
    hashes = {name: hashlib.sha256() for name in ("video", "audio")}
    with av.open(str(path)) as source:
        for s in source.streams:
            hashes[s.type].update(s.codec_context.extradata or b"")
        for p in movie_packets(source):
            h = hashes[p.stream.type]
            h.update(struct.pack(">qqqqqQ", p.pts, p.dts, p.duration,
                                 p.time_base.numerator, p.time_base.denominator, p.size))
            h.update(bytes(p))
    return {name: h.hexdigest() for name, h in hashes.items()}


def benchmark(frozen, plan, folder, rounds=3, reference=None):
    """Time rendering, including the normal checks for each path. Audit each result separately."""
    require(1 <= rounds <= 10, "Use 1 to 10 rounds")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    order = ["full", "python", "blood"]
    examples = {}
    stats = []
    approved = stream_ids(reference) if reference else None
    for trial in range(rounds):
        for engine in order:
            out = folder / f"{trial+1}-{engine}.mp4"
            if engine == "full":
                from contextlib import redirect_stdout
                started = perf_counter()
                with redirect_stdout(sys.stderr):
                    timeline.render(plan, out)
                row = dict(engine=engine, seconds=perf_counter()-started,
                           encoded=plan["frames"], reused=0)
            else:
                row = revise(frozen, plan, out, engine)
            inspect_export(plan, out)
            actual = stream_ids(out)
            group = "full" if engine == "full" else "incremental"
            # Encoders can produce different bytes on independent runs. Record those
            # differences explicitly. revise() still checks every copied packet.
            first = examples.setdefault(group, actual)
            row["repeat_match"] = {k: v == first[k] for k, v in actual.items()}
            if approved:
                row["reference_match"] = {k: v == approved[k] for k, v in actual.items()}
            row.update(trial=trial+1, bytes=out.stat().st_size)
            stats.append(row)
            with out.with_suffix(".json").open("x", encoding="utf-8") as f:
                json.dump(row, f, indent=2)
            print(f"Round {trial+1} {engine} {row['seconds']:.3f}s", file=sys.stderr, flush=True)
        order = order[1:] + order[:1]
    medians = {e: statistics.median(r["seconds"] for r in stats if r["engine"] == e) for e in order}
    report = dict(rounds=rounds, median_seconds=medians,
                  incremental_streams_identical=all(all(r["repeat_match"].values())
                                                    for r in stats if r["engine"] != "full"),
                  full_streams_identical=all(all(r["repeat_match"].values())
                                            for r in stats if r["engine"] == "full") if rounds > 1 else None,
                  trials=stats)
    with (folder/"report.json").open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    return report


def main(argv):
    command = argv[0]
    parser = argparse.ArgumentParser(prog="vw blood " + command, description=__doc__)
    if command == "freeze":
        parser.add_argument("plan", type=Path, help="Approved prepared portrait timeline")
        parser.add_argument("master", type=Path, help="Trusted original export of this exact plan")
        parser.add_argument("--delivery", type=Path, help="Verify the master and inputs against a delivery receipt")
        parser.add_argument("--out", type=Path, required=True, help="New local snapshot JSON")
    else:
        parser.add_argument("snapshot", type=Path)
        parser.add_argument("plan", type=Path, help="Revised prepared timeline")
        if command == "revise":
            parser.add_argument("--engine", choices=["python", "blood"],
                                help="Regular revisions default to Blood. Exact mode uses Python.")
            parser.add_argument("--exact", action="store_true",
                                help="Replace only allowed V1 shots and verify every protected picture and sound sample")
            parser.add_argument("--allow", nargs=2, action="append", type=int, metavar=("START", "END"),
                                help="Exact edit range in frames, end excluded. Repeat once per changed V1 shot.")
            parser.add_argument("--report", type=Path, help="New JSON file with the exact plan, result or refusal")
            dest = parser.add_mutually_exclusive_group(required=True)
            dest.add_argument("--out", type=Path, help="New MP4 in an existing directory")
            dest.add_argument("--plan-only", action="store_true", help="Report the work without writing a movie")
        else:
            parser.add_argument("--out", type=Path, required=True, help="New benchmark directory")
            parser.add_argument("--runs", type=int, choices=range(1, 11), default=3)
            parser.add_argument("--reference", type=Path, help="Optional approved revised movie for packet comparison")
    args = parser.parse_args(argv[1:])
    receipt = None
    if command == "revise":
        if args.exact:
            if not args.allow or args.engine == "blood":
                parser.error("Exact mode requires --allow START END and uses the Python planner")
            if args.report and args.out and args.report.resolve() == args.out.resolve():
                parser.error("The report must be separate from the movie")
        elif args.allow or args.report:
            parser.error("--allow and --report require --exact")
    try:
        if command == "revise" and args.report:
            receipt = args.report.open("x", encoding="utf-8")
        plan = read(args.plan)
        if command == "freeze":
            snapshot = freeze(plan, args.master, read(args.delivery) if args.delivery else None)
            with args.out.open("x", encoding="utf-8") as f:
                json.dump(snapshot, f, indent=2)
            result = dict(frames=plan["frames"], clips=len(snapshot["clips"]), snapshot=str(args.out))
        elif command == "revise" and args.exact:
            import revision_exact
            result = revision_exact.revise(read(args.snapshot), plan, args.out, args.allow)
        elif command == "revise":
            result = revise(read(args.snapshot), plan, args.out, args.engine or "blood")
        else:
            result = benchmark(read(args.snapshot), plan, args.out, args.runs, args.reference)
        if receipt:
            json.dump(result, receipt, indent=2)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, RuntimeError, KeyError, AttributeError, IndexError, TypeError) as exc:
        if receipt and not receipt.tell():
            json.dump(dict(mode="exact", status="refused", allowed=args.allow, reason=str(exc)), receipt, indent=2)
        parser.exit(2, f"Revision failed. {exc}\n")
    finally:
        if receipt:
            receipt.close()
