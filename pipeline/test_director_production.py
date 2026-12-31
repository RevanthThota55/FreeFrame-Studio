import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
import numpy as np

import director_production as film
import director_reference as ref
import director_studio as studio
import director_taste as taste
import footage
from director_story import Story
from director_studio import worker as real_worker
from types import SimpleNamespace


def profile():
    pixels=np.zeros((90,8,8,3),np.uint8)
    pixels[:45]=[60,100,180]
    pixels[45:]=[180,100,60]
    return ref.fingerprint(pixels,dict(selected=[45],dips=[45]))


class Matching(unittest.TestCase):
    def test_visual_only(self):
        p=profile()
        self.assertEqual([s['look'] for s in p['segments']],['honey','slate'])
        self.assertEqual(p['median_seconds'],1.5)
        self.assertNotIn('path',p)
        self.assertEqual(p['segments'][0]['movement'],0)

    def test_dip_protection(self):
        for locked,cue,expected in [(False,60,'dip'),(False,46,'cut'),(True,60,'cut')]:
            shots=[dict(start=0,end=45,cue=22),dict(start=45,end=90,cue=cue)]
            report=ref.match(shots,profile(),locked)
            self.assertEqual(shots[1]['finish']['transition'],expected)
            self.assertFalse(report['unmatched'])

    def test_timing_loss(self):
        result=ref.match([dict(start=0,end=90,cue=45)],profile())
        self.assertEqual(result['unmatched'],[45])


class Learning(unittest.TestCase):
    def test_distinct_recordings_and_undo(self):
        with TemporaryDirectory() as tmp:
            db=Path(tmp)/'votes.db'
            pool=[dict(asset=k*64,terms={k},composition='wide panel',role=k) for k in 'abc']
            def model():
                return taste.Taste(taste.history(path=db),pool)
            for i in range(3):
                taste.record('keep','a'*64,path=db)
            self.assertEqual(model().score(pool[2]),0)
            event=taste.record('keep','b'*64,path=db)
            self.assertGreater(model().score(pool[2]),0)
            self.assertEqual(model().explain(pool[2])['framing/wide panel']['keep'],2)
            self.assertEqual(taste.history(path=db,scope='studio'),[])
            taste.undo(event,path=db)
            self.assertEqual(model().score(pool[2]),0)
            taste.record('avoid','b'*64,path=db)
            self.assertEqual(model().score(pool[2]),0)
            self.assertEqual(model().score(pool[1]),-float('inf'))


