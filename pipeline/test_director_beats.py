"""Test the acoustic timeline and real decoded change edges without a model or personal footage."""
import unittest
from unittest.mock import patch
import numpy as np
import director as d
import director_beats as beats
import director_story as story
import director_studio as studio


def make(step=.694,count=12):
    times=18.4+np.arange(count+1)*step
    grid=beats.boundaries(times,times[::4],18.49,count*step-.09)
    cues=dict(grid=grid,frames=grid['frames'][-1],attacks=[],section_changes=[])
    shots=d.pacing(cues,'journey')
    return cues,dict(grid=grid,shots=shots,key='journey',revision=0)


class BeatGrid(unittest.TestCase):
    def test_nearest_absolute_frame_without_drift(self):
        cues,cut=make(count=40)
        grid=cues['grid']
        self.assertEqual(grid['downbeats'],list(range(0,40,4)))
        self.assertEqual(grid['offset'],18.4)
        self.assertEqual(cues['frames'],833)
        self.assertTrue(all(abs(s['start']-s['music_beat']*30)<=.5 for s in cut['shots']))
        beats.validate(cut,18.4,833)
        for style in studio.STYLES:
            self.assertEqual([s['start'] for s in d.pacing(cues,style)],grid['frames'][:-1])

    def test_tempo_can_change(self):
        marks=[0,.7,1.4,2.08,2.74,3.38,4]
        grid=beats.boundaries(marks,[],0,4)
        self.assertEqual(grid['frames'],[0,21,42,62,82,101,120])

    def test_refuse_unreliable_grid_or_short_excerpt(self):
        for marks in ([],[0,.5,1,1,3],[0,.5,1,2,2.5,3],[0,.5,1,1.1,1.5,2,2.5,3],
                      [0,.5,1,1.5,2],[0,np.nan,3],np.arange(13)/4):
            with self.subTest(marks=marks),self.assertRaises(ValueError):
                beats.boundaries(marks,[],0,3)

    def test_require_local_model(self):
        with patch.object(beats,'ready',return_value=False),self.assertRaisesRegex(ValueError,'local beat'):
            beats.track(None,0,5)

    def test_locked_edges_preserve_source_controls(self):
        cues,cut=make()
        project=dict(cuts=[cut])
        with self.assertRaisesRegex(ValueError,'locked'):
            studio.trim(project,'journey',0,0,20,{})
        with self.assertRaisesRegex(ValueError,'hard cuts'):
            studio.set_finish(project,'journey',0,0,dict(transition='dip'),False,{})
        with self.assertRaises(ValueError):
            beats.validate(cut,18.45,cues['frames'])
        cut['shots'][0]['end']+=1
        with self.assertRaises(ValueError):
            beats.validate(cut,18.4,cues['frames'])

    def test_dropped_shot_or_grid_fails(self):
        cues,cut=make()
        cut['shots'].pop(4)
        with self.assertRaises(ValueError):
            beats.validate(cut,18.4,cues['frames'])
        del cut['grid']
        with self.assertRaises(ValueError):
            beats.validate(cut,18.4,cues['frames'])

    def test_decoded_edges_and_deliberate_one_frame_slip(self):
        cues,cut=make()
        shots=cut['shots']
        frames=np.zeros((cues['frames'],4,3,3),dtype=np.uint8)
        for i,s in enumerate(shots):
            frames[s['start']:s['end']]=20+200*(i%2)
        receipt=beats.audit(shots,frames)
        self.assertEqual((receipt['beats'],receipt['cuts']),(12,11))
        self.assertLessEqual(receipt['worst_ms'],16.667)
        edge=shots[1]['start']
        frames[edge]=frames[edge-1]
        with self.assertRaisesRegex(ValueError,'beat 2'):
            beats.audit(shots,frames)
        with self.assertRaises(ValueError):
            beats.audit(shots,frames*0)

    def test_shot_pins_in_expanded_story_and_guide(self):
        cues,_=make()
        guide=dict(frames=100,segments=[dict(start=0,end=100,light=.55,movement=.3)])
        slots=story.schedule(cues,'journey','#1 passenger > #336@6.37 river boat > sunset',guide)
        self.assertEqual([s['pinned'] for s in slots if 'pinned' in s],[1,336])
        self.assertEqual([s['pinned_time'] for s in slots if 'pinned_time' in s],[6.37])
        self.assertTrue(all('#' not in s['query'] for s in slots))
        self.assertEqual(sum(s['query']=='river boat' for s in slots),1)
        self.assertEqual([s['start'] for s in slots],cues['grid']['frames'][:-1])
        self.assertTrue(all(s['guide_light']==.55 for s in slots))
        for prompt in ('#1 > #1','#1@-2 bike',' > '.join(['sky']*13)):
            with self.assertRaises(ValueError):
                story.schedule(cues,'journey',prompt,None)

    def test_explicit_distinct_shots_survive_similarity(self):
        index=type('Index',(),{'features':np.array([[1.,0],[1.,0]])})()
        def candidate(n):
            return dict(c=dict(asset=str(n),num=n,related=[],role='walk'),key=n-1,score=1)
        with self.assertRaises(ValueError):
            story.choose([[candidate(1)],[candidate(2)]],index)
        self.assertEqual(len(story.choose([[candidate(1)],[dict(candidate(2),pinned=True)]],index)),2)
        with self.assertRaises(ValueError):
            story.choose([[candidate(1)],[dict(candidate(1),pinned=True)]],index)

    def test_style_breaks_ties_without_assuming_identity(self):
        person=dict(description='Seated passenger in white')
        coast=dict(description='Wide cliff by the sea')
        action=dict(description='Breaking waves')
        for style,wanted in [('memory',person),('journey',coast),('pulse',action)]:
            self.assertIs(max([person,coast,action],key=lambda r:story.beat_preference(r,style)),wanted)


if __name__=='__main__':
    unittest.main()
