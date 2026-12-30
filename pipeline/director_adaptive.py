"""Opt-in adaptive conform for frozen, beat-locked Studio exports."""
from copy import deepcopy
from itertools import islice
from pathlib import Path
import re
import shutil
import time
import uuid

import cv2
import numpy as np

import cinema
import director_cinematic as fx
import director_intelligence as intel
import director_studio as studio
import footage


def write_review(home,report):
    comparison=home/'comparison.json'
    result=intel.critique(footage.load(home/'direction.json'),
                          footage.load(comparison) if comparison.exists() else None,report)
    footage.write(home/'creative-review.json',result)
    return result


def same(raw,s):
    if (raw['asset']!=s['asset'] or raw['num']!=s['num'] or raw['cue']!=s['cue'] or
        raw['start']+raw['pre']!=s['start'] or raw['end']-raw['post']!=s['end'] or
        raw['source_time']!=s['camera'] or len(raw['pts'])!=raw['end']-raw['start'] or
        not np.all(np.diff(raw['pts'])>0) or raw.get('composite') or raw.get('push') or
        raw.get('dip_in') or raw.get('dip_out')):raise ValueError('Expected ungraded camera selects')


def retime(src,slot,target):
    s,r=deepcopy(slot),deepcopy(src)
    same(r,s)
    delta=target['start']-s['start']
    if s['end']+delta!=target['end']:raise ValueError('Cannot move unequal beats')
    for obj in [s,r]+r.get('companions',[]):
        for key in ('start','end','cue'):obj[key]+=delta
        if obj is s or obj is r:
            for key in ('music_beat','next_beat','downbeat'):obj[key]=target[key]
    for key in ('visual','push'):s.pop(key,None)
    for key in ('finish','levels','lumetri'):r.pop(key,None)
    same(r,s)
    return s,r


def create(project,key,title,groups,palette=None,flight=None):
    """Make an independent draft. No writes to the reference cut or library."""
    cv2.setNumThreads(1)
    studio.folder(key)
    parent=studio.folder(project)
    old=parent/'exports'/key
    req=footage.load(old/'request.json')
    cut=deepcopy(req['cut'])
    if (req['project']!=project or not cut.get('grid') or not title.strip() or
        footage.load(old/'result.json')['key']!=key or footage.load(old/'verification.json')['errors']):
        raise ValueError('Choose a verified beat-locked export and a new title')
    studio.beats.validate(cut,req['offset'],req['frames'])
    slots=cut['shots']
    sources=footage.load(old/'source-map.json')
    if len(sources)!=len(slots):raise ValueError('Incomplete camera set')
    scans=[]
    for i,s in enumerate(slots):
        path=old/f'raw-{i+1:02}.json'
        if path.is_file():sources[i]=footage.load(path)
        r=sources[i]
        r.setdefault('pre',0)
        r.setdefault('post',0)
        same(r,s)
        if Path(r['file']).resolve().parent!=old.resolve():raise ValueError('Unexpected source folder')
        scans.append(intel.measure(r))
    music=intel.pulse(cinema.decode_sound(old/'mix.wav',24000,1),slots)
    order,options=intel.compare(slots,scans,music,groups)
    pairs=[retime(sources[j],slots[j],slots[i]) for i,j in enumerate(order)]
    sounds=footage.load(palette) if palette else []
    cut.pop('flight',None)
    if flight:
        import director_layers
        cut['flight']=footage.load(flight)
        for layer in cut['flight']['plates']:
            if layer['identity']!=director_layers.identity(pairs[layer['index']][0]):
                raise ValueError('Recheck changed shot before using this flight profile')
    p=footage.load(parent/'project.json')
    cut.update(shots=[s for s,r in pairs],revision=0,treatment='adaptive',palette=sounds,
               idea='Follow the movement between beats. Let the light and location sound lead each change.')
    p.update(title=title.strip(),created=time.time(),id=uuid.uuid4().hex[:16],cuts=[cut],field=bool(sounds),
             music=req['music'],offset=req['offset'],frames=req['frames'])
    dest=studio.folder(p['id'])
    dest.mkdir()
    shutil.copyfile(parent/'cues.json',dest/'cues.json')
    key2=studio.snapshot(p,cut['key'],0)
    home=dest/'exports'/key2
    for i,(s,r) in enumerate(pairs,1):
        for j,part in enumerate([r]+r.get('companions',[])):
            for field in ('file','center_file'):
                if field not in part:continue
                src=Path(part[field]).resolve()
                if src.parent!=old.resolve() or src.suffix.lower()!='.mp4':raise ValueError('Unknown camera media')
                dst=home/(f'shot-{i:02}.mp4' if not j and field=='file' else f'view-{i:02}-{j}-{field}.mp4')
                shutil.copyfile(src,dst)
                part[field]=str(dst)
        footage.write(home/f'raw-{i:02}.json',r)
    footage.write(home/'comparison.json',dict(parent=project,export=key,groups=groups,candidates=options,
        order=order,original=[s['num'] for s in slots],chosen=[s['num'] for s,r in pairs]))
    footage.write(dest/'project.json',p)
    print('New Studio project and export',p['id'],key2,flush=True)
    return p['id'],key2


