"""Tests for the V7 motion and landscape strip features."""
import unittest
import tempfile
from pathlib import Path
import shutil
import numpy as np
import cinema
import cinema_video as cv
import cinema_motion as motion


class SlowMotion(unittest.TestCase):
    def test_odd_and_even_anchor(self):
        for n in (19,20):
            for anchor in (0,1,10,11,n-1):
                shot=dict(start=34,end=34+n,cue=34+anchor,source_time=4.7,
                          speed=[[0,.5],[1,.5]])
                target=cinema.schedule(shot)
                source,pad=motion.camera_times(shot,target)
                self.assertEqual((anchor+pad)%2,0)
                self.assertAlmostEqual(source[(anchor+pad)//2],4.7)
                self.assertGreaterEqual(2*len(source)-1,n+pad)
                np.testing.assert_allclose(np.interp(np.arange(n)+pad,2*np.arange(len(source)),source),target)
        with self.assertRaises(ValueError):
            motion.camera_times(shot,np.arange(10)/50)

    def test_midpoint_translation(self):
        w,h=240,144
        rng=np.random.default_rng(98)
        a=np.full(w*h*3//2,128,np.uint8)
        a[:w*h]=rng.integers(16,225,size=w*h,dtype=np.uint8)
        b=a.copy()
        b[:w*h]=np.roll(a[:w*h].reshape(h,w),4,axis=1).ravel()
        c=motion.midpoint(a,b,w,h)
        self.assertTrue(np.all(c[w*h:]==128))
        truth=np.roll(a[:w*h].reshape(h,w),2,axis=1)
        distance=np.abs(c[:w*h].reshape(h,w).astype(float)-truth)
        self.assertLess(distance[18:-18,30:-30].mean(),12)

    def test_crop_wide_without_stretch(self):
        row=dict(width=3840,height=2160,rotation=-90,turn=90)
        frames=np.zeros((5,324,576),np.uint8)
        for height in (592,720):
            w,h,xy,_=cv.framing(row,dict(frame_size=[1080,height],zoom=1.01),frames)
            self.assertEqual(w*height,h*1080)
            self.assertGreater(w,3150)
            self.assertTrue(np.all(xy%2==0))
        for height in (0,721):
            with self.assertRaises(ValueError):
                cv.size(dict(frame_size=[1080,height]))

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'requires local FFmpeg')
    def test_stacked_order_and_timing(self):
        with tempfile.TemporaryDirectory() as temp:
            files=[Path(temp)/f'{i}.mp4' for i in range(5)]
            for file,h,col,n in zip(files,(592,720,592,592),('white','gray','black','gray'),(3,3,3,2)):
                cv.run(cv.FF+['-v','error','-f','lavfi','-i',f'color={col}:s=1080x{h}:r=30',
                               '-frames:v',n,'-threads','1','-c:v','libx264','-preset','ultrafast',file])
            with self.assertRaises(ValueError):
                motion.stack(files[0],files[1],files[3],files[4])
            motion.stack(*files[:3],files[4])
            raw=cv.run(cv.FF+['-v','error','-i',files[4],'-vf','format=gray','-threads','1','-f','rawvideo','-'])[0]
            a=np.frombuffer(raw,np.uint8).reshape(3,1920,1080)
            self.assertTrue(np.all(a[:,220,:]>245))
            self.assertTrue(np.all(abs(a[:,950,:].astype(float)-128)<4))
            self.assertTrue(np.all(a[:,1590,:]<4))

if __name__=='__main__':
    unittest.main()
