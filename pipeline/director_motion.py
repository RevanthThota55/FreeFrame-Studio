"""Find reviewable motion peaks on original camera timestamps, around a retrieved frame."""
from pathlib import Path
import hashlib
import re

import cv2
import numpy as np

import cinema_video as cv
from director_vision import HOME
import footage

CACHE=HOME/'motion-peaks'


def read_window(row,center,span=1.45):
    w,h,turn=cv.geometry(row)
    pw,ph=(256,144) if w>h else (144,256)
    begin=max(0,center-span)
    path=next((p for p in row['paths'] if Path(p).is_file()),None)
    if path is None:raise ValueError('Camera original offline')
    # Sample at ~15 Hz and retain each decoded presentation timestamp.
    every=max(1,round(row['fps']/15))
    vf=f"select='not(mod(n,{every}))',showinfo=checksum=0,"+turn+f"scale={pw}:{ph}:flags=fast_bilinear,format=bgr24"
    raw,log=cv.run(cv.source_args(dict(row,paths=[path]),begin)+['-t',str(2*span),'-vf',vf,'-fps_mode','passthrough',
                                                        '-threads','1','-f','rawvideo','-'])
    frames=np.frombuffer(raw,np.uint8).reshape(-1,ph,pw,3)
    stamps=np.array([begin+float(t) for t in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:\s*([0-9.eE+-]+)',log)][:len(frames)])
    if len(frames)<5 or len(frames)!=len(stamps) or np.any(np.diff(stamps)<=0):
        raise ValueError('No continuous camera interval around that action')
    return frames,stamps


def measurements(frames):
    """Separate camera drift from local movement. Estimate vertical flow and feature reliability."""
    cv2.setNumThreads(1)
    stats=[]
    prev=None
    last=np.zeros(2)
    for frame in frames:
        y=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
        h,w=y.shape
        p=q=None
        if prev is not None:
            p=cv2.goodFeaturesToTrack(prev,110,.012,5)
            if p is not None:
                q,ok,err=cv2.calcOpticalFlowPyrLK(prev,y,p,None,winSize=(15,15),maxLevel=2)
                keep=(ok.ravel()==1)&(err.ravel()<27)
                p,q=p[keep,0],q[keep,0]
        good=q is not None and len(q)>=8
        if good:
            flow=q-p
            camera=np.median(flow,axis=0)
            local=flow-camera
            residual=np.linalg.norm(local,axis=1)
            movement=np.percentile(residual,80)
            fall=np.mean(np.clip(local[:,1],0,6))
            lift=np.mean(np.clip(-local[:,1],0,6))
            shake=np.linalg.norm(camera-last)
            last=camera
        else:
            movement=fall=lift=0
            shake=4
        hsv=cv2.cvtColor(frame,cv2.COLOR_BGR2HSV)
        warm=(hsv[:,:,0]<=37)&(hsv[:,:,1]>56)&(hsv[:,:,2]>130)
        # Small separated yellow objects help locate showers of flowers. They are only a cue.
        blobs=cv2.connectedComponentsWithStats(warm.astype('uint8'),8)[2][1:,-1]
        flecks=int(((blobs>=2)&(blobs<=48)).sum())
        stats.append([float(cv2.Laplacian(y,cv2.CV_32F).var()),float(np.mean(y>=250)),float(shake),
                      float(movement),float(fall),float(lift),flecks,float(warm[:h//2].mean()),int(good),float(y.mean())])
        prev=y
    return np.asarray(stats)


def unit(x):
    lo,hi=np.percentile(x,[10,90])
    return np.clip((x-lo)/max(1e-4,hi-lo),0,1)


def rank(stats,pts,center,query,lo,hi,drive=None):
    detail,clip,jolt,action,fall,lift,specks,high,good,light=stats.T
    # Rank sustained movement. Single-frame jolts and unstable neighbours lose credit.
    sharp=unit(np.log1p(detail))
    shake=np.minimum(jolt/4,1)
    movement=unit(action)
    q=query.lower()
    kind='Steady detail'
    target=1-movement
    if re.search(r'petal|flower|confetti|bloom',q):
        kind='Falling detail'
        target=.52*unit(specks)+.30*unit(fall)+.18*movement
    elif re.search(r'lift|rais|above|overhead|flame|lamp',q):
        kind='Upward gesture'
        target=.55*unit(high)+.35*unit(lift)+.10*movement
    elif re.search(r'sunlight|sunrise|golden|sunlit',q):
        kind='Light on the ridge'
        target=.55*unit(high)+.25*unit(light)+.2*sharp
    elif re.search(r'rush|turn|walk|wave|crash|rid(er|ing)|wind|action|run|jump|splash',q):
        kind='Subject movement'
        target=movement
    elif drive is not None:
        kind='Reference motion'
        target=1-np.abs(movement-min(1,drive/9))
    raw=.49*target+.17*sharp+.15*good-.24*shake-.38*np.minimum(1,clip*7)
    score=np.convolve(raw,[.16,.23,.22,.23,.16],mode='same')-.20*np.minimum(abs(pts-center),1.5)
    valid=np.flatnonzero((pts>=lo)&(pts<=hi)&(pts>=pts[0]+.12)&(pts<=pts[-1]-.12))
    if len(valid)==0:raise ValueError('Not enough camera handles around this frame')
    result=[]
    for i in valid[np.argsort(-score[valid])]:
        if any(abs(pts[i]-r['at'])<.38 for r in result):continue
        neighbours=slice(i-2,i+3)
        result.append(dict(at=round(float(pts[i]),6),kind=kind,detail=round(float(detail[i]),1),
            stability=round(float(1-shake[neighbours].mean()),3),motion=round(float(action[neighbours].mean()),2),
            clipped=round(float(clip[i]*100),3),tracked=bool(good[neighbours].mean()>=.6),frame=int(i)))
        if len(result)==3:break
    return result


def find(row,slot,center,query,lo,hi,drive=None):
    key=hashlib.sha256(repr((3,row['id'],row['turn'],center,query,lo,hi,drive)).encode()).hexdigest()
    folder=CACHE/key
    meta=folder/'cues.json'
    if meta.is_file():
        info=footage.load(meta)
        if all((folder/f"{v['frame']}.jpg").is_file() for v in info['choices']):return info
    frames,pts=read_window(row,center)
    options=rank(measurements(frames),pts,center,query,lo,hi,drive)
    folder.mkdir(parents=True,exist_ok=True)
    for choice in options:
        photo=folder/f"{choice['frame']}.jpg"
        photo.write_bytes(cv2.imencode('.jpg',frames[choice['frame']])[1].tobytes())
        choice['image']='/media/'+photo.relative_to(footage.ROOT).as_posix()
    info=dict(choices=options,samples=len(frames),start=round(float(pts[0]),4),end=round(float(pts[-1]),4))
    footage.write(meta,info)
    return info
