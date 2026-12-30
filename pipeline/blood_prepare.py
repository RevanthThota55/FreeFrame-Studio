"""Bounded single-pass OpenCV camera preparation with optional Blood comparison."""
import argparse
from collections import deque
from contextlib import closing
import ctypes as ct
from fractions import Fraction
import hashlib
from itertools import chain
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
from time import perf_counter

import av
from av.video.reformatter import VideoReformatter, Interpolation
import cv2
import numpy as np

from blood_picture import LIBRARY
import cinema_video as cv


# A crop is final once the smoothing kernel can see its entire right side.
LOOKAHEAD = math.ceil(3 * cv.SMOOTH_SIGMA)
BATCH = 8
MAX_FRAMES = 300
ENGINES = ("core", "opencv", "blood")
PROFILES = {
    # Primaries, transfer and matrix in AVFrame numeric and ffprobe text form.
    "HLG": ((9, 18, 9), ("bt2020", "arib-std-b67", "bt2020nc")),
    "Rec.709": ((1, 1, 1), ("bt709", "bt709", "bt709")),
}


def source_color(info):
    tags = tuple(info.get(k) for k in ("color_primaries", "color_transfer", "color_space"))
    for name, (_, fields) in PROFILES.items():
        if (fields == tags and info.get("color_range") == "tv"
                and info.get("pix_fmt") in ("yuv420p", "yuv420p10le")
                and info.get("chroma_location") in ("left", "center", "topleft", "top", "bottomleft", "bottom")):
            return name
    raise ValueError("Need tagged, limited-range 4:2:0 Rec.709 or HLG with known chroma location")


