"""Studio's versioned travel storyboards and offline, single-worker MP4 conform."""
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import time
import uuid

import cv2
import numpy as np

import cinema
import cinema_timeline
import cinema_video as cv
import director
import director_beats as beats
import director_review
import director_finish as finish
import director_taste as taste
from director_vision import HOME, read_rows
import footage

ROOT = footage.ROOT
PROJECTS = HOME/'studio'
MUSIC = ROOT/'music'
OUTPUT = ROOT/'output'/'director'
STYLES = dict(memory=('Memory','Let expressions and small gestures carry the story.'),
              journey=('Journey','Travel from a wide establishing view to a quiet return.'),
              pulse=('Pulse','Cut faster on the approach and hold the big movements.'))


def folder(key):
    if not re.fullmatch('[a-f0-9]{16}',key):
        raise ValueError('Unknown reel')
    return PROJECTS/key


def track(name):
    path = (MUSIC/name).resolve()
    if MUSIC.resolve() not in path.parents or path.suffix.lower() not in ('.wav','.mp3','.m4a','.ogg','.flac') or not path.is_file():
        raise ValueError('Select a local music file')
    return path


def media(path):
    from urllib.parse import quote
    return '/media/'+quote(Path(path).resolve().relative_to(ROOT).as_posix())


def asset_map():
    return {r['id']:r for r in read_rows()}


def bounds(row, slot):
    # Leave at least one original frame before and after a sampled action.
    w,h,_ = cv.geometry(row)
    fps = row['fps']
    if (row['transfer'] not in ('HLG','Rec.709') or abs(max(w,h)/min(w,h)-16/9)>.02
            or fps<29 or 34<=fps<48 or not row.get('samples')):
        raise ValueError('Use a 16:9 or 9:16 camera shot with supported frame rate and colour')
    speed = .5 if fps<34 else max(.37, min(.78,32/fps))
    if 'music_beat' in slot and fps>=48:
        speed=max(speed,.72 if fps<90 else .62)
    lo = .07+(slot['cue']-slot['start'])*speed/30
    hi = row['duration']-.07-(slot['end']-1-slot['cue'])*speed/30
    if slot.get('asset')==row['id'] and 'camera_window' in slot:
        left,right=slot['camera_window']
        lo+=left
        hi-=row['duration']-right
    if hi<=lo:
        raise ValueError('Recording too short for this slot')
    return lo,hi,speed


def choice(row,slot,at=None):
    lo,hi,speed=bounds(row,slot)
    t=at if at is not None else row.get('at')
    if t is None:t=(lo+hi)/2
    t=round(min(hi,max(lo,t)),5)
    frame=min(row['samples'],key=lambda s:abs(s['t']-t))
    w,h,_=cv.geometry(row)
    return dict(asset=row['id'],num=row['num'],description=row['description'],role=row['role'],
                image=media(footage.LIB/frame['url']),camera=t,minimum=lo,maximum=hi,
                speed=speed,wide=w>h,interpolated=row['fps']<34)


def eligible(row,slot):
    try:
        bounds(row,slot)
        return True
    except ValueError:
        return False


