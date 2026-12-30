"""Real-camera transition plates for Director. Keep the unobstructed V1 clip under each V2 composite."""
from pathlib import Path
import subprocess
import json
import cv2
import numpy as np
import cinema_video as video
import footage

W,H=1080,1920


def ease(v):
    t=min(1.,max(0.,v))
    return t*t*(3.-2.*t)


def frames(path):
    # Be explicit on both directions. OpenCV's default decoder may assume BT.601.
    info=json.loads(video.run(['ffprobe','-v','error','-select_streams','v:0','-show_streams','-of','json',path])[0])['streams'][0]
    if ((info['width'],info['height'])!=(W,H) or
            any(info.get(k)!='bt709' for k in ('color_space','color_transfer','color_primaries'))):
        raise ValueError('Expected portrait SDR camera plates')
    cmd=video.FF+['-v','error','-xerror','-i',str(path),'-vf','scale=in_color_matrix=bt709:in_range=tv,format=bgr24',
                  '-an','-threads','1','-f','rawvideo','-']
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as decoder:
        try:
            while True:
                raw=decoder.stdout.read(W*H*3)
                if not raw:break
                yield np.frombuffer(raw,np.uint8).reshape(H,W,3)
            if decoder.wait():raise RuntimeError('Camera decode failed')
        finally:
            if decoder.poll() is None:decoder.terminate()
            decoder.stdout.close()


