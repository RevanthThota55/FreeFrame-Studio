"""Small synthetic camera clocks and real motion measurements. No library needed."""
from copy import deepcopy
from fractions import Fraction
import json
import unittest
from unittest.mock import patch

import numpy as np

import director_moments as moments
import director_studio as studio


def scene(fps=60, **changes):
    row = dict(id='fixture', num=1, fps=fps, width=1080, height=1920, rotation=0, turn=0,
               duration=6., transfer='Rec.709', samples=[dict(t=3., url='fixture.jpg')],
               paths=[], description='Test camera', role='walk')
    shot = dict(start=30, end=105, cue=68, query='coast', name='View', **changes)
    shot.update(studio.choice(row, shot, 3.))
    shot['evidence'] = dict(method='Visual match', terms=['coast'], checked_at=3., visual=.77)
    return row, shot


def clock(fps=60, drop=None):
    times = np.arange(fps * 6) / fps
    return (times if drop is None else np.delete(times, drop)), Fraction(1, 600)


def tracking_window(mode):
    # Camera drift and subject movement have similar pixel speeds. Only the
    # interior patch moving relative to the background should receive credit.
    rng = np.random.default_rng(8)
    base = rng.integers(50, 190, (256, 144), dtype=np.uint8)
    patch_pixels = rng.integers(10, 230, (45, 56), dtype=np.uint8)
    frames = []
    for j in range(31):
        frame = base.copy()
        if mode == 'pan':
            frame = np.roll(frame, j * 2, axis=1)
        if mode in ('action', 'margin'):
            x = 46 + max(0, min(16, (j-17)*2))
            y = 104 if mode == 'action' else 210
            frame[y:y+45, x:x+56] = patch_pixels
        frames.append(np.repeat(frame[:, :, None], 3, axis=2))
    return np.stack(frames), np.arange(len(frames)) / 15 + 2


def run_check(row, shot, samples, **cut_fields):
    cut = dict(shots=[shot], **cut_fields)
    with patch.object(moments, '_clock', return_value=samples):
        result = moments.refine(cut, {row['id']: row})
    json.dumps(result, allow_nan=False)
    return result