def generate(title,name,start,duration,prompt,field=False,smart=False,reference=None,every_beat=False,
             *,draft_only=False,scope='travel',only=None,sequence=False,moments=False,continuity=False,
             pacing=None,soundscape=False,independent_cuts=False):
    if not (0<=start and math.isfinite(start) and 3<=duration<=30):
        raise ValueError('Choose a 3–30 second excerpt')
    if (sequence or moments) and not smart:
        raise ValueError('Choose visual story search to compare sequences or refine moments')
    if pacing is not None and (not smart or pacing not in ('anticipate','linger')):
        raise ValueError('Choose visual story search and either anticipate or linger for pacing')
    options_enabled = {k: True for k, enabled in (
        ('sequence',sequence), ('moments',moments), ('continuity',continuity),
        ('independent_cuts',independent_cuts), ('soundscape',soundscape)) if enabled}
    if pacing:
        options_enabled['pacing']=pacing
    if soundscape:
        if field:
            raise ValueError('Choose either the camera soundscape or field sounds')
        import director_soundscape
        profile=director_soundscape.snapshot(None if soundscape is True else Path(soundscape))
    audio=track(name)
    seconds=round(duration*30)/30
    grid=beats.track(audio,start,seconds) if every_beat else None
    if grid:
        start=grid['offset']
        seconds=grid['frames'][-1]/30
    samples=cinema.decode_sound(audio,start=start,duration=seconds)[:,0]
    if abs(len(samples)/24000-seconds)>.001:
        raise ValueError('The selected section runs past the end of the recording')
    cues=director.musical_map(samples)
    if grid:cues['grid']=grid
    assets=asset_map()
    if not assets:
        raise ValueError('Scan the Visual Library first')
    pool=director.load_pool()
    model=taste.Taste(taste.history(scope=scope),pool)
    planner=guide=None
    if reference and not smart:raise ValueError('Choose visual story search to use a reference')
    if smart:
        import director_reference
        from director_story import Story
        if reference:guide=director_reference.get(reference)
        planner=Story(assets,pool,model,guide)
    cuts=[]
    rejected=[]
    for style,(label,idea) in STYLES.items():
        if only and style!=only:continue
        if planner:
            try:
                shots=planner.plan(cues,style,prompt,cuts) if grid else planner.plan(cues,style,prompt)
            except ValueError as exc:
                if not draft_only or only:raise
                rejected.append(dict(style=style,reason=str(exc)))
                continue
            if guide and style=='journey':
                idea=f"Timing and light from {guide['name']} · {len(guide['segments'])} reference shots"
            else:idea=f"Visual story · {len(shots)} different recordings in the order of your brief"
            cut=dict(key=style,title=label,idea=idea,style=style,shots=shots,revision=0)
            if sequence:
                import director_sequence
                cut['sequence_report']=director_sequence.refine(planner,cut,cuts)
            cuts.append(cut)
            continue
        slots=director.pacing(cues,style)
        from director_story import camera_source
        options=[{r['num'] for r in assets.values() if eligible(r,s) and (not grid or camera_source(r))} for s in slots]
        story=director.select(pool,slots,model,prompt,options)
        shots=[]
        for s in story:
            sel=s['selection']
            shot={k:s[k] for k in ('start','end','cue','beat','query','cue_type')}
            if grid:shot.update({k:s[k] for k in ('music_beat','next_beat','downbeat')})
            shot.update(name=s['beat'].capitalize(),**choice(assets[sel['asset']],s,sum(sel['range'])/2))
            shot['alternatives']=[choice(assets[a['asset']],s,sum(a['range'])/2) for a in s['alternatives']
                                  if a['num'] in options[len(shots)]]
            shots.append(shot)
        cuts.append(dict(key=style,title=label,idea=idea,style=style,shots=shots,revision=0))
    key=uuid.uuid4().hex[:16]
    project=dict(id=key,title=title.strip() or 'Untitled reel',created=time.time(),prompt=prompt,
                 music=name,music_url=media(audio),offset=start,frames=cues['frames'],
                 character=cues['character'],cuts=cuts,field=field,decisions=[e['id'] for e in model.events])
    home=folder(key)
    if soundscape:
        project['soundscape']=profile
    if options_enabled:
        for cut in cuts:
            cut['creative']=dict(options_enabled)
    if grid:
        for cut in cuts:
            cut.update(grid=grid,idea={'memory':'People and small gestures','journey':'Places along the route',
                                     'pulse':'Movement and changes of direction'}[cut['key']]+' · One shot per beat.')
            beats.validate(cut,start,cues['frames'])
    if planner:
        project['smart']=True
        project['reference']=reference
        project['guide']=guide
    if draft_only:
        project['rejected']=rejected
        return project,cues,model,assets
    home.mkdir(parents=True)
    footage.write(home/'cues.json',cues)
    footage.write(home/'project.json',project)
    return project


def _initial_finish(shot, row, auto_transition, field):
    """Mirror Story's finishing defaults on a protected cue without running a motion search."""
    if not shot.get('finish'):
        text=shot.get('query','').lower()
        color=('honey' if re.search(r'sun|fire|lamp|gold|petal',text) else
               'slate' if re.search(r'snow|mist|fog',text) else 'neutral')
        shot['finish']=dict(color=color,strength=65,motion='steady',sound='bridge' if field else 'straight',
                            transition='auto' if auto_transition else 'cut')
        if row['fps']>=48 and re.search(r'fall|lift|petal|wind|wave|raise|waterfall|rise|turn',text):
            shot['finish']['motion']='arrive'
            try:
                finish.curve(shot,row,shot['speed'])
            except ValueError:
                shot['finish']['motion']='steady'
    finish.curve(shot,row,shot['speed'])


