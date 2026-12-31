"""Location-only Director mix, including a small on-disk stereo round trip."""
import hashlib
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

import numpy as np

import cinema
import director_review
import director_soundscape as sound
import footage


def window(name, start, end, **extra):
    return dict(asset='a'*64, name=name, start=start, end=end, auditioned=True, **extra)


def clips():
    return [dict(start=0, end=60, asset='b'*64, name='Walk to shore'),
            dict(start=60, end=120, asset='a'*64, name='Water', cue=67,
                 pts=[round(2+i/60, 6) for i in range(60)])]


def profile():
    return dict(version=1, terms=['shore'],
                ambience=[window('Breeze', 0, 2.5), window('Water', 2.5, 5)],
                bridges=[window('Air before the cut', 1, 3.8, lead_frames=15)],
                accents=[window('Splash', 3.92, 4.6, picture=2.5, hit=4.1, space_db=18)])


def read(item, level):
    n = round((item['end']-item['start'])*sound.RATE)
    wave = np.zeros((n, 2))
    wave[:, int(item['name'] == 'Water')] = .2
    if 'hit' in item:
        wave.fill(0)
        wave[round((item['hit']-item['start'])*sound.RATE), 0] = .6
    return wave


class SoundscapeTests(unittest.TestCase):
    def test_profile_must_reference_reviewed_library_windows(self):
        for invalid in [dict(auditioned=False), dict(auditioned='yes'), dict(start=-1),
                        dict(asset='not-a-recording'), dict(source='elsewhere.wav'),
                        dict(gain_db=float('nan')), dict(end=.01), dict(end=1000)]:
            p = profile()
            p['ambience'][0].update(invalid)
            with self.subTest(invalid), self.assertRaises(ValueError):
                sound.validate(p)
        for key, bad in [('bridges', dict(lead_frames=0)), ('bridges', dict(lead_frames=100)),
                         ('accents', dict(hit=3.9)), ('accents', dict(space_db=-4))]:
            p = profile()
            p[key][0].update(bad)
            with self.subTest(bad), self.assertRaises(ValueError):
                sound.validate(p)

    def test_freeze_is_independent_of_profile_edits(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'reviewed.json'
            with self.assertRaisesRegex(ValueError, 'reviewed local'):
                sound.snapshot(path)
            footage.write(path, profile())
            request = sound.snapshot(path)
            footage.write(path, {})
            self.assertEqual(sound.validate(request), profile())

    def test_no_implicit_loop_or_out_of_context_ambience(self):
        p = profile()
        self.assertIsNone(sound.check_scenes(p, clips()))
        p['terms'] = ['forest']
        with self.assertRaisesRegex(ValueError, 'match the scene'):
            sound.check_scenes(p, clips())
        with self.assertRaisesRegex(ValueError, 'match the scene'):
            sound._layers(clips(), clips(), p, read)
        with self.assertRaisesRegex(ValueError, 'Not enough'):
            sound._layers(clips(), clips(), dict(profile(), offset=.01), read)
        gapped = clips()
        gapped[1]['start'] += 1
        with self.assertRaisesRegex(ValueError, 'continuous'):
            sound._layers(gapped, gapped, profile(), read)

    def test_two_recordings_crossfade_without_level_hole(self):
        events = []
        bed = sound._ambience(profile(), read, 4*sound.RATE, events)
        self.assertEqual(events[1]['overlap_samples'], sound.RATE)
        np.testing.assert_allclose(np.linalg.norm(bed, axis=1), .2)
        self.assertEqual(float(bed[0, 1]), 0.)
        self.assertEqual(float(bed[-1, 0]), 0.)

    def test_bridge_crosses_both_edges_and_hit_follows_camera_clock(self):
        stems, events, skipped = sound._layers(clips(), clips(), profile(), read)
        self.assertFalse(skipped)
        self.assertEqual(list(stems), list(sound.TRACKS))
        self.assertEqual(events[2]['start_sample'], 45*sound.FRAME)
        self.assertEqual(events[2]['cut_frame'], 60)
        self.assertTrue(stems['Bridges'][55*sound.FRAME].any())
        self.assertTrue(stems['Bridges'][61*sound.FRAME].any())
        # The source mark is 30 frames after this shot starts. Its timeline cue is earlier.
        self.assertEqual(events[3]['frame'], 90)
        self.assertEqual(np.argmax(stems['Accents'][:, 0]), 90*sound.FRAME)
        under = stems['Ambience'][86*sound.FRAME]
        self.assertGreater(np.linalg.norm(under), 0.)
        self.assertLess(np.linalg.norm(under), .03)
        for wave in stems.values():
            self.assertLess(np.max(abs(wave[[0, -1]])), 1e-12)

    def test_crop_or_swap_does_not_reuse_a_missing_action(self):
        altered = clips()
        altered[1]['pts'] = [3+t for t in altered[1]['pts']]
        stems, _, skipped = sound._layers(clips(), altered, profile(), read)
        self.assertNotIn('Accents', stems)
        self.assertEqual(skipped[0]['name'], 'Splash')
        altered[1]['asset'] = 'c'*64
        stems, _, skipped = sound._layers(altered, altered, profile(), read)
        self.assertEqual(list(stems), ['Ambience'])
        self.assertEqual(len(skipped), 2)
        with self.assertRaisesRegex(ValueError, 'different shot'):
            sound._layers(clips(), altered, profile(), read)
        bad = clips()
        bad[1]['pts'][2] = bad[1]['pts'][1]
        with self.assertRaisesRegex(ValueError, 'timestamps'):
            sound._layers(clips(), bad, profile(), read)

    def test_unchanged_peak_time_and_headroom_even_if_stems_cancel(self):
        wave = np.zeros((1600, 2))
        wave[500, 1] = 5.
        gain = sound._linked_gain(dict(a=wave, b=-wave), 3.)
        out = wave*gain[:, None]
        self.assertEqual(int(np.argmax(out[:, 1])), 500)
        self.assertLessEqual(out.max(), .731)

    def test_changed_recording_or_out_of_bounds_range_fails(self):
        with TemporaryDirectory() as folder:
            media = Path(folder)/'sound.mov'
            media.write_bytes(b'edited')
            assets = {'a'*64: dict(id='a'*64, description='Hill', paths=[str(media)], audio=[{}], duration=5)}
            read_source = sound._reader(assets)
            with self.assertRaisesRegex(ValueError, 'changed'):
                read_source(window('Breeze', 0, 4), -22)
            with self.assertRaisesRegex(ValueError, 'beyond'):
                read_source(window('Breeze', 0, 6), -22)

    def test_block_known_edits_and_ambiguous_audio_before_decode(self):
        for row in (dict(description='Older edit of the beach'), dict(paths=['dji_export_001.mov']),
                    dict(audio=[{}, {}]), dict(description='')):
            asset = dict(description='Beach', paths=['camera.mov'], audio=[{}])
            with self.subTest(row), self.assertRaisesRegex(ValueError, 'camera original'):
                sound._source(dict(asset, **row))

    def test_pcm_sum_and_compressed_audio_roundtrip(self):
        with TemporaryDirectory() as folder:
            home = Path(folder)
            media = home/'camera.mov'
            samples = np.random.default_rng(10).normal(0, .055, (5*sound.RATE, 2)).astype('<f4')
            samples[196800, 0] = .94
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-threads', '1',
                            '-filter_threads', '1', '-ar', '48000', '-ac', '2', '-f', 'f32le',
                            '-i', '-', '-f', 'lavfi', '-i', 'color=size=16x16:rate=1:duration=5',
                            '-c:v', 'mpeg4', '-c:a', 'pcm_s24le', '-threads', '1', '-n', str(media)],
                           input=samples.tobytes(), check=True)
            key = hashlib.sha256(media.read_bytes()).hexdigest()
            assets = {key: dict(id=key, description='Cliff', paths=[str(media)], audio=[{}], duration=5)}
            duplicate = home/'multiple.mov'
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-threads', '1', '-i', str(media),
                            '-map', '0:v', '-map', '0:a', '-map', '0:a', '-c', 'copy', '-n', str(duplicate)],
                           check=True)
            # Reject a second audio stream even if stale library metadata claims one.
            with self.assertRaisesRegex(ValueError, 'one audio stream'):
                sound._source(dict(assets[key], id=hashlib.sha256(duplicate.read_bytes()).hexdigest(),
                                   paths=[str(duplicate)]))
            shots, p = clips(), profile()
            shots[1]['asset'] = key
            for track in ('ambience', 'bridges', 'accents'):
                for item in p[track]:
                    item['asset'] = key
            stems, ref = sound.build(home, shots, assets, p, prepared=shots)
            report = footage.load(home/'soundscape.json')
            self.assertEqual(report['samples'], 120*1600)
            self.assertLessEqual(report['true_peak_dbtp'], -1.65)
            self.assertAlmostEqual(report['lufs'], -14.3, delta=1.)
            mixed = cinema.decode_sound(ref, 48000, 2)
            self.assertEqual(mixed.shape, (120*1600, 2))
            np.testing.assert_array_equal(mixed, sum(cinema.decode_sound(f, 48000, 2) for f in stems))
            encoded = home/'delivery.m4a'
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-threads', '1',
                            '-filter_threads', '1', '-i', str(ref), '-c:a', 'aac', '-b:a', '320k',
                            '-threads', '1', '-n', str(encoded)], check=True)
            sync = director_review.sync(cinema.decode_sound(encoded, 12000)[:, 0],
                                        cinema.decode_sound(ref, 12000)[:, 0])
            self.assertTrue(all(row['lag_ms'] == 0 and row['correlation'] > .97 for row in sync))
            with self.assertRaises(FileExistsError):
                sound.build(home, shots, assets, p, prepared=shots)


if __name__ == '__main__':
    unittest.main()
