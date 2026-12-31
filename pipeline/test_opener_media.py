"""Small, synthetic, isolated checks for the five-second blind trial."""
from pathlib import Path
import json
import shutil
import subprocess
import tempfile
import unittest
import wave

import av
import numpy as np

import opener_media as media


SIZE = (90, 160)


def shot(path, pattern, frames=75):
    subprocess.run([
        'ffmpeg', '-nostdin', '-v', 'error', '-filter_threads', '1', '-threads', '1',
        '-f', 'lavfi', '-i', f'{pattern}=size=90x160:rate=30',
        '-frames:v', str(frames), '-an', '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
        '-threads', '1', '-preset', 'veryfast', '-g', '15', '-bf', '2', '-crf', '12',
        '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709',
        '-color_range', 'tv',
        '-bsf:v', 'h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1',
        '-metadata', 'title=secret shot name',
        '-metadata:s:v:0', 'handler_name=secret shot name', '-n', str(path)
    ], check=True)
    return path


def sound(path, shift=0, samples=240000):
    # Seeded, band-limited noise with independent left and right channels.
    values = np.random.default_rng(45).normal(0, 1300, size=(samples, 2))
    values = np.roll(values + np.roll(values, 1, axis=0), shift, axis=0)
    with wave.open(str(path), 'wb') as out:
        out.setparams((2, 2, 48000, 0, 'NONE', ''))
        out.writeframes(values.astype('<i2').tobytes())
    return path


@unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg required')
class TrialMedia(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory(prefix="trial's clips ")
        cls.addClassCleanup(folder.cleanup)
        root = cls.root = Path(folder.name)
        cls.first = shot(root/'first.mp4', 'testsrc2')
        cls.alt = shot(root/'other.mp4', 'smptebars')
        cls.tail = shot(root/'tail.mp4', 'testsrc')
        cls.wav = sound(root/'stereo.wav')
        cls.left, cls.right = root/'a.mp4', root/'b.mp4'
        for ref, movie in [(cls.first, cls.left), (cls.alt, cls.right)]:
            media.assemble(ref, cls.tail, cls.wav, movie, size=SIZE)

    def test_every_picture_and_audio_match(self):
        for movie, ref in [(self.left, self.first), (self.right, self.alt)]:
            checks = media.verify(movie, ref, self.tail, self.wav, size=SIZE)
            self.assertEqual(checks['matched_frames'], 150)
            self.assertEqual(checks['samples_per_channel'], 240000)
            self.assertNotIn(b'secret shot name', movie.read_bytes())
            json.dumps(checks, allow_nan=False)
        checks = media.verify_pair(self.left, self.right, size=SIZE)
        self.assertEqual(checks['locked_frames'], 75)
        self.assertEqual(checks['samples_per_channel'], 240000)
        self.assertTrue(checks['pcm_identical'])
        json.dumps(checks, allow_nan=False)

    def test_no_overwrite(self):
        before = self.right.read_bytes()
        with self.assertRaises(FileExistsError):
            media.assemble(self.first, self.tail, self.wav, self.right, size=SIZE)
        self.assertEqual(before, self.right.read_bytes())

    def test_deterministic_without_filename_leaks(self):
        repeated = self.root/'named differently.mp4'
        media.assemble(self.first, self.tail, self.wav, repeated, size=SIZE)
        self.assertEqual(self.left.read_bytes(), repeated.read_bytes())
        self.assertNotIn(b'named differently', repeated.read_bytes())
        self.assertNotIn(b'first.mp4', repeated.read_bytes())

    def test_missing_picture_and_bad_sound_duration(self):
        short = shot(self.root/'short.mp4', 'testsrc', 74)
        out = self.root/'invalid.mp4'
        with self.assertRaises(ValueError):
            media.assemble(short, self.tail, self.wav, out, size=SIZE)
        with self.assertRaises(ValueError):
            media.assemble(self.first, self.tail,
                           sound(self.root/'short.wav', samples=239999), out, size=SIZE)
        self.assertFalse(out.exists())
        with self.assertRaises(ValueError):
            media.verify(self.left, self.first, self.tail, self.wav)

    def test_swapped_and_equally_wrong_sources(self):
        with self.assertRaisesRegex(ValueError, 'frame 0'):
            media.verify(self.left, self.alt, self.tail, self.wav, size=SIZE)
        for path, ref in [(self.left, self.first), (self.right, self.alt)]:
            with self.assertRaisesRegex(ValueError, 'frame 75'):
                media.verify(path, ref, self.first, self.wav, size=SIZE)
        other = self.root/'wrong-tail.mp4'
        media.assemble(self.alt, self.first, self.wav, other, size=SIZE)
        with self.assertRaisesRegex(ValueError, 'frame 75'):
            media.verify_pair(self.left, other, size=SIZE)

    def test_one_changed_chroma_sample_at_first_protected_picture(self):
        left = np.zeros((240, 90), np.uint8)
        right = left.copy()
        right[160, 0] = 1
        with self.assertRaisesRegex(ValueError, 'frame 75'):
            media._same_picture(left, right, 75)

    def test_shifted_sound_is_rejected(self):
        shifted = self.root/'shifted.mp4'
        soundfile = sound(self.root/'shift.wav', shift=1)
        media.assemble(self.first, self.tail, soundfile, shifted, size=SIZE)
        with self.assertRaisesRegex(ValueError, 'audio'):
            media.verify(shifted, self.first, self.tail, self.wav, size=SIZE)
        with self.assertRaisesRegex(ValueError, 'audio'):
            media.verify_pair(self.left, shifted, size=SIZE)

    def test_incorrect_clock_is_rejected(self):
        with av.open(str(self.first)) as source:
            frame = next(source.decode(video=0))
            frame.pts += 1
            with self.assertRaisesRegex(ValueError, 'timing'):
                media._check_frame(frame, 0, SIZE)


if __name__ == '__main__':
    unittest.main()
