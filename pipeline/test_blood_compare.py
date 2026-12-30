"""Small local lossless movies exercise decoding, clock checks, audio and command status."""

import contextlib
from fractions import Fraction
import io
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import av
import numpy as np

import blood_compare as cli
import blood_picture as picture


def movie(path, *, changes=(), count=6, delay_at=100, width=32, sound=True, different_sound=False):
    with av.open(str(path), "w") as output:
        video = output.add_stream("ffv1", rate=25)
        video.thread_count = 1
        video.width, video.height, video.pix_fmt = width, 18, "bgr0"
        if sound:
            audio = output.add_stream("pcm_s16le", rate=8000)
            audio.layout = "mono"
        for i in range(count):
            pixels = np.full((18, width, 3), 20 + i, np.uint8)
            if i in changes:
                pixels[-1, -1, 0] += 1
            frame = av.VideoFrame.from_ndarray(pixels, format="bgr24")
            frame.time_base = Fraction(1, 25)
            frame.pts = i + int(i >= delay_at)
            output.mux(video.encode(frame))
            if sound:
                pcm = np.zeros((1, 320), np.int16)
                if different_sound and i == 3:
                    pcm[0, 0] = 7
                chunk = av.AudioFrame.from_ndarray(pcm, format="s16", layout="mono")
                chunk.sample_rate = 8000
                chunk.pts, chunk.time_base = i * 320, Fraction(1, 8000)
                output.mux(audio.encode(chunk))
        output.mux(video.encode(None))
        if sound:
            output.mux(audio.encode(None))
    return path


class RevisionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.a = movie(self.root / "before.mkv")
        self.b = self.root / "after.mkv"

    def test_lossless_video_pixels_and_exclusive_boundary(self):
        movie(self.b, changes=[0, 2, 3])
        for engine in picture.ENGINES:
            if engine == "blood" and not picture.LIBRARY.exists():
                continue
            with self.subTest(engine=engine):
                scores, info = picture.scan(self.a, self.b, engine, lock_audio=True)
                expected = np.array([1, 0, 1, 1, 0, 0]) / (32 * 18 * 3)
                np.testing.assert_array_equal(scores, expected)
                self.assertTrue(info["audio"]["passed"])
                self.assertEqual(info["size"], [32, 18])
                self.assertEqual(picture.summarize(scores, allowed=(0, 3))["first_unexpected"], 3)
                self.assertTrue(picture.summarize(scores, allowed=(0, 4))["passed"])

    def test_reject_short_long_moved_or_resized_inputs(self):
        for options in [dict(count=5), dict(count=7), dict(delay_at=2), dict(width=36)]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                picture.scan(self.a, movie(self.b, **options), "core")

    def test_matched_variable_frame_timestamps_are_valid(self):
        movie(self.a, delay_at=3)
        movie(self.b, delay_at=3)
        scores, _ = picture.scan(self.a, self.b, "opencv")
        np.testing.assert_array_equal(scores, np.zeros(6))

    def test_audio_lock_is_independent_of_picture(self):
        movie(self.b, different_sound=True)
        scores, info = picture.scan(self.a, self.b, "core", lock_audio=True)
        self.assertTrue(picture.summarize(scores)["passed"])
        self.assertFalse(info["audio"]["passed"])
        movie(self.b, sound=False)
        with self.assertRaises(ValueError):
            picture.audio_packets(self.a, self.b)

    def test_audio_duration_difference_only_beyond_shared_end(self):
        class Packet(bytes):
            time_base = Fraction(1, 48000)
            is_corrupt = False
            size = 1

        def source(durations, end=1984):
            stream = SimpleNamespace(start_time=0, duration=end, time_base=Packet.time_base,
                                     codec_context=SimpleNamespace(name="aac", sample_rate=48000,
                                                                  layout=SimpleNamespace(name="stereo"),
                                                                  extradata=None))
            packets = []
            for i, duration in enumerate(durations):
                packet = Packet(b"x")
                packet.pts = packet.dts = i * 1024
                packet.duration = duration
                packets.append(packet)
            return contextlib.nullcontext(SimpleNamespace(streams=SimpleNamespace(audio=[stream]),
                                                          demux=lambda _: packets))

        with patch.object(av, "open", side_effect=[source([1024, 1024]), source([1024, 960])]):
            result = picture.audio_packets(self.a, self.b)
            self.assertTrue(result["passed"])
            self.assertEqual(result["matched"], 2)
            self.assertAlmostEqual(result["end_padding"]["difference_ms"], 64/48)
        for changed in ([1024, 959], [1000, 1024], [1024]):
            with self.subTest(changed=changed), patch.object(
                    av, "open", side_effect=[source([1024, 1024]), source(changed)]):
                self.assertFalse(picture.audio_packets(self.a, self.b)["passed"])
        with patch.object(av, "open", side_effect=[source([1024, 1024]), source([1024, 960], end=2000)]):
            with self.assertRaises(ValueError):
                picture.audio_packets(self.a, self.b)

    def test_report_and_exit_status(self):
        movie(self.b, changes=[1, 2])
        dest = self.root / "report.json"
        args = ["compare", str(self.a), str(self.b), "--engine", "core", "--lock-audio"]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(args + ["--allow", "0", "3"]), 0)
            self.assertEqual(cli.main(args + ["--out", str(dest)]), 1)
            saved = dest.read_bytes()
            self.assertEqual(json.loads(saved)["picture"]["first_unexpected"], 1)
            self.assertNotIn(str(self.root.name).encode(), saved)
            with self.assertRaises(SystemExit) as failed:
                cli.main(args + ["--out", str(dest)])
            self.assertEqual(failed.exception.code, 2)
            self.assertEqual(dest.read_bytes(), saved)

    def test_default_opencv_needs_no_library_and_explicit_blood_requires_one(self):
        movie(self.b)
        args = ["compare", str(self.a), str(self.b), "--library", str(self.root / "missing.dll")]
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(cli.main(args), 0)
            self.assertEqual(json.loads(output.getvalue())["engine"], "opencv")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as failed:
            cli.main(args + ["--engine", "blood"])
        self.assertEqual(failed.exception.code, 2)

    def test_different_worker_scores_invalidate_benchmark(self):
        def result(value):
            return subprocess.CompletedProcess([], 0, json.dumps([[value], dict(size=[1, 1], audio=None)]))
        with patch.object(subprocess, "run", side_effect=[result(0), result(1)]), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaisesRegex(ValueError, "Results differ"):
            cli.benchmark({}, 1)

    @unittest.skipUnless(picture.LIBRARY.is_file(), "Native Blood is optional")
    def test_padding_differs_and_last_row_ends_exactly(self):
        # The two arrays have different strides, nonzero offsets, and no final-row padding.
        def padded(stride, fill):
            buffer = np.full(4 + 2*stride + 18, fill, np.uint8)
            return np.ndarray((1, 3, 6, 3), dtype=np.uint8, buffer=buffer, offset=4,
                              strides=(0, stride, 3, 1))
        a, b = padded(21, 9), padded(28, 110)
        a[:] = b[:] = 54
        self.assertEqual(picture.compare_frames(a, b, "blood")[0], 0.0)
        b[0, 2, 5, 2] += 1
        self.assertEqual(picture.compare_frames(a, b, "blood")[0], 1/54)