def refine(cut, assets, *, field):
    """Run the usual review, with an optional second check on actual camera times."""
    import director_story
    options=cut.get('creative',{})
    pacing=options.get('pacing')
    if not (options.get('moments') or pacing):
        return director_story.refine(cut,assets,field=field)
    if pacing and cut.get('pacing_report'):
        return  # Refining the same draft twice must not keep rolling its edges.
    import director_moments
    from copy import deepcopy
    previous=cut['shots'][:]
    for i,s in enumerate(cut['shots']):
        auto_transition=i>0 and not cut.get('grid')
        if pacing and (cut.get('locked') or any(s.get(k) for k in ('pacing_locked','timing_locked','locked'))):
            continue
        if director_moments.locked(s,cut):
            if not director_moments.layered(s,cut):
                _initial_finish(s,assets[s['asset']],auto_transition,field)
            continue
        proposal=deepcopy(s)
        try:
            director_story.refine(dict(cut,shots=[proposal]),assets,field=field)
        except ValueError as exc:
            # The proxy pass may have no legal sample. Keep the starting cue for
            # the bounded second search. Missing media and invalid settings fail.
            if str(exc) not in ('Not enough camera handles around this frame',
                                'No continuous camera interval around that action'):
                raise
            fallback=deepcopy(s)
            _initial_finish(fallback,assets[s['asset']],auto_transition,field)
            cut['shots'][i]=fallback
            continue
        if auto_transition and not s.get('finish') and proposal.get('finish'):
            proposal['finish']['transition']='auto'
        cut['shots'][i]=proposal
    if options.get('moments'):
        checked=cut
        if pacing:
            checked=dict(cut,shots=[dict(s,moment_locked=True) if cut.get('locked') or
                s.get('pacing_locked') or s.get('timing_locked') else s for s in cut['shots']])
        cut['moment_report']=director_moments.refine(checked,assets)
        for row in cut['moment_report']['shots']:
            if row['status']=='unavailable':
                original=previous[row['index']]
                cut['shots'][row['index']]=original
                row['after']=original['camera']
    if pacing:
        import director_pacing
        cut['pacing_report']=director_pacing.refine(cut,assets,pacing)


def _protect_timing(cut,shots):
    if cut.get('creative',{}).get('pacing'):
        cut.pop('pacing_report',None)
        for shot in shots:
            shot['pacing_locked']=True
            shot['moment_locked']=True


def edit(project,style,index,revision,row,camera=None):
    cut=next((c for c in project['cuts'] if c['key']==style),None)
    if not cut or not 0<=index<len(cut['shots']):raise ValueError('Unknown shot')
    if cut['revision']!=revision:raise ValueError('Cut changed. Reload before editing again.')
    shot=cut['shots'][index]
    # Allow a slip inside a curated take when this edit uses separate parts of a long recording.
    if any(i!=index and s['asset']==row['id'] for i,s in enumerate(cut['shots'])) and not (
            shot['asset']==row['id'] and 'camera_window' in shot):
        raise ValueError('This recording is already in the cut')
    new=choice(row,shot,camera)
    finish.curve(dict(shot,**new),row,new['speed'])
    if new['asset']!=shot['asset']:
        old={k:shot[k] for k in new}
        for key in ('framing','pinned','camera_window'):
            shot.pop(key,None)
        shot['alternatives']=[old]+[a for a in shot['alternatives'] if a['asset']!=new['asset']][:2]
    if shot['asset']!=new['asset'] or shot.get('camera')!=new['camera']:
        shot.pop('pinned_time',None)
        shot.pop('evidence',None)
        cut.pop('sequence_report',None)
    if cut.get('creative',{}).get('moments'):
        shot['moment_locked']=True
        cut.pop('moment_report',None)
    _protect_timing(cut,[shot])
    shot.update(new)
    cut['revision']+=1


