"""Source-time motion planning and local music cue analysis for FreeFrame."""
from pathlib import Path
import argparse, json, math, os, subprocess
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
import numpy as np

def decode_sound(path, rate=24000, channels=1, start=0., duration=None):
    cmd=['ffmpeg','-v','error','-nostdin','-threads','1','-ss',str(start),'-i',str(path),'-vn']
    if duration is not None:cmd+=['-t',str(duration)]
    data=subprocess.check_output(cmd+['-ac',str(channels),'-ar',str(rate),'-f','f32le','-'])
    return np.frombuffer(data,dtype='<f4').reshape(-1,channels)

def peaks(x,radius):
    ranked=np.argsort(-x)
    blocked=np.zeros(len(x),bool)
    result=[]
    for i in ranked:
        if not blocked[i] and x[i]>0:
            result.append(int(i))
            blocked[max(0,i-radius):i+radius+1]=True
    return sorted(result)

def pulse(x,hz=100):
    """Test tempo lags and a straight pulse against recurring onsets, then snap locally."""
    if len(x)<hz*2 or np.std(x)<1e-5:return None
    y=x-x.mean()
    def ac(lag):
        a,b=y[lag:],y[:-lag]
        return np.dot(a,b)/max(1e-8,np.linalg.norm(a)*np.linalg.norm(b))
    scores=[(float(ac(i)+.38*ac(2*i)+.15*ac(3*i)),i) for i in range(round(hz*60/182),round(hz*60/68))]
    score,lag=max(scores)
    if score<.1:return None
    candidates=[]
    grid=np.arange(len(x))
    for length in np.arange(lag-1.2,lag+1.21,.05):
        phase=np.arange(int(length))
        mass=np.bincount(np.rint(grid%length).astype(int)%len(phase),weights=x)
        phase0=np.argmax(sum(np.roll(mass,k)*(5-abs(k)) for k in range(-4,5)))
        indices=np.arange(phase0,len(x),length)
        dots=[np.average(x[np.clip(round(i)+np.arange(-4,5),0,len(x)-1)],weights=[1,2,3,4,5,4,3,2,1]) for i in indices]
        candidates.append((np.mean(dots),length,indices))
    _,period,beats=max(candidates,key=lambda c:c[0])
    snap=[]
    for i in beats:
        a,b=max(0,round(i)-5),min(len(x),round(i)+6)
        j=a+int(np.argmax(x[a:b]))
        snap.append(j if x[j]>.25 else min(len(x)-1,round(i)))
    return dict(bpm=round(60*hz/period,2),period=round(period/hz,6),strength=round(score,3),
                beats=[round(i/hz,3) for i in snap])

