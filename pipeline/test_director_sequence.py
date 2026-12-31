"""Director opt-in sequence planning and the combined editing passes."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import director_moments
import director_motion
import director_sequence as seq
import director_story
import director_studio as studio
import footage


class Sequence(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        db=patch.object(studio,'PROJECTS',root/'projects')
        db.start()
        self.addCleanup(db.stop)
        self.assets={}
        self.matches=[]
        for i,num in enumerate(range(1,6)):
            path=root/f'{i}.mock'
            path.touch()
            row=dict(id=str(num),num=num,description='Water and rocks',role='shore',
                     paths=[str(path)],fps=60,width=1920,height=1080,rotation=0,turn=0,
                     transfer='Rec.709',duration=8,
                     samples=[dict(t=2,luma=110,detail=100,url=f'{num}.jpg')])
            self.assets[row['id']]=row
            self.matches.append(dict(row=row, key=i,at=2.,time=2.,quality=.7,score=10.,
                visual=.15,source='Visual match',c=dict(asset=row['id'],role='shore',num=num,related=set()),
                item=dict(matches=['water'],parts=dict(personal=0))))
        # #1 and #2 repeat the same wide view. #4 shows the same subject closer
        # and in motion. #5 has a different ID but repeats the ending almost exactly.
        self.vectors=np.eye(5)
        self.vectors[1]=[.94,.341,0,0,0]
        self.vectors[4]=[0,0,.98,0,.199]
        self.scores={name:np.zeros(5) for name in seq.VIEWS}
        self.scores[seq.VIEWS[0]][:3]=.025
        self.scores[seq.VIEWS[1]][3:]=.025
        self.scores[seq.VIEWS[2]][3:]=.025
        self.scores['water']=np.full(5,.15)
        self.index=SimpleNamespace(features=self.vectors,pts=np.array([2.]*5),
            by_num={i+1:np.array([i]) for i in range(5)},scores=lambda q:self.scores[q])
        self.planner=SimpleNamespace(index=self.index,group=lambda s:self.matches,
                                     model=SimpleNamespace(explain=lambda c:{}))
        self.cut=dict(key='journey',revision=0,shots=[])
        for i in range(3):
            slot=dict(start=i*30,end=(i+1)*30,cue=i*30+14,name='Water',query='water',chapter=1)
            slot.update(studio.choice(self.assets[str(i+1)],slot,2))
            slot['evidence']=dict(method='Visual match',terms=['water'],checked_at=2.,
                                  visual=.15,personal=0,traits={},variety=0)
            slot['alternatives']=[studio.choice(self.assets['4'],slot,2)] if i==1 else []
            self.cut['shots'].append(slot)

    def test_changes_only_the_repetitive_view_and_explains_it(self):
        expected=deepcopy(self.cut)
        baseline=deepcopy(self.cut)
        report=seq.refine(self.planner,self.cut)
        self.assertEqual(report['changed'],1)
        self.assertEqual([s['num'] for s in self.cut['shots']],[1,4,3])
        self.assertEqual(self.cut['shots'][1]['alternatives'][0]['num'],2)
        self.assertIn('less repetitive',report['shots'][1]['reason'])
        self.assertLess(report['adjacent_after'][0],report['adjacent_before'][0])
        for a,b in zip(self.cut['shots'],expected['shots']):
            for k in ('start','end','cue','name','query','chapter'):
                self.assertEqual(a[k],b[k])
        self.assertEqual(seq.refine(self.planner,baseline),report)
        self.assertEqual(self.cut,baseline)
        json.dumps(report,allow_nan=False)

    def test_locks_and_lost_subject_matches_block_the_change(self):
        for flag in ('pinned','pinned_time','moment_locked','camera_window','locked'):
            cut=deepcopy(self.cut)
            cut['shots'][1][flag]=True
            old=deepcopy(cut)
            self.assertEqual(seq.refine(self.planner,cut)['changed'],0)
            self.assertEqual(cut,old)
        self.matches[1]['source']='Reviewed cue'
        self.assertEqual(seq.refine(self.planner,self.cut)['changed'],0)
        self.matches[1]['source']='Visual match'
        self.matches[3]['item']['matches']=[]
        self.assertEqual(seq.refine(self.planner,self.cut)['changed'],0)
        self.matches[3]['item']['matches']=['water']
        self.scores['water'][3]=.02
        self.assertEqual(seq.refine(self.planner,self.cut)['changed'],0)

    def test_near_duplicate_of_last_take_is_rejected_even_when_pinned(self):
        self.cut['shots'][2].update(pinned=3,pinned_time=2.)
        middle=self.cut['shots'][1]
        middle['alternatives']=[studio.choice(self.assets['5'],middle,2.)]
        self.assertEqual(seq.refine(self.planner,self.cut)['changed'],0)

    def test_every_beat_preserves_grid_and_prior_direction(self):
        grid=dict(offset=0,frames=[0,30,60,90],times=[0,1,2,3],downbeats=[0])
        self.cut['grid']=grid
        studio.beats.decorate(self.cut['shots'],grid)
        prior=deepcopy(self.cut)
        prior['shots'][1]['asset']='4'
        self.assertEqual(seq.refine(self.planner,self.cut,[prior])['changed'],0)
        self.assertEqual(seq.refine(self.planner,self.cut)['changed'],1)
        studio.beats.validate(self.cut,0,90)

    def test_no_change_with_unavailable_or_unreliable_alternatives(self):
        match=self.matches[3]
        match.update(quality=0)
        self.assertEqual(seq.refine(self.planner,self.cut)['changed'],0)
        match.update(quality=.7)
        match['row']['paths']=[]
        self.assertEqual(seq.refine(self.planner,self.cut)['changed'],0)
        self.scores['water'][1]=np.nan
        with self.assertRaisesRegex(ValueError,'Invalid sequence evidence'):
            seq.refine(self.planner,self.cut)

    def test_one_take_and_previously_saved_cut(self):
        self.cut['shots']=self.cut['shots'][:1]
        self.assertEqual(seq.refine(self.planner,self.cut)['changed'],0)
        self.cut['revision']=1
        with self.assertRaises(ValueError):
            seq.refine(self.planner,self.cut)

    def test_timing_pass_keeps_reviewed_cues_and_normal_finishing(self):
        for i,method in enumerate(('Pinned moment','Visual match','Reviewed in motion')):
            self.cut['shots'][i]['evidence']['method']=method
        self.cut['shots'][0]['pinned_time']=2.
        self.cut['shots'][2]['query']='lift golden lamp'
        baseline=deepcopy(self.cut)
        self.cut['creative']=dict(moments=True)
        found=dict(samples=10,choices=[dict(tracked=True,kind='Action',at=2.2,image='new.jpg')])
        with patch.object(director_motion,'find',return_value=found) as scan, \
             patch.object(director_moments,'_choose',return_value=dict(status='kept',reason='OK')):
            studio.refine(baseline,self.assets,field=True)
            self.assertEqual(scan.call_count,3)
            scan.reset_mock()
            studio.refine(self.cut,self.assets,field=True)
            self.assertEqual(scan.call_count,1)
        self.assertEqual(self.cut['shots'],[dict(s, evidence=self.cut['shots'][i]['evidence'])
                                              for i,s in enumerate(baseline['shots'])])
        self.assertEqual([s['camera'] for s in self.cut['shots']],[2,2.2,2])
        self.assertEqual(self.cut['moment_report']['protected'],2)
        self.assertEqual(self.cut['shots'][1]['finish']['transition'],'auto')
        self.assertEqual(self.cut['shots'][2]['finish']['sound'],'bridge')

    def test_no_usable_moment_restores_original_instead_of_proxy_proposal(self):
        self.cut['creative']=dict(moments=True)
        old=deepcopy(self.cut['shots'])
        found=dict(samples=10,choices=[dict(tracked=True,kind='Action',at=2.2,image='new.jpg')])
        with patch.object(director_motion,'find',return_value=found), \
             patch.object(director_moments,'_choose',side_effect=ValueError('No safe cue')):
            studio.refine(self.cut,self.assets,field=False)
        self.assertEqual(self.cut['shots'],old)
        self.assertEqual(self.cut['moment_report']['unavailable'],3)
        self.assertTrue(all(r['after']==2 for r in self.cut['moment_report']['shots']))

    def test_layered_treatment_is_untouched_and_bad_media_still_fails(self):
        self.cut.update(creative=dict(moments=True),treatment='adaptive')
        initial=deepcopy(self.cut['shots'])
        with patch.object(director_motion,'find',side_effect=ValueError('Camera original offline')) as motion:
            studio.refine(self.cut,self.assets,field=False)
            motion.assert_not_called()
            self.assertEqual(self.cut['shots'],initial)
            self.assertEqual(self.cut['moment_report']['protected'],3)
            self.cut.pop('treatment')
            with self.assertRaisesRegex(ValueError,'offline'):
                studio.refine(self.cut,self.assets,field=False)

    def test_second_search_can_recover_after_empty_proxy_range(self):
        self.cut['creative']=dict(moments=True)
        repaired=dict(status='repaired',after=2.00417,reason='Distinct frames')
        with patch.object(director_motion,'find',side_effect=ValueError('Not enough camera handles around this frame')), \
             patch.object(director_moments,'_choose',return_value=repaired):
            studio.refine(self.cut,self.assets,field=False)
        self.assertEqual(self.cut['moment_report']['repaired'],3)
        self.assertEqual([s['camera'] for s in self.cut['shots']],[2.00417]*3)
        self.assertEqual([s['finish']['transition'] for s in self.cut['shots']],['cut','auto','auto'])

    def test_camera_edit_roll_and_restore_do_not_reuse_stale_reports(self):
        self.cut.update(creative=dict(sequence=True,moments=True,continuity=True),
                        sequence_report=dict(changed=1),moment_report=dict(changed=2))
        project=dict(id='0123456789abcdef',title='Test',frames=90,music='test.wav',
                     offset=0,cuts=[self.cut])
        before=deepcopy(self.cut)
        key=studio.snapshot(project,'journey',0)
        studio.edit(project,'journey',1,0,self.assets['4'],camera=2.2)
        self.assertNotIn('sequence_report',self.cut)
        self.assertNotIn('moment_report',self.cut)
        self.assertTrue(self.cut['shots'][1]['moment_locked'])
        studio.save_revision(before,project)
        request=footage.load(studio.folder(project['id'])/'exports'/key/'request.json')
        self.assertEqual(request['cut'],before)
        studio.restore(project,'journey',1,0)
        current=project['cuts'][0]
        self.assertEqual(current,dict(before,revision=2))
        studio.trim(project,'journey',0,2,31,self.assets)
        self.assertNotIn('moment_report',current)
        self.assertEqual(current['shots'][0]['end'],31)
        with self.assertRaisesRegex(ValueError,'Reload'):
            studio.snapshot(project,'journey',2)

    def test_studio_requires_index_for_story_or_motion(self):
        for flag in ('sequence','moments'):
            with self.assertRaisesRegex(ValueError,'visual story'):
                studio.generate('Test','audio.wav',0,3,'water',**{flag:True})

    def test_only_motion_finish_changes_invalidate_the_timing_report(self):
        self.cut.update(creative=dict(moments=True,continuity=True),moment_report=dict(changed=0))
        project=dict(cuts=[self.cut])
        studio.set_finish(project,'journey',1,0,dict(sound='bridge'),False,self.assets)
        self.assertIn('moment_report',self.cut)
        self.assertNotIn('colour_locked',self.cut['shots'][1])
        studio.set_finish(project,'journey',1,1,dict(motion='arrive'),False,self.assets)
        self.assertNotIn('moment_report',self.cut)


if __name__=='__main__':
    unittest.main()
