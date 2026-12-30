"""Local synthetic Studio handoff tests. No requests are sent to Adobe."""
import gzip
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import director_premiere as handoff
import director_sound
import director_studio as studio
import footage
import premiere_recovery as recovery
from test_director_studio import camera, draft

KEY='0011223344556677'


class PremiereTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        patches=patch.multiple(recovery,OUTPUT=self.root/'output',RECOVERY=self.root/'recovery')
        patches.start()
        self.addCleanup(patches.stop)
        self.home=self.root/'exports'/KEY
        self.req=dict(project='ab'*8,title='The / Journey..',frames=60,cut=dict(key='journey',revision=1,
            shots=[dict(asset='camera',num=2,start=0,end=60,cue=32)]))
        self.folder,self.title=handoff.destination(self.req,KEY)
        self.folder.mkdir(parents=True)
        self.path=self.folder/('FreeFrame-'+KEY+'.prproj')

    def write_project(self,version):
        data=f'<PremiereData><Sequence ObjectUID="X"/><VideoClipTrackItem ObjectID="1"/><version>{version}</version></PremiereData>'
        self.path.write_bytes(gzip.compress(data.encode()))

    def test_versioned_recovery_is_immutable_and_rejects_torn_saves(self):
        self.write_project(1)
        first=recovery.checkpoint(self.path,1)
        self.assertEqual(first,recovery.checkpoint(self.path))
        self.write_project(2)
        second=recovery.checkpoint(self.path)
        self.assertNotEqual(first['backup'],second['backup'])
        self.assertTrue(Path(first['backup']).exists())
        with self.assertRaises(ValueError):
            recovery.checkpoint(self.path,5)
        self.path.write_bytes(b'unfinished')
        with self.assertRaises(OSError):
            recovery.checkpoint(self.path)
        self.assertEqual(footage.load(Path(second['backup']).parent/'latest.json'),second)

    def test_only_managed_locations(self):
        with self.assertRaises(ValueError):
            recovery.checkpoint(self.root/'random.prproj')
        with self.assertRaises(ValueError):
            handoff.destination(self.req,'../existing')
        self.assertEqual(self.folder.parent,recovery.OUTPUT)

    def test_roll_changes_only_shared_edge_keeps_camera_anchors_and_length(self):
        p=draft()
        a,b=p['cuts'][0]['shots']
        b.update(start=90,end=150,cue=127)
        rows={s['asset']:camera(s['num']) for s in (a,b)}
        studio.trim(p,'memory',0,0,94,rows)
        left,right=p['cuts'][0]['shots']
        self.assertEqual((left['end'],right['start'],right['end']),(94,94,150))
        self.assertEqual((left['camera'],right['camera']),(a['camera'],b['camera']))
        for revision,edge in ((0,96),(1,60),(1,130)):
            with self.assertRaises(ValueError):
                studio.trim(p,'memory',0,revision,edge,rows)
        self.assertEqual(p['cuts'][0]['revision'],1)
        self.assertEqual(left['end'],94)

    def test_trim_cannot_silently_move_action_when_handles_run_out(self):
        p=draft()
        a,b=p['cuts'][0]['shots']
        b.update(start=90,end=150,cue=127)
        rows={a['asset']:camera(1,duration=2.6),b['asset']:camera(2)}
        with self.assertRaises(ValueError):
            studio.trim(p,'memory',0,0,114,rows)
        self.assertEqual(a['end'],90)
        self.assertEqual(p['cuts'][0]['revision'],0)

    def test_native_sync_accepts_fixed_subframe_delay_only(self):
        def row(ms,c=1):
            return dict(lag_ms=ms,correlation=c)
        self.assertEqual(handoff.check_sync([row(21.333)]*4),21.333)
        for case in ([],[row(3),row(7)],[row(40)],[row(0,.8)]):
            with self.assertRaises(ValueError):
                handoff.check_sync(case)

    def test_restore_earlier_draft_as_new_revision(self):
        p=draft()
        first=deepcopy(p['cuts'][0])
        with patch.object(studio,'PROJECTS',self.root/'studio'):
            studio.edit(p,'memory',0,0,camera(3))
            studio.save_revision(first,p)
            studio.restore(p,'memory',1,0)
            self.assertEqual(p['cuts'][0]['revision'],2)
            self.assertEqual(p['cuts'][0]['shots'],first['shots'])
            with self.assertRaises(ValueError):
                studio.restore(p,'memory',1,0)
            studio.restore(p,'memory',2,1)
            self.assertEqual(p['cuts'][0]['shots'][0]['num'],3)
            self.assertEqual(footage.load(studio.history_path(p,'memory')/'0.json'),first)

    def test_field_cues_bounded_and_recomputed_after_changes(self):
        profile=[dict(track='Accents',terms=['flags'],lead=13,length=30)]
        s=dict(name='Wind',description='Flags on a ridge',start=0,end=41,cue=8,num=1)
        event=director_sound.events([s],profile)[0]
        self.assertEqual((event['start'],event['peak'],event['end']),(0,8,30))
        s.update(description='Waves on a beach')
        self.assertEqual(director_sound.events([s],profile),[])

    def test_prepare_copies_only_checked_media_and_refuses_replacement(self):
        h=self.home
        h.mkdir(parents=True)
        clip=h/'part.mp4'
        audio=h/'music.wav'
        clip.write_bytes(b'test')
        audio.write_bytes(b'test music')
        footage.write(h/'request.json',self.req)
        footage.write(h/'result.json',dict(revision=1,style='journey',key=KEY))
        footage.write(h/'verification.json',dict(errors=[],frames=60,video=str(clip)))
        footage.write(h/'source-map.json',[dict(self.req['cut']['shots'][0],file=str(clip),source='source.mov',source_time=1.1)])
        footage.write(h/'timeline.json',dict(size=[1080,1920],fps=30,frames=60,markers=[dict(label='Wind',frame=32)],
            clips=[dict(start=0,end=60,track=t,file=str(p)) for t,p in [('V1',clip),('A1',audio)]]))
        plan=handoff.bundle(h,self.folder,self.title)
        dest=Path(plan['clips'][0]['file'])
        self.assertEqual(dest.read_bytes(),clip.read_bytes())
        self.assertEqual(handoff.bundle(h,self.folder,self.title),plan)
        dest.write_bytes(b'new edit')
        with self.assertRaises(ValueError):
            handoff.bundle(h,self.folder,self.title)
        self.assertEqual(dest.read_bytes(),b'new edit')

    def test_refuse_unplanned_modified_timeline_before_export(self):
        class Recorder:
            def __call__(self,name,**kwargs):
                return dict(videoTracks=[],audioTracks=[])
            def scoped(self,code):
                raise AssertionError('An export should not be executed')
        with patch.object(handoff,'ENCODER',Path(__file__)),patch.object(handoff.timeline,'compare',return_value={'V1':'changed'}):
            with self.assertRaisesRegex(ValueError,'edited'):
                handoff.export_native(Recorder(),{},dict(sequence_id='x'),self.root/'out.mp4')