def trim(project,style,index,revision,end,assets):
    """Roll one cut point, retaining both camera actions and total duration."""
    cut=next((c for c in project['cuts'] if c['key']==style),None)
    if not cut or cut['revision']!=revision or not 0<=index<len(cut['shots'])-1:
        raise ValueError('Reload this draft and select a cut between two shots')
    if cut.get('grid'):raise ValueError('Every beat keeps cut times locked. Change the camera moment instead.')
    left,right=cut['shots'][index:index+2]
    if not max(left['start']+12,left['cue']+1)<=end<=min(right['end']-12,right['cue']):
        raise ValueError('Keep both action cues and at least 12 frames per shot')
    if end==left['end']:
        return
    updated=[]
    for s in (dict(left,end=end),dict(right,start=end)):
        row=assets.get(s['asset'])
        if not row:raise ValueError('Missing camera recording')
        new=choice(row,s,s['camera'])
        if abs(new['camera']-s['camera'])>.00001:
            raise ValueError('Not enough camera footage to keep this action in sync')
        s.update(new)
        finish.curve(s,row,new['speed'])
        updated.append(s)
    finish.choose_dips(cut['shots'][:index]+updated+cut['shots'][index+2:],
                       [dict(entry=0,exit=0)]*len(cut['shots']))
    cut['shots'][index:index+2]=updated
    _protect_timing(cut,updated)
    cut.pop('moment_report',None)
    cut['revision']+=1


def set_finish(project,style,index,revision,values,all_shots,assets):
    cut=next((c for c in project['cuts'] if c['key']==style),None)
    if not cut or cut['revision']!=revision or not 0<=index<len(cut['shots']):
        raise ValueError('Reload the current draft before applying changes')
    if cut.get('grid') and values.get('transition','cut')!='cut':
        raise ValueError('Use hard cuts for Every beat')
    proposed=[]
    for j,shot in enumerate(cut['shots']):
        if all_shots or j==index:
            row=assets.get(shot['asset'])
            if not row:raise ValueError('Recording missing')
            previous=finish.settings(shot)
            s=dict(shot,finish=dict(previous,**values))
            if cut.get('creative',{}).get('continuity') and any(
                    previous[k]!=s['finish'][k] for k in ('color','strength')):
                s['colour_locked']=True
            if all_shots and row['fps']<48:s['finish']['motion']='steady'
            if j==0:s['finish']['transition']='cut'
            finish.curve(s,row,s['speed'])
            proposed.append(s)
        else:proposed.append(shot)
    finish.choose_dips(proposed,[dict(entry=0,exit=0)]*len(proposed))
    if proposed!=cut['shots']:
        if cut.get('moment_report') and any(finish.settings(old)['motion']!=finish.settings(new)['motion']
                                            for old,new in zip(cut['shots'],proposed)):
            cut.pop('moment_report',None)
        changed=[new for old,new in zip(cut['shots'],proposed) if any(
            finish.settings(old)[key]!=finish.settings(new)[key] for key in ('transition','motion'))]
        if changed:_protect_timing(cut,changed)
        cut.update(shots=proposed,revision=revision+1)


def history_path(project,style):
    if style not in STYLES:raise ValueError('Unknown direction')
    return folder(project['id'])/'history'/style


def save_revision(previous,project):
    """Archive the previous cut even when it was never rendered."""
    current=next(c for c in project['cuts'] if c['key']==previous['key'])
    if current['revision']==previous['revision']:return
    if current['revision']!=previous['revision']+1:raise ValueError('Unexpected revision')
    old=history_path(project,previous['key'])/f"{previous['revision']}.json"
    if old.exists():
        if footage.load(old)!=previous:raise ValueError('Revision conflict. Reload the current edit.')
    else:
        footage.write(old,previous)
    footage.write(folder(project['id'])/'project.json',project)


def restore(project,style,revision,source):
    cut=next((c for c in project['cuts'] if c['key']==style),None)
    if not cut or cut['revision']!=revision or not 0<=source<revision:
        raise ValueError('Reload before restoring this version')
    old=history_path(project,style)/f"{source}.json"
    if not old.exists():raise ValueError('This earlier draft was not saved')
    archived=footage.load(old)
    if archived['revision']!=source or archived['key']!=style:
        raise ValueError('Mismatched revision')
    project['cuts'][project['cuts'].index(cut)]=dict(archived,revision=revision+1)
    save_revision(cut,project)


def _soundscape(data,cut):
    """A missing flag must never replace reviewed location sound with the timing guide."""
    active=bool(cut.get('creative',{}).get('soundscape'))
    if active!=('soundscape' in data) or active and data.get('field'):
        raise ValueError('Missing or conflicting soundscape settings')
    if active:
        import director_soundscape
        profile=director_soundscape.validate(data['soundscape'])
        director_soundscape.check_scenes(profile,cut['shots'])
        return profile


