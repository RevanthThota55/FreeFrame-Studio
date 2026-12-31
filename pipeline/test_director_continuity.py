"""Continuity rules, encoded pictures and source-map isolation on disposable media."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import av
import numpy as np

import director_continuity as cc


def sample(y=100, u=128, v=128):
    return np.full((12, 96, 3), [y, u, v], dtype=np.uint8)


def pair():
    return [dict(start=i*12, end=(i+1)*12, cue=i*12+6, file=f'{i}.mp4') for i in range(2)]


class Decisions(unittest.TestCase):
    def test_small_changes_are_bounded(self):
        base = cc._profile(sample(115, 127, 129))
        incoming = cc._profile(sample(135, 131, 127))
        self.assertEqual(cc._proposal(base, incoming)[0], [-6, -1, 1])
        self.assertEqual(cc._proposal(incoming, base)[0], [6, 1, -1])
        self.assertIsNone(cc._proposal(base, base)[0])

    def test_saturated_subjects_do_not_set_white_balance(self):
        ref = cc._profile(sample(119, 103, 153))
        self.assertEqual(cc._proposal(ref, cc._profile(sample(129, 106, 151)))[0], [-5, 0, 0])

    def test_keep_deliberate_and_uncertain_changes(self):
        motion = sample(120)
        motion[4:8, :, 0] = 146
        for incoming in (sample(185), sample(40), sample(104, 156), motion):
            self.assertIsNone(cc._proposal(cc._profile(sample(115)), cc._profile(incoming))[0])
        starts_dark = sample(121)
        starts_dark[:3, :, 0] = 108
        self.assertIsNone(cc._proposal(cc._profile(sample(115)), cc._profile(starts_dark))[0])

    def test_reject_flicker_extra_clipping_and_worse_match(self):
        before = sample(119)
        for label, reason in (('flicker', 'motion'), ('clipping', 'clipping'), ('worse', 'improvement')):
            result = sample(124)
            if label == 'flicker':
                result[6, :, 0] += 2
            if label == 'clipping':
                result[6, :2, 0] = 235
            bad = cc._check(before, result, np.array([10,0,0]),
                            np.array([12 if label == 'worse' else 5,0,0]), [5,0,0])
            self.assertIn(reason, bad)

    def test_protected_shots_break_the_chain(self):
        for flags in [dict(colour_locked=True), dict(dip_in=4), dict(fade_out=2),
                      dict(composite='overlay'), dict(companions=['upper', 'lower']),
                      dict(description='The sunset over the water'), dict(before_continuity='old')]:
            shots = pair()
            shots[0].update(flags)
            inputs = deepcopy(shots)
            with patch.object(cc, '_decode', return_value=sample()) as dec:
                report = cc.apply(Path('.'), dict(shots=inputs), shots)
            self.assertEqual(dec.call_count, 1)
            self.assertEqual(shots, inputs)
            self.assertEqual(report['changed'], 0)
            self.assertEqual(report['shots'][1]['reason'], 'Reference shot')

    def test_skip_mixed_framing_and_native_looks(self):
        for flags in [dict(center_file='wide'), dict(finish=dict(color='slate'))]:
            shots = pair()
            shots[1].update(flags)
            with patch.object(cc, '_decode', side_effect=[sample(), sample(111)]):
                report = cc.apply(Path('.'), dict(shots=deepcopy(shots)), shots)
            self.assertEqual(report['shots'][1]['reason'], 'Different look or framing')

    def test_wide_strip_ignores_blurred_extensions(self):
        frame = av.VideoFrame(1080, 1920, 'yuv420p')
        for index, plane in enumerate(frame.planes):
            scale = 2 if index else 1
            values = np.frombuffer(plane, np.uint8).reshape(plane.height, plane.line_size)
            values[:] = 43
            values[656//scale:1264//scale, :plane.width] = 110 + index
        self.assertTrue(np.all(cc._picture(frame, True) == [110, 111, 112]))
        self.assertLess(cc._picture(frame, False).mean(), 85)

    def test_preserve_prompt_only_atmosphere_and_reference_lighting(self):
        for item in [dict(query='Blue hour surf'), dict(brief_scene='Dusk over the shore'),
                     dict(query='Waves at night'), dict(guide_light=.45)]:
            shots = pair()
            cut = dict(shots=deepcopy(shots))
            cut['shots'][1].update(item)
            with patch.object(cc, '_decode', return_value=sample()) as dec:
                report = cc.apply(Path('.'), cut, shots)
            self.assertEqual(dec.call_count, 1)
            self.assertEqual(report['changed'], 0)
            self.assertIn(report['shots'][1]['reason'],
                          ('Intentional light or atmosphere', 'Lighting set by a reference'))

    def test_only_a_manual_look_change_locks_automatic_colour(self):
        import director_studio as studio
        import director_finish as finish
        shots = [dict(asset=str(i), num=i, start=i*60, end=i*60+60, cue=i*60+30,
                      speed=.55, camera=2, finish=dict(finish.BASE, color='neutral', strength=65))
                 for i in range(2)]
        cut = dict(key='journey', shots=shots, revision=1, creative={'continuity': True})
        assets = {str(i): dict(duration=5, fps=60) for i in range(2)}
        for options, expected in [
                (dict(sound='bridge'), False), (dict(motion='arrive'), False),
                (dict(color='slate'), True), (dict(sound='straight'), True)]:
            settings = dict(cut['shots'][1]['finish'], **options)
            studio.set_finish(dict(cuts=[cut]), 'journey', 1, cut['revision'], settings, False, assets)
            self.assertEqual(bool(cut['shots'][1].get('colour_locked')), expected)
        studio.set_finish(dict(cuts=[cut]), 'journey', 0, cut['revision'],
                          dict(strength=80), False, assets)
        with patch.object(cc, '_decode') as decode:
            report = cc.apply(Path('.'), cut, deepcopy(shots))
        decode.assert_not_called()
        self.assertEqual([s['reason'] for s in report['shots']], ['Manual colour lock']*2)

    def test_do_not_force_repair_on_plan_mismatch(self):
        shots = pair()
        cut = dict(shots=deepcopy(shots))
        cut['shots'][0]['end'] = 15
        with self.assertRaises(ValueError):
            cc.apply(Path('.'), cut, shots)
        with self.assertRaises(ValueError):
            cc.apply(Path('.'), cut, shots[:1])


class EncodedSelects(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        size = patch.object(cc, '_SIZE', (108, 192))
        size.start()
        self.addCleanup(size.stop)

    def render(self, filename, y, u=128, v=128, transfer='bt709', fps=30):
        path = self.home / filename
        # The first and last regions test preservation of dark and bright detail.
        picture = (f"nullsrc=size=108x192:r={fps},"
                   f"geq=lum='if(lt(X,12),20,if(gt(X,96),230,{y}+mod(N,2)))':cb={u}:cr={v},"
                   f"setsar=1,setparams=range=limited:color_primaries=bt709:"
                   f"color_trc={transfer}:colorspace=bt709")
        cc.cv.run(cc.cv.FF + ['-v','error','-f','lavfi','-i',picture,'-frames:v','12',
                              '-c:v','libx264','-threads','1','-crf','10','-pix_fmt','yuv420p',
                              '-color_primaries','bt709','-color_trc',transfer,'-colorspace','bt709',
                              '-color_range','tv','-n',path])
        return path

    def test_real_encode_preserves_files_cues_range_and_timing(self):
        left = self.render('a.mp4', 100, 127, 129)
        right = self.render('b.mp4', 115, 131, 127)
        originals = [left.read_bytes(), right.read_bytes()]
        shots = pair()
        shots[0]['file'], shots[1]['file'] = str(left), str(right)
        plan = dict(shots=deepcopy(shots))
        for item in plan['shots']:
            item.update(query='mountain pass', finish=dict(color='slate', strength=65, motion='steady'))
        expected = deepcopy(shots)
        old = deepcopy(plan)
        report = cc.apply(self.home, plan, shots)
        json.dumps(report, allow_nan=False)
        self.assertEqual(report['changed'], 1, report)
        self.assertEqual(plan, old)
        self.assertEqual(originals, [left.read_bytes(), right.read_bytes()])
        self.assertEqual(shots[0], expected[0])
        self.assertEqual(shots[1], dict(expected[1], before_continuity=str(right),
                                       file=str(self.home/'continuity-02.mp4')))
        result = cc._decode(shots[1]['file'], 12, False)
        source = cc._decode(right, 12, False)
        change = (result.astype(float)-source).mean(axis=(0,1))
        self.assertLess(change[0], -2)
        self.assertAlmostEqual(change[1], -1, delta=.25)
        self.assertAlmostEqual(change[2], 1, delta=.25)
        for region in [source[:,:,0] < 25, source[:,:,0] > 225]:
            self.assertTrue(region.any())
            self.assertAlmostEqual(result[region][:,0].mean(), source[region][:,0].mean(), delta=1)
        self.assertEqual(cc.apply(self.home, plan, shots)['changed'], 0)

    def test_skip_hdr_and_nonstandard_timing(self):
        shots = pair()
        shots[0]['file'] = str(self.render('hdr.mp4', 90, transfer='arib-std-b67'))
        shots[1]['file'] = str(self.render('slow.mp4', 100, fps=25))
        report = cc.apply(self.home, dict(shots=deepcopy(shots)), shots)
        self.assertIn('Rec.709', report['shots'][0]['reason'])
        self.assertIn('30 fps', report['shots'][1]['reason'])
        with self.assertRaises(cc.Unsupported):
            cc._decode(self.render('a.mp4', 100), 13, False)

    def test_do_not_replace_an_existing_result(self):
        target = self.home/'continuity-02.mp4'
        target.write_bytes(b'previous edit')
        shots = pair()
        shots[0]['file'] = str(self.render('a.mp4', 100))
        shots[1]['file'] = str(self.render('b.mp4', 112))
        cut = dict(shots=deepcopy(shots))
        with self.assertRaises(FileExistsError):
            cc.apply(self.home, cut, shots)
        self.assertEqual(target.read_bytes(), b'previous edit')
        self.assertEqual(shots, cut['shots'])


if __name__ == '__main__':
    unittest.main()
