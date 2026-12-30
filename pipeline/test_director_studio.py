"""Studio tests use fake camera records and isolated project, audio and output roots."""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import director_studio as studio


SLOT = dict(start=30, end=90, cue=60, name='Turn')


def camera(num, **options):
    row = dict(id=f'{num:064x}', num=num, duration=6, fps=30, width=1920, height=1080,
               rotation=90, turn=0, transfer='HLG', description='Trail', role='walk',
               samples=[dict(t=1, url='one.jpg'), dict(t=4, url='two.jpg')])
    return dict(row, **options)


def draft():
    a, b = camera(1), camera(2)
    shots = [dict(SLOT, alternatives=[], **studio.choice(row, SLOT, 2)) for row in (a, b)]
    return dict(id='0123456789abcdef', title='Test', frames=90, offset=3, music='track.wav',
                cuts=[dict(key='memory', revision=0, shots=shots)])


class StudioTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.music = root/'music'
        self.music.mkdir()
        patches = patch.multiple(studio, PROJECTS=root/'projects', MUSIC=self.music)
        patches.start()
        self.addCleanup(patches.stop)

    def test_only_local_tracks_and_project_ids(self):
        track = self.music/'track.wav'
        track.touch()
        (self.music.parent/'outside.wav').touch()
        (self.music/'item.txt').touch()
        self.assertEqual(studio.track('track.wav'), track.resolve())
        for bad in ('../outside.wav', 'item.txt', 'missing.mp3'):
            with self.assertRaises(ValueError):
                studio.track(bad)
        with self.assertRaises(ValueError):
            studio.folder('../test')

    def test_framing_and_cue_limits(self):
        portrait = studio.choice(camera(1), SLOT, 50)
        self.assertFalse(portrait['wide'])
        self.assertTrue(portrait['interpolated'])
        self.assertAlmostEqual(portrait['camera'], portrait['maximum'], places=5)
        self.assertEqual(portrait['speed'], .5)
        self.assertTrue(portrait['image'].endswith('two.jpg'))
        wide = studio.choice(camera(1, turn=-90, fps=60), SLOT, 0)
        self.assertTrue(wide['wide'])
        self.assertFalse(wide['interpolated'])
        self.assertAlmostEqual(wide['camera'], wide['minimum'], places=5)

    def test_unusable_clips(self):
        for options in (dict(duration=.2), dict(fps=25), dict(transfer='unknown'),
                        dict(width=1080), dict(samples=[]), dict(fps=39)):
            self.assertFalse(studio.eligible(camera(1, **options), SLOT))

    def test_camera_preparation_dispatches_to_the_portrait_renderer(self):
        source = self.music.parent/'original.mov'
        source.touch()
        row = camera(7, width=3840, height=2160, fps=60, paths=[str(source)])
        shot = dict(SLOT, camera=2., asset=row['id'], num=7, wide=False)
        with patch.object(studio.cv,'render_auto',return_value=dict(camera_engine='opencv')) as render:
            record = studio.prepare(row,shot,self.music.parent,1)
        original, spec, home, output = render.call_args.args
        self.assertEqual(record['camera_engine'],'opencv')
        self.assertEqual(original['paths'],[str(source)])
        self.assertEqual((spec['start'],spec['end'],spec['cue']),(30,90,60))
        self.assertFalse(spec['half_step'])
        self.assertEqual(output,home/'shot-01.mp4')

    @unittest.skipUnless(shutil.which('ffmpeg'), 'Needs the local FFmpeg')
    def test_transient_limiter_preserves_sample_count_and_timing(self):
        from cinema_mix import wav
        import qa
        # Sparse peaks over a steady low noise floor force the oversampled limiter.
        samples = np.random.default_rng(4).normal(0, .02, (144000, 2))
        samples[64000] = .91
        source = self.music/'noise.wav'
        dest = self.music/'mix.wav'
        wav(source, samples)
        studio.music_mix(dict(music=source.name, frames=90, offset=0), dest)
        result = studio.cinema.decode_sound(dest, 48000, 2, 0, 4)
        self.assertEqual(result.shape, samples.shape)
        self.assertEqual(np.argmax(abs(result[:, 0])), 64000)
        levels = qa.ffmpeg_scan(dest, hw=False)
        self.assertLessEqual(abs(levels['lufs']+14), 1.5)
        self.assertLessEqual(levels['tp'], -1)

    def test_swaps_preserve_frozen_render_and_offer_previous_selection(self):
        project = draft()
        key = studio.snapshot(project, 'memory', 0)
        studio.edit(project, 'memory', 0, 0, camera(3))
        shot = project['cuts'][0]['shots'][0]
        self.assertEqual(shot['num'], 3)
        self.assertEqual(shot['alternatives'][0]['num'], 1)
        studio.edit(project, 'memory', 0, 1, camera(3), 3.1)
        self.assertEqual(shot['camera'], 3.1)
        frozen = studio.footage.load(studio.folder(project['id'])/'exports'/key/'request.json')
        self.assertEqual(frozen['cut']['shots'][0]['num'], 1)
        self.assertEqual(frozen['cut']['revision'], 0)

    def test_conflicting_draft_changes_do_not_mutate_the_project(self):
        project = draft()
        for row, revision in ((camera(2), 0), (camera(3), 2)):
            with self.assertRaises(ValueError):
                studio.edit(project, 'memory', 0, revision, row)
        with self.assertRaises(ValueError):
            studio.snapshot(project, 'memory', 1)
        with self.assertRaises(ValueError):
            studio.preview(project, 'memory', 0, 1)
        self.assertEqual(project, draft())

    def test_separate_ranges_for_one_recording(self):
        project=draft()
        left,right=project['cuts'][0]['shots']
        left['camera_window']=[0.,2.8]
        right.update(studio.choice(camera(1),SLOT,4.),camera_window=[3.,6.])
        studio.edit(project,'memory',0,0,camera(1),5.)
        # Exclusive end leaves 29 half-speed camera steps after the cue.
        self.assertAlmostEqual(left['camera'],2.8-.07-29*.5/30,places=5)
        studio.edit(project,'memory',1,1,camera(1),1.)
        self.assertAlmostEqual(right['camera'],3.57)
        self.assertLess(left['maximum'],right['minimum'])
        studio.edit(project,'memory',0,2,camera(3),4.)
        self.assertNotIn('camera_window',left)
        self.assertEqual(left['camera'],4.)
        with self.assertRaises(ValueError):
            studio.edit(project,'memory',0,3,camera(1),1.)

    def test_camera_time_window_requires_enough_footage(self):
        row=camera(1)
        self.assertFalse(studio.eligible(row,dict(SLOT,asset=row['id'],camera_window=[2.,2.5])))

    def test_motion_preview_cached_by_revision(self):
        project = draft()
        def fake_render(row, shot, home, index, preview):
            self.assertTrue(preview)
            out = home/'clip.mp4'
            out.touch()
            return {'file': str(out)}
        with patch.object(studio, 'asset_map', return_value={camera(1)['id']:camera(1)}), \
                patch.object(studio, 'prepare', side_effect=fake_render) as renderer, \
                patch.object(studio, 'media', side_effect=str):
            preview = studio.preview(project, 'memory', 0, 0)
            self.assertEqual(preview, studio.preview(project, 'memory', 0, 0))
            self.assertEqual(renderer.call_count, 1)
            studio.edit(project, 'memory', 0, 0, camera(1), 4)
            revised = studio.preview(project, 'memory', 0, 1)
            self.assertNotEqual(preview, revised)
            self.assertTrue(Path(preview).exists())
            self.assertTrue(Path(revised).exists())


if __name__ == '__main__':
    unittest.main()