def snapshot(project,style,revision):
    cut=next((c for c in project['cuts'] if c['key']==style),None)
    if not cut or cut['revision']!=revision:raise ValueError('Reload the current cut before rendering')
    beats.validate(cut,project['offset'],project['frames'])
    extra={}
    profile=_soundscape(project,cut)
    if profile:
        extra['soundscape']=profile
    key=uuid.uuid4().hex[:16]
    home=folder(project['id'])/'exports'/key
    home.mkdir(parents=True)
    footage.write(home/'request.json',dict(project=project['id'],title=project['title'],cut=cut,
        frames=project['frames'],music=project['music'],offset=project['offset'],field=project.get('field',False),**extra))
    return key


def music_mix(request,out):
    n=request['frames']*1600
    stereo=cinema.decode_sound(track(request['music']),48000,2,request['offset'],n/48000)[:n]
    if len(stereo)!=n:raise ValueError('The audio file has changed')
    y=stereo.astype(float)
    first,last=(144,3840) if request.get('cut',{}).get('grid') else (1440,14400)
    y[:first]*=np.linspace(0,1,first)[:,None]
    y[-last:]*=np.linspace(1,0,last)[:,None]
    # Avoid raising a short transient above the delivery ceiling.
    gain=10**(-16/20)/max(y.std(),1e-7)
    y*=min(gain,.82/max(abs(y).max(),1e-7))
    from cinema_mix import wav
    wav(out,y)
    import qa
    levels=qa.ffmpeg_scan(out,hw=False)
    if levels['lufs'] is None:raise ValueError('Could not measure soundtrack level')
    delta=-14.3-levels['lufs']
    if levels['tp'] is None:raise ValueError('Could not measure soundtrack peaks')
    safe_gain=-1.65-levels['tp']
    if delta-safe_gain<=.8:
        wav(out,y*10**(min(delta,safe_gain)/20))
        return
    # Preserve the attack of quieter passages while limiting the occasional loud peak.
    # Oversampling catches peaks between samples. Compensate the lookahead before cutting.
    filters=(f'volume={delta:.5f}dB,aresample=192000,'
             'alimiter=limit=0.795:attack=5:release=70:level=0:latency=1,'
             f'aresample=48000,apad=whole_len={n},atrim=end_sample={n}')
    data,_=cv.run(cv.FF+['-v','error','-i',out,'-af',filters,'-threads','1','-f','f32le','-'])
    limited=np.frombuffer(data,dtype='<f4').reshape(-1,2)
    if len(limited)!=n:raise ValueError('Soundtrack duration changed during limiting')
    wav(out,limited)


