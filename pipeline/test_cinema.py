"""Regression checks for the music, motion, mix and Premiere helpers."""
from pathlib import Path
import shutil
import tempfile
import unittest

import numpy as np
import cinema as cue
import cinema_mix as audio
import cinema_video as picture
import cinema_timeline as timeline


def plan():
    return dict(frames=12, fps=30, size=[1080,1920], markers=[dict(frame=6,label='cut')],
                clips=[dict(file='a.mp4',track='V1',start=0,end=6),
                       dict(file='b.mp4',track='V1',start=6,end=12),
                       dict(file='mix.wav',track='A1',start=0,end=12)])


class Music(unittest.TestCase):
    def test_silence_and_short_input(self):
        data=cue.analyze(np.zeros(72000))
        self.assertEqual(data['attacks'],[])
        self.assertIsNone(data['pulse'])
        with self.assertRaises(ValueError):
            cue.analyze(np.zeros(8))

    def test_repeating_transients(self):
        signal=np.zeros(24000*8)
        signal[6000::12000]=1
        data=cue.analyze(signal)
        self.assertAlmostEqual(data['pulse']['bpm'],120,delta=1)
        self.assertEqual(len(data['attacks']),16)
        self.assertGreaterEqual(len(data['pulse']['bar_candidates']),3)
        for i,hit in enumerate(data['attacks']):
            self.assertAlmostEqual(hit['time'],.25+.5*i,delta=.03)

    def test_envelope_is_bounded_and_rejects_overruns(self):
        a=np.zeros((100,2))
        wave=np.ones_like(a)
        audio.layer(a,wave,10,40,90,-20,hold=2)
        self.assertAlmostEqual(a[40,1],.1)
        self.assertAlmostEqual(a[89,0],0)
        self.assertFalse(a[:11].any() or a[90:].any())
        for start,stop in ((-1,90),(10,102),(40,80)):
            with self.assertRaises(ValueError):
                audio.layer(a,wave,start,40,stop,-20)
        with self.assertRaises(ValueError):
            audio.layer(a,wave*0,10,40,90,-20)


class Motion(unittest.TestCase):
    def test_ramp_anchor_and_order(self):
        s=dict(start=60,end=110,cue=83,source_time=2.53,speed=[[0,1.5],[.5,.75],[1,.35]])
        t=cue.schedule(s)
        self.assertEqual(len(t),50)
        self.assertAlmostEqual(t[23],2.53)
        self.assertTrue(np.all(np.diff(t)>0))
        self.assertTrue(np.all(np.diff(np.diff(t))<0))
        for changes in [dict(cue=110),dict(source_time=0),dict(speed=[[0,1],[1,-1]])]:
            with self.assertRaises(ValueError):
                cue.schedule({**s,**changes})

    def test_irregular_timestamps(self):
        pts=[0,.011,.028,.05,.060,.08]
        self.assertEqual(cue.closest_frames(pts,[.003,.025,.051,.072]).tolist(),[0,2,3,5])
        with self.assertRaises(ValueError):
            cue.closest_frames(pts,[.010,.011])
        with self.assertRaises(ValueError):
            cue.closest_frames([0,.1,.1],[.009])

    def test_subject_tracking(self):
        texture=np.random.default_rng(3).integers(1,255,(70,70),dtype=np.uint8)
        frames=np.zeros((7,130,190),np.uint8)
        for k,f in enumerate(frames):
            f[30+k:100+k,40+2*k:110+2*k]=texture
        path,count=picture.track(frames,[.2,.22,.38,.55])
        np.testing.assert_allclose(path[-1],[12,6],atol=.25)
        self.assertGreater(min(count),5)
        row=dict(width=1920,height=1080,rotation=0,turn=0)
        w,h,xy,_=picture.framing(row,{'center':[.95,.5],'zoom':1.04},frames)
        self.assertEqual(16*w,9*h)
        self.assertTrue((xy>=0).all() and (xy+[w,h]<=[1920,1080]).all())
        self.assertEqual(picture.geometry({**row,'turn':90})[:2],(1080,1920))


class Timeline(unittest.TestCase):
    def test_bad_bounds(self):
        self.assertEqual(len(timeline.validate(plan())['V1']),2)
        for x in (5,7):
            p=plan()
            p['clips'][1]['start']=x
            with self.assertRaises(ValueError):
                timeline.validate(p)
        p=plan()
        p['markers'][0]['frame']=12
        with self.assertRaises(ValueError):
            timeline.validate(p)

    def test_premiere_readback(self):
        p=plan()
        def row(c):
            return dict(name=c['file'],startTime=c['start']/30,endTime=c['end']/30)
        a,b,m=map(row,p['clips'])
        recorded={'videoTracks':[dict(index=0,clips=[a,b])],'audioTracks':[dict(index=0,clips=[m])]}
        self.assertEqual(timeline.compare(p,recorded),{})
        b['startTime']+=1/30
        self.assertEqual(set(timeline.compare(p,recorded)),{'V1'})

    def test_wrong_project_cannot_be_changed(self):
        calls=[]
        def tool(name,**kw):
            calls.append(name)
            return dict(readOnly=False,project=dict(path='different.prproj'))
        p=dict(plan(),project='expected.prproj',name='cut',bin='media')
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError,'Wrong Premiere project'):
                timeline.assemble(tool,p,None,Path(tmp))
        self.assertEqual(calls,['verify_premiere_connection'])

    def test_reject_incomplete_render(self):
        video=dict(codec_name='h264',width=1080,height=1920,avg_frame_rate='30/1',nb_frames='12',start_time=0,duration=.4)
        sound=dict(codec_name='aac',channels=2,sample_rate='48000',start_time=0,duration=.4)
        timeline.check_render(plan(),[video,sound])
        for v,a in [({'nb_frames':'11'},{}),({},dict(start_time=.02)),({},dict(duration=.3))]:
            with self.assertRaises(ValueError):
                timeline.check_render(plan(),[{**video,**v},{**sound,**a}])

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'requires local FFmpeg')
    def test_mixed_pixel_formats_keep_both_shots(self):
        p=plan()
        with tempfile.TemporaryDirectory() as tmp:
            for c in p['clips']:
                c['file']=str(Path(tmp)/c['file'])
            for c,col,fmt in zip(p['clips'],('black','white'),('yuv420p','yuv444p')):
                picture.run(picture.FF+['-v','error','-f','lavfi','-i',
                    f'color={col}:size=1080x1920:r=30,format={fmt}','-frames:v','6',
                    '-threads','1','-c:v','libx264','-preset','ultrafast',c['file']])
            audio.wav(p['clips'][2]['file'],np.zeros((19200,2)))
            output=Path(tmp)/'mixed.mp4'
            timeline.render(p,output)
            pixels=picture.run(picture.FF+['-v','error','-i',output,'-vf','scale=8:8,format=gray',
                                '-an','-threads','1','-f','rawvideo','-'])[0]
            means=np.frombuffer(pixels,np.uint8).reshape(12,8,8).mean(axis=(1,2))
            self.assertLess(means[:6].max(),5)
            self.assertGreater(means[6:].min(),250)
            with self.assertRaises(FileExistsError):
                timeline.render(p,output)


if __name__=='__main__':
    unittest.main()
