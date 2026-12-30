"""Small tracked foreground holdouts and rendered 3D layers for a locked Director cut."""
from pathlib import Path
import subprocess
import shutil
import json
import hashlib
import cv2
import numpy as np
import director_review as review
import director_cinematic as fx
import footage


def track(frames,region):
    """Robust screen translation on a reviewed distant patch, with forward/backward checks."""
    h,w=frames.shape[1:3]
    x,y,u,v=region
    if not 0<=x<u<=1 or not 0<=y<v<=1:raise ValueError('Tracking region outside picture')
    gray=[cv2.cvtColor(f,cv2.COLOR_BGR2GRAY) for f in frames]
    mask=np.zeros((h,w),np.uint8)
    mask[int(y*h):int(v*h),int(x*w):int(u*w)]=255
    anchor=cv2.goodFeaturesToTrack(gray[0],120,.006,4,mask=mask,blockSize=5)
    if anchor is None or len(anchor)<4:raise ValueError('Choose a more detailed background')
    offsets=[[0.,0.]]
    samples=[]
    kw=dict(winSize=(21,21),maxLevel=3)
    for j,picture in enumerate(gray[1:],1):
        for ref in dict.fromkeys([0,j-1]):
            key=gray[ref]
            seeds=anchor if not ref else cv2.goodFeaturesToTrack(key,120,.006,4,mask=mask,blockSize=5)
            if seeds is None:continue
            b,ok,_=cv2.calcOpticalFlowPyrLK(key,picture,seeds,None,**kw)
            a,back,_=cv2.calcOpticalFlowPyrLK(picture,key,b,None,**kw)
            valid=(ok.ravel()>0)&(back.ravel()>0)&(np.linalg.norm(seeds-a,axis=2).ravel()<.85)
            flow=(b-seeds)[valid,0]
            if len(flow)<4:continue
            inliers=flow[np.linalg.norm(flow-np.median(flow,axis=0),axis=1)<2.6]
            if len(inliers)<max(4,.35*len(flow)):continue
            delta=offsets[ref]+np.median(inliers,axis=0)*[1080/w,1920/h]
            if np.linalg.norm(delta-offsets[-1])<42:break
        else:raise ValueError('Camera motion ambiguous at frame '+str(j))
        offsets.append(delta.round(3).tolist())
        samples.append(len(inliers))
    return offsets,samples


def identity(slot):
    fields=('asset','camera','start','end','cue','speed','framing','finish','interpolated')
    data={k:slot.get(k) for k in fields}
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()


def solve(work,slots,shots,profile):
    work=Path(work)
    data=dict(groups=profile['groups'],shots=[])
    cursor=1
    for target in profile['plates']:
        i=target['index']
        s=slots[i]
        if target['identity']!=identity(s):raise ValueError('Recheck framing and timing before reusing this track')
        frames=review.decode(shots[i]['file'],540,960)
        if len(frames)!=s['end']-s['start']:raise ValueError('Invalid camera duration')
        path,support=track(frames,target['region'])
        print(i+1,'camera shift',path[-1],'minimum support',min(support),flush=True)
        tilt=target.get('offset',0)
        data['shots'].append(dict(index=i,identity=identity(s),frame=cursor,name=s['name'],support=support,
             region=target['region'],track=[[x,round(y+tilt,3)] for x,y in path],offset=tilt,sky=target.get('sky',True)))
        cursor+=len(path)
    if len({s['index'] for s in data['shots']})!=len(data['shots']):raise ValueError('Repeated plate')
    f=1
    for g in data['groups']:
        if g['frame']!=f or g['length']<1:raise ValueError('Incorrect animation span')
        f+=g['length']
    if f!=cursor:raise ValueError('Animation must cover every tracked frame')
    work.mkdir(parents=True,exist_ok=False)
    footage.write(work/'camera.json',data)
    return data


def animate(work,blender):
    work=Path(work).resolve()
    if any((work/n).exists() for n in ('Flight.blend','projected.json')):raise FileExistsError(work)
    if not Path(blender).is_file():raise FileNotFoundError(blender)
    run=[str(blender),'--background','--factory-startup','--disable-autoexec','-t','1',
         '--python-exit-code','1','--python',str(Path(__file__).with_name('director_flight.py').resolve()),'--',str(work)]
    kw={}
    if hasattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS'):
        kw['creationflags']=subprocess.BELOW_NORMAL_PRIORITY_CLASS|subprocess.CREATE_NO_WINDOW
    subprocess.run(run,check=True,timeout=220,**kw)
    if not (work/'Flight.blend').is_file():raise ValueError('Blender project missing')


