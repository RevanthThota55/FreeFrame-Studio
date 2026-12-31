"""Local-only Studio endpoints for the travel director."""
import hashlib
from copy import deepcopy
from pathlib import Path
import re
import subprocess
from threading import RLock
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

import director_studio as films
import director_semantic
import director_reference
import director_sound
import director_soundscape
import director_taste as taste
import footage
import premiere_recovery

LOCK=RLock()
PREVIEW_LOCK=RLock()
PREMIERE=films.ROOT/'output'/'premiere'
Style=Literal['memory','journey','pulse']


class Brief(BaseModel):
    title:str=Field(max_length=72)
    music:str=Field(max_length=350)
    start:float=Field(ge=0,allow_inf_nan=False)
    duration:float=Field(ge=3,le=30,allow_inf_nan=False)
    prompt:str=Field(max_length=500)
    field:bool=False
    smart:bool=False
    every_beat:bool=False
    sequence:bool=False
    moments:bool=False
    continuity:bool=False
    pacing:Literal['anticipate','linger']|None=None
    soundscape:bool=False
    independent_cuts:bool=False
    reference:str|None=Field(default=None,pattern='^[a-f0-9]{20}$')


class Version(BaseModel):
    style:Style
    revision:int=Field(ge=0)


class Preview(Version):
    index:int=Field(ge=0)


class Trim(Preview):
    end:int=Field(ge=1,le=900,strict=True)


class Restore(Version):
    source:int=Field(ge=0,strict=True)


class Finish(Preview):
    color:Literal['classic','neutral','honey','slate']
    strength:int=Field(ge=0,le=100,strict=True)
    motion:Literal['steady','arrive','leave','pulse']
    transition:Literal['cut','auto','dip']
    sound:Literal['straight','bridge']
    whole:bool=False


class Change(Preview):
    asset:str=Field(pattern='^[a-f0-9]{64}$')
    camera:float|None=Field(default=None,ge=0,allow_inf_nan=False)


class Decision(BaseModel):
    action:Literal['keep','avoid','style','replace','undo']
    subject:str=Field(max_length=64)
    other:str|None=Field(default=None,max_length=64)


def local(request:Request):
    host=request.headers.get('host','')
    if not re.fullmatch(r'(localhost|127\.0\.0\.1)(:\d+)?',host):
        raise HTTPException(403,'Open Studio on this computer')
    if request.headers.get('sec-fetch-site')=='cross-site':
        raise HTTPException(403,'Local access only')
    if request.method!='GET' and (request.headers.get('origin')!='http://'+host
            or request.headers.get('content-type','').split(';')[0]!='application/json'):
        raise HTTPException(403,'Send changes from the local Studio tab')


def state():
    history=taste.history()
    model=taste.Taste(history,[])
    return dict(style=model.style,votes=model.votes,last=history[-1]['id'] if history else None,
                count=len(history))


def load_project(key):
    try:
        path=films.folder(key)/'project.json'
    except ValueError:
        raise HTTPException(404,'Unknown reel')
    if not path.is_file():
        raise HTTPException(404,'Reel not found')
    return footage.load(path)


def with_exports(project):
    path=films.folder(project['id'])/'exports'
    exports=sorted((footage.load(p) for p in path.glob('*/result.json')),key=lambda r:-r['created'])
    for item in exports:
        resolve=path/item['key']/'resolve.json'
        if resolve.is_file():
            item['resolve']=footage.load(resolve)
        doc=path/item['key']/'premiere.json'
        if doc.is_file():
            link=footage.load(doc)
            name=Path(link['project']).parent.name
            recent=footage.load(premiere_recovery.RECOVERY/name/'latest.json',{})
            link['latest_backup']=recent.get('backup',link['backup'])
            link['backup_time']=recent.get('saved_ns',0)/1e9
            item['premiere']=link
    for cut in project['cuts']:
        cut['history']=sorted((int(p.stem) for p in films.history_path(project,cut['key']).glob('*.json')
                              if p.stem.isdigit() and int(p.stem)<cut['revision']),reverse=True)
        cut['exports']=[e for e in exports if e['style']==cut['key']]
        latest=next((e for e in cut['exports'] if e['revision']==cut['revision']),None)
        if latest:
            cut.update(file=latest['file'],qa=latest,premiere=latest.get('premiere'),resolve=latest.get('resolve'))
    return project


