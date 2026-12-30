"""Closed video groups, locked audio, verification, and a real small revision."""

from copy import deepcopy
from pathlib import Path
import random
import shutil
import tempfile
import unittest
from unittest.mock import patch
import wave

import av

import blood_revision as rev


def packet_map(n, keys):
    return b"".join(rev.PACKET.pack(i in keys, i) for i in range(n))


def clip(track, start, end, name):
    return dict(track=track, start=start, end=end, sha256=name)


def planners():
    yield rev.PythonPlanner()
    if rev.LIBRARY.is_file():
        yield rev.BloodPlanner()


class PacketPlans(unittest.TestCase):
    def test_changed_intro_rebuilds_first_four_frames_under_unchanged_overlay(self):
        before = [clip("V1", 0, 75, "old"), clip("V1", 75, 375, "tail"),
                  clip("V2", 62, 84, "light"), clip("A1", 0, 375, "mix")]
        after = [dict(before[0], sha256="new"), *before[1:]]
        old, new = rev.records(375, before, after)
        for planner in planners():
            packets = packet_map(375, [0, 30, 60, 79, 109])
            self.assertEqual(planner.span(old, new, packets), 79)
            self.assertEqual(planner.span(old, old, packets), 0)

    def test_overlay_and_shifted_source_affect_the_correct_groups(self):
        before = [clip("V1", 0, 90, "same"), clip("V2", 40, 45, "light")]
        for after in [[before[0]], [before[0], clip("V2", 41, 45, "light")]]:
            old, new = rev.records(90, before, after)
            for planner in planners():
                self.assertEqual(planner.span(old, new, packet_map(90, [0, 30, 60])), 30 << 32 | 60)

    def test_unsupported_samples_and_nal_boundaries(self):
        for planner in planners():
            for data in [b"", b"\0\0\0\0", bytes([0,0,0,3,101]), bytes([0,0,0,1,128]),
                         bytes([0,0,0,1,103]), bytes([0,0,0,1,101,0,0,0,1,65])]:
                self.assertEqual(planner.idr(data), rev.MAX)
            self.assertEqual(planner.idr(bytes([0,0,0,1,6,0,0,0,1,101])), 1)
            self.assertEqual(planner.idr(bytes([0,0,0,1,65])), 0)

    def test_no_safe_start_or_packet_crossing(self):
        old = bytes(100)
        for planner in planners():
            for packets in [packet_map(5, [2]), packet_map(4, [0]),
                            b"".join(rev.PACKET.pack(i in (0,2), j)
                                     for i, j in enumerate([0,3,2,1,4]))]:
                self.assertEqual(planner.span(old, old, packets), rev.MAX)

    @unittest.skipUnless(rev.LIBRARY.is_file(), "Optional Blood build")
    def test_200_random_windows_against_group_enumeration(self):
        rng = random.Random(20261230)
        native = rev.BloodPlanner()
        for _ in range(200):
            n = rng.randint(2, 400)
            keys = [0] + [i for i in range(1, n) if rng.random() < .09] + [n]
            edits = rng.sample(range(n), rng.randint(1, min(5, n)))
            data = bytearray(20*n)
            for i in edits:
                data[i*20+rng.randrange(8)] = 71
            spans = [(a,b) for a,b in zip(keys, keys[1:]) if any(a <= i < b for i in edits)]
            expected = (spans[0][0] << 32) | spans[-1][1]
            self.assertEqual(native.span(bytes(20*n), bytes(data), packet_map(n, keys)), expected)

    def test_clock_and_source_guards(self):
        from fractions import Fraction
        self.assertEqual(rev.frame_index(512, Fraction(1,15360)), 1)
        with self.assertRaises(ValueError):
            rev.frame_index(511, Fraction(1,15360))
        with self.assertRaises(ValueError):
            rev.inspect_plan(dict(frames=3, size=[1080,1920], fps=30, markers=[],
                                  clips=[dict(file="a", track=t, start=0, end=3, gain=4)
                                         for t in ["V1", "A1"]]))

    def test_reject_modified_snapshot(self):
        with self.assertRaisesRegex(ValueError, "Snapshot"):
            rev.plan_range({"snapshot_id": "bad"}, {}, rev.PythonPlanner())


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Local FFmpeg required")
class RenderChecks(unittest.TestCase):
    def test_rebuild_group_and_protect_other_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clips = []
            for name in ("black", "yellow", "blue"):
                dest = root / f"{name}.mp4"
                rev.run(rev.FF + ["-v", "error", "-f", "lavfi", "-i",
                                  f"color={name}:size=1080x1920:r=30", "-frames:v", "30",
                                  "-c:v", "libx264", "-threads", "1", "-preset", "ultrafast",
                                  "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
                                  *rev.COLOR, "-movflags", "+write_colr", dest])
                clips.append(dict(track="V1", file=str(dest), start=0, end=30))
            sound = root / "quiet.wav"
            with wave.open(str(sound), "wb") as f:
                f.setparams((2, 2, 48000, 0, "NONE", ""))
                f.writeframes(bytes(2 * 48000 * 4))
            plan = dict(frames=60, fps=30, size=[1080,1920], markers=[],
                        clips=[clips[0], dict(clips[1], start=30, end=60),
                               dict(track="A1", file=str(sound), start=0, end=60)])
            base = root / "base.mp4"
            rev.timeline.render(plan, base)
            frozen = rev.freeze(plan, base)
            changed = deepcopy(plan)
            changed["clips"][0] = clips[2]
            with self.assertRaisesRegex(ValueError, "No media changed"):
                rev.revise(frozen, plan, root/"unchanged.mp4", "python")
            with self.assertRaises(FileExistsError):
                rev.revise(frozen, changed, base, "python")
            engine = "blood" if rev.LIBRARY.is_file() else "python"
            target = root / "new.mp4"
            with patch.object(rev, "verify_packets", side_effect=ValueError("bad output")):
                with self.assertRaisesRegex(ValueError, "bad output"):
                    rev.revise(frozen, changed, target, engine)
            self.assertFalse(target.exists())
            report = rev.revise(frozen, changed, target, engine)
            self.assertEqual((report["encoded"],report["reused"]), (30,30))
            self.assertTrue(report["audio"]["passed"])
            with av.open(str(target)) as f:
                f.streams.video[0].thread_count = 1
                colors = [tuple(frame.to_ndarray(format="rgb24")[0,0]) for frame in f.decode(video=0)]
            self.assertEqual(len(colors), 60)
            self.assertGreater(colors[0][2], 200)
            self.assertGreater(colors[30][0], 200)
            self.assertLess(colors[30][2], 30)
            second = deepcopy(plan)
            second["clips"][1]["file"] = clips[2]["file"]
            second_target = root / "second.mp4"
            result = rev.revise(frozen, second, second_target, engine)
            self.assertEqual((result["start"],result["end"]), (30,60))
            with av.open(str(second_target)) as f:
                f.streams.video[0].thread_count = 1
                last = [tuple(frame.to_ndarray(format="rgb24")[0,0]) for frame in f.decode(video=0)]
            self.assertLess(max(last[29]), 10)
            self.assertGreater(last[30][2], 200)
            all_changed = deepcopy(changed)
            all_changed["clips"][1]["file"] = clips[2]["file"]
            with self.assertRaisesRegex(ValueError, "All groups"):
                rev.revise(frozen, all_changed, root / "all.mp4", engine)
            # A renamed copy is equivalent. Changing the bytes at the same path is not.
            moved = root / "copy.wav"
            shutil.copyfile(sound, moved)
            changed["clips"][-1]["file"] = str(moved)
            self.assertEqual(rev.revise(frozen, changed, None, engine)["encoded"], 30)
            moved.write_bytes(b"altered")
            with self.assertRaisesRegex(ValueError, "Locked audio"):
                rev.revise(frozen, changed, None, engine)
            self.assertEqual(rev.digest(base), frozen["sha256"])
            with self.assertRaisesRegex(ValueError, "Approved export"):
                rev.revise(dict(frozen, master=str(target),
                                snapshot_id=rev.snapshot_id(dict(frozen, master=str(target)))),
                           changed, None, engine)
