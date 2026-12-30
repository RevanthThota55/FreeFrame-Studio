"""Independent low-cost regressions for foreground, camera tracks and interchange."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np
import cv2
import director_layers as layers
import director_cinematic as fx
import director_interchange as handoff
import director_resolve as resolve


class LayerChecks(unittest.TestCase):
    def setUp(self):
        cv2.setNumThreads(1)

    def test_camera_sign_and_scale(self):
        a=np.random.default_rng(91).integers(0,256,(160,90,3),np.uint8)
        frames=np.stack([np.roll(a,(i,-2*i),axis=(0,1)) for i in range(4)])
        path,support=layers.track(frames,[.2,.2,.8,.8])
        self.assertGreaterEqual(min(support),4)
        np.testing.assert_allclose(path[-1],[-72,36],atol=1.)

    def test_camera_rejects_empty_or_bad_region(self):
        frames=np.zeros((3,80,45,3),np.uint8)
        for region in [[0,0,1,1],[-.2,0,.5,.5],[.7,0,.5,.5]]:
            with self.assertRaises(ValueError):layers.track(frames,region)

    def test_pose_invalidates_when_reframed_or_moved(self):
        s=dict(asset='A',start=30,end=50,cue=42,camera=7,framing=dict(center=[.5,.5]))
        for change in [dict(asset='B'),dict(start=29),dict(cue=43),dict(camera=8),dict(framing={}),dict(speed=.4)]:
            self.assertNotEqual(layers.identity(s),layers.identity(dict(s,**change)))
        with self.assertRaises(ValueError):
            layers.solve(Path('unused'),[s],[{}],dict(groups=[],plates=[dict(index=0,identity='wrong')]))

    def test_matte_protects_foreground(self):
        screen=np.full((384,216,3),210,np.uint8)
        screen[194:]=[0,110,0]
        screen[100:198,94:134]=[52,53,56]
        screen[240:300,22:144]=225
        alpha=layers.holdout(screen)
        self.assertEqual(alpha[120,108],0)
        self.assertEqual(alpha[142,55],1)
        self.assertEqual(alpha[270,55],0)
        with self.assertRaises(ValueError):layers.holdout(screen*0)

    def test_occlusion_and_out_of_frame(self):
        frame=np.full((384,216,3),210,np.uint8)
        frame[194:]=0
        frame[90:200,97:125]=35
        proto=dict(depth=11,polygons=[[[300,500],[730,500],[730,590],[300,590]]])
        pic,a,tint,stats=layers.composite(frame,[[proto]])
        self.assertGreater(stats[0],stats[1])
        self.assertGreater(stats[1],0)
        self.assertTrue(np.array_equal(pic[105,110],frame[105,110]))
        self.assertLess(pic[105,72,1],frame[105,72,1])
        self.assertLessEqual(a.max(),1.)
        self.assertEqual(layers.silhouette([[]],(240,120)).sum(),0)

    def test_particles_do_not_cross_flame(self):
        flowers=np.zeros((800,450,3),np.uint8)
        lamp=flowers.copy()
        flowers[104:114,140:150]=(10,153,250)
        lamp[60:125,100:160]=(44,95,225)
        self.assertFalse(np.array_equal(lamp,fx.petals(lamp,flowers,0)))
        np.testing.assert_array_equal(fx.petals(lamp,flowers,0,protect=True),lamp)

    def test_resolve_overlay_roundtrip(self):
        shots=[dict(file='Camera 01.mp4',start=0,end=20,cue=0,name='View',
                    camera=125,input='Rec.709',source_pts=[1.2])]
        overlays=[dict(file='Detail.mp4',start=0,end=20)]
        stems=[Path('Music.wav')]
        xml=resolve.xml_timeline('Test',20,shots,stems,overlays=overlays)
        resolve.audit(xml,20,shots,stems,overlays=overlays)
        with self.assertRaises(ValueError):
            resolve.audit(xml.replace('<value>-1</value>','<value>0</value>'),20,shots,stems,overlays=overlays)
        with self.assertRaises(ValueError):resolve.audit(xml,20,shots,stems)
        with self.assertRaises(ValueError):resolve.audit(xml,20,shots,stems,overlays=[dict(overlays[0],end=19)])
        with self.assertRaises(ValueError):resolve.audit(xml.replace('Detail.mp4','Other.mp4'),20,shots,stems,overlays=overlays)

    def test_ae_script_new_project_only(self):
        jsx=handoff.after_effects([dict(name='Test',count=21)])
        self.assertIn('AlphaMode.STRAIGHT',jsx)
        self.assertIn('numItems !== 0',jsx)
        self.assertNotIn('.save(',jsx)
        self.assertIn('conformFrameRate = 30',jsx)

if __name__=='__main__':unittest.main()
