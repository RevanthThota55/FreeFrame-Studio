"""Check the hardware-only contract without requiring a GPU on the test machine."""
from contextlib import redirect_stdout
from io import StringIO
import json
import math
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import MagicMock, patch

import numpy as np

import blood_prepare as prep
import gpu_prepare as gpu


def frame(i, fmt):
    return SimpleNamespace(pts=i, time_base=.01, time=i*.01, format=SimpleNamespace(name=fmt),
                           width=32, height=18, color_primaries=1, color_trc=1, colorspace=1,
                           interlaced_frame=False, is_corrupt=False, color_range=1)


ROW = dict(paths=["sample.mp4"], transfer="Rec.709", pix_fmt="yuv420p", width=32, height=18)


class HardwareChecks(TestCase):
    def test_decline_software_fallback(self):
        for active, fmt in [(True,"yuv420p"), (False,"cuda")]:
            with patch.object(prep.av, "open") as opening:
                ctx = opening.return_value.__enter__.return_value
                ctx.streams.video = [SimpleNamespace(time_base=.01, codec_context=SimpleNamespace(is_hwaccel=active))]
                ctx.decode.return_value = [frame(0,fmt)]
                with self.assertRaisesRegex(RuntimeError,"CPU fallback"):
                    list(prep.camera(ROW, [0.], hwaccel=object()))

    def test_transfer_only_selected_frames(self):
        def decoder(row, goal):
            return ( (i*.01, frame(i,"cuda")) for i in range(10) )
        with patch.object(prep,"VideoReformatter") as factory:
            copy = factory.return_value.reformat
            copy.side_effect = lambda f,format,threads: frame(f.pts,format)
            selected = list(prep.selected(ROW, [.01,.05,.08], decoder))
            self.assertEqual([x.pts for _,x in selected], [1,5,8])
            self.assertEqual(copy.call_count, 3)
            copy.side_effect = lambda f,format,threads: frame(8,format)
            with self.assertRaisesRegex(ValueError,"clock"):
                list(prep.selected(ROW, [.01], decoder))
            copy.side_effect = lambda f,format,threads: frame(f.pts,"nv12")
            with self.assertRaisesRegex(ValueError,"format"):
                list(prep.selected(ROW, [.01], decoder))

    def test_no_device_is_an_error(self):
        with patch.object(gpu,"accelerator", side_effect=RuntimeError("No CUDA")):
            with self.assertRaisesRegex(RuntimeError,"No CUDA"):
                list(gpu.nvdec(ROW, np.array([0.])))

    def test_gpu_prepare_always_uses_opencv_and_nvenc_is_explicit(self):
        for args, encoder in (([], None), (["--nvenc"], gpu.nvenc)):
            with patch.object(prep,"probe",return_value=ROW), patch.object(prep,"prepare",return_value={}) as run:
                with redirect_stdout(StringIO()) as stdout:
                    gpu.main(["prepare","cam.mov","--at","0","--frames","12","--out","a.mp4",*args])
                self.assertEqual(run.call_args.args[3],"opencv")
                self.assertIs(run.call_args.kwargs["decoder"],gpu.nvdec)
                self.assertIs(run.call_args.kwargs["encoder"],encoder)
                self.assertEqual(json.loads(stdout.getvalue())["encoder"],"h264_nvenc" if args else "libx264")
        params = gpu.nvenc("shot.mp4")
        self.assertEqual(params[params.index("-rc")+1], "constqp")
        self.assertEqual(params[params.index("-qp")+1], "16")
        self.assertIn("h264_nvenc", params)
        self.assertIn("-n", params)

    def test_core_does_not_claim_hardware_results(self):
        with self.assertRaisesRegex(ValueError, "reference"):
            prep.prepare(ROW, {}, Path("ignored.mp4"), "core", decoder=gpu.nvdec)
        with self.assertRaisesRegex(ValueError, "reference"):
            prep.prepare(ROW, {}, Path("ignored.mp4"), "core", encoder=gpu.nvenc)

    @skipUnless(shutil.which("ffmpeg"), "Needs the local FFmpeg")
    def test_encoder_audit_compares_the_original_sample_range(self):
        # Encode a lossless, known offset in limited-range luma. The raw
        # reference needs the same colour tags to avoid a second conversion.
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            ref = np.full((48,64), 128, np.uint8)
            ref[:32] = np.arange(64,dtype=np.uint8) * 3 + 18
            movie = ref.copy()
            movie[:32] += 2
            (folder/"input.yuv").write_bytes(movie.tobytes())
            gpu.cv.run(gpu.cv.FF + ["-v","error","-f","rawvideo","-pixel_format","yuv420p",
                        "-video_size","64x32","-framerate","30",*gpu.cv.COLOR,"-i",folder/"input.yuv",
                        "-c:v","libx264","-crf","0","-threads","1",*gpu.cv.COLOR,folder/"test.mp4"])
            def source(row, shot, goal, path, engine, encoder):
                path.write_bytes(ref.tobytes())
            shot = dict(frame_size=[64,32],start=0,end=1,source_time=0,cue=0,speed=[[0,1],[1,1]])
            trials = [dict(file="test.mp4")]
            with patch.object(prep,"encode",side_effect=source):
                gpu.quality_report(ROW, shot, folder, trials)
            self.assertAlmostEqual(trials[0]["luma_psnr_db"],20*math.log10(255/2),places=5)
            self.assertTrue(0 < trials[0]["ssim"] < 1)

    def test_round_order_and_picture_failure(self):
        calls = []
        def run(row, shot, movie, engine, decoder):
            calls.append(decoder)
            self.assertEqual(engine, "opencv")
            movie.touch()
            return dict(pts=[0.], crop_xy=[[0,0]], crop_size=[8,8])
        with tempfile.TemporaryDirectory() as tmp, patch.object(prep,"prepare",side_effect=run), \
                patch.object(prep,"decoded_ids",side_effect=[["a"],["a"],["b"],["a"]]), \
                patch.object(gpu,"source_audit",return_value=dict(passed=True, frames=1)):
            dest = Path(tmp)/"measure"
            report = gpu.benchmark(ROW, dict(start=0,end=1), dest, 2)
            self.assertEqual(calls,[None,gpu.nvdec,gpu.nvdec,None])
            self.assertFalse(report["passed"])
            self.assertEqual(report["trials"][2]["audit"]["changed_pictures"],[0])
            self.assertTrue((dest/"report.json").exists())
            with self.assertRaises(FileExistsError):
                gpu.benchmark(ROW, dict(start=0,end=1), dest, 2)

    def test_encoding_trial_allows_only_compression_differences(self):
        for problem in (None, "source", "position", "size", "time"):
            def run(row, shot, movie, engine, decoder, encoder=None):
                movie.touch()
                self.assertIs(encoder, gpu.nvenc if decoder else None)
                error = problem if decoder else None
                return dict(pts=[.02 if error == "time" else 0.],
                            crop_xy=[[2 if error == "position" else 0, 0]],
                            crop_size=[6 if error == "size" else 8, 8])
            with self.subTest(problem=problem), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(prep,"prepare",side_effect=run), \
                    patch.object(prep,"decoded_ids",side_effect=[["a"],["b"]]), \
                    patch.object(gpu,"source_audit",return_value=dict(passed=problem != "source")), \
                    patch.object(gpu,"quality_report") as quality:
                report = gpu.benchmark(ROW, dict(start=0,end=1), Path(tmp)/"trial", 1, test_encoding=True)
                self.assertEqual(report["passed"], problem is None)
                self.assertFalse(report["exact_outputs"])
                self.assertEqual(report["trials"][1]["audit"]["changed_pictures"], [0])
                quality.assert_called_once()

    def test_source_checks_include_colour_and_times(self):
        def data(pixel, timestamp=1):
            f=frame(timestamp,"yuv420p")
            f.to_ndarray = MagicMock(return_value=np.array([10, 20, pixel],np.uint8))
            yield f.time, f
        with patch.object(gpu.cv,"schedule",return_value=np.array([.01])):
            for pair, expected in [((data(4),data(5)),([0],[])), ((data(4),data(4,2)),([],[0])),
                                   ((data(4),data(4)),([],[]))]:
                with patch.object(prep,"selected",side_effect=pair):
                    result = gpu.source_audit(ROW, {})
                self.assertEqual((result["different_pixels"],result["different_times"]),expected)
                self.assertEqual(result["passed"], expected == ([], []))
