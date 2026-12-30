"""Opt-in frame checks for a revision with one permitted edit interval."""

import ctypes as ct
from functools import lru_cache
from itertools import zip_longest
import math
from numbers import Integral
import os
from pathlib import Path
from time import perf_counter

import av
import cv2
import numpy as np

from director_review import picture_mae, picture_mae_numpy

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "work" / "blood" / "picture" / ("ff_picture.dll" if os.name == "nt" else "libff_picture.so")
ENGINES = ("core", "opencv", "blood")
DEFAULT_ENGINE = "opencv"


@lru_cache(maxsize=4)
def _open_native(path):
    path = path.resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Build the optional Blood picture library first. Missing {path}")
    library = ct.CDLL(str(path))
    try:
        sad = library.ff_picture_sad
    except AttributeError:
        # On Windows the SDK-free build exports the signal-safe C wrapper.
        sad = library.ff_picture_sad_direct
        rows = library.ff_picture_rows_direct
        trap = None
    else:
        rows = library.ff_picture_rows
        trap = library.blood_last_trap_code
        trap.argtypes = []
        trap.restype = ct.c_int32
    sad.argtypes = [ct.c_void_p, ct.c_size_t] * 2
    sad.restype = ct.c_uint64
    rows.argtypes = sad.argtypes + [ct.c_uint64] * 4
    rows.restype = ct.c_uint64
    return sad, rows, trap


def _native(before, after, library):
    sad, rows, trap = _open_native(Path(library or LIBRARY))
    _, height, width, _ = before.shape
    row = width * 3
    size = row * height

    def layout(batch):
        # Read normal PyAV padding in place. Pack flipped or subsampled views.
        if batch.strides[-2:] != (3, 1) or batch.strides[1] < row:
            batch = np.ascontiguousarray(batch)
        stride = batch.strides[1]
        return batch, stride, (height - 1) * stride + row

    a, stride_a, span_a = layout(before)
    b, stride_b, span_b = layout(after)
    if max(span_a, span_b) >= 1 << 48:
        raise ValueError("Frame is too large for the Blood slice ABI")
    left, right = a.ctypes.data, b.ctypes.data
    result = np.empty(len(a), dtype=np.float64)
    for index in range(len(a)):
        x, y = left + index * a.strides[0], right + index * b.strides[0]
        if stride_a == stride_b == row:
            total = sad(x, size, y, size)
        else:
            total = rows(x, span_a, y, span_b, row, height, stride_a, stride_b)
        if trap is not None and trap():
            raise RuntimeError("Blood trapped during a picture comparison")
        if total > size * 255:
            raise ValueError("Invalid Blood difference sum")
        result[index] = total / size
    return result


def compare_frames(before, after, engine=DEFAULT_ENGINE, library=None):
    """Compare aligned uint8 BGR batches, returning unrounded differences."""
    if not all(isinstance(x, np.ndarray) and x.ndim == 4 and x.shape[-1] == 3
               and x.dtype == np.uint8 and x.size for x in (before, after)) or before.shape != after.shape:
        raise ValueError("Expected equal nonempty BGR byte arrays shaped (frames, height, width, 3)")
    if engine == "core":
        return picture_mae_numpy(before, after)
    if engine == "opencv":
        return picture_mae(before, after)
    if engine == "blood":
        return _native(before, after, library)
    raise ValueError(f"Unknown engine {engine}")


def _index(n):
    return isinstance(n, Integral) and not isinstance(n, bool) and n >= 0


def summarize(scores, start=0, allowed=None, threshold=0.0):
    """Count changes without rounding. Frame ranges include the start and exclude the end."""
    values = np.asarray(scores, dtype=np.float64)
    if (values.ndim != 1 or not values.size or not np.isfinite(values).all()
            or values.min() < 0 or values.max() > 255 or not _index(start)
            or not math.isfinite(threshold) or not 0 <= threshold <= 255):
        raise ValueError("Invalid frame scores, start or threshold")
    changed = values > threshold
    outside = changed.copy()
    if allowed is not None:
        left, right = allowed
        if not (_index(left) and _index(right) and start <= left < right <= start + len(values)):
            raise ValueError("Allowed interval must be inside the comparison")
        outside[left-start:right-start] = False
    indices = np.flatnonzero(outside)
    return dict(frames=len(values), outside=len(indices), allowed_changed=int(changed.sum()) - len(indices),
                first_unexpected=int(start + indices[0]) if len(indices) else None,
                last_unexpected=int(start + indices[-1]) if len(indices) else None,
                peak_outside=float(values[outside].max()) if len(indices) else 0.0,
                passed=not len(indices))


