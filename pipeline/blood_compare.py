"""Compare two local exports, or time the same check with three implementations."""

import argparse
import ctypes
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time

import blood_picture as picture


def _peak_mib():
    if sys.platform == "win32":
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD),
                        ("peak", ctypes.c_size_t), ("rest", ctypes.c_size_t * 7)]

        data = Counters()
        data.cb = ctypes.sizeof(data)
        handle = ctypes.c_void_p(-1)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(data), data.cb):
            raise ctypes.WinError()
        return data.peak / (1024 * 1024)
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1048576 if sys.platform == "darwin" else 1024)


def _worker(config):
    picture.cv2.setNumThreads(1)
    scores, metrics = picture.scan(**config)
    metrics["peak_process_mib"] = _peak_mib()
    return scores.tolist(), metrics


def benchmark(config, runs):
    """Start a fresh worker per measurement. Rotate order to share filesystem cache effects."""
    trials = {name: [] for name in picture.ENGINES}
    expected = None
    for trial in range(runs):
        order = picture.ENGINES
        start = trial % len(order)
        for engine in order[start:] + order[:start]:
            print(f"Round {trial+1}/{runs} · {engine}", file=sys.stderr, flush=True)
            t0 = time.perf_counter()
            worker = subprocess.run([sys.executable, "-B", __file__, "--worker"],
                                    input=json.dumps(dict(config, engine=engine)), text=True,
                                    encoding="utf-8", stdout=subprocess.PIPE, check=True)
            wall = time.perf_counter() - t0
            scores, info = json.loads(worker.stdout)
            info["process_seconds"] = wall
            evidence = scores, info["size"], info["audio"]
            if expected is None:
                expected = evidence
            if evidence != expected:
                raise ValueError(f"Results differ for {engine} in trial {trial+1}. Reject timing comparison.")
            trials[engine].append(info)
    keys = ("seconds", "comparison_seconds", "process_seconds", "peak_process_mib")
    medians = {name: {k: statistics.median(r[k] for r in rows) for k in keys}
               for name, rows in trials.items()}
    return expected[0], dict(size=expected[1], audio=expected[2], exact_score_parity=True,
                             median=medians, trials=trials)


def execute(args):
    config = dict(before=str(args.before.resolve()), after=str(args.after.resolve()),
                  proxy=args.proxy, lock_audio=args.lock_audio,
                  library=str(args.library.resolve()) if args.library else None)
    if not args.before.is_file() or not args.after.is_file():
        raise ValueError("Expected two local movie files")
    if args.command == "bench":
        scores, metrics = benchmark(config, args.runs)
    else:
        scores, metrics = _worker(dict(config, engine=args.engine))
    summary = picture.summarize(scores, allowed=args.allow, threshold=args.threshold)
    passed = summary["passed"] and (metrics["audio"] is None or metrics["audio"]["passed"])
    result = dict(passed=passed, mode="proxy" if args.proxy else "full_bgr24",
                  allowed=args.allow, threshold=args.threshold, picture=summary, **metrics)
    if args.command == "compare":
        result["engine"] = args.engine
    result["versions"] = dict(python=sys.version.split()[0], numpy=picture.np.__version__,
                              opencv=picture.cv2.__version__, pyav=picture.av.__version__)
    if args.out:
        # Keep paths and footage out of the report. Never overwrite an earlier result.
        with args.out.open("x", encoding="utf-8") as file:
            json.dump(dict(result, frame_scores=scores), file, indent=2, allow_nan=False)
            file.write("\n")
    print(json.dumps({k: v for k, v in result.items() if k != "trials"}, indent=2, allow_nan=False))
    # A benchmark can correctly detect a violation. A guard must fail on it.
    return 0 if args.command == "bench" or passed else 1


def main(argv):
    parser = argparse.ArgumentParser(prog=f"vw blood {argv[0]}", description=__doc__)
    parser.set_defaults(command=argv[0])
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--allow", type=int, nargs=2, metavar=("START", "END"),
                        help="Permit changes from START up to but excluding END. First frame is 0.")
    parser.add_argument("--threshold", type=float, default=0, help="Ignore mean byte changes up to this value")
    parser.add_argument("--lock-audio", action="store_true", help="Verify one encoded audio track and its timing")
    parser.add_argument("--proxy", action="store_true", help="Sample 90 by 160 pixels. May miss small changes.")
    parser.add_argument("--out", type=Path, help="New JSON report including one score per frame")
    parser.add_argument("--library", type=Path, help="Explicit trusted path to a native Blood library")
    if argv[0] == "bench":
        parser.add_argument("--runs", type=int, default=3, choices=range(1, 11), help="Rounds per engine")
    else:
        parser.add_argument("--engine", choices=picture.ENGINES, default=picture.DEFAULT_ENGINE,
                            help="Use OpenCV by default, core for the original NumPy calculation or blood for native Blood")
    try:
        return execute(parser.parse_args(argv[1:]))
    except (OSError, ValueError, RuntimeError, AttributeError, subprocess.CalledProcessError) as exc:
        parser.exit(2, f"Cannot verify revision. {exc}\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        scores, metrics = _worker(json.load(sys.stdin))
        print(json.dumps([scores, metrics], allow_nan=False))
    else:
        sys.exit(main(sys.argv[1:]))
