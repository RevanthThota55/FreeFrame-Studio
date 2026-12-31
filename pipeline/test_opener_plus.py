"""05A+ uses synthetic motion and shot measurements only. No votes or archive access."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import opener_plus as plus
import opener_trial as trial


def candidate(label, values=(.105, .61, .38, .5), warnings=()):
    return dict(id=label,overall=values,parts=[values]*3,warnings=list(warnings))


def choice(other, focus='action'):
    return plus.rank([candidate('director'),other,candidate('equal')],
                     dict(focus=focus,movement='action'))['winner']


class Preference(unittest.TestCase):
    def test_good_baseline_can_lose_to_stronger_evidence(self):
        for focus, index in [('action',2),('story',1),('composition',3)]:
            row = list(candidate('director')['overall'])
            row[index] += .28
            self.assertEqual(choice(candidate('better',row),focus),'better')

    def test_tie_weak_change_and_flash_do_not_win(self):
        self.assertEqual(choice(candidate('other')),'director')
        self.assertEqual(choice(candidate('other',(.106,.61,.39,.50))),'director')
        item = candidate('flash',(.105,.61,.95,.5))
        item['parts'] = candidate('typical')['parts'][:2]+item['parts'][-1:]
        self.assertEqual(choice(item),'director')

    def test_unknown_motion_never_counts_as_motion(self):
        for x,y in ((None, .95), (.95, None), (None,None)):
            base,alt = [candidate('item',(.105,.61,v,.5)) for v in (x,y)]
            self.assertEqual(plus.compare(base,alt,'action')['contributions']['movement'],0.)

    def test_subject_loss_and_new_warning_protect_opening(self):
        self.assertEqual(choice(candidate('noise',(.105,.61,.97,.6),['clipping'])),'director')
        self.assertEqual(choice(candidate('wrong subject',(.03,.98,.93,.8))),'director')

    def test_best_candidate_wins_within_shared_pool(self):
        alt=candidate('one',(.105,.61,.7,.5))
        best=candidate('two',(.105,.61,.9,.58))
        result = plus.rank([candidate('first'),alt,best],dict(focus='action',movement='action'))
        self.assertEqual(result['winner'],'two')
        self.assertEqual(result['baseline'],'first')
        self.assertTrue(result['reasons'])

    def test_reject_unknown_focus(self):
        with self.assertRaises(ValueError):
            choice(candidate('wrong'),'guess')


class Pictures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cv2.setNumThreads(1)
        cls.rng = np.random.default_rng(44259)
        cls.bg = cv2.GaussianBlur(cls.rng.integers(0,256,(384,216),np.uint8),(5,5),1.)

    def test_pan_roll_and_zoom_are_camera_movement(self):
        def view(t):
            m=cv2.getRotationMatrix2D((108,192),t*.5,1+t*.005)
            m[0,2]+=3*t
            return cv2.warpAffine(self.bg,m,(216,384),borderMode=cv2.BORDER_REFLECT)
        self.assertLess(plus._gesture(view(-1),view(0),view(1)),.1)

    def test_motion_inside_the_frame_and_distracting_edge(self):
        image = self.bg
        def sample(y):
            def view(x):
                frame = image.copy()
                frame[y:y+60, x:x+98] = image[55:115, 0:98]
                return frame
            return plus._gesture(*[view(60+t) for t in (-4,0,4)])
        self.assertGreater(sample(164),.25)
        self.assertLess(sample(324),.1)

    def test_noisy_or_featureless_frames_do_not_earn_action(self):
        black=np.zeros_like(self.bg)
        self.assertIsNone(plus._gesture(black,black,black))
        self.assertIsNone(plus._spatial(black))
        noise=[self.rng.integers(0,256,self.bg.shape,np.uint8) for _ in range(3)]
        self.assertIn(plus._gesture(*noise),(None,0.))

    def test_local_contrast_near_either_third_can_beat_a_cut_off_edge(self):
        def framed(x):
            pic = np.full((384,216),65,np.uint8)
            cv2.circle(pic,(x,192),32,220,-1)
            return plus._spatial(pic)
        self.assertGreater(min(framed(73),framed(143)),framed(0))

    def test_soft_region_spreading_in_from_edge(self):
        typical = np.full((32,18),12.)
        sky = typical.copy()
        sky[:6]=.2
        self.assertEqual(max(plus._soft_edge([sky]*15)),0.)
        self.assertGreater(min(plus._soft_edge([typical]*11+[sky]*4)[-4:]),.12)

    def test_same_picture_across_cut_loses_reveal_credit(self):
        item = dict(id='A',subject=[.1]*15,reveal=[.05]*15,
                    features=np.tile([1.,0.],(15,1)))
        tail = dict(features=item['features'],reveal=[.12]*15)
        frame = np.eye(2)
        brief=dict(movement='free')
        with patch.object(plus,'motion_and_frame',return_value=(
                dict(warnings=[]),[.5]*15,[None]*23)):
            first=plus._profile(item,tail,frame,brief)
            tail['features']=np.tile([.6,.8],(15,1))
            next_one=plus._profile(item,tail,frame,brief)
        self.assertEqual(first['overall'][1],0.)
        self.assertGreater(next_one['overall'][1],.5)


class Locking(unittest.TestCase):
    def test_digest_covers_both_code_and_camera_inputs_and_cannot_be_replaced(self):
        with TemporaryDirectory() as tmp:
            home=Path(tmp)
            track=home/'reference.wav'
            track.write_bytes(b'test')
            frozen=dict(design=dict(rule=plus.RULE,audio=str(track),
                                    sections=[dict(focus='story',handoff='contrast')]*6),
                        audio_hash=trial.prep.digest(track))
            trial.prep.write(home/'frozen.json',frozen)
            index=dict(frozen=trial.prep.digest(home/'frozen.json'),chosen=list(range(1,7)),pools={})
            for i in index['chosen']:
                path=home/f'pool-{i:02d}'/'pool.json'
                path.parent.mkdir()
                trial.prep.write(path,dict(pool=i))
                index['pools'][str(i)]=trial.prep.digest(path)
            trial.prep.write(home/'prepared.json',index)
            with self.assertRaises(FileNotFoundError):
                trial.inputs(home)
            trial.lock(home)
            self.assertEqual(len(trial.inputs(home)[1]),6)
            with self.assertRaises(FileExistsError):
                trial.lock(home)
            with patch.object(plus,'signature',return_value='changed'):
                with self.assertRaisesRegex(ValueError, 'locked'):
                    trial.inputs(home)
            (home/'prepared.json').write_text(json.dumps(index,indent=4))
            with self.assertRaisesRegex(ValueError, 'locked'):
                trial.inputs(home)

    def test_mismatched_embeddings(self):
        rows=[dict(file=str(i),id=str(i),subject=[.1]*15,reveal=[.1]*15,
                   features=np.zeros((15,3))) for i in range(4)]
        with self.assertRaisesRegex(ValueError,'features'):
            plus.evaluate(rows[:3],rows[-1],dict(movement='action'))

    def test_original_selector_still_routes_to_original_review(self):
        mock = dict(id='a')
        pool=dict(brief=dict(query='street',reveal='market'),ordered=[mock],second=mock)
        with patch.object(trial.semantic,'text_vector',return_value=np.array([.2])), \
                patch.object(trial,'describe',return_value=mock), \
                patch.object(trial.selector,'evaluate',return_value=dict(baseline='a',winner='a')) as orig, \
                patch.object(plus,'evaluate',return_value=dict(baseline='a',winner='a')) as extended:
            trial.score(pool)
            orig.assert_called_once()
            extended.assert_not_called()
            trial.score(pool,plus.RULE)
            extended.assert_called_once()


if __name__ == '__main__':
    unittest.main()