def manifest_paths():
    return sorted(PREMIERE.glob('*/Watch.preview.json'),key=lambda p:-p.stat().st_mtime)


def screening_id(file):
    return 'review-'+hashlib.sha256(file.parent.name.encode()).hexdigest()[:16]


def screening(file):
    data=footage.load(file)
    cuts=[]
    for cut in data['cuts']:
        path=(file.parent/cut['file']).resolve()
        if PREMIERE.resolve() not in path.parents or not path.is_file() or path.suffix.lower()!='.mp4':
            continue
        cut.update(file=films.media(path),revision=0,exports=[])
        details=footage.load(path.parent/'verification.json',{})
        if details.get('checks') and details.get('sync'):
            cut['qa']=dict(frames=details['frames'],windows=len(details['sync']),
                lag=max(abs(x['lag_ms']) for x in details['sync']),
                notes=[f"{r['name']} · {n}" for r in details['checks'] for n in r['notes']],
                report=films.media(path.parent/'verification.json'))
        cuts.append(cut)
    if not cuts:raise HTTPException(404,'No playable cuts in this review')
    return dict(id=screening_id(file),title=data['title'],readonly=True,cuts=cuts,
                frames=cuts[0]['shots'][-1]['end'])


def mount(app,submit,probe,jobs,audio_ext):
    router=APIRouter(prefix='/api/director',dependencies=[Depends(local)])

    @router.get('')
    def index():
        entries=[]
        for p in films.PROJECTS.glob('*/project.json'):
            r=footage.load(p)
            entries.append(dict(id=r['id'],title=r['title'],created=r['created']))
        entries.sort(key=lambda x:-x['created'])
        for p in manifest_paths():
            entries.append(dict(id=screening_id(p),title=footage.load(p)['title'],readonly=True))
        tracks=[]
        for p in sorted(films.MUSIC.rglob('*')):
            if p.is_file() and p.suffix.lower() in audio_ext and films.MUSIC.resolve() in p.resolve().parents:
                tracks.append(dict(name=p.name,path=p.relative_to(films.MUSIC).as_posix(),
                                   url=films.media(p),duration=probe(p)['duration']))
        assets=films.asset_map()
        visual=director_semantic.INDEX.exists() and (director_semantic.MODEL/'tokenizer.json').exists()
        refs=[dict(key=k,name=p.stem) for k,p in director_reference.guides()] if visual and director_reference.TOOLS.exists() else []
        return dict(projects=entries,tracks=tracks,profile=state(),count=len(assets),field=director_sound.PROFILE.is_file(),
                    visual=visual,references=refs,beats=films.beats.ready(),soundscape=director_soundscape.PROFILE.is_file(),
                    ready=bool(assets) and (films.HOME/'signals.json').exists())

    @router.get('/project/{key}')
    def project(key:str):
        if key.startswith('review-'):
            for p in manifest_paths():
                if screening_id(p)==key:return screening(p)
            raise HTTPException(404,'Review not found')
        return with_exports(load_project(key))

    @router.get('/library')
    def search(q:str='',visual:bool=False):
        if len(q)>140:raise HTTPException(400,'Shorten your search')
        text=q.strip()
        if text and not text.lstrip('#').isdigit():
            if visual:
                import director_story
                try:
                    pool=films.director.load_pool()
                    return director_story.search(films.asset_map(),pool,taste.Taste(taste.history(),pool),text)
                except (ValueError,FileNotFoundError) as e:
                    raise HTTPException(409,'Refresh the visual index before searching by scene.') from e
            rows=footage.search(footage.LIB/'library.sqlite',text,limit=36)
        else:
            rows=films.asset_map().values()
            rows=[r for r in rows if (str(r['num'])==text.lstrip('#') if text else r.get('pick'))]
        results=[]
        for r in rows:
            if not r.get('samples'):continue
            results.append(dict(asset=r['id'],num=r['num'],description=r['description'],role=r['role'],
                image=films.media(footage.LIB/r['poster']),seconds=round(r['duration'],1)))
        return results

    @router.post('/plan')
    def plan(b:Brief):
        try:
            if not (films.HOME/'signals.json').exists():
                raise ValueError('Refresh the visual index first')
            if b.field and not director_sound.PROFILE.is_file():
                raise ValueError('Field recordings unavailable')
            return with_exports(films.generate(b.title,b.music,b.start,b.duration,b.prompt,b.field,b.smart,
                b.reference,b.every_beat,sequence=b.sequence,moments=b.moments,continuity=b.continuity,
                pacing=b.pacing,soundscape=b.soundscape,independent_cuts=b.independent_cuts))
        except (RuntimeError,ImportError) as e:
            raise HTTPException(400,'Cannot analyze this local guide. Check the reference and the project tools.') from e
        except (ValueError,FileNotFoundError) as e:
            raise HTTPException(400,str(e))
        except subprocess.CalledProcessError:
            raise HTTPException(400,'Could not decode this music file. Try another recording.')

    @router.post('/scan')
    def scan():
        if not (footage.LIB/'library.jsonl').exists():raise HTTPException(400,'Set up the Visual Library first')
        op='index-moments' if (director_semantic.MODEL/'tokenizer.json').exists() else 'scan'
        return submit('render','Director','Refresh visual index',['director',op]).public()

    @router.post('/project/{key}/refine')
    def refine(key:str,b:Version):
        with LOCK:
            project=load_project(key)
            current=next((c for c in project['cuts'] if c['key']==b.style and c['revision']==b.revision),None)
            if not project.get('smart') or not current:
                raise HTTPException(409,'Refresh the story draft first.')
            candidate=deepcopy(current)
        with PREVIEW_LOCK:
            try:films.refine(candidate,films.asset_map(),field=project.get('field',False))
            except ValueError as e:raise HTTPException(409,str(e))
            except RuntimeError:raise HTTPException(409,'A camera interval could not be decoded. The draft is unchanged.')
        with LOCK:
            fresh=load_project(key)
            if current not in fresh['cuts']:
                raise HTTPException(409,'Someone changed the cut during analysis. Reload to keep those edits.')
            candidate['revision']+=1
            fresh['cuts'][fresh['cuts'].index(current)]=candidate
            films.save_revision(current,fresh)
            return with_exports(fresh)

    @router.post('/project/{key}/moments')
    def moments(key:str,b:Preview):
        import director_motion
        with LOCK:
            p=load_project(key)
            cut=next((s for s in p['cuts'] if s['key']==b.style and s['revision']==b.revision),None)
            if cut is None or not 0<=b.index<len(cut['shots']):
                raise HTTPException(409,'The draft changed. Select the shot again.')
            shot=cut['shots'][b.index]
        row=films.asset_map().get(shot['asset'])
        if not row:raise HTTPException(404,'Camera recording unavailable')
        with PREVIEW_LOCK:
            try:
                lo,hi,_=films.bounds(row,shot)
                return director_motion.find(row,shot,shot['camera'],shot.get('query') or shot['name'],lo,hi,shot.get('guide_motion'))
            except ValueError as e:raise HTTPException(409,str(e))
            except RuntimeError:raise HTTPException(409,'Could not decode this camera interval')

    @router.post('/project/{key}/preview')
    def preview(key:str,b:Preview):
        with PREVIEW_LOCK:
            project=load_project(key)
            try:
                return dict(file=films.preview(project,b.style,b.index,b.revision))
            except ValueError as e:
                raise HTTPException(409,str(e))
            except (RuntimeError,OSError,subprocess.CalledProcessError):
                raise HTTPException(422,'Cannot preview this range. Check the recording or adjust the source cue.')

    @router.post('/project/{key}/shot')
    def change(key:str,b:Change):
        with LOCK:
            project=load_project(key)
            row=films.asset_map().get(b.asset)
            if not row:raise HTTPException(404,'Recording missing from the library')
            try:
                before=deepcopy(next(c for c in project['cuts'] if c['key']==b.style))
                films.edit(project,b.style,b.index,b.revision,row,b.camera)
                films.save_revision(before,project)
            except ValueError as e:
                raise HTTPException(409,str(e))
            return with_exports(project)

    @router.post('/project/{key}/trim')
    def trim(key:str,b:Trim):
        with LOCK:
            project=load_project(key)
            try:
                before=deepcopy(next(c for c in project['cuts'] if c['key']==b.style))
                films.trim(project,b.style,b.index,b.revision,b.end,films.asset_map())
                films.save_revision(before,project)
            except ValueError as e:
                raise HTTPException(409,str(e))
            return with_exports(project)

    @router.post('/project/{key}/restore')
    def restore(key:str,b:Restore):
        with LOCK:
            project=load_project(key)
            try:
                films.restore(project,b.style,b.revision,b.source)
            except ValueError as e:
                raise HTTPException(409,str(e))
            return with_exports(project)

    @router.post('/project/{key}/finish')
    def finish(key:str,b:Finish):
        with LOCK:
            project=load_project(key)
            before=deepcopy(next(c for c in project['cuts'] if c['key']==b.style))
            if b.sound=='bridge' and not project.get('field'):
                raise HTTPException(409,'Enable field sounds when creating the reel to mix across cuts')
            values=dict(color=b.color,strength=b.strength,motion=b.motion,transition=b.transition,sound=b.sound)
            try:
                films.set_finish(project,b.style,b.index,b.revision,values,b.whole,films.asset_map())
                films.save_revision(before,project)
            except ValueError as e:
                raise HTTPException(409,str(e))
            return with_exports(project)

    @router.post('/project/{key}/{operation}')
    def export(key:str,b:Version,operation:Literal['export','premiere','verify','resolve']):
        with LOCK:
            project=load_project(key)
            for j in list(jobs.values()):
                if j.status in ('queued','running','cancelling') and isinstance(j.result,dict) and (
                        j.result.get('director'),j.result.get('style'))==(key,b.style):
                    raise HTTPException(409,'This cut is already in the render queue')
            current=next((c for c in project['cuts'] if c['key']==b.style and c['revision']==b.revision),None)
            if not current:
                raise HTTPException(409,'Reload this revision before sending it')
            if operation=='resolve' and any(s.get('interpolated') for s in current['shots']):
                raise HTTPException(409,'Resolve camera-color export requires high-frame-rate clips. Replace interpolated shots first.')
            versions=sorted((footage.load(f) for f in (films.folder(key)/'exports').glob('*/result.json')),
                            key=lambda r:-r['created'])
            prior=next((v for v in versions if v['style']==b.style and v['revision']==b.revision),None)
            if operation=='verify' and (not prior or not (films.folder(key)/'exports'/prior['key']/'premiere.json').is_file()):
                raise HTTPException(409,'Send this revision to Premiere first')
            if prior and operation=='export':
                raise HTTPException(409,'This revision has already rendered. Refresh to see the MP4.')
            version=prior['key'] if prior else films.snapshot(project,b.style,b.revision)
            title={'premiere':'Send to Premiere','verify':'Check Adobe export','export':'Export','resolve':'Prepare Resolve media'}[operation]
            return submit('render',project['title'],f"{title} · {b.style} · {project['title']}",
                          ['director','studio-'+operation,key,version],
                          dict(director=key,style=b.style,export=version,operation=operation)).public()

    @router.post('/feedback')
    def feedback(b:Decision):
        with LOCK:
            try:
                if b.action=='undo':
                    if str(state()['last'])!=b.subject:raise ValueError('Feedback changed. Refresh the page.')
                    taste.undo(int(b.subject))
                else:
                    if b.action!='style':
                        ids=films.asset_map()
                        if b.subject not in ids or b.other is not None and b.other not in ids:
                            raise ValueError('Unknown library recording')
                    taste.record(b.action,b.subject,b.other,reason='Studio Director')
            except ValueError as e:
                raise HTTPException(400,str(e))
            return state()

    app.include_router(router)