def metadata(path):
    return json.loads(cv.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", path])[0])["streams"]


def probe(path, turn=0):
    path = Path(path).resolve(strict=True)
    streams = [s for s in metadata(path) if s["codec_type"] == "video"]
    if len(streams) != 1:
        raise ValueError("Expected one camera video track")
    info = streams[0]
    rotation = next((m["rotation"] for m in info.get("side_data_list", []) if "rotation" in m), 0)
    w, h = info["width"], info["height"]
    if (min(w, h) <= 0 or max(w, h) > 3840 or w*h > 3840*2160 or w % 2 or h % 2
            or min(abs(w/h - aspect) for aspect in (16/9, 9/16)) > .02
            or rotation % 90 or turn % 90 or float(info.get("start_time", -1)) != 0
            or info.get("field_order") not in (None, "unknown", "progressive")
            or info.get("sample_aspect_ratio") not in (None, "1:1")):
        raise ValueError("Expected a zero-start, progressive 16:9 or 9:16 camera file up to UHD")
    return dict(paths=[str(path)], width=w, height=h, duration=float(info["duration"]),
                rotation=rotation, turn=turn, pix_fmt=info["pix_fmt"], transfer=source_color(info),
                chroma=info["chroma_location"], num=0, id=None)


def select(decoded, goal):
    """Select nearest real presentation times with one frame of lookahead."""
    previous = current = None
    last = -math.inf
    for target in goal:
        while current is None or current[0] < target:
            candidate = next(decoded, None)
            if candidate is None:
                break
            if not math.isfinite(candidate[0]) or (current and candidate[0] <= current[0]):
                raise ValueError("Missing or non-increasing camera times")
            previous, current = current, candidate
        if current is None:
            raise ValueError("No camera frames")
        use = previous if previous and abs(target - previous[0]) <= abs(target - current[0]) else current
        if use[0] <= last or abs(target - use[0]) > .024:
            raise ValueError("No unique camera frame within 24 ms of the requested time")
        last = use[0]
        yield use


def check_frame(row, frame, fmt):
    if ((frame.width, frame.height, frame.format.name) != (row["width"], row["height"], fmt)
            or frame.interlaced_frame or frame.color_range != 1
            or (frame.color_primaries, frame.color_trc, frame.colorspace) != PROFILES[row["transfer"]][0]):
        raise ValueError("Camera resolution, scan, format or colour profile changed")


def camera(row, goal, *, hwaccel=None):
    begin = max(0, goal[0] - .07)
    with av.open(row["paths"][0], **({"hwaccel": hwaccel} if hwaccel is not None else {})) as source:
        stream = source.streams.video[0]
        stream.thread_count = 2
        source.seek(int(begin / stream.time_base), stream=stream)
        for frame in source.decode(stream):
            if frame.pts is None or frame.is_corrupt:
                raise ValueError("Damaged camera frame or missing timestamp")
            if hwaccel is not None and (not stream.codec_context.is_hwaccel or frame.format.name != "cuda"):
                raise RuntimeError("NVDEC did not return a CUDA frame. Refusing a CPU fallback.")
            if frame.time < begin:
                continue
            check_frame(row, frame, "cuda" if hwaccel is not None else row["pix_fmt"])
            yield frame.time, frame


def studio_camera(row, goal):
    """Use Studio's FFmpeg proxy clock for frame selection and the Resolve source map."""
    begin = cv.proxy_start(goal)
    start = Fraction(round(begin * 1_000_000), 1_000_000)
    with closing(camera(row, goal)) as frames:
        for _, frame in frames:
            # FFmpeg subtracts the seek time in stream ticks, rounding half up.
            offset = int(start / frame.time_base + Fraction(1, 2))
            seconds = (frame.pts - offset) * float(frame.time_base)
            # Match showinfo's six decimals and six significant digits below 1 s.
            relative = float(format(seconds, ".6g" if seconds < 1 else ".6f"))
            yield begin + relative, frame


class Tracker:
    """Preserve the original optical flow history while discarding old pictures."""
    def __init__(self, row, shot):
        self.row, self.shot = row, shot
        self.last = None
        self.motion, self.counts = [np.zeros(2)], []

    def push(self, proxy):
        if self.last is not None:
            path, counts = cv.track(np.stack((self.last, proxy)), self.shot.get("box"), initial=self.motion[-1])
            self.motion.append(path[-1])
            self.counts.extend(counts)
        self.last = proxy

    def plan(self):
        return cv.framing(self.row, self.shot, self.last[None],
                          tracking=(np.array(self.motion), self.counts))


class Cropper:
    """Read a camera plane once into a reusable, tightly packed encoder buffer."""
    def __init__(self, engine):
        self.native = {}
        if engine == "opencv":
            return
        if engine != "blood":
            raise ValueError("Unknown crop engine")
        lib = ct.CDLL(str(LIBRARY.resolve()))
        suffix = "" if hasattr(lib, "ff_crop8") else "_direct"
        self.trap = None if suffix else lib.blood_last_trap_code
        if self.trap:
            self.trap.argtypes, self.trap.restype = [], ct.c_int32
        for size, name in ((1, "ff_crop8"), (2, "ff_crop16")):
            fn = getattr(lib, name + suffix)
            fn.argtypes = [ct.c_void_p, ct.c_size_t] * 2 + [ct.c_uint64] * 8
            fn.restype = ct.c_uint64
            self.native[size] = fn

    def plane(self, src, w, turn, x, y, dst):
        h, stride = src.shape
        dh, dw = dst.shape
        if (src.dtype not in (np.uint8, np.uint16) or src.dtype != dst.dtype
                or not src.flags.c_contiguous or not dst.flags.c_contiguous or not dst.flags.writeable
                or not src.flags.aligned or not dst.flags.aligned or np.shares_memory(src, dst)
                or not 0 < w <= stride or turn not in range(4) or x < 0 or y < 0 or min(dh, dw) == 0
                or x + dw > (h if turn % 2 else w) or y + dh > (w if turn % 2 else h)):
            raise ValueError("Invalid camera plane or crop")
        if self.native:
            size = self.native[src.itemsize](src.ctypes.data, src.size, dst.ctypes.data, dst.size,
                                             w, h, stride, turn, x, y, dw, dh)
            if (self.trap and self.trap()) or size != dst.size:
                raise ValueError("Blood rejected the camera plane")
        elif turn == 0:
            np.copyto(dst, src[y:y+dh, x:x+dw])
        elif turn == 1:
            cv2.rotate(src[x:x+dw, w-y-dh:w-y], cv2.ROTATE_90_COUNTERCLOCKWISE, dst)
        elif turn == 2:
            cv2.rotate(src[h-y-dh:h-y, w-x-dw:w-x], cv2.ROTATE_180, dst)
        else:
            cv2.rotate(src[h-x-dw:h-x, y:y+dh], cv2.ROTATE_90_CLOCKWISE, dst)

    def pack(self, frame, turn, x, y, cw, ch, buf):
        if x % 2 or y % 2 or cw % 2 or ch % 2:
            raise ValueError("4:2:0 crops must be even")
        offset = 0
        for div, plane in zip((1, 2, 2), frame.planes, strict=True):
            width, height = cw // div, ch // div
            src = np.frombuffer(plane, buf.dtype).reshape(plane.height, -1)
            dst = buf[offset:offset + width * height].reshape(height, width)
            self.plane(src, plane.width, turn, x // div, y // div, dst)
            offset += dst.size


def selected(row, goal, decoder=None):
    """Transfer only the chosen GPU pictures and release device surfaces before tracking."""
    transfer = None
    with closing((decoder or camera)(row, goal)) as decoded:
        for pts, frame in select(decoded, goal):
            if frame.format.name == "cuda":
                if transfer is None:
                    transfer = VideoReformatter()
                host = transfer.reformat(frame, format=row["pix_fmt"], threads=1)
                check_frame(row, host, row["pix_fmt"])
                if (host.pts, host.time_base) != (frame.pts, frame.time_base):
                    raise ValueError("Camera clock changed during GPU transfer")
                frame = host
            yield pts, frame


def windows(row, shot, goal, info, *, decoder=None):
    """Keep only the pending crops plus decoder references. Never store raw frames on disk."""
    tracker = Tracker(row, shot)
    pending = deque()
    turn = (row["rotation"] + row["turn"]) // 90 % 4
    pw, ph = (576, 324) if row["width"] > row["height"] else (324, 576)
    scaler = VideoReformatter()
    times, used = [], []
    peak = 0
    with closing(selected(row, goal, decoder)) as decoded:
        for pts, frame in decoded:
            times.append(pts)
            pending.append(frame)
            peak = max(peak, len(pending))
            gray = scaler.reformat(frame, pw, ph, "gray", interpolation=Interpolation.FAST_BILINEAR, threads=1)
            tracker.push(np.ascontiguousarray(np.rot90(gray.to_ndarray(), turn)))
            final = len(times) == len(goal)
            if not final and len(pending) < LOOKAHEAD + BATCH:
                continue
            cw, ch, xy, metrics = tracker.plan()
            if used != xy[:len(used)].tolist():
                raise ValueError("An already emitted crop moved")
            while len(pending) > (0 if final else LOOKAHEAD):
                x, y = xy[len(used)].tolist()
                used.append([x, y])
                yield pending.popleft(), turn, x, y, cw, ch
    info.update(crop_size=[cw, ch], crop_xy=used, pts=np.round(times, 6).tolist(),
                peak_held_frames=peak, max_error_ms=float(np.max(np.abs(times-goal)) * 1000), **metrics)


def encode(row, shot, goal, output, engine, *, decoder=None, encoder=None):
    cropper = Cropper(engine)
    info = dict(crop_seconds=0.)
    with closing(windows(row, shot, goal, info, decoder=decoder)) as samples:
        first = next(samples)
        cw, ch = first[-2:]
        items = chain((first,), samples)
        del first
        write_shot(row, shot, goal, output, cropper, cw, ch, items, info, encoder or cv.shot_encoder)
    return info


def write_shot(row, shot, goal, output, cropper, cw, ch, items, info, encoder):
    dtype = np.uint16 if row["pix_fmt"] == "yuv420p10le" else np.uint8
    buf = np.empty(cw*ch*3//2, dtype)
    primary, trc, matrix = PROFILES[row["transfer"]][1]
    # Raw pipes lose colour tags, including where the sampled chroma lies.
    cmd = cv.FF + ["-v","error","-xerror","-f","rawvideo","-pixel_format",row["pix_fmt"],
                   "-video_size",f"{cw}x{ch}","-framerate","30","-color_range","tv",
                   "-chroma_sample_location",row["chroma"],"-colorspace",matrix,"-color_trc",trc,
                   "-color_primaries",primary,"-i","pipe:0","-an","-vf",cv.finish_filters(row,shot,len(goal)),
                   "-map_metadata","-1","-frames:v",str(len(goal)),"-r","30","-fps_mode","cfr",
                   *encoder(output)]
    with tempfile.TemporaryFile() as log, subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=log) as ff:
        try:
            for item in items:
                t = perf_counter()
                cropper.pack(*item, buf)
                info["crop_seconds"] += perf_counter() - t
                ff.stdin.write(memoryview(buf).cast("B"))
                del item
            ff.stdin.close()
        except BrokenPipeError:
            # The encoder already closed its end. Read the actual error below.
            pass
        if ff.wait() or "pts" not in info:
            log.seek(0)
            raise RuntimeError("Shot encoder failed. " + log.read().decode(errors="replace")[-1800:])


def prepare(row, shot, output, engine="opencv", cache=None, *, decoder=None, encoder=None):
    """Write one new, silent prepared shot. Core keeps its normal two-pass implementation."""
    target = Path(output).resolve()
    if target.suffix.lower() != ".mp4" or engine not in ENGINES:
        raise ValueError("Choose a known engine and a new MP4")
    if engine == "core" and (decoder is not None or encoder is not None):
        raise ValueError("The reference renderer uses its own decoder and encoder")
    if target.exists():
        raise FileExistsError(target)
    if shot.get("half_step") or not 1 <= shot["end"]-shot["start"] <= MAX_FRAMES:
        raise ValueError("Use 1 to 300 actual frames. Interpolation requires the normal workflow.")
    goal = cv.schedule(shot)
    if not np.all(np.isfinite(goal)) or goal[-1] >= row["duration"]:
        raise ValueError("Requested camera time is out of range")
    ow, oh = cv.size(shot)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        tmp = Path(temp)
        movie = tmp / "shot.mp4"
        if engine == "core":
            rec = cv.render(row, shot, cache or tmp, movie)
            info = {k: rec[k] for k in ("crop_size","crop_xy","pts","max_error_ms")}
        else:
            info = encode(row, shot, goal, movie, engine, decoder=decoder, encoder=encoder)
        streams = metadata(movie)
        if len(streams) != 1:
            raise ValueError("Expected one silent video track")
        v = streams[0]
        if ((v["width"],v["height"],int(v["nb_frames"]),v["r_frame_rate"])
                != (ow,oh,len(goal),"30/1") or v["pix_fmt"] != "yuv420p"
                or v["codec_name"] != "h264" or v["color_range"] != "tv"
                or any(v.get(k) != "bt709" for k in ("color_space","color_primaries","color_transfer"))
                or any(x.get("rotation") for x in v.get("side_data_list", []))):
            raise ValueError("Shot metadata or duration mismatch")
        os.link(movie, target)
    return info


def decoded_ids(path):
    """Digest every visible luma and chroma sample, with an independent clock check."""
    ids = []
    with av.open(str(path)) as movie:
        movie.streams.video[0].thread_count = 1
        for n, frame in enumerate(movie.decode(video=0)):
            if frame.is_corrupt or frame.pts * frame.time_base * 30 != n:
                raise ValueError("Corrupt or mistimed decoded picture")
            ids.append(hashlib.sha256(frame.to_ndarray(format="yuv420p")).hexdigest())
    return ids


def compare(expected, actual):
    ref, original = expected
    rec, ids = actual
    if (not ids or len(ids) != len(original)
            or any(len(ids) != len(r[k]) for r in (ref, rec) for k in ("pts", "crop_xy"))):
        raise ValueError("Decoded frame count differs from the plan")
    # Core's showinfo log rounds to six significant digits. Use the decoded
    # pictures as a separate check against accidental neighbour selection.
    delta = float(np.max(np.abs(np.subtract(ref["pts"], rec["pts"]))))
    changed = [i for i, (a, b) in enumerate(zip(original, ids)) if a != b]
    moves = [i for i, (a, b) in enumerate(zip(ref["crop_xy"], rec["crop_xy"])) if a != b]
    size_ok = ref["crop_size"] == rec["crop_size"]
    return dict(passed=not changed and not moves and size_ok and delta <= .0001,
                changed_pictures=changed, changed_positions=moves, same_crop_size=size_ok,
                max_camera_delta_ms=round(1000*delta, 6))


def benchmark(row, shot, folder, runs):
    """Rotate all engines. Timings exclude the independent full decode and input probe."""
    if not 1 <= runs <= 10:
        raise ValueError("Use 1 to 10 rounds")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    trials = []
    reference = None
    order = ["core", "cached", "opencv", "blood"]
    with tempfile.TemporaryDirectory(dir=folder) as saved:
        for trial in range(1, runs+1):
            for mode in order:
                destination = folder / f"{trial}-{mode}.mp4"
                engine = "core" if mode == "cached" else mode
                # Only the first core trial populates the reusable tracking cache.
                cache = Path(saved) if mode == "cached" or (mode == "core" and trial == 1) else None
                start = perf_counter()
                info = prepare(row, shot, destination, engine, cache)
                elapsed = perf_counter() - start
                ids = decoded_ids(destination)
                if reference is None:
                    reference = info, ids
                audit = compare(reference, (info, ids))
                result = dict(trial=trial, engine=mode, seconds=elapsed, file=destination.name,
                              audit=audit, **{k: info[k] for k in ("crop_seconds","peak_held_frames") if k in info})
                trials.append(result)
                destination.with_suffix(".json").write_text(
                    json.dumps(dict(result=result, details=info, decoded_sha256=ids), indent=2), encoding="utf8")
                print(f"Round {trial} {mode} {elapsed:.3f}s. Match {audit['passed']}", file=sys.stderr, flush=True)
            order = order[1:] + order[:1]
    medians = {e: statistics.median(r["seconds"] for r in trials if r["engine"] == e) for e in order}
    report = dict(passed=all(t["audit"]["passed"] for t in trials), runs=runs,
                  input={k: v for k,v in row.items() if k not in ("paths","num","id")}, shot=shot,
                  median_seconds=medians, trials=trials)
    (folder/"report.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    return report


def camera_arguments(parser):
    parser.add_argument("source", type=Path, help="Original tagged limited-range camera movie")
    parser.add_argument("--at", type=float, required=True, help="First camera time in seconds")
    parser.add_argument("--frames", type=int, required=True, help="1 to 300 output frames at 30 fps")
    parser.add_argument("--speed", type=float, default=1., help="Playback speed multiplier")
    parser.add_argument("--turn", type=int, choices=(0,90,-90,180), default=0,
                        help="Extra counterclockwise rotation after the display rotation")
    parser.add_argument("--zoom", type=float, default=1.)
    parser.add_argument("--center", type=float, nargs=2, default=[.5,.5], metavar=("X","Y"))
    parser.add_argument("--out", type=Path, required=True, help="Unused MP4 path or new benchmark directory")


def shot_arguments(parser, a):
    cv2.setNumThreads(1)
    if (not all(math.isfinite(x) for x in (a.at, a.speed, a.zoom, *a.center))
            or not 1 <= a.frames <= MAX_FRAMES or a.speed <= 0 or a.at < 0 or a.zoom < 1
            or not all(0 <= v <= 1 for v in a.center)):
        parser.error("Invalid time, frame count, speed, zoom or centre")
    return dict(start=0, end=a.frames, cue=0, source_time=a.at, speed=[[0,a.speed],[1,a.speed]],
                zoom=a.zoom, center=a.center)


def main(argv):
    command = argv[0]
    parser = argparse.ArgumentParser(prog="vw blood " + command, description=__doc__)
    camera_arguments(parser)
    if command == "prepare":
        parser.add_argument("--engine", choices=ENGINES, default="opencv")
    else:
        parser.add_argument("--runs", type=int, default=3)
    a = parser.parse_args(argv[1:])
    shot = shot_arguments(parser, a)
    try:
        row = probe(a.source, a.turn)
        if command == "prepare":
            info = prepare(row, shot, a.out, a.engine)
            print(json.dumps(dict(file=str(a.out.resolve()), engine=a.engine, **info), indent=2))
        else:
            report = benchmark(row, shot, a.out, a.runs)
            print(json.dumps(dict(passed=report["passed"], median_seconds=report["median_seconds"],
                                  report=str(a.out.resolve()/"report.json")), indent=2))
            if not report["passed"]:
                parser.exit(1, "Picture, framing or timing mismatch. Treat this run as a failed comparison.\n")
    except (OSError, KeyError, ValueError, AttributeError, RuntimeError) as exc:
        parser.exit(2, f"Camera preparation failed. {exc}\n")
