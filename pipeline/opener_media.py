"""Assemble and audit the fixed 75 + 75 frame opening trial, without encoding video."""
from contextlib import closing
from fractions import Fraction
from itertools import chain
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import av
import cv2
import numpy as np

from blood_picture import audio_packets
from cinema import decode_sound


SIZE = (1080, 1920)
CUT = 75
FRAMES = 2 * CUT
FPS = 30
RATE = 48000
SAMPLES = FRAMES * RATE // FPS
FF = ['ffmpeg', '-nostdin', '-hide_banner', '-v', 'error', '-xerror', '-n',
      '-filter_threads', '1', '-filter_complex_threads', '1', '-threads', '1']
AAC = ['-c:a', 'aac', '-b:a', '256k', '-threads:a', '1', '-flags:a', '+bitexact']


def _require(ok, problem):
    if not ok:
        raise ValueError(problem)


def _run(args):
    result = subprocess.run([*FF, *map(str, args)], capture_output=True)
    if result.returncode:
        raise ValueError('Trial assembly failed: ' + result.stderr.decode(errors='replace')[-1000:])


def _video_header(stream, count, size):
    codec = stream.codec_context
    _require(codec.name == 'h264' and (codec.width, codec.height) == tuple(size)
             and codec.pix_fmt == 'yuv420p' and stream.sample_aspect_ratio in (None, 1),
             'Expected square-pixel H.264 4:2:0 video at the trial size')
    _require(stream.start_time == 0 and stream.average_rate == FPS and stream.frames == count
             and stream.duration is not None and stream.duration * stream.time_base == Fraction(count, FPS),
             f'Expected exactly {count} pictures at 30 fps from zero')
    _require((codec.color_primaries, codec.color_trc, codec.colorspace, codec.color_range)
             == (1, 1, 1, 1), 'Expected limited-range Rec.709 video')


def _audio_header(stream, wav=False):
    codec = stream.codec_context
    _require(codec.name.startswith('pcm_') if wav else codec.name == 'aac',
             'Expected PCM reference or AAC playback audio')
    _require(stream.start_time in ((None, 0) if wav else (0,)) and
             stream.duration is not None and stream.duration * stream.time_base * RATE == SAMPLES
             and codec.sample_rate == RATE and codec.channels == 2,
             'Expected exactly five seconds of 48 kHz stereo audio from zero')


def _reference(wav):
    with av.open(str(wav)) as source:
        _require(source.format.name == 'wav' and len(source.streams) == len(source.streams.audio) == 1,
                 'Expected a single WAV reference')
        _audio_header(source.streams.audio[0], wav=True)
    pcm = decode_sound(wav, RATE, 2)
    _require(pcm.shape == (SAMPLES, 2) and np.isfinite(pcm).all() and np.std(pcm) > 1e-6,
             'Missing, damaged or silent reference audio')
    return pcm


def _movie_header(source, count, size):
    full = count == FRAMES
    _require(len(source.streams.video) == 1 and len(source.streams.audio) == int(full)
             and len(source.streams) == 1 + int(full), 'Unexpected streams in trial input')
    _video_header(source.streams.video[0], count, size)
    if full:
        _audio_header(source.streams.audio[0])
        _require(not source.chapters(), 'Unexpected chapter labels in trial')
        _require(set(source.metadata) <= {'major_brand', 'minor_version', 'compatible_brands', 'encoder'}
                 and source.metadata.get('encoder', 'Lavf').startswith('Lavf'),
                 'Unexpected metadata in trial')
        for stream in source.streams:
            _require(set(stream.metadata) <= {'language', 'handler_name'}
                     and stream.metadata.get('language', 'und') == 'und'
                     and stream.metadata.get('handler_name') in ('VideoHandler', 'SoundHandler', None),
                     'Unexpected track labels in trial')


def assemble(opener, second, wav, output, *, size=SIZE):
    """Copy both independently encoded video streams and add one uninterrupted AAC track."""
    output = Path(output).absolute()
    if os.path.lexists(output):
        raise FileExistsError(output)
    _require(output.suffix.lower() == '.mp4', 'Expected an MP4 destination')
    _reference(wav)
    lines = ['ffconcat version 1.0']
    for shot in (opener, second):
        path = Path(shot).resolve(strict=True)
        with av.open(str(path)) as source:
            _movie_header(source, CUT, size)
        _require('\r' not in str(path) and '\n' not in str(path), 'Invalid input path')
        escaped = path.as_posix().replace("'", "'\\''")
        lines.extend([f"file '{escaped}'", 'duration 2.500000'])
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as folder:
        manifest = Path(folder)/'shots.txt'
        temp = Path(folder)/'render.mp4'
        manifest.write_text('\n'.join(lines) + '\n', encoding='utf8')
        _run(['-f', 'concat', '-safe', '0', '-i', manifest, '-threads', '1', '-i', wav,
              '-map', '0:v:0', '-map', '1:a:0', '-map_metadata', '-1', '-map_metadata:s', '-1',
              '-map_chapters', '-1', '-c:v', 'copy', *AAC, '-movie_timescale', '48000',
              '-movflags', '+faststart+write_colr', temp])
        with av.open(str(temp)) as movie:
            _movie_header(movie, FRAMES, size)
        # Publish atomically. A concurrent creator wins rather than being overwritten.
        os.link(temp, output)
    return output