def holdout(frame):
    """Select only continuous light sky, eroding the sky at hair, fingers and grass."""
    h,w=frame.shape[:2]
    small=cv2.resize(frame,(w//2,h//2),interpolation=cv2.INTER_AREA)
    b,g,r=cv2.split(small)
    luminance=cv2.cvtColor(small,cv2.COLOR_BGR2GRAY)
    bright=(luminance>133)&(r>114)&(b>123)&(g>130)&(np.maximum(b,r).astype(float)-np.minimum(b,r)<60)
    clean=cv2.morphologyEx(bright.astype('uint8'),cv2.MORPH_OPEN,np.ones((5,5),'uint8'))
    count,labels,stats,_=cv2.connectedComponentsWithStats(clean,8)
    visible=(stats[:,cv2.CC_STAT_TOP]<.06*len(clean))&(stats[:,cv2.CC_STAT_AREA]>.018*clean.size)
    visible[0]=False
    sky=cv2.erode(visible[labels].astype('uint8'),np.ones((3,3),'uint8'))
    if not .075<sky.mean()<.73:raise ValueError('An editor needs to check this sky')
    alpha=cv2.resize(sky.astype('float32'),(w,h))
    result=cv2.GaussianBlur(alpha,(0,0),.85)
    result[result>1.-1.e-6]=1.
    result[result<1.e-6]=0.
    return result


def silhouette(samples,shape):
    h,w=shape
    mask=np.zeros((h,w),np.float32)
    # Average shutter samples in linear coverage. Each bird is rendered only in its local bounds.
    for moment in samples:
        single=np.zeros((h,w),np.float32)
        for model in moment:
            shapes=[np.array(poly,dtype=np.float32)*[w/1080,h/1920] for poly in model['polygons']]
            pts=np.concatenate(shapes)
            x,y=np.maximum(0,np.floor(pts.min(axis=0)-3).astype(int))
            u,v=np.minimum([w,h],np.ceil(pts.max(axis=0)+3).astype(int))
            if x>=u or y>=v:continue
            k=3
            patch=np.zeros(((v-y)*k,(u-x)*k),np.uint8)
            for j,p in enumerate(shapes):
                q=np.rint((p-[x,y])*k).astype(np.int32)
                if len(p)==64:q=cv2.convexHull(q)
                cv2.fillPoly(patch,[q],255,cv2.LINE_AA)
            d=model['depth']
            fill=np.clip(.96-.012*d,.46,.93)
            a=cv2.resize(patch,(u-x,v-y),interpolation=cv2.INTER_AREA).astype('float32')*(fill/255)
            a=cv2.GaussianBlur(a,(0,0),max(.42,w/1700))
            single[y:v,x:u]=np.maximum(single[y:v,x:u],a)
        mask+=single/len(samples)
    return mask


def composite(frame,samples,sky=True):
    shape=frame.shape[:2]
    opacity=silhouette(samples,shape)
    raw=float(opacity.sum())
    if sky:opacity*=holdout(frame)
    tint=np.uint8([52,42,33] if sky else [39,47,63])
    visible=float(opacity.sum())
    if not visible:return frame,opacity,tint,[round(raw,1),0.]
    merged=frame.copy()
    x,y,w,h=cv2.boundingRect((opacity>0).astype('uint8'))
    a=opacity[y:y+h,x:x+w,None]
    region=merged[y:y+h,x:x+w]
    region[:]=np.rint(region*(1-a)+tint*a).astype('uint8')
    return merged,opacity,tint,[round(raw,1),round(visible,1)]


def apply(home,slots,shots,profile,fxmap):
    """A separate render for each plate. Preserve the incoming grade and any previous V2 layer."""
    work=home/'Flight'
    camera=solve(work,slots,shots,profile)
    animate(work,shutil.which('blender') or 'D:/Blender/blender.exe')
    data=footage.load(work/'projected.json')
    if len(data)!=sum(len(s['track']) for s in camera['shots']):raise ValueError('Missing projection')
    layers=[]
    for s in camera['shots']:
        i=s['index']
        sh=shots[i]
        count=sh['end']-sh['start']
        target=work/f'Layer-{i+1:02}'
        target.mkdir()
        underlying=sh.get('composite',sh['file'])
        audit=[]
        def frames():
            for j,picture in enumerate(fx.frames(underlying)):
                image,a,color,stats=composite(picture,data[s['frame']-1+j],s['sky'])
                audit.append(stats)
                rgba=np.zeros((*a.shape,4),np.uint8)
                rgba[:,:,3]=np.rint(a*255)
                rgba[a>0,:3]=color
                if not cv2.imwrite(str(target/f'Flight-{j+1:04}.png'),rgba,[cv2.IMWRITE_PNG_COMPRESSION,2]):
                    raise IOError('Cannot save alpha pass')
                yield image
        dest=home/f'VFX {i+1:02} Flight.mp4'
        plate=fx.encode(dest,frames(),count)
        if max(a[1] for a in audit)<30:raise ValueError('No visible layer on this shot')
        entry=dict(shot=i+1,frame=s['frame'],count=count,start=sh['start'],end=sh['end'],
            camera=Path(underlying).name,base=Path(sh['file']).name,alpha=target.name+'/Flight-0001.png',
            composite=dest.name,coverage=audit,support=min(s['support']))
        layers.append(entry)
        fxmap[i]=dict(kind='flight',under=fxmap.get(i),first=s['frame'],support=entry['support'])
        sh.update(composite=plate)
        print('VFX',i+1,'frames',count,'track points',entry['support'],flush=True)
    footage.write(work/'layers.json',layers)
    footage.write(work/'profile.json',profile)
    return [dict(track='V2',start=s['start'],end=s['end'],file=s['composite']) for s in shots if s.get('composite')]