def prepare(row,s,home,index,preview=False):
    if row['id']!=s['asset']:raise ValueError('Recording changed')
    lo,hi,speed=bounds(row,s)
    if not lo-.001<=s['camera']<=hi+.001:raise ValueError('Insufficient source frames')
    path=home/f'shot-{index:02}.mp4'
    source=next((p for p in row['paths'] if Path(p).is_file()),None)
    if not source:raise ValueError(f"Recording #{s['num']} is offline")
    row=dict(row,paths=[source])
    spec=dict(num=row['num'],start=s['start'],end=s['end'],cue=s['cue'],name=s['name'],
              source_time=s['camera'],speed=[[0,speed],[1,speed]],half_step=row['fps']<34,
              zoom=1.012,stabilize=.65,look='eq=contrast=1.015:gamma=1.08:saturation=1.045',
              npl=565,peak=9,tonemap='mobius:param=0.20')
    spec['speed']=finish.curve(s,row,speed)
    if 'music_beat' in s:
        spec.update({k:s[k] for k in ('music_beat','next_beat','downbeat')})
    spec.update(finish.base_grade(row,s))
    if preview:
        spec['frame_size']=[288,512]
    framing=s.get('framing',{})
    if 'center' in framing:spec['center']=framing['center']
    if 'zoom' in framing:spec['zoom']=framing['zoom']
    if framing.get('panels'):
        from cinema_motion import stack
        mid=home/f'wide-{index:02}.mp4'
        result=cv.render(row,dict(spec,frame_size=[1080,720]),home,mid)
        parts=[]
        library=asset_map()
        for i,view in enumerate(framing['panels']):
            companion=library[view['asset']]
            extra=dict(start=s['start'],end=s['end'],cue=s['cue'],num=companion['num'],
                       source_time=view['camera'],frame_size=[1080,592],zoom=1.01,stabilize=.52,
                       look=view['look'],speed=[[0,.52],[1,.52]])
            parts.append(cv.render(companion,extra,home,home/f'panel-{index:02}-{i}.mp4'))
        stack(parts[0]['file'],mid,parts[1]['file'],path)
        result.update(center_file=str(mid),file=str(path),companions=parts)
    elif s['wide'] and not framing.get('center'):
        # Preserve a full horizontal view between two soft extensions of that same frame.
        spec['frame_size']=[288,162] if preview else [1088,612]
        mid=home/f'wide-{index:02}.mp4'
        result=cv.render(row,spec,home,mid)
        w,h,band=(288,512,162) if preview else (1080,1920,608)
        graph=('[0:v]split=2[a][b];[a]scale=144:256:force_original_aspect_ratio=increase,'
               f'crop=144:256,gblur=sigma=11,eq=brightness=-0.12:saturation=0.7,scale={w}:{h}[bg];'
               f'[b]scale={w}:{band}[main];[bg][main]overlay=0:(H-h)/2,setsar=1,format=yuv420p')
        cv.run(cv.FF+['-v','error','-i',mid,'-filter_complex',graph,'-threads','2','-c:v','libx264',
                      '-preset','veryfast','-crf','13',*cv.COLOR,'-n',path])
        result.update(center_file=str(mid),file=str(path))
    else:
        result=cv.render_auto(row,spec,home,path)
    return result


def preview(project,style,index,revision):
    """Preview the same camera timestamps, speed and framing as the final master."""
    cut=next((c for c in project['cuts'] if c['key']==style),None)
    if not cut or cut['revision']!=revision or not 0<=index<len(cut['shots']):
        raise ValueError('Reload the current cut before previewing')
    shot=cut['shots'][index]
    cache=folder(project['id'])/'previews'
    path=cache/f"{cut['key']}-{revision}-{index}.mp4"
    if not path.exists():
        row=asset_map().get(shot['asset'])
        if not row:raise ValueError('Recording missing from library')
        cache.mkdir(parents=True,exist_ok=True)
        cv2.setNumThreads(1)
        with TemporaryDirectory(dir=cache) as scratch:
            result=prepare(row,shot,Path(scratch),index,preview=True)
            Path(result['file']).rename(path)
    return media(path)


