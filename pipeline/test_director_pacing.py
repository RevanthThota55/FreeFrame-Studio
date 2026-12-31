"""Deterministic synthetic camera movement, head turns and protected timings."""
from copy import deepcopy
import json
import shutil
import subprocess
import unittest
from unittest.mock import patch

import numpy as np

import director_pacing as pacing
import director_studio as studio
from test_director_moments import clock, scene, tracking_window


def draft(n=2,fps=60):
    assets={}
    shots=[]
    for i in range(n):
        row,s=scene(fps)
        row.update(id=str(i),num=i+1)
        s.update(start=60*i,end=60*i+60,cue=60*i+30,alternatives=[])
        s.update(studio.choice(row,s,3.))
        assets[row['id']]=row
        shots.append(s)
    return assets,dict(key='memory',revision=0,creative={'pacing':'linger'},shots=shots)


def signal(**overrides):
    return dict(dict(turn=None,quiet=False,early=False,rise=0.,settle=0.),**overrides)


def review(assets,cut,signals,mode='linger',fps=60):
    with patch.object(pacing,'_inspect',side_effect=signals), \
         patch.object(pacing.moments,'_clock',return_value=clock(fps)):
        report=pacing.refine(cut,assets,mode)
    json.dumps(report,allow_nan=False)
    return report


def landmarks(offsets):
    for i,offset in enumerate(offsets):
        x=20+2*i
        face=np.array([x,10,40,48,x+11,25,x+29,25,x+20+40*offset,35,0,0,0,0,.93])
        yield i/15,[face]


