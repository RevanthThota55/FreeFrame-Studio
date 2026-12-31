"""Precise revisions, including decoded checks against disposable local video."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np

import blood_revision as rev
import revision_exact as exact


class Locks(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(track="V1", start=a, end=a+12, sha256="same") for a in (0, 12, 24)]
        self.rows += [dict(track=t, start=0, end=36, sha256="same") for t in ("V2", "A1", "A2", "A3")]
        self.frozen = dict(marker_frames=[8], clips=deepcopy(self.rows))
        self.plan = dict(frames=36, markers=[dict(frame=8)])
        self.rows[0]["sha256"] = "new"

    def test_original_permission_is_exact_and_each_range_covers_one_change(self):
        for ranges in (None, [], [(0, 11)], [(0, 13)], [(0, 12), (0, 12)], [(-1, 12)], [(False, 12)]):
            with self.subTest(ranges=ranges), self.assertRaises(ValueError):
                exact._changes(self.frozen, self.plan, self.rows, ranges)
        self.rows[2]["sha256"] = "also new"
        changes, spans = exact._changes(self.frozen, self.plan, self.rows, [(24, 36), (0, 12)])
        self.assertEqual(spans, [(0, 12), (24, 36)])
        self.assertEqual(len(changes), 2)
        for ranges in [[(0, 12)], [(0, 36)]]:
            with self.assertRaisesRegex(ValueError, "exactly"):
                exact._changes(self.frozen, self.plan, self.rows, ranges)
        self.rows[1]["sha256"] = "new"
        with self.assertRaisesRegex(ValueError, "Every shot"):
            exact._changes(self.frozen, self.plan, self.rows, [(0, 12), (12, 24), (24, 36)])

    def test_graphics_audio_cuts_cues_and_old_snapshots(self):
        for i in range(3, 7):
            changed = deepcopy(self.rows)
            changed[i]["sha256"] = "new"
            with self.assertRaisesRegex(ValueError, "sound or graphics"):
                exact._changes(self.frozen, self.plan, changed, [(0, 12)])
        self.rows[0]["end"] = self.rows[1]["start"] = 11
        with self.assertRaisesRegex(ValueError, "cuts"):
            exact._changes(self.frozen, self.plan, self.rows, [(0, 11)])
        self.plan["markers"][0]["frame"] = 9
        with self.assertRaisesRegex(ValueError, "cue times"):
            exact._changes(self.frozen, self.plan, self.rows, [(0, 11)])
        self.frozen.pop("marker_frames")
        with self.assertRaisesRegex(ValueError, "Freeze the original"):
            exact._changes(self.frozen, self.plan, self.rows, [(0, 11)])

    def test_runs_include_both_movie_ends(self):
        self.assertEqual(exact._ranges(np.array([True, True, False, True])), [[0, 2], [3, 4]])
        self.assertEqual(exact._ranges(np.zeros(28, dtype=bool)), [])

    def test_each_requested_shot_must_contain_a_real_picture_change(self):
        decoded = dict(changed_ranges=[[0, 11]], outside_ranges=[])
        with self.assertRaisesRegex(ValueError, "No visible picture change"):
            exact._check_result(decoded, [(0, 11), (22, 33)])
        exact._check_result(dict(changed_ranges=[[0, 22]], outside_ranges=[]), [(0, 11), (11, 22)])

    def test_cli_never_ignores_a_lock_or_reuses_a_report(self):
        for args in (["--exact"], ["--allow", "0", "12"],
                     ["--exact", "--allow", "0", "12", "--engine", "blood"]):
            with self.assertRaises(SystemExit), redirect_stderr(StringIO()), patch.object(rev, "read") as read:
                rev.main(["revise", "old", "new", "--plan-only", *args])
            read.assert_not_called()
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp)/"result.json"
            args = ["revise", "old", "new", "--exact", "--allow", "0", "12", "--plan-only",
                    "--report", str(report)]
            with self.assertRaises(SystemExit), redirect_stderr(StringIO()), patch.object(rev, "read", return_value={}):
                rev.main(args)
            self.assertEqual(rev.read(report)["status"], "refused")
            original = report.read_bytes()
            with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                rev.main(args)
            self.assertEqual(report.read_bytes(), original)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Local FFmpeg required")
class EncodedLocks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = root = Path(tmp.name)
        for color in ("black", "red", "blue"):
            rev.run(rev.FF + ["-v", "error", "-f", "lavfi", "-i", f"color={color}:size=1080x1920:r=30",
                              "-frames:v", "11", "-c:v", "libx264", "-threads", "1", "-preset", "ultrafast",
                              "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
                              *rev.COLOR, "-movflags", "+write_colr", root/f"{color}.mp4"])
        with wave.open(str(root/"test.wav"), "wb") as f:
            f.setparams((2, 2, 48000, 0, "NONE", ""))
            samples = np.zeros((33*1600, 2), dtype="<i2")
            samples[17::3000, 0] = 600
            samples[30::4000, 1] = -700
            f.writeframes(samples.tobytes())
        clips = [dict(track="V1", start=x, end=x+11, file=str(root/"black.mp4")) for x in (0, 11, 22)]
        clips.append(dict(track="A1", start=0, end=33, file=str(root/"test.wav")))
        cls.plan = dict(frames=33, size=[1080, 1920], fps=30, clips=clips, markers=[dict(frame=6, label="Cue")])
        cls.master = root/"base.mp4"
        with redirect_stdout(StringIO()):
            rev.timeline.render(cls.plan, cls.master, independent_cuts=True)
        cls.snapshot = rev.freeze(cls.plan, cls.master)
        cls.opening = deepcopy(cls.plan)
        cls.opening["clips"][0]["file"] = str(root/"blue.mp4")

    def test_replace_two_disjoint_shots_then_another_on_the_new_master(self):
        both = deepcopy(self.opening)
        both["clips"][2]["file"] = str(self.root/"red.mp4")
        target = self.root/"both.mp4"
        ranges = [(0, 11), (22, 33)]
        dry = exact.revise(self.snapshot, both, None, ranges)
        self.assertEqual((dry["status"], dry["to_encode"], dry["to_copy"]), ("planned", 22, 11))
        with patch.object(rev, "encode_window", wraps=rev.encode_window) as encoder:
            actual = exact.revise(self.snapshot, both, target, ranges)
        self.assertEqual([c.args[1:3] for c in encoder.call_args_list], ranges)
        self.assertEqual(actual["decoded"]["changed_ranges"], [[0, 11], [22, 33]])
        self.assertEqual(actual["decoded"]["protected_frames"], 11)
        self.assertEqual(actual["decoded"]["outside_frames"], 0)
        self.assertGreaterEqual(actual["decoded"]["decoded_stereo_samples"], 33*1600)
        self.assertTrue(actual["decoded"]["audio_samples_identical"])
        saved = rev.freeze(both, target)
        middle = deepcopy(both)
        middle["clips"][1]["file"] = str(self.root/"red.mp4")
        third = self.root/"third.mp4"
        row = exact.revise(saved, middle, third, [(11, 22)])
        self.assertEqual(row["decoded"]["changed_ranges"], [[11, 22]])
        self.assertEqual(row["reused"], 22)
        self.assertEqual(rev.digest(target), saved["sha256"])
        self.assertEqual(rev.digest(self.master), self.snapshot["sha256"])

    def test_no_independent_frame_means_refusal_on_an_older_master(self):
        old = self.root/"old.mp4"
        with redirect_stdout(StringIO()):
            rev.timeline.render(self.plan, old)
        saved = rev.freeze(self.plan, old)
        target = self.root/"unsafe.mp4"
        with self.assertRaisesRegex(ValueError, "independent picture"), patch.object(rev, "encode_window") as enc:
            exact.revise(saved, self.opening, target, [(0, 11)])
        enc.assert_not_called()
        self.assertFalse(target.exists())

    def test_no_output_after_verification_failure_or_path_collision(self):
        with self.assertRaises(FileExistsError):
            exact.revise(self.snapshot, self.opening, self.master, [(0, 11)])
        target = self.root/"failed.mp4"
        with patch.object(exact, "compare_decoded", return_value=dict(outside_ranges=[[11, 12]])):
            with self.assertRaisesRegex(ValueError, "Protected pictures changed"):
                exact.revise(self.snapshot, self.opening, target, [(0, 11)])
        self.assertFalse(target.exists())
        self.assertEqual(rev.digest(self.master), self.snapshot["sha256"])

    def test_cli_receipt_checked_and_unchanged_media_rejected(self):
        root = self.root
        (root/"saved.json").write_text(json.dumps(self.snapshot), encoding="utf-8")
        (root/"changed.json").write_text(json.dumps(self.opening), encoding="utf-8")
        with redirect_stdout(StringIO()):
            rev.main(["revise", str(root/"saved.json"), str(root/"changed.json"), "--exact", "--allow", "0", "11",
                      "--out", str(root/"cli.mp4"), "--report", str(root/"cli.json")])
        receipt = rev.read(root/"cli.json")
        self.assertEqual(receipt["status"], "verified")
        self.assertEqual(receipt["output_sha256"], rev.digest(root/"cli.mp4"))
        self.assertEqual(receipt["decoded"]["outside_ranges"], [])
        mismatch = exact.compare_decoded(self.master, root/"cli.mp4", 33, [(11, 22)])
        self.assertEqual(mismatch["outside_ranges"], [[0, 11]])
        with self.assertRaisesRegex(ValueError, "No media changed"):
            exact.revise(self.snapshot, self.plan, None, [(0, 11)])

    def test_bad_audio_and_wrong_media_fail_independently_of_packet_comparison(self):
        silent = self.root/"silenced.mp4"
        rev.run(rev.FF + ["-v", "error", "-i", self.master, "-f", "lavfi", "-i",
                          "anullsrc=r=48000:cl=stereo", "-map", "0:v", "-map", "1:a", "-t", "1.1",
                          "-c:v", "copy", "-c:a", "aac", "-threads", "1", "-n", silent])
        with self.assertRaisesRegex(ValueError, "Decoded audio differs"):
            exact.compare_decoded(self.master, silent, 33, [(0, 11)])
        bad = deepcopy(self.opening)
        bad["clips"][0]["file"] = str(self.master)
        with self.assertRaisesRegex(ValueError, "one silent prepared shot"):
            exact.revise(self.snapshot, bad, None, [(0, 11)])