class Production(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.guide=self.root/'guide.mock'
        self.guide.touch()
        self.rows={}
        for i,k in enumerate('ab',1):
            path=self.root/(k+'.mock')
            path.touch()
            self.rows[k]=dict(id=k,num=i,paths=[str(path)],description='coast',width=1920,
                height=1080,rotation=0,turn=0,fps=60,transfer='Rec.709',duration=8,
                samples=[dict(t=2,luma=110,detail=60)])
        def mock(obj,name,**kw):
            cm=patch.object(obj,name,**kw)
            self.addCleanup(cm.stop)
            return cm.start()
        mock(studio,'PROJECTS',new=self.root/'studio')
        mock(studio,'ROOT',new=self.root)
        mock(studio,'asset_map',return_value=self.rows)
        mock(studio,'track',return_value=self.root/'noise.mock')
        mock(studio.cinema,'decode_sound',return_value=np.zeros((72000,1)))
        mock(studio.director,'musical_map',return_value=dict(frames=90,character='soft'))
        mock(studio.director,'load_pool',return_value=[])
        self.events=mock(taste,'history',return_value=[dict(id=1,action='style',subject='pulse')])
        mock(ref,'guides',return_value=[('key',self.guide)])
        mock(ref,'get',return_value=dict(profile(),name='guide'))
        self.planner=mock(film.story,'Story').return_value
        self.planner.plan.side_effect=self.plan
        mock(film.story,'refine')
        self.worker=mock(studio,'worker',side_effect=self.delivery)
        self.lag=0

    def plan(self,cues,style,prompt,*prior):
        return [dict(start=i*45,end=(i+1)*45,cue=i*45+20,asset=k,num=i+1,camera=2,name='Coast',
                     evidence=dict(visual=.3,personal=0,traits={},variety=0)) for i,k in enumerate('ab')]

    def run_film(self,**kwargs):
        return film.produce('Test','noise.mock','coast',3,**kwargs)

    def delivery(self,project,key):
        home=studio.folder(project)/'exports'/key
        shots=footage.load(home/'request.json')['cut']['shots']
        video=home/'mock.marker'
        video.touch()
        footage.write(home/'result.json',dict(key=key,revision=0,style='journey',frames=90,
            file=studio.media(video),checks=[dict(level='PASS')],notes=[]))
        footage.write(home/'verification.json',dict(video=str(video),errors=[],frames=90,
            sync=[dict(lag_ms=self.lag,correlation=1)],checks=[dict(s,errors=[]) for s in shots]))
        clips=[dict(track='V1',file=str(video),start=s['start'],end=s['end']) for s in shots]
        clips.append(dict(track='A1',file=str(video),start=0,end=90))
        markers=[dict(frame=s['cue'],label=s['asset']) for s in shots]
        footage.write(home/'timeline.json',dict(frames=90,fps=30,size=[1080,1920],clips=clips,markers=markers))
        footage.write(home/'source-map.json',[dict(s,source_time=s['camera'],file=str(video)) for s in shots])

    def test_qa_contact_sheet_supplements_real_checks(self):
        audit=self.run_film(guide='key',execute=True)
        root=studio.folder(audit['project'])
        home=root/'exports'/audit['export']
        req=footage.load(home/'request.json')
        result=footage.load(home/'result.json')
        sheet=dict(check='sheet',level='INFO',msg='contact sheet')
        passed=dict(check='format',level='PASS')
        footage.write(home/'result.json',dict(result,checks=[passed,sheet]))
        self.assertEqual(film.verify(home,req,req['cut'])['notes'],[])
        for checks in ([sheet],[passed,dict(sheet,level='FAIL')],[passed,dict(sheet,check='format')]):
            footage.write(home/'result.json',dict(result,checks=checks))
            with self.assertRaisesRegex(ValueError,'Failed delivery checks'):
                film.verify(home,req,req['cut'])

    def test_dry_run_prefers_explicit_vote(self):
        audit=self.run_film(scope='test')
        self.events.assert_called_once_with(scope='test')
        self.assertEqual(audit['selected'],'pulse')
        self.assertEqual(len(audit['candidates']),3)
        self.assertFalse(studio.PROJECTS.exists())
        self.worker.assert_not_called()
        self.assertNotIn('options',audit)

    def test_dry_run_plans_sequences_but_defers_media_checks(self):
        import director_sequence, director_moments, director_continuity
        report=dict(changed=0,shots=[],summary='Kept original choices.')
        with patch.object(director_sequence,'refine',return_value=report) as plan, \
             patch.object(director_moments,'refine') as moments, \
             patch.object(director_continuity,'apply') as balance:
            audit=self.run_film(style='journey',sequence=True,moments=True,continuity=True)
        self.assertEqual(audit['options'],dict(sequence=True,moments=True,continuity=True))
        self.assertEqual(audit['sequence_report'],report)
        plan.assert_called_once()
        moments.assert_not_called()
        balance.assert_not_called()
        self.worker.assert_not_called()
        self.assertFalse(studio.PROJECTS.exists())

    def test_camera_timing_alone_does_not_run_sequence_or_colour(self):
        import director_sequence, director_moments, director_continuity
        report=dict(changed=0,shots=[],summary='Kept originals.',unavailable=1)
        with patch.object(director_sequence,'refine') as plan, \
             patch.object(director_moments,'refine',return_value=report) as moments, \
             patch.object(director_continuity,'apply') as balance:
            audit=self.run_film(style='journey',moments=True,execute=True)
        self.assertEqual(audit['options'],dict(moments=True))
        self.assertEqual(audit['status'],'review')
        self.assertEqual(audit['moment_report'],report)
        plan.assert_not_called()
        moments.assert_called_once()
        balance.assert_not_called()

    def test_candidate_failure(self):
        self.planner.plan.side_effect=[ValueError('No distinct take'),self.plan({},'',''),ValueError('short')]
        audit=self.run_film()
        self.assertEqual(audit['selected'],'journey')
        self.assertEqual(len(audit['rejected']),2)

    def test_guide_and_snapshot(self):
        audit=self.run_film(guide='key',execute=True)
        self.assertEqual(audit['status'],'verified')
        root=studio.folder(audit['project'])
        request=footage.load(root/'exports'/audit['export']/'request.json')
        self.assertEqual(request['cut']['shots'][1]['finish']['color'],'slate')
        self.assertNotIn('guide',request)
        self.assertEqual(footage.load(root/'production.json'),audit)

    def test_mismatch_fails_closed(self):
        self.lag=2
        with self.assertRaisesRegex(ValueError,'Soundtrack'):
            self.run_film(style='journey',execute=True)
        self.assertEqual(footage.load(next(studio.PROJECTS.glob('*/production.json')))['status'],'failed')

    def test_explicit_avoid_blocks(self):
        self.events.return_value=[dict(id=2,action='avoid',subject='a')]
        with self.assertRaisesRegex(ValueError,'excluded'):
            self.run_film(execute=True)
        self.worker.assert_not_called()

    def test_guide_not_reused(self):
        self.rows['a']['paths']=[str(self.guide)]
        with self.assertRaisesRegex(ValueError,'Reference cannot'):
            self.run_film(guide='key',execute=True)
        self.worker.assert_not_called()

    def test_incompatible_style(self):
        with self.assertRaisesRegex(ValueError,'Journey'):
            self.run_film(style='pulse',guide='key')

    def test_real_story_with_synthetic_index(self):
        pool=[]
        for key,row in self.rows.items():
            row.update(role='land',moments=[])
            row['samples'][0]['url']='synthetic.jpg'
            pool.append(dict(asset=key,num=row['num'],role='land',related=set(),
                terms={'coast'},duration=8,transfer='Rec.709',fps=60,pick=False,
                composition='wide panel',basis='manual',signal=dict(face=0,clipped=0,detail=60)))
        idx=SimpleNamespace(by_num={1:np.array([0]),2:np.array([1])},features=np.eye(2),
            pts=[2,2],scores=lambda q: np.array([.6,.5]))
        studio.director.load_pool.return_value=pool
        studio.director.musical_map.return_value.update(attacks=[],envelope=[dict(drive=.5)]*6)
        film.story.Story.side_effect=lambda *a: Story(*a,index=idx)
        self.events.return_value=[dict(id=1,action='keep',subject='a')]
        with patch.object(studio,'media',return_value='/synthetic'):
            audit=self.run_film(guide='key')
        self.assertEqual([r['personal'] for r in audit['selection']],[4,.75])
        self.assertEqual(audit['match']['applied'][1]['transition'],'dip')
        self.worker.assert_not_called()

    def test_locked_beats_priority(self):
        grid=dict(offset=0,frames=[0,45,90],times=[0,1.5,3],downbeats=[0])
        self.planner.plan.side_effect=lambda *a: studio.beats.decorate(self.plan(*a),grid)
        with patch.object(studio.beats,'track',return_value=grid):
            audit=self.run_film(guide='key',every_beat=True)
        self.assertEqual(audit['match']['applied'][1]['transition'],'cut')
        self.assertTrue(audit['match']['locked'])

    def test_missing_palette(self):
        with self.assertRaisesRegex(ValueError,'palette'):
            self.run_film(field=True,every_beat=True)

    def test_marker_mismatch(self):
        audit=self.run_film(style='journey',execute=True)
        root=studio.folder(audit['project'])
        home=root/'exports'/audit['export']
        plan=footage.load(home/'timeline.json')
        plan['markers'][0]['frame']+=1
        footage.write(home/'timeline.json',plan)
        project=footage.load(root/'project.json')
        with self.assertRaisesRegex(ValueError,'Timeline'):
            film.verify(home,project,project['cuts'][0])

    def test_worker_orchestration_with_mock_media(self):
        self._check_worker()

    def test_film_cli_defaults_and_explicit_creative_options(self):
        for flags,expected in [
            ([],(None,False,False)),
            (['--pacing','linger','--soundscape','--independent-cuts'],('linger',True,True)),
            (['--pacing','anticipate','--soundscape','local.json'],('anticipate',Path('local.json'),False)),
        ]:
            with patch.object(film,'produce',return_value={}) as produce,patch('builtins.print'):
                film.main(['--music','track.wav','--prompt','pool',*flags])
            actual=produce.call_args.kwargs
            self.assertEqual(tuple(actual[k] for k in ('pacing','soundscape','independent_cuts')),expected)

    def test_new_options_defer_pacing_and_keep_local_profile_out_of_cli_plan(self):
        import director_pacing, director_soundscape
        with patch.object(director_pacing,'refine') as check, \
             patch.object(director_soundscape,'snapshot',return_value={'private':'source'}) as snapshot:
            audit=self.run_film(pacing='anticipate',soundscape=True,independent_cuts=True)
        snapshot.assert_called_once_with(None)
        self.assertEqual(audit['options'],dict(pacing='anticipate',soundscape=True,independent_cuts=True))
        self.assertNotIn('private',str(audit))
        check.assert_not_called()
        self.worker.assert_not_called()
        self.assertFalse(studio.PROJECTS.exists())

    def test_incompatible_options_rejected_before_a_worker_runs(self):
        with self.assertRaisesRegex(ValueError,'pacing'):
            self.run_film(pacing='guess')
        with self.assertRaisesRegex(ValueError,'soundscape'):
            self.run_film(field=True,soundscape=True)
        self.worker.assert_not_called()

    def test_camera_ambience_keeps_the_same_timing_checks_without_assuming_music(self):
        note=studio.director_review.accent_note
        for location in (False,True):
            self.assertIsNone(note(-33.334,location))
            self.assertIsNotNone(note(None,location))
        self.assertIn('musical attack',note(-60))
        self.assertIn('60 ms',note(-60,True))
        self.assertIn('location sound',note(53.33,True))

    def test_timing_guide_cannot_replace_an_inconsistent_frozen_soundscape(self):
        profile=dict(version=1,ambience=[dict(name='Wind',asset='a'*64,start=0,end=6,auditioned=True)])
        p=dict(id='abcdef1234567890',offset=0,frames=90,music='guide.wav',title='Trip',
               soundscape=profile,cuts=[dict(key='memory',revision=0,shots=[])])
        with self.assertRaisesRegex(ValueError,'soundscape'):
            studio.snapshot(p,'memory',0)
        p['cuts'][0]['creative']=dict(soundscape=True)
        key=studio.snapshot(p,'memory',0)
        frozen=studio.folder(p['id'])/'exports'/key/'request.json'
        profile['ambience'][0]['name']='Changed'
        request=footage.load(frozen)
        self.assertEqual(request['soundscape']['ambience'][0]['name'],'Wind')
        with patch.object(studio,'music_mix') as music:
            for part in ('soundscape','flag','field'):
                bad=footage.load(frozen)
                if part=='soundscape':bad.pop('soundscape')
                if part=='flag':bad['cut']['creative'].pop('soundscape')
                if part=='field':bad['field']=True
                footage.write(frozen,bad)
                with self.assertRaisesRegex(ValueError,'soundscape'):
                    real_worker(p['id'],key)
                footage.write(frozen,request)
            music.assert_not_called()

    def test_profile_scene_mismatch_prevents_freezing_an_incompatible_cut(self):
        profile=dict(version=1,terms=['sea'],ambience=[
            dict(name='Wind',asset='a'*64,start=0,end=6,auditioned=True)])
        p=dict(id='abcdef1234567890',offset=0,frames=90,music='guide.wav',title='Trip',
               soundscape=profile,cuts=[dict(key='memory',revision=0,creative=dict(soundscape=True),
               shots=[dict(name='Morning on the farm')])])
        with self.assertRaisesRegex(ValueError,'match the scene'):
            studio.snapshot(p,'memory',0)
        self.assertFalse(studio.PROJECTS.exists())

    def test_new_passes_together_use_prepared_timestamps_and_independent_shots(self):
        import director_pacing, director_soundscape
        profile=dict(version=1,ambience=[dict(name='Wind',asset='a'*64,start=0,end=6,auditioned=True)])
        path=self.root/'profile.json'
        footage.write(path,profile)
        report=dict(frames=90,samples=144000,stems=['Ambience','Accents'])
        def mix(home,shots,assets,frozen,*,prepared):
            self.assertEqual(frozen,profile)
            self.assertEqual([s['camera'] for s in shots],[s['source_time'] for s in prepared])
            self.assertFalse((home/'mix.wav').exists())
            paths=[home/(stem+'.wav') for stem in report['stems']]
            for stem in paths:stem.touch()
            ref=home/'reference.wav'
            ref.write_bytes(b'new camera mix')
            footage.write(home/'soundscape.json',report)
            return paths,ref
        pacing=dict(summary='Hold',changed=1,shots=[])
        with patch.object(director_soundscape,'build',side_effect=mix) as render, \
             patch.object(director_pacing,'refine',return_value=pacing) as time:
            audit=self._check_worker(pacing='linger',soundscape=path,independent_cuts=True)
        self.assertEqual(time.call_args.args[2],'linger')
        self.assertEqual(audit['pacing_report'],pacing)
        self.assertEqual(audit['soundscape_report'],report)
        render.assert_called_once()
        root=studio.folder(audit['project'])
        home=root/'exports'/audit['export']
        self.assertEqual((home/'mix.wav').read_bytes(),b'new camera mix')
        request=footage.load(home/'request.json')
        timeline=footage.load(home/'timeline.json')
        timeline['clips'][-1]['file']=str(home/'mix.wav')
        footage.write(home/'timeline.json',timeline)
        with self.assertRaisesRegex(ValueError,'stems'):
            film.verify(home,request,request['cut'])

    def test_all_passes_with_mock_media_preserve_reports_and_timeline(self):
        import director_sequence, director_moments, director_continuity
        report=dict(changed=0,shots=[],summary='Kept original.')
        with patch.object(director_sequence,'refine',return_value=report) as plan, \
             patch.object(director_moments,'refine',return_value=report) as moments, \
             patch.object(director_continuity,'apply',return_value=report) as balance:
            result=self._check_worker(sequence=True,moments=True,continuity=True)
        plan.assert_called_once()
        moments.assert_called_once()
        balance.assert_called_once()
        job=studio.folder(result['project'])/'exports'/result['export']
        self.assertEqual(footage.load(job/'request.json')['cut']['creative'],result['options'])
        self.assertEqual(footage.load(job/'continuity.json'),report)
        for key in ('sequence_report','moment_report','continuity_report'):
            self.assertEqual(result[key],report)
        for name in ('result.json','verification.json'):
            self.assertEqual(footage.load(job/name)['continuity_report'],report)

    def _check_worker(self,**options):
        import qa
        self.worker.side_effect=real_worker
        def prepare(row,s,home,index):
            marker=home/f'{index}.mock'
            marker.touch()
            return dict(s,file=str(marker),name='Coast',source_time=s['camera'])
        def check(master,shots,*args,location_sound=False):
            self.assertEqual(location_sound,bool(options.get('soundscape')))
            return dict(frames=90,errors=[],sync=[dict(lag_ms=0,correlation=1)],
                        checks=[dict(s,errors=[],notes=[]) for s in shots])
        with patch.object(studio,'OUTPUT',self.root/'mock-output'), \
             patch.object(studio,'music_mix',side_effect=lambda req,p:p.touch()), \
             patch.object(studio,'prepare',side_effect=prepare), \
             patch.object(studio.finish,'finish'), \
             patch.object(studio.cinema_timeline,'render',side_effect=lambda plan,p,**kw:p.touch()) as encode, \
             patch.object(studio.director_review,'review_cut',side_effect=check), \
             patch.object(qa,'qa',return_value=SimpleNamespace(failed=False,rows=[dict(level='WARN',msg='inspect')])):
            result=self.run_film(guide='key',execute=True,**options)
        self.assertEqual(encode.call_args.kwargs,{'independent_cuts':True} if options.get('independent_cuts') else {})
        self.assertEqual(result['status'],'review')
        self.assertIn('inspect',result['notes'])
        return result

    def test_do_not_drop_chapters(self):
        with patch.object(studio.director,'pacing',return_value=[dict(start=0,end=30)]):
            with self.assertRaisesRegex(ValueError,'More scenes'):
                film.story.schedule({},'journey','coast > hills',None)