def candidates(scans,slots):
    """Discovery is independent of filenames, prior effects, numbers and pre-existing handles."""
    choices=[]
    for i,(a,b) in enumerate(zip(scans,scans[1:])):
        s,t=slots[i:i+2]
        if (a.get('opening') and s['end']-s['start']>=20 and b['brightness']>105 and b['travel']<3
            and not any(v.get('framing',{}).get('panels') for v in (s,t))):
            choices.append((i,'opening'))
        elif (a['flecks']>85 and a['sparkle']>.04 and a['brightness']<106 and b['brightness']<129
              and b['warm']>.009 and t['end']-t['start']>=6):
            choices.append((i,'particles'))
    return choices


def obtain(home,slots,assets):
    raw=[]
    for i,s in enumerate(slots,1):
        target=home/f'raw-{i:02}.json'
        if target.exists():r=footage.load(target)
        else:
            r=dict(studio.prepare(assets[s['asset']],s,home,i),pre=0,post=0)
            footage.write(target,r)
        same(r,s)
        if Path(r['file']).resolve().parent!=home.resolve():raise ValueError('Select outside the new export')
        raw.append(r)
    return raw


def extend(home,index,slots,raw,assets,head,tail):
    """Ask for a real camera handle only when a qualified transition needs one."""
    r=raw[index]
    if (r['pre'],r['post'])==(head,tail):return
    if r['pre'] or r['post'] or r.get('companions') or r.get('center_file'):raise ValueError('Conflicting handles')
    s=slots[index]
    extended=dict(s,start=s['start']-head,end=s['end']+tail)
    row=assets[s['asset']]
    lo,hi,_=studio.bounds(row,extended)
    if not lo<=s['camera']<=hi:raise ValueError('Outside camera range')
    extra=dict(studio.prepare(row,extended,home,1000+index),pre=head,post=tail)
    same(extra,s)
    if not np.allclose(extra['pts'][head:head+len(r['pts'])],r['pts'],atol=.002):raise ValueError('Extension moves the action')
    raw[index]=extra
    footage.write(home/f'raw-{index+1:02}.json',extra)