def worker(project,key,*,prepared=None):
    import qa
    cv2.setNumThreads(1)
    folder(key)  # validate the export ID independently
    home=folder(project)/'exports'/key
    request=footage.load(home/'request.json')
    cut=request['cut']
    profile=_soundscape(request,cut)
    beats.validate(cut,request['offset'],request['frames'])
    if cut.get('grid'):
        origin,length=cut['grid']['context']
        import hashlib
        audio=cinema.decode_sound(track(request['music']),22050,1,origin,length)
        if hashlib.sha256(audio).hexdigest()!=cut['grid']['audio_sha256']:
            raise ValueError('Music has changed since beat detection. Create a new draft.')
    if request['project']!=project or (home/'result.json').exists():raise ValueError('Invalid export request')
    assets=asset_map()
    sound=home/'mix.wav'
    options=cut.get('creative',{})
    if profile:
        sound=home/'timing-guide.wav'
    if not profile or cut.get('treatment')=='adaptive':
        music_mix(request,sound)
    stems,reference=[sound],sound
    treatment=cut.get('treatment')=='river-lift'
    adaptive=cut.get('treatment')=='adaptive'
    if adaptive:
        import director_adaptive
        prepared=director_adaptive.render(home,request,assets,sound)
        treatment=True
    if treatment:
        import director_cinematic
    if request.get('field'):
        if adaptive:
            import director_location
            stems,reference=director_location.build(home,cut['shots'],sound,{},events=prepared['events'])
        elif treatment:
            import director_location
            stems,reference=director_location.build(home,cut['shots'],sound,{r['num']:r for r in assets.values()})
        else:
            from director_sound import build
            stems,reference=build(home,cut['shots'],sound)
    shots=[]
    inserts=[]
    print('Preparing camera selects',flush=True)
    for i,s in enumerate(cut['shots'],1):
        print(f"{i}/{len(cut['shots'])} · {s['name']} · #{s['num']}",flush=True)
        try:
            if treatment and prepared is not None:
                shot=prepared['shots'][i-1]
                if (any(shot.get(k)!=s.get(k) for k in ('asset','start','end','num','cue','music_beat','next_beat'))
                        or shot['source_time']!=s['camera'] or Path(shot['file']).resolve().parent!=home.resolve()):
                    raise ValueError('Prepared shot differs from the frozen cut')
                shots.append(shot)
            elif treatment:
                shots.append(director_cinematic.select(s,assets[s['asset']],home,i,prepare))
            else:shots.append(prepare(assets[s['asset']],s,home,i))
        except Exception as exc:
            raise ValueError(f"Shot {i} (#{s['num']}) needs a different range or recording. {str(exc)[-200:]}") from exc
    if treatment:
        if prepared is None:shots,inserts=director_cinematic.conform(home,cut['shots'],shots)
        else:
            inserts=[dict(track='V2',start=s['start'],end=s['end'],file=s['composite']) for s in shots if s.get('composite')]
            if inserts!=prepared['inserts'] or any(Path(c['file']).resolve().parent!=home.resolve() for c in inserts):
                raise ValueError('Wrong V2 composites')
    finish.finish(home,cut['shots'],shots)
    extra={}
    if profile:
        import director_soundscape
        import shutil
        stems,reference=director_soundscape.build(home,cut['shots'],assets,profile,prepared=shots)
        # Native handoff checks and later adaptive revisions read the delivered mix here.
        shutil.copyfile(reference,home/'mix.wav')
        sound=reference
        extra['soundscape_report']=footage.load(home/'soundscape.json')
    if cut.get('creative',{}).get('continuity'):
        import director_continuity
        continuity=(dict(changed=0,summary='Kept original colour for a layered treatment.',shots=[])
                    if treatment else director_continuity.apply(home,cut,shots))
        footage.write(home/'continuity.json',continuity)
        extra['continuity_report']=continuity
    plan=dict(name=request['title'],size=[1080,1920],fps=30,frames=request['frames'],
              clips=[dict(track='V1',start=s['start'],end=s['end'],file=s['file']) for s in shots]+inserts+
                    [dict(track=f'A{i}',start=0,end=request['frames'],file=str(p)) for i,p in enumerate(stems,1)],
              markers=[dict(frame=s['start'] if cut.get('grid') else s['cue'],
                            label=f"{i+1} {s['name']}",comment=f"#{s['num']}") for i,s in enumerate(shots)])
    footage.write(home/'timeline.json',plan)
    footage.write(home/'source-map.json',shots)
    stem=re.sub(r'[^\w -]','',request['title']).strip()[:42] or 'Reel'
    master=home/f"{stem} - {cut['title']} - {key[:8]}.mp4"
    print('Encoding portrait master',flush=True)
    if options.get('independent_cuts'):
        cinema_timeline.render(plan,master,independent_cuts=True)
        extra['independent_cuts']=True
    else:
        cinema_timeline.render(plan,master)
    print('Checking frames, action cues and soundtrack',flush=True)
    report=director_review.review_cut(master,shots,reference,sound,home/'verification.json',location_sound=bool(profile))
    delivery=qa.qa(master)
    if delivery.failed:raise ValueError('Delivery checks failed. Review the job log before exporting.')
    OUTPUT.mkdir(parents=True,exist_ok=True)
    destination=OUTPUT/master.name
    if destination.exists():raise FileExistsError(destination)
    master.rename(destination)
    report['video']=str(destination)
    report.update(extra)
    footage.write(home/'verification.json',report)
    if adaptive:
        director_adaptive.write_review(home,report)
    footage.write(home/'result.json',dict(key=key,style=cut['key'],revision=cut['revision'],**extra,
        file=media(destination),created=time.time(),checks=delivery.rows,
        notes=[f"{r['name']} · {n}" for r in report['checks'] for n in r['notes']],
        frames=report['frames'],windows=len(report['sync']),beat_sync=report.get('beat_sync'),
        lag=max(abs(r['lag_ms']) for r in report['sync']),report=media(home/'verification.json')))
    print('Verified',destination,flush=True)
