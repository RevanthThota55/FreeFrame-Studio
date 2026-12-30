"""Camera plane, timestamp, tracking and shot preparation regressions."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import blood_prepare as prep
import cinema_video as cv


class CameraMath(unittest.TestCase):
    def test_padded_and_tiled_camera_crops(self):
        rng = np.random.default_rng(529)
        engines = [prep.Cropper("opencv")]
        if prep.LIBRARY.is_file():
            engines.append(prep.Cropper("blood"))
        for dtype in (np.uint8, np.uint16):
            for turn in range(4):
                for _ in range(30):
                    w, h, pad = map(int, rng.integers([2, 2, 0], [145, 141, 24]))
                    source = rng.integers(0, 256 if dtype == np.uint8 else 1024, (h,w+pad), dtype=dtype)
                    rotated = np.rot90(source[:, :w], turn)
                    dh, dw = [int(rng.integers(1, n+1)) for n in rotated.shape]
                    y, x = [int(rng.integers(0, n-m+1)) for n, m in zip(rotated.shape, (dh, dw))]
                    for fn in engines:
                        target = np.full((dh, dw), 71, dtype)
                        fn.plane(source, w, turn, x, y, target)
                        np.testing.assert_array_equal(target, rotated[y:y+dh, x:x+dw])

    def test_command_defaults_to_opencv_and_preserves_explicit_engines(self):
        for engine in (None, "blood", "core"):
            args = ["prepare","sample.mp4","--at","0","--frames","6","--out","shot.mp4"]
            if engine:
                args += ["--engine", engine]
            with patch.object(prep,"probe",return_value={}), patch.object(prep,"prepare",return_value={}) as run:
                with redirect_stdout(StringIO()) as output:
                    prep.main(args)
                self.assertEqual(json.loads(output.getvalue())["engine"], engine or "opencv")
                self.assertEqual(run.call_args.args[3], engine or "opencv")


class StudioRoute(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.work = Path(scratch.name)
        self.target = self.work/"shot.mp4"
        self.row = dict(paths=[str(self.work/"camera.mov")], width=3840, height=2160, fps=59.94,
                        duration=10, id="identity", num=17, rotation=-90, turn=0, transfer="HLG")
        self.shot = dict(start=50, end=80, cue=50, source_time=.5, speed=[[0,.6],[1,.6]])
        self.probed = dict(self.row, rotation=270, chroma="left", pix_fmt="yuv420p10le")

    def test_fresh_camera_keeps_library_identity_and_motion_receipt(self):
        with patch.object(prep,"probe",return_value=self.probed), patch.object(cv,"render") as fallback, \
                patch.object(prep,"prepare",return_value={"crop_xy":[[6,0]],"max_error_ms":.567}) as fast:
            rec = cv.render_auto(self.row,self.shot,self.work,self.target)
        fallback.assert_not_called()
        self.assertEqual(fast.call_args.kwargs["engine"],"opencv")
        self.assertIs(fast.call_args.kwargs["decoder"], prep.studio_camera)
        self.assertEqual(rec["camera_engine"],"opencv")
        self.assertEqual((rec["asset"], rec["source"], rec["file"]),
                         (self.row["id"], self.row["paths"][0], str(self.target)))
        self.assertEqual((rec["crop_xy"], rec["max_error_ms"]), ([[6,0]], .57))

    def test_skip_existing_tracking_and_nonstandard_shots_without_probing(self):
        with patch.object(prep,"probe") as probe, patch.object(cv,"render",return_value={}) as fallback:
            for extra in (dict(half_step=True), dict(frame_size=[288,512]), dict(end=351), dict(box=[0,0,.4,.4])):
                cv.render_auto(self.row,dict(self.shot,**extra),self.work,self.target)
            cv.render_auto(dict(self.row,width=1920,height=1080),self.shot,self.work,self.target)
            start, log, raw = cv.proxy_paths(self.row,self.work,cv.schedule(self.shot))
            self.assertAlmostEqual(start,.43)
            self.assertEqual(log.name, "proxy17_0.430000_1.080000.json")
            log.touch()
            raw.touch()
            result = cv.render_auto(self.row,self.shot,self.work,self.target)
            self.assertEqual(result["camera_engine"],"core")
            probe.assert_not_called()
            self.assertEqual(fallback.call_count, 6)

    def test_unsupported_or_failed_fast_path_uses_core_without_publishing_over_existing_output(self):
        with patch.object(cv,"render",return_value={}) as fallback, \
                patch.object(prep,"prepare",side_effect=ValueError("bad timing")) as fast:
            for changes in (dict(width=1920),dict(transfer="Rec.709"),dict(rotation=0),dict(chroma="center"),{}):
                with patch.object(prep,"probe",return_value=dict(self.probed,**changes)):
                    result = cv.render_auto(self.row,self.shot,self.work,self.target)
                self.assertEqual(result["camera_engine"],"core")
            self.target.write_bytes(b"keep")
            with self.assertRaises(FileExistsError):
                cv.render_auto(self.row,self.shot,self.work,self.target)
            self.assertEqual(self.target.read_bytes(), b"keep")
            self.assertEqual(fallback.call_count, 5)
            self.assertEqual(fast.call_count, 1)


class CameraSafety(unittest.TestCase):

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
    def test_studio_clock_matches_the_existing_proxy_on_fractional_camera_offsets(self):
        # Resolve reopens the camera file against the stored Studio clock at 1 us tolerance.
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp)
            src = dest / "fractional.mp4"
            cv.run(cv.FF+["-v","error","-f","lavfi","-i","testsrc2=s=320x180:r=60000/1001",
                          "-frames:v","115","-c:v","libx264","-threads","1","-preset","ultrafast",
                          "-bsf:v","h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
                          "-pix_fmt","yuv420p",*cv.COLOR,"-video_track_timescale","600",
                          "-chroma_sample_location","left",src])
            row = prep.probe(src)
            for start in (.101567, .107391, .470833):
                shot = dict(start=0,end=63,cue=0,source_time=start,speed=[[0,.61],[1,.61]])
                _, goal, _, expected, _ = cv.proxy(row, shot, dest)
                actual = np.array([ts for ts, _ in prep.selected(row,goal,prep.studio_camera)])
                np.testing.assert_allclose(actual, expected, rtol=0, atol=.000001)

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