def analyze(samples,sr=24000,fps=30):
    """10 ms log spectral flux with independent bass/mid/high bands and section novelty."""
    hz=100
    samples=np.asarray(samples).ravel()
    win=round(.05*sr)
    if len(samples)<win:raise ValueError('Audio is too short')
    f=np.fft.rfftfreq(win,1/sr)
    frames=np.lib.stride_tricks.sliding_window_view(np.pad(samples,win//2),win)[::sr//hz]
    bands=[(f>=a)&(f<b) for a,b in [(30,140),(140,600),(600,2800),(2800,10000)]]
    # Keep only reduced spectral bands and onset strengths between chunks.
    flux=[];energy=[];prev=None
    for start in range(0,len(frames),512):
        spec=np.log1p(4*np.abs(np.fft.rfft(frames[start:start+512]*np.hanning(win))))
        delta=np.maximum(np.diff(spec,axis=0,prepend=prev if prev is not None else spec[:1]),0)
        prev=spec[-1:]
        flux.append(np.stack([delta[:,b].mean(axis=1) for b in bands],axis=1))
        energy.append(np.stack([spec[:,b].mean(axis=1) for b in bands],axis=1))
    flux=np.concatenate(flux);energy=np.concatenate(energy)
    flux/=np.maximum(np.percentile(flux,96,axis=0),1e-5)
    raw=flux@np.array([.34,.21,.19,.26])
    sm=np.convolve(raw,[.15,.70,.15],mode='same')
    x=np.maximum(0,sm-.85*np.convolve(np.pad(sm,15,mode='edge'),np.ones(31)/31,mode='valid'))
    x/=max(np.percentile(x,98),1e-4)
    onset=[]
    for i in peaks(x,14):
        if x[i]<.36 or i>=len(samples)/sr*hz:continue
        onset.append(dict(time=i/hz,frame=round(i*fps/hz),strength=round(float(x[i]),3),
                          band=['bass','low mid','mid','high'][flux[i].argmax()]))
    changes=np.zeros(len(x))
    energy/=np.maximum(energy.std(0),1e-4)
    for i in range(70,len(x)-70,3):
        changes[i]=np.linalg.norm(energy[i-70:i].mean(0)-energy[i:i+70].mean(0))
    grid=pulse(x,hz)
    # Group the proposed pulse into bars. Prefer bar starts with recurring low attacks
    # and large timbral changes, while leaving weak estimates open to review.
    phrases=[]
    if grid and len(grid['beats'])>=8:
        ticks=[round(t*hz) for t in grid['beats']]
        rel=changes/max(1e-5,float(changes.max()))
        scores=[float(x[i]+.32*flux[i,0]+.8*max(rel[max(0,i-10):i+11])) for i in ticks]
        offset=max(range(4),key=lambda k:np.mean(scores[k::4]))
        grid['bar_candidates']=grid['beats'][offset::4]
        for i in range(offset,len(scores),4):
            if max(rel[max(0,ticks[i]-20):ticks[i]+21])>=.42:phrases.append(grid['beats'][i])
    return dict(duration=round(len(samples)/sr,6),fps=fps,pulse=grid,phrase_candidates=phrases,
                section_changes=[i/hz for i in peaks(changes,135) if changes[i]>.42*changes.max()],
                attacks=onset)

def schedule(shot,fps=30):
    """Integrated smooth speed curve. Pin one source event to an exact timeline frame."""
    n=shot['end']-shot['start']
    if n<1:raise ValueError('Empty shot')
    knots=np.asarray(shot['speed'],float)
    if knots.ndim!=2 or len(knots)<2 or knots.shape[1]!=2 or knots[0,0]!=0 or knots[-1,0]!=1 or np.any(np.diff(knots[:,0])<=0) or np.min(knots[:,1])<=0:raise ValueError('Invalid speed curve')
    pos=(np.arange(n-1)+.5)/max(n-1,1)
    speed=np.empty(len(pos))
    for (a,v),(b,w) in zip(knots[:-1],knots[1:]):
        mask=(pos>=a)&(pos<b)
        u=(pos[mask]-a)/(b-a)
        speed[mask]=v+(w-v)*(u*u*(3-2*u))
    source=np.r_[0,np.cumsum(speed)/fps]
    cue=shot['cue']-shot['start']
    if not 0<=cue<n:raise ValueError('Cue outside shot')
    source+=shot['source_time']-source[cue]
    if source.min()<0:raise ValueError('Negative source time')
    return source

def closest_frames(timestamps,targets):
    """Choose nearest real presentation time. Preserve order and reject accidental freezes."""
    pts=np.array(timestamps)
    if not len(pts) or np.any(np.diff(pts)<=0):raise ValueError('Invalid source PTS')
    hi=np.clip(np.searchsorted(pts,targets),0,len(pts)-1)
    lo=np.maximum(0,hi-1)
    idx=np.where(np.abs(pts[lo]-targets)<=np.abs(pts[hi]-targets),lo,hi)
    if np.any(np.diff(idx)<=0):raise ValueError('Insufficient unique frames for the requested speed')
    return idx

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='operation',required=True)
    cues=sub.add_parser('cues')
    cues.add_argument('audio',type=Path)
    cues.add_argument('--fps',type=int,default=30)
    cues.add_argument('--out',type=Path)
    renderer=sub.add_parser('render')
    renderer.add_argument('plan',type=Path)
    renderer.add_argument('--out',type=Path,required=True)
    renderer.add_argument('--independent-cuts',action='store_true',
                          help='Start each main shot independently for later exact revisions')
    a=p.parse_args(argv)
    if a.operation=='render':
        from cinema_timeline import render
        return render(json.loads(a.plan.read_text(encoding='utf8')),a.out.resolve(),
                      independent_cuts=a.independent_cuts)
    data=analyze(decode_sound(a.audio)[:,0],fps=a.fps)
    text=json.dumps(data,indent=2)
    if a.out:a.out.write_text(text,encoding='utf8')
    else:print(text)
if __name__=='__main__':main()
