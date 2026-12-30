"""Unit and integration tests, no access to the owner's decision database or footage."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np

import director as d
import director_compare as dc
import director_review as review
import director_taste as taste


def clip(n, role='walk', text='cliff dog', brightness=.5):
    return dict(num=n,asset=f'{n:064x}',description=text,role=role,label=text,terms=set(text.split()),
                duration=4, fps=60, pick=False, basis='camera', start=0,end=2, transfer='HLG',
                composition='full height', related=set(), signal=dict(t=.5,face=.08,clipped=.01,
                detail=33,signature=[brightness]*75))


SLOT = dict(start=0,end=45,beat='path',query='dog',roles='walk')


class Feedback(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name)/'local.db'
        self.a,self.b,self.c = [clip(i) for i in (1,2,3)]
        self.pool = [self.a,self.b,self.c,clip(4,'land','snow')]

    def record(self,*args,**kw):
        return taste.record(*args,path=self.db,**kw)

    def model(self):
        return taste.Taste(taste.history(path=self.db),self.pool)

    def test_read_only_cold_start(self):
        self.assertIsNone(self.model().style)
        self.assertEqual(self.model().score(self.a),0)
        self.assertFalse(self.db.exists())

    def test_keep_does_not_change_style(self):
        self.record('keep',self.a['asset'])
        m = self.model()
        self.assertIsNone(m.style)
        self.assertGreater(m.score(self.a),m.score(self.b))
        self.assertGreater(m.score(self.b),0)
        self.assertEqual(m.score(self.pool[3]),0)

    def test_replace_and_undo(self):
        self.record('keep',self.a['asset'])
        prior = self.model().votes
        e = self.record('replace',self.a['asset'],self.c['asset'])
        ranks = d.ranking(self.pool,SLOT,self.model())
        self.assertEqual([r['candidate']['num'] for r in ranks],[3,2])
        taste.undo(e,path=self.db)
        self.assertEqual(prior,self.model().votes)
        with self.assertRaises(ValueError):
            taste.undo(e,path=self.db)

    def test_latest_explicit_choice_and_scope(self):
        self.record('avoid',self.a['asset'])
        self.record('keep',self.a['asset'])
        self.record('style','pulse')
        self.record('style','memory',scope='wedding')
        self.assertEqual(self.model().style,'pulse')
        self.assertEqual(self.model().votes,{self.a['asset']:1})

    def test_bad_feedback(self):
        for args in [('keep','1'),('avoid',None),('replace',self.a['asset'],self.a['asset']),
                     ('style','fake'),('keep',self.a['asset'],self.b['asset'])]:
            with self.assertRaises(ValueError):
                self.record(*args)

    def test_notes_never_override_exclusions(self):
        self.record('avoid',self.a['asset'])
        with self.assertRaises(ValueError):
            d.select(self.pool,[SLOT],self.model(),options=[[1]])

    def test_loopback_review_and_byte_ranges(self):
        data=dict(title='Local </script> test',cuts=[dict(file='file.mp4',style='journey',
                  shots=[dict(asset=self.a['asset'],alternatives=[dict(asset=self.b['asset'])])])])
        manifest = self.db.parent/'review.json'
        for f in [manifest,manifest.with_suffix('.preview.json')]:
            f.write_text(json.dumps(data))
        (self.db.parent/'file.mp4').write_bytes(b'abcdef')
        self.assertNotIn('Local </script>',dc.page(data))
        with dc.make_server(manifest,self.db) as server:
            thread = threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                base='http://'+server.host
                with urlopen(Request(base+'/film/0',headers={'Range':'bytes=1-3'}),timeout=3) as r:
                    self.assertEqual(r.status,206)
                    self.assertEqual(r.read(),b'bcd')
                with self.assertRaises(HTTPError):
                    urlopen(base+'/review.json',timeout=3)
                with self.assertRaises(HTTPError):
                    urlopen(Request(base+'/choice',data=b'{}'),timeout=3)
                self.assertFalse(self.db.exists())
            finally:
                server.shutdown()
                thread.join(3)


class Story(unittest.TestCase):
    def test_distinct_sources_and_determinism(self):
        clips=[clip(1),clip(1),clip(2),clip(3,brightness=.25)]
        slots=[SLOT,dict(SLOT,start=45,end=90)]
        a=d.select(clips,slots,taste.Taste([],clips))
        self.assertEqual(a,d.select(clips,slots,taste.Taste([],clips)))
        self.assertEqual([r['selection']['num'] for r in a],[1,3])
        self.assertEqual([r['num'] for r in a[0]['alternatives']],[2])

    def test_hard_filters(self):
        a,b,c,e,f=[clip(i) for i in range(5)]
        a['signal']['face']=.55
        b['duration']=.24
        c['signal']['clipped']=.8
        e['transfer']='unknown'
        self.assertEqual([r['candidate']['num'] for r in d.ranking([a,b,c,e,f],SLOT,taste.Taste([],[]))],[4])

    def test_different_pace_and_full_coverage(self):
        samples=np.zeros(24000*12)
        samples[::12000]=.7
        cues=d.musical_map(samples)
        counts=[]
        for style in taste.STYLES:
            shots=d.pacing(cues,style)
            counts.append(len(shots))
            self.assertEqual(shots[0]['start'],0)
            self.assertEqual(shots[-1]['end'],360)
            for a,b in zip(shots,shots[1:]):
                self.assertEqual(a['end'],b['start'])
                self.assertTrue(a['start']<=a['cue']<a['end'])
        self.assertTrue(counts[0]<counts[1]<counts[2])

    def test_quiet_section(self):
        cues=dict(frames=200,envelope=[dict(drive=0.)]*14,attacks=[],section_changes=[])
        self.assertTrue(all(s['cue_type']=='hold' for s in d.pacing(cues,'journey')))
        with self.assertRaises(ValueError):
            d.musical_map(np.zeros(200000))


class Review(unittest.TestCase):
    def setUp(self):
        a=np.arange(18)*2+40
        self.frames=np.broadcast_to(a.astype('uint8')[:,None,None,None],(18,32,18,3)).copy()

    def test_face_and_crop(self):
        r=review.analyze_shot(self.frames,[[[0,.2,.45,.42]]])
        self.assertIn('face near crop boundary',r['notes'])
        self.assertIn('large face, consider wide panel',r['notes'])
        self.assertFalse(r['errors'])

    def test_black_edges(self):
        self.frames[:,[0,1,2,-3,-2,-1]]=0
        self.assertIn('opposite black edges',review.analyze_shot(self.frames,[])['errors'])

    def test_freeze(self):
        self.frames[4:9]=50
        self.assertIn('frozen frames',review.analyze_shot(self.frames,[])['errors'])

    def test_flash(self):
        self.frames[6]=255
        self.assertIn('single frame flash or jump',review.analyze_shot(self.frames,[])['errors'])

    def test_fade(self):
        self.frames[-5:]=0
        self.assertFalse(review.analyze_shot(self.frames,[],fade=5)['errors'])

    def test_timing_from_camera_not_just_markers(self):
        shot=dict(start=30,end=35,cue=32,source_time=.1,pts=[0,.025,.05,.075,.1])
        r=review.cue_check(shot,[dict(time=32/30)])
        self.assertEqual(r['nearest_camera_frame'],34)
        self.assertGreater(r['accent_delta_ms'],60)

    def test_sync_detects_delay_and_drift(self):
        a=np.random.default_rng(3).normal(size=12000*6)
        b=np.roll(a,256)
        b[36000:]=np.roll(a,480)[36000:]
        rows=review.sync(b,a)
        self.assertAlmostEqual(rows[0]['lag_ms'],21.333,places=3)
        self.assertAlmostEqual(rows[-1]['lag_ms'],40,places=3)
        with self.assertRaises(ValueError):
            review.sync(a[:1000],a)


if __name__=='__main__':
    unittest.main()