class MotionEvidence(unittest.TestCase):
    @unittest.skipUnless(shutil.which('ffmpeg'),'Needs the local FFmpeg')
    def test_long_camera_select_keeps_exact_nonuniform_frame_numbers(self):
        self.assertEqual(studio.cv.select_expression([1,4]),'eq(n,1)+eq(n,4)')
        # The additional lead extended an 88-frame shot to 103 frames.
        # Feed FFmpeg an exact index pattern and inspect every decoded byte.
        indices=[(i*3)//2+8 for i in range(103)]
        expr=studio.cv.select_expression(indices)
        cmd=studio.cv.FF+['-v','error','-f','rawvideo','-s','2x2','-pix_fmt','gray','-i','pipe:0',
                          '-vf',f"select='{expr}'",'-fps_mode','passthrough','-threads','1','-f','rawvideo','-']
        raw=subprocess.check_output(cmd,input=np.arange(200,dtype=np.uint8).repeat(4).tobytes())
        self.assertEqual(raw,bytes(value for n in indices for value in [n]*4))

    def test_head_turn_needs_stable_observations_on_both_sides(self):
        samples=list(landmarks([-.15,-.14,-.11,-.06,-.02,-.01]))
        self.assertAlmostEqual(pacing._turn(samples),.2)
        for offsets in ([0]*8,[.15]+[0]*5,[0,0,0,0,.2,0]):
            self.assertIsNone(pacing._turn(landmarks(offsets)))
        t,faces=samples[3]
        samples[3]=(t,faces*2)
        self.assertIsNone(pacing._turn(samples))
        samples[3]=(t+.2,faces)
        self.assertIsNone(pacing._turn(samples))

    def test_face_turn_near_profile_includes_change_in_visible_eye_spacing(self):
        samples=list(landmarks([-.15,-.14,-.12,-.1,-.1,-.09]))
        self.assertIsNone(pacing._turn(samples))
        for _,faces in samples[:2]:
            faces[0][4]+=5
            faces[0][6]-=5
        self.assertIsNotNone(pacing._turn(samples))

    @patch.object(pacing,'_head_turn',return_value=None)
    def test_local_action_and_pan_get_different_evidence(self,_):
        active=pacing.observe(*tracking_window('action'),3.22)
        self.assertGreater(active['rise'],.4)
        self.assertGreater(active['settle'],.4)
        for kind in ('pan','still'):
            other=pacing.observe(*tracking_window(kind),3.22)
            self.assertEqual((other['rise'],other['settle'],other['quiet']),(0,0,False))

    @patch.object(pacing,'_head_turn',return_value=None)
    def test_one_spike_at_either_edge_or_in_the_middle_cannot_move_a_cut(self,_):
        frames,pts=tracking_window('still')
        for i in (0,15,28):
            scores=np.zeros(len(pts)-2)
            scores[i]=1.
            with patch.object(pacing,'_gesture',side_effect=scores):
                event=pacing.observe(frames,pts,pts[i+1])
            self.assertEqual((event['early'],event['rise'],event['settle']),(False,0.,0.))
            for mode in ('anticipate','linger'):
                self.assertEqual(pacing._proposal(event,event,mode)[0],0)

    @patch.object(pacing,'_head_turn',return_value=None)
    def test_quiet_view_has_live_motion_and_finite_timing(self,_):
        frames,pts=tracking_window('still')
        frames[::2]+=1
        self.assertTrue(pacing.observe(frames,pts,3.)['quiet'])
        pts[10:]+=.25
        with self.assertRaisesRegex(ValueError,'consecutive'):
            pacing.observe(frames,pts,3.)
        frames[10:]=255
        with self.assertRaisesRegex(ValueError,'Light'):
            pacing.observe(frames,np.arange(len(frames))/15,1.)


class Timing(unittest.TestCase):
    def test_same_shots_different_readings_and_fixed_pins(self):
        assets,original=draft(3)
        original['shots'][1].update(pinned=2,pinned_time=3.,finish=dict(motion='arrive'))
        signals=[signal(),signal(turn=3.02),signal()]
        for mode,starts in [('anticipate',[0,46,120]),('linger',[0,60,135])]:
            cut=deepcopy(original)
            report=review(assets,cut,signals,mode)
            self.assertEqual(report['changed'],1)
            self.assertEqual([s['start'] for s in cut['shots']],starts)
            self.assertEqual([s['end'] for s in cut['shots']],starts[1:]+[180])
            for a,b in zip(original['shots'],cut['shots']):
                for key in set(a)-{'start','end','minimum','maximum'}:
                    self.assertEqual(a[key],b[key])
                goal=pacing._schedule(b,assets[b['asset']])[2]
                self.assertAlmostEqual(goal[b['cue']-b['start']],3.)
            cut['pacing_report']=report
            saved=deepcopy(cut)
            studio.refine(cut,assets,field=False)
            self.assertEqual(cut,saved)

    def test_beat_and_manual_locks_prevent_both_neighbour_rolls(self):
        for lock in [dict(locked=True),dict(moment_locked=True),dict(timing_locked=True),
                     dict(music_beat=0),dict(framing={'panels':[1]}),
                     dict(evidence={'method':'Manual cue'})]:
            assets,cut=draft(3)
            cut['shots'][1].update(lock)
            original=deepcopy(cut['shots'])
            report=review(assets,cut,[signal(settle=.8)]*2)
            self.assertEqual(report['shots'][1]['status'],'protected')
            self.assertEqual(cut['shots'],original)
        for option in (dict(grid={'frames':[0,60,120]}),dict(locked=True),dict(treatment='adaptive')):
            assets,cut=draft()
            cut.update(option)
            with patch.object(pacing.moments,'_clock',side_effect=AssertionError):
                self.assertEqual(pacing.refine(cut,assets,'linger')['changed'],0)

    def test_manual_trim_slip_or_ramp_survives_rereview(self):
        for op in ('trim','edit','finish'):
            assets,cut=draft()
            cut['pacing_report']=dict(changed=0)
            project=dict(cuts=[cut])
            if op=='trim':studio.trim(project,'memory',0,0,62,assets)
            if op=='edit':studio.edit(project,'memory',0,0,assets['0'],2.4)
            if op=='finish':studio.set_finish(project,'memory',0,0,{'motion':'pulse'},False,assets)
            self.assertNotIn('pacing_report',cut)
            self.assertTrue(cut['shots'][0]['pacing_locked'])
            saved=deepcopy(cut['shots'])
            self.assertEqual(review(assets,cut,[signal(settle=1.)])['changed'],0)
            self.assertEqual(cut['shots'],saved)

    def test_unreadable_or_weak_evidence_keeps_existing_cut(self):
        for reason in [ValueError('No action samples'),OSError('Offline camera')]:
            assets,cut=draft()
            old=deepcopy(cut['shots'])
            report=review(assets,cut,[signal(turn=3.15),reason])
            self.assertEqual((report['unavailable'],report['changed']),(1,0))
            self.assertEqual(cut['shots'],old)
        self.assertEqual(review(*draft(),[signal(),signal()])['changed'],0)

    def test_donor_never_loses_a_visible_event_or_more_than_one_third(self):
        assets,cut=draft(3)
        report=review(assets,cut,[signal(settle=.9),signal(),signal(quiet=True)])
        self.assertEqual(report['changed'],2)
        self.assertGreaterEqual(report['shots'][1]['after'],40)
        assets,cut=draft()
        report=review(assets,cut,[signal(settle=.9),signal(turn=2.48)])
        self.assertEqual(report['changed'],0)

    def test_early_peak_and_half_speed_stay_on_real_camera_clock(self):
        assets,cut=draft(fps=30)
        report=review(assets,cut,[signal(),signal(early=True)],'anticipate',fps=30)
        self.assertEqual(report['changed'],1)
        self.assertLessEqual(report['edges'][0]['max_error_ms'],24)
        self.assertEqual(cut['shots'][0]['end'],45)

    def test_roll_shortens_when_the_new_seek_would_change_the_pinned_image(self):
        assets,cut=draft()
        shot=cut['shots'][1]
        shot.update(pinned=2,pinned_time=3.008,camera=3.008)
        goal=pacing._schedule(dict(shot,start=45),assets['1'])[2]
        _,wrong=pacing.moments._check(clock(),goal,(0,6),cue=3.008)
        self.assertNotEqual(wrong,3.)
        report=review(assets,cut,[signal(),signal(early=True)],'anticipate')
        self.assertEqual(shot['cue'],90)
        self.assertEqual(cut['shots'][1]['start'],46)
        self.assertEqual(report['shots'][1]['signal']['native_cue'],3.)

    def test_combined_passes_skip_locked_timing_before_any_camera_search(self):
        for all_locked in [False,True]:
            assets,cut=draft()
            cut['creative']['moments']=True
            if all_locked:
                cut['locked']=True
            else:
                for shot in cut['shots']:
                    shot['timing_locked']=True
            saved=deepcopy(cut['shots'])
            with patch.object(pacing.moments,'_clock',side_effect=AssertionError), \
                 patch('director_story.refine',side_effect=AssertionError):
                studio.refine(cut,assets,field=False)
            self.assertEqual(cut['shots'],saved)
            for report in ('moment_report','pacing_report'):
                self.assertEqual([s['status'] for s in cut[report]['shots']],['protected']*2)

    def test_invalid_or_limited_handles(self):
        assets,cut=draft()
        cut['shots'][0]['camera_window']=[2.2,3.61]
        report=review(assets,cut,[signal(settle=.9),signal()])
        self.assertEqual(report['changed'],0)
        with self.assertRaisesRegex(ValueError,'direction'):
            pacing.refine(cut,assets,'other')
        cut['shots'][1]['start']+=1
        with self.assertRaisesRegex(ValueError,'contiguous'):
            pacing.refine(cut,assets,'linger')


if __name__=='__main__':
    unittest.main()