def _check_frame(frame, index, size):
    _require(not frame.is_corrupt and frame.pts is not None and
             frame.pts * frame.time_base == Fraction(index, FPS) and
             frame.duration * frame.time_base == Fraction(1, FPS),
             f'Invalid picture timing at frame {index}')
    _require((frame.width, frame.height) == tuple(size) and not frame.rotation and not frame.interlaced_frame
             and frame.format.name == 'yuv420p'
             and (frame.color_primaries, frame.color_trc, frame.colorspace, frame.color_range) == (1, 1, 1, 1),
             f'Format or colour mismatch at frame {index}')
    if index % CUT == 0:
        _require(frame.key_frame, f'Shot at frame {index} must be independently decodable')


def _pictures(path, count, size):
    with av.open(str(path)) as source:
        _movie_header(source, count, size)
        stream = source.streams.video[0]
        stream.thread_count = 1
        received = 0
        for frame in source.decode(stream):
            _check_frame(frame, received, size)
            received += 1
            _require(received <= count, 'Extra picture at end of trial')
            # Compare all visible, native Y, U and V samples. Converting to RGB can hide differences.
            yield frame.to_ndarray(format='yuv420p')
        _require(received == count, f'Incomplete decode, expected {count} frames and got {received}')


def _same_picture(a, b, index):
    _require(cv2.norm(a, b, cv2.NORM_INF) == 0, f'Picture mismatch at frame {index}')


def _presented_audio(path):
    # Even a seek to zero may drop the first AAC priming packet in audio-only M4A.
    # Decode in order, cropping only the padding beyond the declared five seconds.
    raw = subprocess.check_output([*FF, '-i', str(path), '-map', '0:a:0',
                                   '-t', str(SAMPLES / RATE), '-f', 'f32le', '-'])
    return np.frombuffer(raw, '<f4').reshape(-1, 2)


def _sound_match(left, right):
    packet = audio_packets(left, right)
    _require(packet['passed'], f"Different audio packet or timing at packet {packet['first_mismatch']}")
    a, b = map(_presented_audio, (left, right))
    _require(a.shape == b.shape == (SAMPLES, 2) and np.isfinite(a).all() and np.array_equal(a, b),
             'Different audio samples or missing audio')
    return a, dict(samples_per_channel=SAMPLES, pcm_identical=True, matched_packets=packet['matched'],
                   end_padding_difference=packet['end_padding'])


def verify(movie, opener, second, wav, *, size=SIZE):
    """Require exact pictures against both independent sources and exact AAC against the WAV encode."""
    cv2.setNumThreads(1)
    with closing(_pictures(movie, FRAMES, size)) as output, \
            closing(_pictures(opener, CUT, size)) as start, closing(_pictures(second, CUT, size)) as end:
        for i, (actual, expected) in enumerate(zip(output, chain(start, end), strict=True)):
            _same_picture(actual, expected, i)
    original = _reference(wav)
    with TemporaryDirectory() as folder:
        encoded = Path(folder)/'reference.m4a'
        _run(['-i', wav, '-map', '0:a:0', '-map_metadata', '-1', *AAC, '-movie_timescale', '48000', encoded])
        pcm, sound = _sound_match(movie, encoded)
    # AAC is lossy. Measure fidelity to the original independently from exact playback checks.
    corrs = []
    for c in range(2):
        ref, actual = original[:, c], pcm[:, c]
        if ref.std() < 1e-6:
            corrs.append(None)
            continue
        corr = float(np.corrcoef(ref, actual)[0, 1])
        _require(corr >= .95, f'Poor zero-lag audio match on channel {c + 1}')
        corrs.append(round(corr, 6))
    return dict(passed=True, size=list(size), fps=FPS, matched_frames=FRAMES, cut=CUT,
                zero_lag_correlation=corrs, **sound)


def verify_pair(left, right, *, size=SIZE):
    """Each file also needs verify(). The same incorrect second shot can appear in both files."""
    cv2.setNumThreads(1)
    changed = 0
    with closing(_pictures(left, FRAMES, size)) as a, closing(_pictures(right, FRAMES, size)) as b:
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            if i < CUT:
                changed += int(cv2.norm(x, y, cv2.NORM_INF) > 0)
            else:
                _same_picture(x, y, i)
    _, sound = _sound_match(left, right)
    return dict(passed=True, locked_frames=FRAMES-CUT, changed_first_shot_frames=changed,
                first_locked_frame=CUT, fps=FPS, frames=FRAMES, **sound)
