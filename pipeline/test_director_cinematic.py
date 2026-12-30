"""Small offline regressions for the tracked two-layer Director treatment."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import cv2
import numpy as np
import director_cinematic as fx
import director_finish as finish
import director_location as sound
import director_premiere as adobe
import footage


class CinematicTests(unittest.TestCase):
    def test_tracked_opening_across_known_translation(self):
        cv2.setNumThreads(1)
        image=np.random.default_rng(17).integers(0,255,(240,192),dtype=np.uint8)
        seq=[np.roll(image,(k,2*k),axis=(0,1)) for k in range(5)]
        quad=np.float32([[33,29],[161,29],[161,208],[33,208]])
        pts,counts=fx.track_opening(seq,quad+[8,4])
        np.testing.assert_allclose(pts[0],quad,atol=.5)
        self.assertGreaterEqual(np.min(counts),3)

    def test_featureless_mask_is_rejected(self):
        scene=np.zeros((200,150),np.uint8)
        with self.assertRaises(ValueError):
            fx.track_opening([scene]*3,[[8,21],[140,21],[140,181],[8,181]])

    def test_opaque_frame_and_open_center(self):
        door=np.zeros((240,180,3),np.uint8)
        river=np.full_like(door,168)
        q=np.float32([[40,40],[135,40],[135,190],[40,190]])
        self.assertFalse(np.any(fx.portal(door,river,q,0)))
        done=fx.portal(door,river,q,1)
        self.assertEqual(int(done[105,80,1]),168)
        self.assertFalse(np.any(done[:5]))

    def test_petal_alpha_preserves_faces_and_avoids_white(self):
        src=np.zeros((800,450,3),np.uint8)
        target=src.copy()
        src[70:78,100:108]=(12,182,247)
        src[80:88,240:248]=255
        src[500:506,120:126]=(5,122,249)
        first=fx.petals(target,src,0)
        self.assertGreater(first[74,104,2],170)
        self.assertFalse(first[84,244].any())
        self.assertFalse(first[503,123].any())
        self.assertLess(fx.petals(target,src,5).sum(),first.sum())
        with self.assertRaises(ValueError):fx.petals(target,src,6)

    def test_unbroken_source_handles(self):
        self.assertEqual(fx.handles(dict(visual='river')),(20,0))
        self.assertEqual(fx.handles(dict(visual='petals')),(0,6))
        self.assertEqual(fx.handles({}),(0,0))
        with self.assertRaises(ValueError):fx.conform(Path('.'),[{}],[])

    def test_mix_cues_follow_camera_edits(self):
        ids=[204,213,388,395,1,4,18,19,342,335,332,331,322,346,355,3,283,429,283,429,287,439,2,20]
        shots=[dict(num=n,start=i*21,end=(i+1)*21,camera=22 if i==16 else (26 if i==19 else 10))
               for i,n in enumerate(ids)]
        catalog={n:dict(paths=[__file__]) for n in ids}
        events=sound.plan(shots,catalog)
        self.assertTrue(all(0<=s['start']<s['peak']<=s['peak']+s['hold']<s['end']<=504 for s in events))
        self.assertEqual({e['track'] for e in events},{'Accents','Location'})
        sweep=next(e for e in events if e['name']=='Fire over the cut')
        self.assertLess(sweep['start'],shots[15]['start'])
        self.assertGreater(sweep['end'],shots[16]['start'])
        with self.assertRaises(ValueError):sound.plan(shots[:4],catalog)

    def test_separate_v2_grading_and_identity(self):
        def clip(name):return dict(name=name,id=name,startTime=0,endTime=1)
        expected=[dict(num=1,name='Lamp',file='A',start=0,end=30,composite='B',lumetri={'Contrast':2})]
        tracks=[dict(index=0,clips=[clip('A')]),dict(index=1,clips=[clip('B')])]
        tool=lambda *a,**k:dict(videoTracks=tracks)
        with patch('cinema_grade.grade',return_value={'Contrast':2}) as grade:
            result=finish.native(tool,'s',expected,read_only=True)
            self.assertEqual(result[0]['overlay']['id'],'B')
            self.assertEqual(grade.call_count,2)
            self.assertTrue(all(x.kwargs['read_only'] for x in grade.call_args_list))
            tracks[1]['clips'][0]['endTime']=29/30
            with self.assertRaises(ValueError):finish.native(tool,'s',expected,read_only=True)

    def test_v2_bundle_refuses_unplanned_insert(self):
        with TemporaryDirectory() as tmp:
            home=Path(tmp)/'1234567890abcdef'
            home.mkdir()
            out=Path(tmp)/'target'
            shot=dict(asset='A',num=22,start=0,end=30,cue=9,file=str(home/'A.mp4'),source='a',source_time=1,
                      composite=str(home/'B.mp4'))
            for f in ['A.mp4','B.mp4','C.mp4','a.wav']:(home/f).write_bytes(b'fixture')
            data=dict(frames=30,size=[1080,1920],fps=30,markers=[dict(label='Cue',frame=9)],
                      clips=[dict(track=t,file=str(home/f),start=0,end=30) for t,f in
                             [('V1','A.mp4'),('V2','C.mp4'),('A1','a.wav')]])
            footage.write(home/'request.json',dict(frames=30,cut=dict(key='journey',revision=0,shots=[shot])))
            footage.write(home/'result.json',dict(style='journey',revision=0,key=home.name))
            footage.write(home/'verification.json',dict(errors=[],frames=30,video=str(home/'A.mp4')))
            footage.write(home/'source-map.json',[shot])
            footage.write(home/'timeline.json',data)
            with self.assertRaisesRegex(ValueError,'Upper layer'):adobe.bundle(home,out,'vfx')
            data['clips'][1]['file']=shot['composite']
            footage.write(home/'timeline.json',data)
            adobe.bundle(home,out,'vfx')
            self.assertEqual(footage.load(out/'source-map.json')[0]['composite'],str(out/'Media'/'B.mp4'))


if __name__=='__main__':
    unittest.main()
