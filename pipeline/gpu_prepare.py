"""Compare NVIDIA hardware decoding with software decoding on the same OpenCV shot."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import statistics
import sys
import tempfile
from time import perf_counter

import av

import blood_prepare as prep
import cinema_video as cv


def accelerator():
    try:
        from av.codec.hwaccel import HWAccel, hwdevices_available
        if "cuda" not in hwdevices_available():
            raise RuntimeError("This PyAV build has no CUDA support")
        return HWAccel("cuda", device="0", allow_software_fallback=False, is_hw_owned=True)
    except (ImportError, TypeError) as exc:
        raise RuntimeError("Need PyAV with CUDA device frame support") from exc


def nvdec(row, goal):
    """The shared reader requires a live hardware context and CUDA surfaces."""
    yield from prep.camera(row, goal, hwaccel=accelerator())


def nvenc(path):
    """Experimental high quality encode. These pixels may differ from x264."""
    return ["-c:v", "h264_nvenc", "-gpu", "0", "-preset", "p6", "-tune", "hq",
            "-rc", "constqp", "-qp", "16", "-pix_fmt", "yuv420p", "-g", "15", "-bf", "2",
            *cv.COLOR, "-movflags", "+faststart", "-n", path]


def source_audit(row, shot):
    """Independent, untimed check before tracking, cropping or lossy compression."""
    goal = cv.schedule(shot)

    def samples(decoder):
        records = []
        with closing(prep.selected(row, goal, decoder)) as frames:
            for _, frame in frames:
                # Preserve all bits, including chroma, with no resize or RGB conversion.
                pixels = frame.to_ndarray()
                records.append((frame.pts * frame.time_base, hashlib.sha256(pixels).digest()))
        if len(records) != len(goal):
            raise ValueError("Missing source frames during decoder check")
        return records

    cpu, gpu = samples(None), samples(nvdec)
    pixels = [i for i,(a,b) in enumerate(zip(cpu,gpu)) if a[1] != b[1]]
    times = [i for i,(a,b) in enumerate(zip(cpu,gpu)) if a[0] != b[0]]
    return dict(passed=not pixels and not times, frames=len(goal),
                different_pixels=pixels, different_times=times)


def quality_report(row, shot, folder, trials):
    """Compare lossy outputs with the same uncompressed, graded pixels outside the timer."""
    def raw(path):
        return ["-c:v", "rawvideo", "-threads", "1", "-pix_fmt", "yuv420p", "-f", "rawvideo", "-n", path]

    w, h = cv.size(shot)
    goal = cv.schedule(shot)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        original = Path(temp)/"original.yuv"
        prep.encode(row, shot, goal, original, "opencv", encoder=raw)
        if original.stat().st_size != w*h*3//2 * len(goal):
            raise ValueError("Unexpected uncompressed reference length")
        for trial in trials:
            # Untagged raw YUV can provoke an implicit range conversion in FFmpeg.
            args = cv.FF + ["-f", "rawvideo", "-pixel_format", "yuv420p", "-video_size", f"{w}x{h}",
                            "-framerate", "30", *cv.COLOR, "-i", original, "-threads", "1", "-i", folder/trial["file"],
                            "-filter_complex", "[0:v]split[a][b];[1:v]split[c][d];[a][c]ssim;[b][d]psnr",
                            "-an", "-f", "null", "-"]
            _, log = cv.run(args)
            similarity = re.search(r"SSIM .*?All:([0-9.]+)", log)
            brightness = re.search(r"PSNR y:([0-9.]+|inf)", log)
            if not similarity or not brightness:
                raise ValueError("FFmpeg did not report structural similarity and brightness error")
            value = brightness[1]
            trial.update(ssim=float(similarity[1]), luma_psnr_db=float(value) if value != "inf" else None)


def benchmark(row, shot, folder, runs=3, *, test_encoding=False):
    if not 1 <= runs <= 10:
        raise ValueError("Use 1 to 10 rounds")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    reference, trials = None, []
    order = ("cpu", "nvdec_nvenc" if test_encoding else "nvdec")
    for trial in range(1, runs + 1):
        for engine in order:
            output = folder / f"{trial}-{engine}.mp4"
            decoder = nvdec if engine != "cpu" else None
            options = {"encoder": nvenc} if engine == "nvdec_nvenc" else {}
            start = perf_counter()
            info = prep.prepare(row, shot, output, "opencv", decoder=decoder, **options)
            elapsed = perf_counter() - start
            ids = prep.decoded_ids(output)
            if len(ids) != shot["end"] - shot["start"]:
                raise ValueError("Prepared shot has the wrong frame count")
            if reference is None:
                reference = info, ids
            audit = prep.compare(reference, (info, ids))
            result = dict(engine=engine, trial=trial, file=output.name, seconds=elapsed,
                          file_bytes=output.stat().st_size, audit=audit)
            trials.append(result)
            with output.with_suffix(".json").open("x", encoding="utf8") as f:
                json.dump(dict(result=result, details=info, decoded_sha256=ids), f, indent=2)
            print(f"Round {trial} {engine} {elapsed:.3f}s. Exact match {audit['passed']}", file=sys.stderr, flush=True)
        order = order[::-1]
    source = source_audit(row, shot)
    if test_encoding:
        quality_report(row, shot, folder, trials)
    medians = {e: statistics.median(t["seconds"] for t in trials if t["engine"] == e) for e in order}
    def valid(trial):
        audit = trial["audit"]
        if trial["engine"] == "nvdec_nvenc":
            # Report compression differences. No automatic visual quality verdict.
            return audit["same_crop_size"] and not audit["changed_positions"] and audit["max_camera_delta_ms"] <= .1
        return audit["passed"]
    report = dict(passed=source["passed"] and all(valid(t) for t in trials),
                  exact_outputs=all(t["audit"]["passed"] for t in trials),
                  source=source, trials=trials, runs=runs, median_seconds=medians, shot=shot,
                  input={k:v for k,v in row.items() if k not in ("paths","num","id")},
                  crop="opencv", cpu_encoder="libx264", gpu_trial_encoder="h264_nvenc" if test_encoding else "libx264",
                  device="cuda:0", software_fallback=False,
                  pyav=av.__version__)
    with (folder/"report.json").open("x", encoding="utf8") as f:
        json.dump(report, f, indent=2)
    return report


def main(argv):
    parser = argparse.ArgumentParser(prog="vw gpu", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare", help="Prepare a silent portrait shot with NVDEC and OpenCV")
    bench = commands.add_parser("bench", help="Time CPU and NVDEC with the same crop, colour and encoder")
    for sub in (prepare, bench):
        prep.camera_arguments(sub)
        sub.add_argument("--nvenc", action="store_true",
                         help="Also compress with NVIDIA QP 16. Pixel values and file size may change.")
    bench.add_argument("--runs", type=int, default=3, choices=range(1,11))
    a = parser.parse_args(argv)
    shot = prep.shot_arguments(parser, a)
    try:
        row = prep.probe(a.source, a.turn)
        if a.command == "prepare":
            info = prep.prepare(row, shot, a.out, "opencv", decoder=nvdec, encoder=nvenc if a.nvenc else None)
            print(json.dumps(dict(file=str(a.out.resolve()), decoder="nvdec", crop="opencv",
                                  encoder="h264_nvenc" if a.nvenc else "libx264", **info), indent=2))
        else:
            report = benchmark(row, shot, a.out, a.runs, test_encoding=a.nvenc)
            print(json.dumps(dict(passed=report["passed"], exact_outputs=report["exact_outputs"],
                                  median_seconds=report["median_seconds"],
                                  report=str(a.out.resolve()/"report.json")), indent=2))
            if not report["passed"]:
                parser.exit(1, "Decoding, framing or shot mismatch. Inspect the report before using these results.\n")
    except (OSError, KeyError, ValueError, AttributeError, RuntimeError, av.error.FFmpegError) as exc:
        parser.exit(2, f"NVIDIA preparation failed. {exc}\n")