def _pixels(frame, proxy):
    data = frame.reformat(format="bgr24", threads=1).to_ndarray()
    if proxy:
        data = cv2.resize(data, (90, 160), interpolation=cv2.INTER_AREA)
    return data


def _frame_key(frame):
    if frame.pts is None or frame.time_base is None:
        raise ValueError("A frame is missing its presentation timestamp")
    return (frame.pts * frame.time_base, frame.duration * frame.time_base, frame.width, frame.height,
            frame.rotation, frame.colorspace, frame.color_range, frame.format.name)


def pairs(before, after, proxy=False):
    """Stream a pair at a time. Never truncate to the shorter stream."""
    with av.open(str(before)) as a, av.open(str(after)) as b:
        if len(a.streams.video) != 1 or len(b.streams.video) != 1:
            raise ValueError("Each input must have one video stream")
        x, y = a.streams.video[0], b.streams.video[0]
        for stream in (x, y):
            stream.thread_count = 1
        if x.sample_aspect_ratio != y.sample_aspect_ratio:
            raise ValueError("Different pixel aspect ratios")
        last = None
        count = 0
        for index, (left, right) in enumerate(zip_longest(a.decode(x), b.decode(y))):
            if left is None or right is None:
                raise ValueError(f"Video lengths differ at frame {index}")
            key = _frame_key(left)
            if key != _frame_key(right) or (last is not None and key[0] <= last):
                raise ValueError(f"Picture format or timing mismatch at frame {index}")
            if left.is_corrupt or right.is_corrupt:
                raise ValueError(f"Corrupt picture at frame {index}")
            last = key[0]
            count += 1
            yield _pixels(left, proxy), _pixels(right, proxy)
        if not count or any(stream.frames and stream.frames != count for stream in (x, y)):
            raise ValueError("Empty or incomplete video decode")


def audio_packets(before, after):
    """Compare encoded packets and times on a single audio track. No audio is written."""
    def packets(container, stream):
        for p in container.demux(stream):
            if not p.size:
                continue
            if p.is_corrupt or p.pts is None or p.dts is None:
                raise ValueError("Damaged audio packet or missing audio timing")
            yield (p.pts * p.time_base, p.dts * p.time_base, p.duration * p.time_base, bytes(p))

    def settings(stream):
        c = stream.codec_context
        return c.name, c.sample_rate, c.layout.name, c.extradata

    def span(stream):
        if stream.start_time is None or stream.duration is None:
            return None
        return stream.start_time * stream.time_base, (stream.start_time + stream.duration) * stream.time_base

    with av.open(str(before)) as a, av.open(str(after)) as b:
        if len(a.streams.audio) != 1 or len(b.streams.audio) != 1:
            raise ValueError("Audio lock requires exactly one audio stream in each file")
        x, y = a.streams.audio[0], b.streams.audio[0]
        if settings(x) != settings(y) or span(x) != span(y):
            raise ValueError("Audio codec settings or presentation interval differ")
        count, padding = 0, None
        for idx, (left, right) in enumerate(zip_longest(packets(a, x), packets(b, y))):
            if padding:
                return dict(passed=False, matched=count-1, first_mismatch=idx-1)
            if left != right:
                # AAC can include encoder padding past the declared track end. Accept a
                # difference only on the last packet and only beyond that shared end.
                if (left is None or right is None or left[:2] != right[:2] or left[3] != right[3]
                        or not span(x) or not left[0] < span(x)[1] <= left[0] + min(left[2], right[2])):
                    return dict(passed=False, matched=count, first_mismatch=idx)
                padding = dict(packet=idx, difference_ms=float(abs(left[2]-right[2])*1000))
            count += 1
        if not count:
            raise ValueError("No audio evidence")
        return dict(passed=True, matched=count, first_mismatch=None, end_padding=padding)


def scan(before, after, engine=DEFAULT_ENGINE, *, proxy=False, library=None, lock_audio=False):
    """Measure full video decoding, format conversion, checks and optional audio packet matching."""
    started = perf_counter()
    scores = []
    comparison = 0.0
    # Resolve the path once per scan. Include native loading in total elapsed time.
    if engine == "blood":
        library = Path(library or LIBRARY).resolve()
        _open_native(library)
    for left, right in pairs(before, after, proxy):
        t = perf_counter()
        score = compare_frames(left[None], right[None], engine=engine, library=library)
        comparison += perf_counter() - t
        scores.append(float(score[0]))
    audio = audio_packets(before, after) if lock_audio else None
    return np.asarray(scores), dict(seconds=perf_counter()-started, comparison_seconds=comparison,
                                    size=[left.shape[1], left.shape[0]], audio=audio)