def encode(dest,source,count):
    cmd=video.FF+['-v','error','-s','1080x1920','-r','30','-pix_fmt','bgr24','-f','rawvideo','-i','-',
         '-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709',
         '-an','-c:v','libx264','-crf','12','-bsf:v','h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1',
         '-preset','veryfast','-threads','2','-g','15',*video.COLOR,'-n',str(dest)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        written=0
        try:
            for frame in source:
                if frame.shape!=(H,W,3) or frame.dtype!=np.uint8:raise ValueError('Wrong composite geometry')
                proc.stdin.write(frame.tobytes())
                written+=1
        finally:proc.stdin.close()
        if proc.wait() or written!=count:raise RuntimeError('Incomplete composite')
    return str(dest)


def push(frame,scale,cx=.5,cy=.5):
    if abs(scale-1)<1e-7:return frame
    h,w=frame.shape[:2]
    matrix=cv2.getRotationMatrix2D((w*cx,h*cy),0,scale)
    return cv2.warpAffine(frame,matrix,(w,h),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)


def track_opening(grays,anchors):
    """Track from the clearest end frame back. Check each feature against the reverse flow."""
    points=np.asarray(anchors,np.float32)
    h,w=grays[-1].shape
    paths=[points.copy()]
    support=[]
    for src,dst in zip(grays[::-1],grays[-2::-1]):
        regions=np.zeros((h,w),np.uint8)
        for x,y in points:cv2.circle(regions,(int(x),int(y)),63,255,-1)
        a=cv2.goodFeaturesToTrack(src,220,.006,4,mask=regions,blockSize=5)
        if a is None:raise ValueError('Tracking lost the opening')
        kw=dict(winSize=(23,23),maxLevel=2)
        b,status,_=cv2.calcOpticalFlowPyrLK(src,dst,a,None,**kw)
        back,ok,_=cv2.calcOpticalFlowPyrLK(dst,src,b,None,**kw)
        valid=(ok.ravel()>0)&(status.ravel()>0)&(np.linalg.norm(back-a,axis=2).ravel()<.75)
        a,b=a[:,0],b[:,0]
        motion=[]
        n=[]
        for p in points:
            good=valid&(np.linalg.norm(a-p,axis=1)<65)
            d=(b-a)[good]
            if len(d)<3:raise ValueError('Sparse corner. Use a clean cut or supply a better anchor.')
            keep=np.linalg.norm(d-np.median(d,axis=0),axis=1)<1.8
            if keep.sum()<3:raise ValueError('Insufficient consistent features on the door')
            motion.append(np.median(d[keep],axis=0))
            n.append(int(keep.sum()))
        if np.max(np.abs(motion))>14:raise ValueError('Unsafe camera jump')
        points=points+np.array(motion)
        paths.append(points.copy())
        support.append(n)
    for quad in paths:
        if not cv2.isContourConvex(quad) or cv2.contourArea(quad)<w*h*.29:
            raise ValueError('Bad opening geometry')
    return np.array(paths[::-1]),support[::-1]


def portal(door,river,quad,progress):
    # The near stone walls move faster than the distant water. Preserve the natural horizon.
    h,w=door.shape[:2]
    aperture=np.zeros((h,w),np.uint8)
    poly=np.array([[0,.047],[.02,.043],[.029,.019],[.057,.017],[.065,0],
                   [.92,0],[.931,.018],[.952,.021],[.96,.055],[1,.057],[1,1],[0,1]],np.float32)
    m=cv2.getPerspectiveTransform(np.array([[0,0],[1,0],[1,1],[0,1]],np.float32),np.float32(quad))
    edge=cv2.perspectiveTransform(poly[None],m)[0]
    cv2.fillPoly(aperture,[np.rint(edge).astype(np.int32)],255,lineType=cv2.LINE_AA)
    aperture=cv2.GaussianBlur(aperture,(0,0),max(.6,w/640))
    # A soft descending reveal prevents double exposure of the rail against the boat.
    phase=ease(progress/.62)
    sweep=np.clip((phase*1.1+.02-np.arange(h,dtype=np.float32)/h)/.22,0,1)
    a=(aperture.astype('float32')/255*(sweep*sweep*(3-2*sweep))[:,None])[:,:,None]
    distance=ease(progress)
    z=.915+.058*distance
    center=np.mean(quad,axis=0)
    matrix=np.float32([[z,0,center[0]-z*w*.5],[0,z,center[1]-z*h*.5]])
    plate=cv2.warpAffine(river,matrix,(w,h),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    merged=np.clip(door*(1.-a)+plate*a,0,255).astype(np.uint8)
    return push(merged,1.2+.16*ease(progress**1.55),.47,.31+.12*ease(progress))


def petals(lamp,flowers,index,*,protect=False):
    # Limit the matte to the airborne flowers and reject bright lamps, people and buildings.
    if not 0<=index<6:raise ValueError('Six contiguous post-cut frames required')
    h,w=flowers.shape[:2]
    hsv=cv2.cvtColor(flowers,cv2.COLOR_BGR2HSV)
    hue,sat,value=cv2.split(hsv)
    mask=(((hue<39)|(hue>147))&(sat>62)&(value>112)).astype('uint8')
    mask[int(.47*h):]=0
    mask[:,:int(.123*w)]=0
    mask[:int(.1*h),int(.74*w):]=0
    count,labels,stats,_=cv2.connectedComponentsWithStats(mask,8)
    valid=(stats[:,4]>3)&(stats[:,4]<w*h*.0012)&(stats[:,3]<h*.046)
    valid[0]=False
    soft=cv2.GaussianBlur(valid[labels].astype('float32'),(0,0),max(.6,w/980))
    y=np.arange(h,dtype='float32')/h
    fall=np.clip((.47-y)/.17,0.,1.)[:,None]
    fade=(.91,.86,.73,.54,.31,.12)[index]
    alpha=(fade*fall*soft)[:,:,None]
    if protect:
        # Keep the real flame, brass and skin in front of the carried particles.
        b,g,r=cv2.split(lamp)
        warm=((r.astype('int16')-b>20)&(r>70))|(g>202)
        zone=cv2.dilate(warm.astype('uint8'),np.ones((9,9),'uint8'))
        transmission=np.clip(1-cv2.GaussianBlur(zone.astype('float32'),(0,0),2.6),0,1)
        transmission[transmission<1.e-6]=0.
        alpha*=transmission[:,:,None]
    return np.clip(lamp*(1-alpha)+flowers*alpha,0,255).astype(np.uint8)

def handles(slot):
    key=slot.get('visual')
    return (20 if key=='river' else 0,6 if key=='petals' else 0)


def select(slot,row,home,index,prepare):
    head,tail=handles(slot)
    x=dict(slot,start=slot['start']-head,end=slot['end']+tail)
    s=prepare(row,x,home,index)
    return dict(s,pre=head,post=tail)


def conform(home,slots,raw,*,measured=False):
    """Conform source handles, then derive two switchable upper-track inserts."""
    if len(raw)!=len(slots):raise ValueError('Incomplete selects')
    shots=[]
    inserts=[]
    export={}
    for i,(x,source) in enumerate(zip(slots,raw)):
        head,tail=(source['pre'],source['post']) if measured else handles(x)
        if measured and (head not in (0,20) or tail not in (0,6) or x.get('visual')):
            raise ValueError('Expected clean selects with measured handles')
        if (source['asset']!=x['asset'] or source['num']!=x['num'] or source['source_time']!=x['camera']
            or source['start']!=x['start']-head or source['end']!=x['end']+tail or source['cue']!=x['cue']
            or Path(source['file']).resolve().parent!=home.resolve() or (head,tail)!=(source['pre'],source['post'])):
            raise ValueError('Staged picture no longer matches the shot')
        n=x['end']-x['start']
        s=dict(source,start=x['start'],end=x['end'])
        for key in ('pts','crop_xy','flow_path','flow_inliers'):
            if key in s:s[key]=s[key][head:head+n]
        if len(s['pts'])!=n or not np.all(np.diff(s['pts'])>0):raise ValueError('Invalid source timestamps')
        amount=x.get('push',0)
        if head or tail or amount:
            if not 0<=amount<=.10:raise ValueError('Push needs a reviewed crop')
            def active():
                for j,pic in enumerate(frames(source['file'])):
                    if head<=j<head+n:yield push(pic,1+amount*ease((j-head)/max(n-1,1)))
            s.update(clean_plate=source['file'],push=amount,file=encode(home/f'sdr-camera-{i+1:02}.mp4',active(),n))
        shots.append(s)
    for i,(x,s) in enumerate(zip(slots,shots)):
        kind=x.get('visual')
        if kind not in ('portal','lamp'):continue
        n=s['end']-s['start']
        if kind=='portal':
            if (i+1>=len(slots) or slots[i+1].get('visual')!='river' or s['num']!=342 or shots[i+1]['num']!=335
                    or n<20 or abs(s['pts'][-1]-3.335)>.03 or x.get('framing')):
                raise ValueError('Door tracking needs a reviewed end frame and incoming river')
            door,river=raw[i]['file'],raw[i+1]['file']
            grays=[cv2.cvtColor(cv2.resize(im,(540,960),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
                   for im in frames(door)][-20:]
            anchors=[[21,144],[476,156],[474,771],[36,777]]
            path,support=track_opening(grays,anchors)
            export['opening']=dict(start=s['end']-20,end=s['end'],camera=342,insert=335,
              points=(path*2).round(3).tolist(),inliers=support,incoming_times=raw[i+1]['pts'][:20])
            def door_frames():
                boat=frames(river)
                for j,d in enumerate(frames(door)):
                    k=j-(n-20)
                    if k<0:yield push(d,1.2,.47,.31)
                    else:yield portal(d,next(boat),path[k]*2,k/19)
            dest=home/'VFX 01 River through stone.mp4'
            plate=encode(dest,door_frames(),n)
        else:
            if i<1 or slots[i-1].get('visual')!='petals' or s['num']!=3 or shots[i-1]['num']!=355 or n<6:
                raise ValueError('Petal carry needs checked flower and lamp shots')
            lamp,flower=raw[i]['file'],raw[i-1]['file']
            export['petals']=dict(start=s['start'],end=s['start']+6,camera=355,
                                    outgoing_times=raw[i-1]['pts'][-6:])
            def lamp_frames():
                from itertools import islice
                extra=islice(frames(flower),len(raw[i-1]['pts'])-6,None)
                for j,d in enumerate(frames(lamp)):
                    yield petals(d,next(extra),j) if j<6 else d
            dest=home/'VFX 02 Falling petals.mp4'
            plate=encode(dest,lamp_frames(),n)
        inserts.append(dict(track='V2',start=s['start'],end=s['end'],file=plate))
        s.update(composite=plate)
    footage.write(home/'composites.json',export)
    return shots,inserts
