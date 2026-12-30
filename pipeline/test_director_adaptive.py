"""Small deterministic camera, sound, edit isolation and safety checks."""
import unittest
from pathlib import Path
from unittest.mock import patch
import cv2
import numpy as np
import director_adaptive as edit
import director_intelligence as scan
import director_location


class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        cv2.setNumThreads(1)
        self.slots=[dict(asset=str(i),num=i,start=10*i,end=10*(i+1),cue=i*10+6,camera=3,
                         music_beat=i/3,next_beat=(i+1)/3,downbeat=i%4==0,name='Overlook',description='Mountains')
                    for i in range(6)]
        self.audio=[dict(strength=.55)]*6

    def test_duration_and_dynamics(self):
        a=np.arange(8000)
        wave=np.hstack([v*np.sin(a*.5) for v in (.1,.2,.4,.4,.04,.1)])
        curve=scan.pulse(wave,self.slots)
        self.assertEqual(curve[4]['trend'],'drop')
        self.assertEqual(curve[4]['phrase'],5)
        self.assertEqual(curve[1]['trend'],'lift')
        self.assertTrue(all(s['strength']==0 for s in scan.pulse(wave*0,self.slots)))
        with self.assertRaises(ValueError):scan.pulse(wave[:-1],self.slots)

    def test_optical_flow_sign(self):
        frame=np.random.default_rng(5).integers(0,255,(192,108),dtype=np.uint8)
        v=scan.flow(frame,np.roll(frame,-4,axis=1))
        self.assertAlmostEqual(v[0],-2,delta=.23)
        self.assertEqual(scan.flow(frame*0,frame*0),[0.,0.,0.])

    def test_review_separates_cautions_and_suggestions(self):
        music=scan.pulse(np.zeros(48000),self.slots)
        data=dict(music=music,shots=[dict(travel=.1)]*6,skipped=[],joins=[dict(type='motion match'),dict(type='reversal')])
        report=scan.critique(data,None,dict(checks=[dict(name='A',notes=['inspect light'])]))
        self.assertEqual([p['beats'] for p in report['phrases']],[4,2])
        self.assertEqual(report['phrases'][1]['suggestion'],'release')
        self.assertEqual(report['matches'],[10])
        self.assertEqual(report['inspect'][0]['frame'],20)
        self.assertEqual(len(report['frame_review']),1)

    def test_an_unrelated_opening_and_sky(self):
        frame=np.zeros((960,540,3),np.uint8)+30
        self.assertIsNone(scan.opening(frame))
        frame[182:793,78:460]=214
        points=scan.opening(frame)
        self.assertIsNotNone(points)
        np.testing.assert_allclose(points[:2],[[78,182],[460,182]],atol=5)
        frame[:200]=210
        self.assertIsNone(scan.opening(frame))

    def test_motion_joins(self):
        x=lambda n:dict(first=[100]*3,last=[100]*3,outgoing=[n,0,2],incoming=[n,0,2],travel=2)
        self.assertEqual(scan.join(x(-1),x(1))['type'],'reversal')
        self.assertEqual(scan.join(x(-1),x(-1))['type'],'motion match')
        frames=[x(i) for i in (1,-1,1,-1,-1,-1)]
        order,options=scan.compare(self.slots,frames,self.audio,[[1,2]])
        self.assertEqual(order,[0,2,1,3,4,5])
        self.assertGreater(options[-1]['score'],options[0]['score'])
        for group in ([[0,1]],[[2,5]],[[1,2],[2,3]],[[1,1]]):
            with self.assertRaises(ValueError):scan.compare(self.slots,frames,self.audio,group)

    def test_immovable_picture_and_repeat(self):
        with patch.object(scan,'join',return_value=dict(score=.5)):
            frames=[dict(travel=0)]*6
            self.slots[2]['end']+=1
            order,options=scan.compare(self.slots,frames,self.audio,[[1,2]])
            self.assertEqual(len(options),1)
            self.slots[2]['end']-=1
            self.slots[2]['asset']=self.slots[0]['asset']
            self.assertEqual(len(scan.compare(self.slots,frames,self.audio,[[1,2]])[1]),1)

    def test_cue_relative_to_new_beat(self):
        s=dict(self.slots[1],visual='lamp',push=.09)
        r=dict(s,post=0,pre=0,source_time=3,pts=np.arange(10).tolist())
        del r['visual'],r['push']
        slot,plate=edit.retime(r,s,self.slots[3])
        self.assertEqual(plate['cue'],36)
        self.assertEqual(slot['music_beat'],1.)
        self.assertNotIn('push',slot)
        self.assertNotIn('visual',slot)
        self.assertEqual(r['cue'],16)
        self.assertEqual(r['pts'],plate['pts'])
        for bad in (dict(r,asset='other'),dict(r,composite='prior'),dict(r,pts=[1]*10)):
            with self.assertRaises(ValueError):edit.retime(bad,s,self.slots[3])

    def test_texture_is_not_falling_particles(self):
        a=dict(flecks=193,sparkle=0,brightness=54,warm=.02,travel=.5)
        shots=[dict(start=0,end=25)]*2
        self.assertEqual(edit.candidates([a,a],shots),[])
        self.assertEqual(edit.candidates([dict(a,sparkle=.13),a],shots),[(0,'particles')])
        self.assertEqual(edit.candidates([dict(a,sparkle=.13),dict(a,warm=.001)],shots),[])

    def test_opt_out_on_tracking_failure(self):
        scans=[dict(flecks=0,sparkle=0,brightness=155,warm=.001,travel=.5,swing=0,clip=0,
            first=[90]*3,last=[90]*3,incoming=[0,0,0],outgoing=[0,0,0]) for _ in range(2)]
        scans[0]['opening']=[[9,9],[160,9],[160,220],[9,220]]
        slots=[dict(start=0,end=25),dict(start=25,end=50)]
        with patch.object(scan.review,'decode',return_value=np.zeros((20,240,180,3),np.uint8)):
            effects,skipped=edit.design(None,slots,[dict(file='',pre=0,post=0)]*2,scans,self.audio[:2],{})
        self.assertFalse(effects)
        self.assertEqual(len(skipped),1)

    def test_neutral_pixels_and_directional_motion(self):
        f=np.zeros((180,108,3),np.uint8)
        f[80:90,50:60]=255
        np.testing.assert_array_equal(edit.glow(f,.45),f)
        f[80:90,50:60]=(0,160,245)
        self.assertGreater(edit.glow(f,.7).sum(),f.sum())
        self.assertEqual(edit.streak(f,[1,0],1)[79].sum(),0)
        self.assertGreater(edit.streak(f,[1,0],1)[85,49].sum(),0)

    def test_auditioned_only_and_silent_fallback(self):
        scans=[dict(travel=.5)]*6
        palette=[dict(track='Location',name='Wind',asset='1',terms=['mountains'],at=.3,delay=1,lead=3,
                      length=20,hold=4,rms=-31,highpass=50,lowpass=4000)]
        self.assertFalse(edit.sound_plan(self.slots,scans,self.audio,palette,{}))
        events=edit.sound_plan(self.slots,scans,self.audio,palette,{'1':dict(num=77,paths=[str(Path(__file__))])})
        self.assertEqual(len(events),2)
        self.assertTrue(all(0<=e['start']<e['peak']<e['end']<=60 for e in events))
        self.assertEqual(director_location.build(None,[],1,{},events=[]),([1],1))


if __name__=='__main__':unittest.main()
