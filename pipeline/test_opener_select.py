"""Synthetic controls for Experiment 05A. Never open the camera archive."""
from contextlib import nullcontext
from copy import deepcopy
from fractions import Fraction
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import av
import cv2
import numpy as np

import opener_select as select


def review(name, subject="unknown", movement="unknown", handoff="unknown", warnings=()):
    return dict(id=name, checks=dict(subject=subject, movement=movement, handoff=handoff),
                warnings=list(warnings))


def clip(name, subject=.15, reveal=.10):
    return dict(id=name, file=name+".mp4", subject=[subject]*15, reveal=[reveal]*15)


def texture(seed):
    noise = np.random.default_rng(seed).integers(30, 220, (384, 216), np.uint8)
    return cv2.GaussianBlur(noise, (5, 5), .9)


def pictures(mode):
    bg = texture(5)
    patch_image = texture(21)[80:230, :114]
    for i in range(75):
        if mode == "action":
            frame = bg.copy()
            frame[50+i:200+i, 52:166] = patch_image
            yield frame
        elif mode in ("right", "left"):
            yield np.roll(bg, i if mode == "right" else -i, axis=1)
        elif mode == "clipped":
            yield np.full_like(bg, 255)
        elif mode == "sky":
            yield np.full_like(bg, 164)
        elif mode == "jolts":
            yield np.roll(bg, (i % 2) * 5, axis=1)
        else:
            yield bg


class Decision(unittest.TestCase):
    def test_unknown_is_not_repair_and_extra_passes_are_not_repair(self):
        neutral = [review("a"), review("b", "pass"), review("c", "pass", "pass")]
        self.assertEqual(select.decide(neutral)[0], "a")
        neutral[0] = review("a", handoff="conflict")
        self.assertEqual(select.decide(neutral)[0], "a")

    def test_conflicts_passes_and_warnings_protected_together(self):
        items = [review("a", "conflict", "pass"),
                 review("lost strength", "pass", "unknown"),
                 review("new problem", "pass", "pass", "conflict"),
                 review("new warning", "pass", "pass", warnings=["clipping"]),
                 review("winner", "pass", "pass")]
        before = deepcopy(items)
        winner, log = select.decide(items)
        self.assertEqual(items, before)
        self.assertEqual(winner, "winner")
        self.assertEqual(log[1]["lost"], ["movement"])
        self.assertEqual(log[2]["new_conflicts"], ["handoff"])
        self.assertEqual(log[3]["new_warnings"], ["clipping"])
        self.assertEqual(log[4]["resolved"], ["subject"])

    def test_order_breaks_ties(self):
        items = [review("a", "conflict"), review("z", "pass"), review("b", "pass")]
        self.assertEqual(select.decide(items)[0], "z")

    def test_invalid_evidence(self):
        with self.assertRaises(ValueError):
            select.decide([review("a", "good")])


