"""Phase 8. No camera archive, Adobe process or personal preference store required."""
import unittest
from pathlib import Path

import numpy as np

import cinema
import director_finish as finish
import director_resolve as resolve
import director_review as review
import director_sound as sound
import director_studio as studio


def slot(i, **options):
    return dict(asset=str(i), num=i, start=i*60, end=i*60+60, cue=i*60+30, speed=.55,
                camera=2, finish=options, description='sunset', name='Sea & sky')


class Finishing(unittest.TestCase):
    def test_transfer_and_legacy(self):
        self.assertEqual(finish.base_grade(dict(transfer='HLG'),{}),{})
        s=slot(0,color='honey')
        self.assertEqual(finish.base_grade(dict(transfer='Rec.709'),s),{})
        self.assertEqual(finish.base_grade(dict(transfer='HLG'),s)['tonemap'],'reinhard:param=0.5')
        with self.assertRaises(ValueError):
            finish.base_grade(dict(transfer='unknown'),s)
        for v in [dict(strength=102),dict(strength=True),dict(color='unknown'),dict(extra=2)]:
            with self.assertRaises(ValueError):finish.settings(dict(finish=v))

    def test_control_limits(self):
        lv=dict(low=25,mid=103,high=253)
        warm=slot(1,color='honey')
        sunset=finish.lumetri(warm,lv)
        self.assertLess(sunset['Temperature'],finish.lumetri(dict(warm,description='forest'),lv)['Temperature'])
        self.assertLess(sunset['Highlights'],0)
        self.assertEqual(finish.lumetri(slot(0,strength=0,color='slate'),lv),{})
        self.assertEqual(finish.lumetri({},lv),{})

    def test_ramps_anchor_and_sample_unique_frames(self):
        for mode in ('arrive','leave','pulse'):
            s=slot(1,motion=mode)
            row=dict(fps=60,duration=5)
            knots=finish.curve(s,row,s['speed'])
            self.assertGreater(len(knots),2)
            pts=cinema.schedule(dict(s,speed=knots,source_time=s['camera']))
            self.assertAlmostEqual(pts[30],s['camera'])
            indices=cinema.closest_frames(np.arange(300)/60,pts)
            self.assertTrue((np.diff(indices)>0).all())
            for bad in (dict(s,camera=.01),dict(s,camera=4.99)):
                with self.assertRaises(ValueError):finish.curve(bad,row,.55)
            with self.assertRaises(ValueError):finish.curve(s,dict(row,fps=30),.55)

    def test_transitions_respect_actions_and_spacing(self):
        shots=[slot(i,transition='auto') for i in range(6)]
        stats=[dict(entry=25,exit=26) for s in shots]
        for i,value in [(0,155),(1,111),(4,115)]:stats[i]['exit']=value
        self.assertEqual(finish.choose_dips(shots,stats),[1,5])
        shots[2]['finish']['transition']='dip'
        self.assertEqual(finish.choose_dips(shots,stats),[2])
        shots[2]['cue']=122
        with self.assertRaises(ValueError):finish.choose_dips(shots,stats)
        shots[2]['finish']['transition']='auto'
        self.assertEqual(finish.choose_dips(shots,stats),[1,5])

    def test_bulk_revision_and_atomic_failure(self):
        shots=[slot(i) for i in range(2)]
        cut=dict(key='journey',revision=1,shots=shots)
        project=dict(cuts=[cut])
        assets={'0':dict(duration=5,fps=60),'1':dict(duration=5,fps=30)}
        values=dict(motion='pulse',transition='auto',color='honey')
        with self.assertRaises(ValueError):studio.set_finish(project,'journey',1,1,values,False,assets)
        self.assertEqual(cut['revision'],1)
        studio.set_finish(project,'journey',1,1,values,True,assets)
        a,b=cut['shots']
        self.assertEqual((a['finish']['motion'],b['finish']['motion']),('pulse','steady'))
        self.assertEqual((a['finish']['transition'],b['finish']['transition']),('cut','auto'))
        self.assertEqual(cut['revision'],2)
        studio.set_finish(project,'journey',1,2,values,True,assets)
        self.assertEqual(cut['revision'],2)
        with self.assertRaises(ValueError):studio.set_finish(project,'journey',0,1,{},False,assets)

    def test_color_correction_cannot_cover_spatial_error(self):
        rgb=np.random.default_rng(7).integers(20,230,size=(8,24,24,3),dtype=np.uint8)
        changed=rgb+np.array([2,5,8],dtype=np.uint8)
        raw,res=review.compare_graded(changed,rgb)
        self.assertAlmostEqual(raw.max(),5)
        self.assertLess(res.max(),.01)
        changed[4]=changed[4,::-1]
        _,res=review.compare_graded(changed,rgb)
        self.assertGreater(res[4],6)

    def test_location_bridge_and_accent(self):
        shots=[slot(i) for i in range(3)]
        shots[1]['description']='ocean'
        palette=[dict(track=k,name=k,lead=30,length=80,terms=['ocean']) for k in ('Location','Accents')]
        standard=sound.events(shots,palette)
        shots[1]['finish']['sound']='bridge'
        room,peak=sound.events(shots,palette)
        self.assertEqual(peak,standard[1])
        self.assertEqual((room['start'],room['peak'],room['end']),(52,90,130))
        self.assertEqual((standard[0]['start'],standard[0]['end']),(60,120))


class ResolveTests(unittest.TestCase):
    def test_camera_metadata(self):
        for k,(p,t,m) in resolve.PROFILES.items():
            info=dict(color_primaries=p,color_transfer=t,color_space=m,color_range='tv')
            self.assertEqual(resolve.camera_tags(info),k)
            for invalid in (dict(color_range='pc'),dict(color_transfer=None),dict(color_space='unknown')):
                with self.assertRaises(ValueError):resolve.camera_tags(dict(info,**invalid))

    def test_interchange_preserves_edit_and_detects_corruption(self):
        clips=[dict(slot(i),file=f'camera #{i}.mov',source_pts=list(range(60)),input='HLG') for i in range(2)]
        stems=[Path(f'track {n}.wav') for n in range(3)]
        doc=resolve.xml_timeline('Wind & waves',120,clips,stems)
        self.assertIn('camera%20%231.mov',doc)
        self.assertIn('Sea &amp; sky',doc)
        resolve.audit(doc,120,clips,stems)
        for a,b in [('<in>90</in>','<in>89</in>'),('<start>60','<start>61'),
                    ('track%202.wav','track%203.wav'),('<trackindex>2','<trackindex>1'),
                    ('<groupindex>1','<groupindex>2'),('<outputchannelindex>2','<outputchannelindex>1'),
                    ('<effectid>audiopan','<effectid>other'),('<linkclipref>clip-a1-1','<linkclipref>clip-a2-1'),
                    ('camera%20%230.mov','bad.mov')]:
            self.assertIn(a,doc)
            with self.assertRaises(ValueError):resolve.audit(doc.replace(a,b,1),120,clips,stems)


if __name__=='__main__':
    unittest.main()
