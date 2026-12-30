"""Measure incoming and outgoing motion, practical lights and music before choosing edits."""
from itertools import combinations
import cv2
import numpy as np
import director_review as review
import director_cinematic as fx


def relative(y):
    lo,hi=np.percentile(y,[12,88])
    return np.clip((y-lo)/max(.00001,hi-lo),0,1)


def pulse(samples,slots):
    """24 kHz mono. The edit grid stays immutable. Accents are measured independently."""
    signal=np.asarray(samples,dtype=float).reshape(-1)
    if len(signal)!=slots[-1]['end']*800:raise ValueError('Wrong duration or sample rate')
    frames=signal.reshape(-1,800)
    bins=abs(np.fft.rfft(frames*np.hanning(800),axis=1))
    flux=np.maximum(0,np.diff(bins,axis=0,prepend=np.zeros_like(bins[:1]))).mean(axis=1)
    def span(s):return frames[s['start']:s['end']]
    db=np.array([10*np.log10(np.mean(span(s)**2)+1e-10) for s in slots])
    hits=np.array([max(flux[max(0,s['start']-1):s['start']+4]) for s in slots])
    attacks=relative(hits)
    strength=.57*attacks+.43*relative(db)
    out=[]
    for i,s in enumerate(slots):
        if not i or s.get('downbeat') or i-first==4:first=i
        delta=db[i]-np.mean(db[max(0,i-3):i]) if i else 0.
        trend='drop' if delta<-2 else 'lift' if delta>2 else 'build' if i>=2 and np.all(np.diff(db[i-2:i+1])>.25) else 'level'
        out.append(dict(frame=s['start'],db=round(float(db[i]),2),attack=round(float(attacks[i]),3),
                        phrase=first+1,trend=trend,strength=round(float(strength[i]),3)))
    return out


def critique(direction,options,report):
    """Keep observable cues separate from an editor's interpretation of the music."""
    music=direction['music']
    arc=[]
    for first in dict.fromkeys(s['phrase'] for s in music):
        group=[x for x in music if x['phrase']==first]
        energy=float(np.mean([x['strength'] for x in group]))
        motion=float(np.mean([s['travel'] for s in direction['shots'][first-1:first-1+len(group)]]))
        feel='drive' if energy>=.56 else 'release' if energy<.28 else 'hold'
        if any(x['trend']=='build' for x in group):feel='build'
        arc.append(dict(beat=first,frame=group[0]['frame'],beats=len(group),energy=round(energy,3),
                        motion=round(motion,3),suggestion=feel,strongest=max(group,key=lambda x:x['strength'])['frame']))
    edits=[]
    if options:
        for i,j in enumerate(options['order']):
            if i!=j:edits.append(dict(beat=i+1,was=options['original'][i],now=options['chosen'][i]))
    return dict(phrases=arc,changes=edits,candidates=len(options['candidates']) if options else 1,
        matches=[music[i+1]['frame'] for i,j in enumerate(direction['joins']) if j['type']=='motion match'],
        inspect=[dict(frame=music[i+1]['frame'],reason=j['type']) for i,j in enumerate(direction['joins'])
                 if j['type'] in ('reversal','light contrast')],
        frame_review=[dict(shot=r['name'],notes=r['notes']) for r in report['checks'] if r['notes']],
        skipped=direction['skipped'])