class Playback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        old = cv2.getNumThreads()
        cv2.setNumThreads(1)
        cls.addClassCleanup(cv2.setNumThreads, old)
        cls.shots = {mode: select._measure(pictures(mode)) for mode in
                     ("static", "action", "right", "left", "sky", "jolts", "clipped")}

    def test_single_peak_cannot_win_subject(self):
        item = clip("one", .11, .11)
        item["subject"][0] = .80
        self.assertEqual(select._subject(select._phrases(item))[0], "unknown")
        item["subject"][:6] = [.2]*6
        self.assertEqual(select._subject(select._phrases(item))[0], "unknown")
        self.assertEqual(select._subject(select._phrases(clip("all")))[0], "pass")

    def test_quiet_and_action_change_with_intent(self):
        for mode, expected in [("static", ("pass", "conflict")), ("action", ("conflict", "pass"))]:
            motion = self.shots[mode]["motion"]
            outcomes = tuple(select._movement(motion, m)[0] for m in ("quiet", "action"))
            self.assertEqual(outcomes, expected, motion)

    def test_no_credit_for_camera_pan_or_shake(self):
        for mode in ("right", "jolts"):
            motion = self.shots[mode]["motion"]
            self.assertGreater(motion["camera_p75"], .7)
            self.assertEqual(select._movement(motion, "action")[0], "conflict")
        self.assertTrue(self.shots["jolts"]["warnings"])

    def test_grain_and_empty_sky(self):
        self.assertFalse(self.shots["sky"]["warnings"])
        self.assertTrue(self.shots["clipped"]["warnings"])
        self.assertEqual(select._movement(self.shots["sky"]["motion"], "quiet")[0], "unknown")
        # Extra texture can raise detail, but cannot itself select a shot.
        self.assertGreater(self.shots["static"]["native_detail_median"],
                           self.shots["sky"]["native_detail_median"])
        values = [review(k, warnings=self.shots[k]["warnings"]) for k in ("sky", "static")]
        self.assertEqual(select.decide(values)[0], "sky")

    def test_noise_changing_every_frame_is_not_action(self):
        rng = np.random.default_rng(55)
        still = texture(17)
        noisy = select._measure(np.clip(still + rng.normal(0, 18, still.shape), 0, 255)
                                .astype(np.uint8) for _ in range(75))
        self.assertGreaterEqual(noisy["motion"]["active_pairs"], 15)
        self.assertFalse(noisy["motion"]["confirmed"])
        self.assertEqual(select._movement(noisy["motion"], "action")[0], "unknown")
        self.assertTrue(self.shots["action"]["motion"]["confirmed"])

    def test_handoff_checks_only_reliable_motion(self):
        def item(k):
            return dict(self.shots[k], phrases=select._phrases(clip(k)))
        right, left = item("right"), item("left")
        self.assertEqual(select._handoff(right, right, "continue")[0], "pass")
        self.assertEqual(select._handoff(right, left, "continue")[0], "conflict")
        self.assertEqual(select._handoff(right, left, "contrast")[0], "pass")
        self.assertEqual(select._handoff(right, item("sky"), "continue")[0], "unknown")

    def test_short_shot(self):
        with self.assertRaisesRegex(ValueError, "75"):
            select._measure([texture(17)]*2)

    def test_actual_gray_decode_and_pts_guards(self):
        stream = SimpleNamespace(thread_count=0)
        frames = []
        for i in (0, 2):
            f = av.VideoFrame.from_ndarray(np.full((1920,1080), 140, np.uint8), format="gray")
            f.pts, f.time_base = i, Fraction(1, 30)
            frames.append(f)
        movie = SimpleNamespace(streams=SimpleNamespace(video=[stream]), decode=lambda s: iter(frames))
        with patch.object(av, "open", return_value=nullcontext(movie)):
            reader = select._frames(dict(clip("demo"), active=[0, 656, 1080, 608]))
            self.assertEqual(next(reader).shape, (608, 1080))
            self.assertEqual(stream.thread_count, 1)
            with self.assertRaisesRegex(ValueError, "frame 1"):
                next(reader)

    def test_evaluate_snapshot_serializes_and_ignores_library_number(self):
        candidates = [clip("a", .08, .16), clip("b"), clip("c")]
        candidates[2]["num"] = 1
        candidates[1]["num"] = 999
        candidates[0]["num"] = 20
        before = deepcopy(candidates)
        second = clip("tail", .11, .17)
        with patch.object(select, "_frames", side_effect=lambda item: pictures("sky")):
            result = select.evaluate(candidates, second, dict(movement="quiet", handoff="free"))
        json.dumps(result, allow_nan=False)
        self.assertEqual(candidates, before)
        self.assertEqual(result["winner"], "b")
        self.assertEqual(result["baseline"], "a")
        self.assertTrue(result["reasons"])
        self.assertEqual(result["candidates"][1]["checks"]["handoff"], "pass")

    def test_refuses_invalid_inputs_before_reading_files(self):
        brief = dict(movement="free", handoff="continue")
        items = [clip(i) for i in "abcd"]
        broken = [dict(clip("a"), subject=[0.]*14), dict(clip("a"), reveal=[float("nan")]*15),
                  clip("b"), dict(clip("a"), file="d.mp4")]
        for bad in broken:
            with self.assertRaises(ValueError):
                select.evaluate([bad, *items[1:3]], items[-1], brief)
        with self.assertRaises(ValueError):
            select.evaluate(items[:2], items[-1], brief)
        with self.assertRaises(ValueError):
            select.evaluate(items[:3], items[-1], dict(brief, handoff="always"))


if __name__ == "__main__":
    unittest.main()
