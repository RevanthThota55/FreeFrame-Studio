"""Compare transitions and borrow shot timing and light from a local guide, with no audio or media reuse."""
import hashlib
import sys
from functools import lru_cache

import cv2
import numpy as np

import cinema_video as cv
from director_vision import HOME
import footage

TOOLS=footage.ROOT/'models'/'scene-tools'


def guides():
    for folder in [footage.ROOT/'output'/'director',footage.ROOT/'reference']:
        for p in sorted(folder.rglob('*'),reverse=True):
            if p.suffix.lower() not in {'.mp4','.mov','.mkv','.webm'} or not p.is_file():continue
            if folder.resolve() not in p.resolve().parents:continue
            yield hashlib.sha256(str(p.resolve()).encode()).hexdigest()[:20],p


def cuts(frames):
    if str(TOOLS) not in sys.path:sys.path.insert(0,str(TOOLS))
    from scenedetect import AdaptiveDetector, ContentDetector, FrameTimecode
    detectors={'adaptive':AdaptiveDetector(min_scene_len=12),'content':ContentDetector(min_scene_len=12)}
    results={k:[] for k in detectors}
    for i,frame in enumerate(frames):
        for k,detector in detectors.items():
            results[k].extend(int(t.frame_num) for t in detector.process_frame(FrameTimecode(i,fps=30.0),frame))
    levels=frames.mean(axis=(1,2,3))
    black=[i for i in range(6,len(levels)-6) if levels[i]<10 and levels[i]==min(levels[i-4:i+5])
           and levels[i-5]>levels[i]+18 and levels[i+5]>levels[i]+18]
    chosen=[]
    for i in sorted(set(black)):
        if not chosen or i-chosen[-1]>=12:chosen.append(i)
    for i in results['adaptive']:
        if 12<=i<=len(frames)-12 and all(abs(i-j)>=12 for j in chosen):chosen.append(i)
    return dict(**results,dips=black,selected=sorted(chosen))


def analyze(path):
    # Work at constant rate, never stream reference sound or hand this path to the renderer.
    cv2.setNumThreads(1)
    data,_=cv.run(cv.FF+['-v','error','-protocol_whitelist','file','-i',path,'-map','0:v:0','-an','-sn',
                    '-vf','fps=30,scale=96:96:flags=area,format=bgr24','-frames:v','1800',
                    '-threads','1','-f','rawvideo','-'])
    frames=np.frombuffer(data,np.uint8).reshape(-1,96,96,3)
    if len(frames)<45:raise ValueError('Use a reference with at least 1.5 seconds of footage.')
    return dict(fingerprint(frames,cuts(frames)),name=path.stem)


def fingerprint(frames,result):
    """Only visual statistics leave the decoder. Channel order is BGR."""
    edges=[0,*result['selected'],len(frames)]
    segments=[]
    for a,b in zip(edges,edges[1:]):
        seq=frames[a+2:b-2]
        y=np.array([cv2.cvtColor(f,cv2.COLOR_BGR2GRAY) for f in seq],dtype=np.float32)
        bgr=np.median(seq.mean((1,2)),axis=0)
        warmth=float((bgr[2]-bgr[0])/255)
        saturation=float(np.median([cv2.cvtColor(f,cv2.COLOR_BGR2HSV)[:,:,1].mean() for f in seq])/255)
        segments.append(dict(start=a,end=b,light=round(float(np.median(y.mean((1,2)))/255),3),
            contrast=round(float(np.median(y.std((1,2)))/255),3),
            warmth=round(warmth,3),saturation=round(saturation,3),
            look='honey' if warmth>.06 else 'slate' if warmth<-.06 else 'neutral',
            transition='dip' if a and a in result['dips'] else 'cut',
            movement=round(float(np.median(abs(np.diff(y,axis=0)).mean((1,2)))),2)))
    return dict(version=3,frames=len(frames),segments=segments,
                median_seconds=round(float(np.median(np.diff(edges)))/30,3),**result)


def match(shots,guide,locked=False):
    """Map style by normalized time. Keep accents clear and report timing loss."""
    scale=guide['frames']/shots[-1]['end']
    starts=[s['start']*scale for s in shots]
    previous_dip=-225
    applied=[]
    for i,s in enumerate(shots):
        mid=(s['start']+s['end'])*scale/2
        seg=next(r for r in guide['segments'] if r['start']<=mid<r['end'])
        dip=(i and not locked and seg['transition']=='dip' and
             abs(seg['start']/scale-s['start'])<=3 and s['start']-previous_dip>=225 and
             min(s['cue']-s['start'],s['start']-1-shots[i-1]['cue'])>=5)
        if dip:previous_dip=s['start']
        strength=round(np.clip(45+80*abs(seg['warmth'])-30*seg['saturation']+25*seg['contrast'],20,75))
        s.setdefault('finish',{}).update(color=seg['look'],strength=strength,transition='dip' if dip else 'cut')
        applied.append(dict(frame=s['start'],source_frame=seg['start'],**s['finish']))
    return dict(applied=applied,locked=locked,unmatched=[
        p for p in guide['selected'] if not any(abs(p-a)<=3*scale for a in starts[1:])])


@lru_cache(maxsize=12)
def _load(path,mtime,size):
    key=hashlib.sha256(f'3:{path}:{mtime}:{size}'.encode()).hexdigest()
    cache=HOME/'references'/(key+'.json')
    if cache.exists():return footage.load(cache)
    profile=analyze(path)
    footage.write(cache,profile)
    return profile


def get(key):
    path=dict(guides()).get(key)
    if path is None:raise ValueError('Choose an available local reference')
    stat=path.stat()
    return _load(path,stat.st_mtime_ns,stat.st_size)


def guide_slots(cues,profile):
    """Retain the relative rhythm. Nudge boundaries onto strong local musical accents."""
    n=cues['frames']
    starts=[0]
    for i in profile['selected']:
        frame=round(n*i/profile['frames'])
        nearby=[h for h in cues['attacks'] if abs(h['frame']-frame)<=3 and starts[-1]+18<=h['frame']<=n-18]
        if nearby:frame=max(nearby,key=lambda h:h['strength']-.10*abs(h['frame']-frame))['frame']
        if starts[-1]+18<=frame<=n-18:starts.append(frame)
    if len(starts)==1:return []
    slots=[]
    for a,b in zip(starts,starts[1:]+[n]):
        interior=[h for h in cues['attacks'] if a+6<=h['frame']<b-5]
        hit=max(interior,key=lambda h:h['strength']-abs((h['frame']-a)/(b-a)-.57),default=None)
        slot=dict(start=a,end=b,cue=hit['frame'] if hit else (a+b)//2,cue_type='attack' if hit else 'hold')
        slots.append(slot)
    return slots
