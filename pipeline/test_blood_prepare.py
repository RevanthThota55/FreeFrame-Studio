"""Camera plane, timestamp, tracking and shot preparation regressions."""
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import blood_prepare as prep
import cinema_video as cv


class CameraMath(unittest.TestCase):
    @unittest.skipUnless(prep.LIBRARY.is_file(), "Build the optional Blood library")
    def test_padded_and_tiled_camera_crops(self):
        rng = np.random.default_rng(529)
        run = prep.Cropper("blood")
        control = prep.Cropper("opencv")
        for dtype in (np.uint8, np.uint16):
            for turn in range(4):
                for _ in range(30):
                    w, h, pad = map(int, rng.integers([2, 2, 0], [145, 141, 24]))
                    source = rng.integers(0, 256 if dtype == np.uint8 else 1024, (h,w+pad), dtype=dtype)
                    rotated = np.rot90(source[:, :w], turn)
                    dh, dw = [int(rng.integers(1, n+1)) for n in rotated.shape]
                    y, x = [int(rng.integers(0, n-m+1)) for n, m in zip(rotated.shape, (dh, dw))]
                    for fn in (run, control):
                        target = np.full((dh, dw), 71, dtype)
                        fn.plane(source, w, turn, x, y, target)
                        np.testing.assert_array_equal(target, rotated[y:y+dh, x:x+dw])

    def test_stream_tracking_matches_full_tracking(self):
        rng = np.random.default_rng(11)
        base = rng.integers(0, 255, (72,128), np.uint8)
        frames = np.stack([np.roll(base, (i//5, i//3), (0,1)) for i in range(58)])
        row = dict(width=3840,height=2160,rotation=0,turn=0)
        for box in (None, [.1,.1,.75,.8]):
            shot = dict(zoom=1.09, box=box)
            expected = cv.framing(row, shot, frames)
            follow = prep.Tracker(row, shot)
            used = []
            for i, proxy in enumerate(frames):
                follow.push(proxy)
                if i >= prep.LOOKAHEAD:
                    used.append(follow.plan()[2][i-prep.LOOKAHEAD])
            used.extend(follow.plan()[2][len(used):])
            np.testing.assert_array_equal(used, expected[2])
            self.assertEqual(follow.plan()[3], expected[3])

    def test_real_times_and_invalid_speed(self):
        times = [.1, .121, .151, .19, .242, .27]
        goal = np.array([.112, .155, .179, .249])
        results = list(prep.select(iter((t, str(t)) for t in times), goal))
        self.assertEqual([a for a,b in results], [times[i] for i in cv.closest_frames(times, goal)])
        for pts, targets in [([0,.05],[.01,.02]), ([0,.1],[0,.14]), ([.01,.01],[.004,.026])]:
            with self.assertRaises(ValueError):
                list(prep.select(((t, None) for t in pts), np.array(targets)))

    def test_invalid_metadata(self):
        with self.assertRaises(ValueError):
            prep.source_color(dict(color_range="pc",pix_fmt="yuv420p",color_transfer="bt709"))
        with self.assertRaises(ValueError):
            prep.source_color(dict(color_range="tv",pix_fmt="yuv420p10le",color_transfer="smpte2084"))

    def test_audit_fails_on_motion_timing_and_picture_even_if_duration_matches(self):
        base = dict(pts=[2.,2.016667], crop_size=[4,6], crop_xy=[[0,0],[2,2]])
        expected = base, ["first","last"]
        for changes in (dict(pts=[2.,2.017]), dict(crop_xy=[[2,2],[2,2]]), dict(crop_size=[2,4])):
            self.assertFalse(prep.compare(expected, (dict(base, **changes), expected[1]))["passed"])
        bad = prep.compare(expected, (base, ["first","bad"]))
        self.assertFalse(bad["passed"])
        self.assertEqual(bad["changed_pictures"], [1])
        with self.assertRaises(ValueError):
            prep.compare(expected, (base, ["first"]))

    def test_camera_memory_guards(self):
        run = prep.Cropper("opencv")
        src = np.zeros((34,32), np.uint16)
        for out in (src, src[:7], np.empty((8,6),np.float32), np.zeros((6,8), np.uint16).T):
            with self.assertRaises(ValueError):
                run.plane(src, 32, 0, 0, 0, out)
        for args in ((32,0,-1,1),(32,0,26,1),(32,3,1,25),(33,0,0,0)):
            with self.assertRaises(ValueError):
                run.plane(src, *args, np.empty((8,8), np.uint16))


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Local FFmpeg required")
class ShotChecks(unittest.TestCase):
    def test_rebuild_full_shot_against_original_renderer(self):
        # Isolate the camera pixels from multithreaded lossy encoder decisions.
        # The CLI benchmark always uses the normal encoder and compares every picture.
        original_encoder = cv.shot_encoder

        def lossless(movie):
            args = original_encoder(movie)
            args[args.index("-threads") + 1] = "1"
            args[args.index("-crf") + 1] = "0"
            return args

        with tempfile.TemporaryDirectory() as temp, patch.object(cv, "shot_encoder", lossless):
            dest = Path(temp)
            src = dest / "camera.mp4"
            cv.run(cv.FF+["-v","error","-f","lavfi","-i","testsrc2=s=640x360:r=60",
                          "-frames:v","58","-c:v","libx264","-threads","1","-preset","ultrafast",
                          "-bsf:v","h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
                          "-pix_fmt","yuv420p",*cv.COLOR,"-chroma_sample_location","left",src])
            row = prep.probe(src, -90)
            shot = dict(start=0,end=51,cue=0,source_time=.05,speed=[[0,.5],[1,.5]],
                        frame_size=[144,256],stabilize=0,zoom=1.1,fade_out=5)
            target = dest / "new.mp4"
            ref = dest / "original.mp4"
            reference = cv.render(row, shot, dest, ref)
            engine = "blood" if prep.LIBRARY.exists() else "opencv"
            info = prep.prepare(row, shot, target, engine)
            self.assertLessEqual(info["peak_held_frames"], prep.LOOKAHEAD + prep.BATCH)
            self.assertEqual(info["crop_xy"], reference["crop_xy"])
            self.assertEqual(prep.decoded_ids(ref), prep.decoded_ids(target))
            with self.assertRaises(FileExistsError):
                prep.prepare(row, shot, target, engine)
            bad = dest / "bad.mp4"
            with self.assertRaises(ValueError):
                prep.prepare(row, dict(shot,half_step=True), bad, engine)
            self.assertFalse(bad.exists())
            with patch.object(prep,"metadata", return_value=[]):
                with self.assertRaises(ValueError):
                    prep.prepare(row, dict(shot,end=6), bad, engine)
            self.assertFalse(bad.exists())