def opening(image):
    """Find a large bright, enclosed quadrilateral. Require a dark lintel and two jambs."""
    g=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
    h,w=g.shape
    if np.median(g[:h//10])>95 or np.median(g[h//4:h//2,w//3:2*w//3])<155:return None
    threshold=(np.median(g[:h//10])*.59+np.median(g[h//4:h//2,w//3:2*w//3])*.41)
    k=max(3,w//36)
    mask=cv2.morphologyEx((g>threshold).astype('uint8'),cv2.MORPH_CLOSE,np.ones((k,k),'uint8'))
    contours=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]
    if not contours:return None
    c=max(contours,key=cv2.contourArea)
    hull=cv2.convexHull(c)
    q=cv2.approxPolyDP(hull,.067*w,True).reshape(-1,2)
    if len(q)!=4 or not .32<cv2.contourArea(c)/(w*h)<.8:return None
    tl,tr=sorted(sorted(q.tolist(),key=lambda a:a[1])[:2])
    bl,br=sorted(sorted(q.tolist(),key=lambda a:a[1])[2:])
    if (min(tl[1],tr[1])<.075*h or max(tl[1],tr[1])>.33*h or min(bl[1],br[1])<.63*h
        or min(tl[0],bl[0])<.015*w or max(tr[0],br[0])>.97*w or tr[0]-tl[0]<.56*w
        or max(abs(tl[0]-bl[0]),abs(tr[0]-br[0]))>.12*w):return None
    # Fit the bright-to-stone edges. The bottom step often belongs to the foreground.
    def line(a,b,lo,hi):
        xs=np.arange(round(lo),round(hi))
        coords=[]
        for x in xs:
            t=a+(b-a)*(x-lo)/(hi-lo)
            j=max(2,int(t-.066*w))
            end=min(w-2,int(t+.066*w))
            if j>=end:continue
            diff=np.abs(g[x,j+2:end+2].astype(float)-g[x,j-2:end-2])
            if diff.max()>43:coords.append((x,j+diff.argmax()))
        if len(coords)<len(xs)*.25:return None
        y,x=np.transpose(coords)
        slope,offset=np.polyfit(y,x,1)
        good=np.abs(x-(y*slope+offset))<.024*w
        if good.sum()<len(xs)*.22:return None
        return np.polyfit(y[good],x[good],1)
    left=line(tl[0],bl[0],tl[1],bl[1])
    right=line(tr[0],br[0],tr[1],br[1])
    if left is None or right is None:return None
    ys=[]
    for u in (.27,.7):
        top=g[:int(.34*h),int((u-.06)*w):int((u+.06)*w)].astype(float).mean(axis=1)
        if np.diff(top).max()<30:return None
        ys.append(np.diff(top).argmax()+1)
    dy=(ys[1]-ys[0])/.43
    base=ys[0]-.27*dy
    if abs(dy)>.09*h:return None
    bottom=round(min(bl[1],br[1])-.085*h)
    points=[]
    for edge,y,offset in ((left,base,1),(right,base+dy,-1),(right,bottom,-1),(left,bottom,1)):
        x=float(np.polyval(edge,y))
        points.append([round(x+offset),round(y)])
    if min(p[0] for p in points)<1 or max(p[0] for p in points)>=w-1:return None
    return points


def flow(a,b):
    v=cv2.calcOpticalFlowFarneback(a,b,None,.5,3,17,3,5,1.2,0)/2.
    edges=cv2.magnitude(cv2.Sobel(a,cv2.CV_32F,1,0),cv2.Sobel(a,cv2.CV_32F,0,1))>34
    if edges.mean()<.015:return [0.,0.,0.]
    moving=v[edges]
    return [round(float(x),3) for x in (*np.median(moving,axis=0),np.percentile(np.linalg.norm(moving,axis=1),70))]


def highlights(frame):
    hue,sat,val=cv2.split(cv2.cvtColor(frame,cv2.COLOR_BGR2HSV))
    hot=(hue<38)&(sat>48)&(val>190)
    area=((hue<39)|(hue>147))&(sat>65)&(val>117)
    area=area[:int(.46*len(area)),int(.13*area.shape[1]):].astype('uint8')
    components=cv2.connectedComponentsWithStats(area,8)[2][1:]
    count=int(((components[:,4]>=1)&(components[:,4]<35)&(components[:,3]<11)).sum())
    return count,float(hot.mean()),float((val>248).mean())


def measure(spec):
    frames=review.decode(spec['file'])
    if len(frames)!=len(spec['pts']):raise ValueError('Camera select changed length')
    active=frames[spec.get('pre',0):len(frames)-spec.get('post',0)]
    if len(active)<5:raise ValueError('Need five frames per select')
    gray=np.array([cv2.cvtColor(f,cv2.COLOR_BGR2GRAY) for f in active])
    lights=np.array([highlights(f) for f in active[::3]])
    begin,end=flow(gray[0],gray[2]),flow(gray[-3],gray[-1])
    luma=np.median(gray,axis=(1,2))
    # Reject static flecks. The carried particles have to move within the upper frame.
    change=np.abs(np.diff(gray[:,:140].astype(float),axis=0))
    d=dict(incoming=begin,outgoing=end,travel=round((begin[2]+end[2])/2,3),
           brightness=int(np.median(luma)),swing=round(float(np.ptp(luma)),2),
           flecks=int(np.median(lights[:,0])),sparkle=round(float((change>35).mean()),4),
           warm=round(float(np.median(lights[:,1])),4),clip=round(float(np.median(lights[:,2])),4),
           first=active[0].mean(axis=(0,1)).round(1).tolist(),last=active[-1].mean(axis=(0,1)).round(1).tolist())
    if np.median(gray[-1,:32])<95 and np.median(gray[-1,80:160,60:120])>155:
        picture=review.decode(spec['file'],540,960)[len(frames)-spec.get('post',0)-1]
        d['opening']=opening(picture)
    return d


def join(left,right):
    a,b=np.array(left['outgoing']),np.array(right['incoming'])
    confidence=min(1.,np.linalg.norm(a[:2])/.48,np.linalg.norm(b[:2])/.48)
    align=float(a[:2]@b[:2])/max(.0001,np.linalg.norm(a[:2])*np.linalg.norm(b[:2]))
    shift=np.linalg.norm(np.subtract(left['last'],right['first']))/255.
    pace=abs(np.log((.4+a[2])/(.4+b[2])))
    score=.5+.36*confidence*align-.15*min(1.,pace)-.20*min(1.,shift)
    return dict(score=round(float(score),4),alignment=round(float(align*confidence),3),
                light_change=round(float(shift),3),type='motion match' if confidence*align>.55 else
                'reversal' if confidence*align<-.55 else 'light contrast' if shift>.55 else 'cut')


def compare(slots,scans,music,groups):
    """Only explicitly interchangeable equal-length beats move. Preserve all chosen takes."""
    order=list(range(len(slots)))
    def score(o):
        return round(sum(join(scans[a],scans[b])['score'] for a,b in zip(o,o[1:]))+
                     sum(.26*music[i]['strength']*min(1.,scans[j]['travel']/2.4) for i,j in enumerate(o)),5)
    tries=[dict(order=order,score=score(order))]
    used=set()
    for group in groups:
        if (len(group)!=len(set(group)) or used.intersection(group) or
            any(i<=0 or i>=len(order)-1 for i in group)):raise ValueError('Use distinct interior shots')
        used.update(group)
        for a,b in combinations(group,2):
            if (slots[a]['end']-slots[a]['start'])!=(slots[b]['end']-slots[b]['start']):continue
            option=order.copy()
            option[a],option[b]=option[b],option[a]
            if any(slots[x]['asset']==slots[y]['asset'] for x,y in zip(option,option[1:])):continue
            tries.append(dict(order=option,score=score(option)))
        best=max(tries,key=lambda o:o['score'])
        if best['score']>score(order)+.045:order=best['order']
    return order,tries