class CameraTimingTests(unittest.TestCase):
    def test_automatic_repair_preserves_every_other_field_and_advances(self):
        row, shot = scene()
        original = deepcopy(shot)
        samples = clock(drop=150)
        result = run_check(row, shot, samples)
        self.assertEqual(result['repaired'], 1)
        self.assertLess(abs(shot['camera'] - 3), 1/30)
        self.assertNotEqual(shot['camera'], 3)
        for k in original.keys() - {'camera', 'image', 'evidence'}:
            self.assertEqual(shot[k], original[k])
        self.assertEqual(shot['evidence']['visual'], .77)
        self.assertEqual(shot['evidence']['checked_at'], shot['camera'])
        curve = studio.finish.curve(shot, row, shot['speed'])
        before = moments._schedule(shot, curve, 3, False)
        after = moments._schedule(shot, curve, shot['camera'], False)
        with self.assertRaisesRegex(ValueError, 'unique'):
            moments._check(samples, before, (0, 6))
        self.assertLessEqual(moments._check(samples, after, (0, 6)), 24)
        self.assertEqual(after[shot['cue']-shot['start']], shot['camera'])
        np.testing.assert_allclose(np.diff(before), np.diff(after), atol=1e-9)
        self.assertEqual(run_check(row, shot, samples)['kept'], 1)

    def test_half_step_checks_actual_native_frames_with_odd_anchor(self):
        row, shot = scene(30)
        shot['cue'] -= 1
        original = deepcopy(shot)
        result = run_check(row, shot, clock(30))
        self.assertEqual(result['kept'], 1)
        self.assertEqual(result['shots'][0]['native_frames'], 39)
        self.assertEqual(shot, original)

    def test_speed_ramp_and_beat_clock(self):
        row, shot = scene(music_beat=0, next_beat=1, finish={'motion': 'pulse'})
        before = studio.finish.curve(shot, row, shot['speed'])
        decision = run_check(row, shot, clock())['shots'][0]
        self.assertEqual(decision['status'], 'kept')
        self.assertEqual(before, studio.finish.curve(shot, row, shot['speed']))
        self.assertEqual((shot['music_beat'], shot['next_beat']), (0, 1))

    def test_camera_window_limits_repairs(self):
        row, shot = scene()
        shot['camera_window'] = [2.2541, 3.7101]
        original = deepcopy(shot)
        result = run_check(row, shot, clock(drop=150))
        self.assertEqual(result['unavailable'], 1)
        self.assertIn('No proposed change', result['shots'][0]['reason'])
        self.assertEqual(shot, original)

    def test_no_candidates_when_requested_speed_cannot_be_met(self):
        row, shot = scene()
        original = deepcopy(shot)
        self.assertEqual(run_check(row, shot, clock(24))['unavailable'], 1)
        self.assertEqual(shot, original)

    def test_invalid_timing_gap_and_missing_tail(self):
        with self.assertRaisesRegex(ValueError, '24 ms'):
            moments._check((np.array([2., 2.09, 2.14]), Fraction(1, 100)), np.array([2.04, 2.1]), (0, 6))
        with self.assertRaisesRegex(ValueError, 'tail'):
            moments._check(clock(), np.array([5.8, 6.1]), (0, 6))

    def test_protect_time_locks_even_if_cue_is_zero(self):
        for data in [dict(pinned_time=0.), dict(moment_locked=True), dict(locked=True),
                     dict(evidence={'method': 'Reviewed cue'}), dict(evidence={'method': 'Pinned moment'}),
                     dict(evidence={'initial_method': 'Reviewed in motion'}),
                     dict(framing={'panels': [1]}), dict(overlay={'clip': 'test'})]:
            row, shot = scene()
            shot.update(data)
            self.assertTrue(moments.locked(shot))
            original = deepcopy(shot)
            self.assertEqual(run_check(row, shot, clock(drop=150))['protected'], 1)
            self.assertEqual(shot, original)

    def test_protect_treatments_and_overlays_before_inspection(self):
        for context in [dict(flight={'plates': [1]}), dict(treatment='adaptive'),
                        dict(treatment='river-lift'), dict(layers=[1]), dict(overlays=[1])]:
            row, shot = scene()
            cut = dict(creative={'moments': True}, shots=[shot], **context)
            original = deepcopy(shot)
            self.assertTrue(moments.locked(shot, cut))
            with patch.object(moments, '_clock', side_effect=AssertionError('Read a locked camera')):
                result = moments.refine(cut, {row['id']: row})
            self.assertEqual(result['protected'], 1)
            self.assertEqual(cut['shots'][0], original)

    def test_manual_slip_locks_the_next_refinement(self):
        row, shot = scene()
        cut = dict(key='journey', revision=0, creative={'moments': True}, shots=[shot])
        studio.edit(dict(cuts=[cut]), 'journey', 0, 0, row, 2.31)
        self.assertTrue(moments.locked(shot))
        studio.refine(cut, {row['id']: row}, field=False)
        self.assertEqual(cut['shots'][0]['camera'], 2.31)
        self.assertEqual(cut['moment_report']['protected'], 1)

    def test_offline_camera_is_reported_without_mutation(self):
        row, shot = scene()
        previous = deepcopy(shot)
        self.assertEqual(moments.refine(dict(shots=[shot]), {row['id']: row})['unavailable'], 1)
        self.assertEqual(previous, shot)


class ActivityTests(unittest.TestCase):
    def test_automatic_cue_moves_inside_sustained_local_action(self):
        row, shot = scene()
        shot['query'] = 'walking'
        with patch.object(moments.motion, 'read_window', return_value=tracking_window('action')):
            result = run_check(row, shot, clock())
        self.assertEqual(result['action'], 1)
        self.assertGreater(shot['camera'], 3.13)
        self.assertLess(shot['camera'], 3.6)
        self.assertGreater(result['shots'][0]['score_after'], result['shots'][0]['score_before'])

    def test_no_credit_for_global_pan_or_edge_distraction(self):
        for mode in ('pan', 'margin'):
            row, shot = scene()
            shot['query'] = 'walking'
            with patch.object(moments.motion, 'read_window', return_value=tracking_window(mode)):
                result = run_check(row, shot, clock())
            self.assertEqual(result['changed'], 0)
            self.assertEqual(shot['camera'], 3.)

    def test_static_or_outside_the_cut_is_not_action(self):
        row, shot = scene()
        with patch.object(moments, '_activity', side_effect=AssertionError('Decoded a quiet shot')):
            self.assertEqual(run_check(row, shot, clock())['kept'], 1)
        values = [(j/15, 1, 0, 0) for j in range(11)]
        self.assertIsNone(moments._score(values, .4, [.4, 1.]))
        self.assertIsNone(moments._score(values, .4, [0., .4]))

    def test_wide_frame_and_declared_crop_only(self):
        sample = np.zeros((3, 144, 256, 3), np.uint8)
        sample[:, :, :90] = 240
        wide = moments._crop(sample, dict(wide=True))
        framed = moments._crop(sample, dict(wide=True, framing={'center': [.77, .5]}))
        self.assertGreater(wide.shape[2], wide.shape[1])
        self.assertLess(framed.shape[2], framed.shape[1])
        self.assertGreater(wide.max(), 0)
        self.assertEqual(framed.max(), 0)


if __name__ == '__main__':
    unittest.main()
