"""Phase 9 tests are synthetic. No camera drive, model downloads or live edits."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import director_motion as motion
import director_reference as ref
import director_review as review
import director_semantic as sem
import director_story as story


def candidate(k,score):
    return dict(key=k,score=score,c=dict(asset=str(k),num=k,related=set(),role='land'))


class VisualSearch(unittest.TestCase):
    def test_vectors_and_invalid_features(self):
        v=sem.normalize([[3,4],[0,0]])
        np.testing.assert_allclose(v,[[.6,.8],[0,0]])
        with self.assertRaises(ValueError):sem.normalize([[np.nan,3]])

    def test_cache_is_bound_to_content_and_time(self):
        r=dict(id='recording',turn=0,samples=[dict(t=1.25,url='1.jpg')])
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'cache.npz'
            sem.write_npz(p,num=[1,1,2],pts=[0,1,0],features=[[3,4],[0,1],[1,0]],fingerprints=[sem.fingerprint(r)])
            idx=sem.Index(p).validate([r])
            self.assertEqual(idx.by_num[1].tolist(),[0,1])
            with patch.object(sem,'text_vector',return_value=np.array([0.,1.])):
                np.testing.assert_allclose(idx.scores('river'),[.8,1,0])
            with self.assertRaises(ValueError):idx.validate([dict(r,turn=90)])
            r['samples'][0]['t']=3
            with self.assertRaises(ValueError):idx.validate([r])

    def test_checked_marker_and_new_scene(self):
        row=dict(moments=[dict(basis='manual',label='priest lift',source_cue=10)])
        self.assertEqual(story.anchor(row,9.4,'priest lift'),(10,'Reviewed cue'))
        self.assertEqual(story.anchor(row,1.6,'water'),(1.6,'Visual match'))

    def test_whole_story_duplicate_and_hard_exclusion(self):
        idx=SimpleNamespace(features=np.array([[1,0,0],[0,1,0],[.998,.002,0],[0,0,1]]))
        a,b,c,d=[candidate(k,20-k) for k in range(4)]
        self.assertEqual([r['key'] for r in story.choose([[a],[b],[a,c,d]],idx)],[0,1,3])
        with self.assertRaises(ValueError):story.choose([[a],[c]],idx)

    def test_subject_order_and_bookends(self):
        parts=story.chapters('A reel that starts with mist, builds into fire, and ends with sunset. Keep it calm.')
        self.assertEqual(parts,['mist','fire','sunset'])
        self.assertEqual(story.chapters('ice → prayer flags > waves'),['ice','prayer flags','waves'])
        with self.assertRaises(ValueError):story.chapters('x,'*26)

    def test_reference_bounds_and_local_audio(self):
        guide=dict(selected=[5,60,140,204,290],frames=300)
        slots=ref.guide_slots(dict(frames=150,attacks=[dict(frame=32,strength=2)]),guide)
        self.assertEqual([s['start'] for s in slots],[0,32,70,102])
        self.assertEqual(slots[-1]['end'],150)
        for s in slots:
            self.assertGreaterEqual(s['end']-s['start'],18)
            self.assertLess(s['start'],s['cue'])
            self.assertLess(s['cue'],s['end'])

    def test_short_brief_gets_related_supporting_scenes(self):
        self.assertEqual(story.chapters('Start with hills, then a sunset. Keep it emotional, slow and atmospheric.'),
                         ['hills','a sunset'])
        parts=story.supporting_scenes('falling petals',4)
        self.assertEqual(parts.count('falling petals'),1)
        self.assertIn('ceremony',parts[0])
        self.assertEqual(story.supporting_scenes('sunset',3)[-1],'sunset')
        self.assertEqual(story.supporting_scenes('my street',1),['my street'])

    def test_keep_known_exports_out_of_automatic_cuts(self):
        row=dict(description='A misty road',paths=[r'D:\Camera\IMG_0211.MOV'])
        self.assertTrue(story.camera_source(row))
        self.assertFalse(story.camera_source(dict(row,description='Older edit of a misty road')))
        self.assertFalse(story.camera_source(dict(row,paths=[r'D:\Camera\dji_export_005.mov'])))

    def test_order_and_guide_hints(self):
        times=dict(frames=150,attacks=[])
        reference=dict(frames=150,selected=[50,100],segments=[
            dict(start=k,end=k+50,light=.4,movement=3.1) for k in (0,50,100)])
        with patch.object(story.director,'pacing',return_value=[]):
            slots=story.schedule(times,'journey','hills > petals > sunset',reference)
        self.assertEqual([s['query'] for s in slots],['hills','petals','sunset'])
        self.assertEqual([s['guide_motion'] for s in slots],[3.1]*3)

    def test_precision_preserved_in_mixed_search(self):
        self.assertEqual(story.interleave([4,2,1,5,6],[3,2,6,1]),[4,3,2,1,5,6])

    def test_unlisted_reference_is_rejected(self):
        with patch.object(ref,'guides',return_value=[]):
            with self.assertRaises(ValueError):ref.get('../../outside')

    @unittest.skipUnless(ref.TOOLS.is_dir(),'Optional project scene detector unavailable')
    def test_fade_detected_without_a_scene_change(self):
        seq=np.full((90,32,32,3),145,np.uint8)
        for i in range(-4,5):seq[45+i]=abs(i)*36
        profile=ref.cuts(seq)
        self.assertIn(45,profile['dips'])
        self.assertEqual(profile['selected'],[45])


class MotionSearch(unittest.TestCase):
    def test_wide_motion_requires_source_correlated_changes_for_both_pairs(self):
        rng=np.random.default_rng(5)
        src=rng.integers(25,200,size=(3,72,128),dtype=np.uint8)
        self.assertTrue(all(p['confirmed'] for p in review.motion_evidence(src,src+3)))
        repeat=src.copy()
        repeat[2]=repeat[1]
        self.assertFalse(review.motion_evidence(src,repeat)[1]['confirmed'])
        noisy=np.full_like(src,50)+rng.integers(0,10,src.shape,dtype=np.uint8)
        self.assertFalse(any(p['confirmed'] for p in review.motion_evidence(src,noisy)))

    def test_sustained_burst_beats_isolated_frame(self):
        times=np.arange(42)/15
        s=np.zeros((42,10))
        s[:,8]=1
        s[22:29,6]=20
        s[22:29,4]=1
        s[15,6]=50
        s[15,2]=40
        picks=motion.rank(s,times,1,'falling flower petals',.55,2.35)
        self.assertTrue(22<=picks[0]['frame']<=28)
        for p in picks:
            self.assertTrue(.55<=p['at']<=2.35)
            self.assertTrue(all(abs(p['at']-q['at'])>=.38 for q in picks if p!=q))

    def test_flat_frames_warn_and_unavailable_handles_fail(self):
        frames=np.zeros((12,36,48,3),dtype=np.uint8)
        a=motion.measurements(frames)
        times=np.arange(12)/15
        self.assertTrue(np.isfinite(a).all())
        self.assertFalse(motion.rank(a,times,.45,'sky',0,1)[0]['tracked'])
        with self.assertRaises(ValueError):motion.rank(a,times,.45,'sky',2,3)


if __name__=='__main__':unittest.main()
