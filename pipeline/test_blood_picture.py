"""Independent checks of decoded BGR frame differences and locked edit ranges."""

from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

import blood_picture as picture
import director_review as review


def reference(before, after):
    """Use Python integers so unsigned subtraction and array reduction cannot hide mistakes."""
    return np.array([
        sum(abs(int(x) - int(y)) for x, y in zip(left.flat, right.flat)) / left.size
        for left, right in zip(before, after)
    ], dtype=np.float64)


def one_byte_change():
    a = np.zeros((3, 160, 90, 3), dtype=np.uint8)
    b = a.copy()
    b[-1, -1, -1, -1] = 1
    return a, b


def samples():
    black = np.zeros((1, 1, 1, 3), dtype=np.uint8)
    yield black, black
    yield black, np.full_like(black, 255)
    yield np.array([[[[255, 12, 0]]]], dtype=np.uint8), black
    rng = np.random.default_rng(173)
    a, b = rng.integers(0, 256, size=(2, 7, 9, 17, 3), dtype=np.uint8)
    yield a, b
    # Different strides on each input. Neither buffer can be treated as a flat frame.
    yield a[::-1, :, ::2, ::-1], b[:, ::-1, ::2, :]
    yield one_byte_change()


class FrameDifferences(unittest.TestCase):
    def check_engine(self, engine):
        for i, (a, b) in enumerate(samples()):
            with self.subTest(engine=engine, case=i):
                expected = reference(a, b)
                a.flags.writeable = b.flags.writeable = False
                actual = picture.compare_frames(a, b, engine=engine)
                self.assertEqual(actual.dtype, np.dtype(np.float64))
                np.testing.assert_array_equal(actual, expected)
                np.testing.assert_array_equal(picture.compare_frames(b, a, engine=engine), expected)

    def test_core_and_opencv_match_independent_byte_sums(self):
        self.check_engine("core")
        self.check_engine("opencv")

    def test_studio_and_default_compare_use_opencv_but_core_stays_independent(self):
        a, b = one_byte_change()
        b[0] = b[1] = 6
        b[1, -1, -1, -1] += 1
        expected = reference(a, b)
        with patch.object(review.cv2, "norm", wraps=review.cv2.norm) as norm:
            np.testing.assert_array_equal(picture.compare_frames(a, b, "core"), expected)
            norm.assert_not_called()
            np.testing.assert_array_equal(review.picture_mae(a, b), expected)
            self.assertEqual(norm.call_count, len(a))
            np.testing.assert_array_equal(picture.compare_frames(a, b), expected)
            self.assertEqual(norm.call_count, 2 * len(a))
        np.testing.assert_array_equal(expected > 6, [False, True, False])

    def test_studio_keeps_float_and_broadcast_input_behaviour(self):
        a = np.arange(36, dtype=np.uint8).reshape(2, 2, 3, 3)
        for b in (a[::-1] + .25, a[:1], np.ma.masked_equal(a[::-1], 0)):
            expected = abs(a.astype(float) - b).mean(axis=(1, 2, 3))
            np.testing.assert_array_equal(review.picture_mae(a, b), expected)
        with self.assertRaises(ValueError):
            review.picture_mae(a, np.repeat(a[:1], 3, axis=0))

    @unittest.skipUnless(picture.LIBRARY.is_file(), "Optional native Blood library is absent")
    def test_native_matches_byte_sums_and_handles_4k_without_overflow(self):
        self.check_engine("blood")
        # A black-to-white 4K frame sums to 6,345,216,000, beyond an unsigned 32-bit result.
        a = np.zeros((1, 2160, 3840, 3), dtype=np.uint8)
        b = np.full_like(a, 255)
        score = picture.compare_frames(a, b, engine="blood", library=picture.LIBRARY)
        np.testing.assert_array_equal(score, [255.0])
        np.testing.assert_array_equal(review.picture_mae(a, b), score)

    def test_invalid_arrays_and_unknown_engine(self):
        a = np.zeros((2, 3, 5, 3), dtype=np.uint8)
        for bad in (a[0], a[:0], a[:, :0], a[:, :, :0], a[..., :1], a.astype(np.float32)):
            with self.subTest(shape=bad.shape, dtype=bad.dtype), self.assertRaises(ValueError):
                picture.compare_frames(bad, bad)
        for bad in (a[:1], a.transpose(0, 2, 1, 3), a.astype(np.int8)):
            with self.subTest(shape=bad.shape, dtype=bad.dtype), self.assertRaises(ValueError):
                picture.compare_frames(a, bad)
        with self.assertRaises(ValueError):
            picture.compare_frames(a, a, engine="unknown")

    def test_explicit_missing_library_never_falls_back(self):
        a = np.zeros((1, 2, 2, 3), dtype=np.uint8)
        missing = Path(__file__) / "absent.dll"
        with self.assertRaises(FileNotFoundError):
            picture.compare_frames(a, a, engine="blood", library=missing)


class LockedFrames(unittest.TestCase):
    def test_single_changed_byte_is_visible_before_rounding(self):
        a, b = one_byte_change()
        report = picture.summarize(picture.compare_frames(a, b), start=11, allowed=(11, 13))
        self.assertEqual(report["frames"], 3)
        self.assertEqual(report["allowed_changed"], 0)
        self.assertEqual(report["outside"], 1)
        self.assertEqual(report["first_unexpected"], 13)
        self.assertIs(report["passed"], False)

    def test_only_strictly_larger_changes_count_and_end_is_exclusive(self):
        scores = np.array([6, 7, 10, 6.00001, 255], dtype=float)
        report = picture.summarize(scores, start=100, allowed=(101, 103), threshold=6)
        self.assertEqual(report["outside"], 2)
        self.assertEqual(report["allowed_changed"], 2)
        self.assertEqual(report["first_unexpected"], 103)
        self.assertIs(report["passed"], False)

    def test_default_locks_every_frame_including_frame_zero(self):
        report = picture.summarize(np.array([255, 0, 1]))
        self.assertEqual(report["outside"], 2)
        self.assertEqual(report["allowed_changed"], 0)
        self.assertEqual(report["first_unexpected"], 0)
        self.assertIs(report["passed"], False)

    def test_allowed_changes_and_identical_frames_pass(self):
        for allowed, scores, count in ((None, [0], 0), ((5, 6), [1, 0], 1), ((5, 7), [1, 2], 2)):
            with self.subTest(allowed=allowed):
                report = picture.summarize(np.array(scores), start=5, allowed=allowed)
                self.assertEqual(report["frames"], len(scores))
                self.assertEqual(report["allowed_changed"], count)
                self.assertEqual(report["outside"], 0)
                self.assertIsNone(report["first_unexpected"])
                self.assertIs(report["passed"], True)

    def test_reject_incomplete_or_invalid_evidence(self):
        for scores in ([], [[0]], [-1], [256], [np.nan], [np.inf], [-np.inf]):
            with self.subTest(scores=scores), self.assertRaises(ValueError):
                picture.summarize(np.array(scores))
        scores = np.zeros(3)
        for allowed in ((4, 6), (5, 9), (6, 6), (7, 6), (5.5, 7)):
            with self.subTest(allowed=allowed), self.assertRaises(ValueError):
                picture.summarize(scores, start=5, allowed=allowed)
        for options in (dict(start=-1), dict(start=0.5), dict(threshold=-1),
                        dict(threshold=np.nan), dict(threshold=np.inf)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                picture.summarize(scores, **options)