def glow(frame,strength):
    """Diffuse only warm source highlights. Dark detail stays clear."""
    h,w=frame.shape[:2]
    small=cv2.resize(frame,(w//4,h//4),interpolation=cv2.INTER_AREA).astype(np.float32)/255
    b,g,r=cv2.split(small)
    key=np.clip((r-.74)*4,0,1)*np.clip((r-b)*5,0,1)*np.clip((g-.32)*2.1,0,1)
    hot=small*key[:,:,None]
    halo=.68*cv2.GaussianBlur(hot,(0,0),max(w/155,1))+.32*cv2.GaussianBlur(hot,(0,0),max(w/54,1))
    halo=cv2.resize(halo,(w,h))*np.float32([.44,.76,1.0])*strength
    return np.rint(frame+(255-frame)*np.minimum(halo,.65)).astype('uint8')


def streak(frame,v,amount):
    h,w=frame.shape[:2]
    v=np.asarray(v[:2],dtype=float)
    dx,dy=np.rint(v/max(.001,np.linalg.norm(v))*w*.019*amount).astype(int)
    r=max(abs(dx),abs(dy))
    if r==0:return frame
    kernel=np.zeros((2*r+1,2*r+1),np.float32)
    cv2.line(kernel,(r-dx,r-dy),(r+dx,r+dy),1,1)
    result=cv2.filter2D(frame,-1,kernel/kernel.sum(),borderType=cv2.BORDER_REFLECT)
    return cv2.addWeighted(frame,1-.81*amount,result,.81*amount,0)


def design(home,slots,raw,scans,music,assets):
    fxmap={}
    skipped=[]
    for i,kind in candidates(scans,slots):
        if i in fxmap or i+1 in fxmap:continue
        try:
            if kind=='opening':
                if raw[i]['pre'] or raw[i]['post']:raise ValueError('Conflicting outgoing handle')
                grays=[cv2.cvtColor(f,cv2.COLOR_BGR2GRAY) for f in intel.review.decode(raw[i]['file'],540,960)[-20:]]
                path,support=fx.track_opening(grays,scans[i]['opening'])
                extend(home,i+1,slots,raw,assets,20,0)
                fxmap[i]=dict(kind=kind,points=(path*2).round(3).tolist(),support=support,
                              incoming_times=raw[i+1]['pts'][:20])
            else:
                extend(home,i,slots,raw,assets,0,6)
                fxmap[i+1]=dict(kind=kind,outgoing_times=raw[i]['pts'][-6:])
        except (ValueError,cv2.error) as exc:skipped.append(dict(index=i,kind=kind,reason=str(exc)))
    # A single directional acceleration across the best fast, aligned beat.
    ranked=[]
    for i in range(1,len(scans)):
        a,b=scans[i-1:i+1]
        match=intel.join(a,b)['alignment']
        if (match>.53 and min(a['outgoing'][2],b['incoming'][2])>1.5 and music[i]['strength']>.48
            and not any(k in fxmap or raw[k].get('companions') for k in [i-1,i])):
            ranked.append((match*music[i]['strength'],i))
    if ranked:
        _,i=max(ranked)
        fxmap[i-1]=dict(kind='accelerate',vector=scans[i-1]['outgoing'])
        fxmap[i]=dict(kind='settle',vector=scans[i]['incoming'])
    for i,(s,a,m) in enumerate(zip(slots,scans,music)):
        if i in fxmap or raw[i].get('companions'):continue
        if a['warm']>.022 and a['brightness']<110 and a['clip']<.045 and a['travel']<.9:
            fxmap[i]=dict(kind='halation',gain=.52+.24*m['strength'])
        elif i==len(slots)-1 and .06<a['warm']<.44 and a['clip']<.04 and a['travel']<.45:
            fxmap[i]=dict(kind='sunset',gain=.28)
        elif a['travel']<.52 and a['swing']<32 and m['strength']>.62 and a['brightness']>85:
            s['push']=round(.026+.045*m['strength'],4)
    return fxmap,skipped


def composite(i,info,shots,raw):
    kind=info['kind']
    n=shots[i]['end']-shots[i]['start']
    if kind=='opening':
        boat=fx.frames(raw[i+1]['file'])
        path=np.array(info['points'],np.float32)
    elif kind=='particles':
        extra=islice(fx.frames(raw[i-1]['file']),len(raw[i-1]['pts'])-6,None)
    for j,d in enumerate(fx.frames(shots[i]['file'])):
        t=j/(n-1)
        if kind=='opening':
            k=j-(n-20)
            yield fx.push(d,1.2,.47,.31) if k<0 else fx.portal(d,next(boat),path[k],k/19)
        elif kind=='particles':
            pic=fx.petals(d,next(extra),j,protect=info.get('protect',False)) if j<6 else d
            yield glow(pic,.7*fx.ease(t))
        elif kind in ('accelerate','settle'):
            distance=n-1-j if kind=='accelerate' else j
            amount=fx.ease(1-distance/5)
            yield streak(fx.push(d,1+.073*amount),info['vector'],amount) if amount else d
        elif kind in ('halation','sunset'):
            strength=info['gain']*(.42+.58*fx.ease(t))
            yield glow(fx.push(d,1+.032*fx.ease(t)),strength)
        else:raise ValueError(kind)


def sound_plan(slots,scans,music,palette,assets):
    """Use only auditioned ranges from the local library. Never borrow unscreened audio."""
    events=[]
    end=slots[-1]['end']
    used={}
    for i,(s,a,m) in enumerate(zip(slots,scans,music)):
        words=set(re.findall('[a-z]+',(s['name']+' '+s['description']).lower()))
        for track in ('Location','Accents'):
            options=[]
            for item in palette:
                if item['track']!=track or not words.intersection(item['terms']):continue
                if item['name'] in used and i-used[item['name']]<item.get('spacing',4):continue
                if item['asset'] not in assets:continue
                if m['strength']<item.get('threshold',0):continue
                score=len(words.intersection(item['terms']))+.3*(s['asset']==item['asset'])
                options.append((score,item))
            if not options:continue
            item=max(options,key=lambda pair:pair[0])[1]
            loc=track=='Location'
            peak=max(1,(s['cue'] if item.get('action') else s['start'])+item.get('delay',0))
            start=max(0,peak-item['lead'])
            stop=min(end,start+item['length'])
            if not start<peak<stop-1 or (item.get('echo') and stop-start<30):continue
            hold=min(item['hold'],stop-peak-1)
            row=assets[item['asset']]
            src=next((p for p in row['paths'] if Path(p).is_file()),None)
            if not src:continue
            gain=(min(1.,a['travel']/2.) if loc else m['strength'])*1.9
            events.append(dict(name=item['name'],source=src,camera=row['num'],shot=s['num'],at=item['at'],
                start=start,peak=peak,hold=hold,end=stop,rms=round(item['rms']+gain,2),
                highpass=item['highpass'],lowpass=item['lowpass'],track=track,
                reverse=item.get('reverse',False),echo=item.get('echo',False)))
            used[item['name']]=i
    return events


def render(home,request,assets,sound):
    slots=deepcopy(request['cut']['shots'])
    if not request['cut'].get('grid'):raise ValueError('Adaptive treatment needs locked beats')
    raw=obtain(home,slots,assets)
    scans=[intel.measure(r) for r in raw]
    music=intel.pulse(cinema.decode_sound(sound,24000,1),slots)
    joins=[intel.join(a,b) for a,b in zip(scans,scans[1:])]
    events=sound_plan(slots,scans,music,request['cut'].get('palette',[]),assets) if request['field'] else []
    fxmap,skipped=design(home,slots,raw,scans,music,assets)
    if request['cut'].get('flight',{}).get('protect_particles'):
        for effect in fxmap.values():
            if effect['kind']=='particles':effect['protect']=True
    print('Adaptive decisions',[(i+1,v['kind']) for i,v in fxmap.items()],skipped,flush=True)
    footage.write(home/'direction.json',dict(shots=scans,music=music,joins=joins,skipped=skipped,
        pushes=[s.get('push',0) for s in slots],effects=fxmap))
    shots,inserts=fx.conform(home,slots,raw,measured=True)
    for i,info in sorted(fxmap.items()):
        s=shots[i]
        path=home/f"VFX {i+1:02} {info['kind']}.mp4"
        plate=fx.encode(path,composite(i,info,shots,raw),s['end']-s['start'])
        inserts.append(dict(track='V2',start=s['start'],end=s['end'],file=plate))
        s.update(composite=plate)
    if request['cut'].get('flight'):
        import director_layers
        inserts=director_layers.apply(home,slots,shots,request['cut']['flight'],fxmap)
        footage.write(home/'direction.json',dict(shots=scans,music=music,joins=joins,skipped=skipped,
            pushes=[s.get('push',0) for s in slots],effects=fxmap))
    footage.write(home/'composites.json',fxmap)
    return dict(shots=shots,inserts=inserts,events=events)
