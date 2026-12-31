"""09. Roll cut edges around real action cues. Never guess a person's feelings."""
import cv2
import numpy as np

import director_finish as finish
import director_moments as moments
import director_motion as motion
import director_studio as studio
import director_vision as vision
from opener_plus import _gesture


def _turn(samples):
    """Look for a sustained change in face angle, rejecting cuts and competing faces."""
    run=[]
    for time,faces in samples:
        if faces is None or len(faces)!=1:
            run=[]
            continue
        f=faces[0]
        origin=f[:2]+f[2:4]/2
        axis=f[6:8]-f[4:6]
        span=np.linalg.norm(axis)
        if f[2]<20 or span<.17*f[2] or f[14]<.78:
            run=[]
            continue
        if run:
            t,center,width,_,_=run[-1]
            if time-t>.12 or np.linalg.norm(origin-center)>.45*width or not .68<f[2]/width<1.47:
                run=[]
        # The nose moves across the line between the eyes when a head turns.
        # Normalise by face width and project on the eye line to discount zoom and roll.
        offset=float((f[8:10]-(f[4:6]+f[6:8])/2)@axis/(span*f[2]))
        run.append((time,origin,f[2],offset,span/f[2]))
        if len(run)>=6:
            # A profile turning towards the camera can also reveal the far eye.
            # Require two stable observations on both sides of that change.
            past,now=run[-6:-4],run[-2:]
            a,b=[np.array([r[3:] for r in group]) for group in (past,now)]
            nose,eyes=np.abs(a.mean(axis=0)-b.mean(axis=0))
            if (nose>=.085 or (nose>=.04 and eyes>=.16)) and max(np.ptp(a[:,0]),np.ptp(b[:,0]))<.06:
                return round(float(run[-3][0]),5)
    return None


def _head_turn(frames,pts):
    if not vision.MODEL.is_file():
        return None
    try:
        net=vision.Faces().net
        h,w=frames.shape[1:3]
        net.setInputSize((w,h))
        return _turn((t,net.detect(im)[1]) for im,t in zip(frames,pts))
    except cv2.error:
        return None  # Motion is still useful without the optional face signal.


def observe(frames,pts,at):
    """Brief three-part motion trace. Only aggregate evidence leaves this function."""
    if len(pts)<8 or len(frames)!=len(pts) or np.any(np.diff(pts)>.12) or np.any(np.diff(pts)<=0):
        raise ValueError('Too few consecutive camera samples')
    stats=motion.measurements(frames)
    light=stats[:,9]
    if np.max(abs(np.diff(light)))>32 or np.median(light)<15 or np.median(stats[:,1])>.20:
        raise ValueError('Light changes or clipping obscure the movement')
    turn=_head_turn(frames,pts)
    gray=[cv2.cvtColor(im,cv2.COLOR_BGR2GRAY) for im in frames]
    samples=[]
    for i in range(1,len(pts)-1):
        if not stats[i,8] or stats[i,2]>3:
            continue
        score=_gesture(*gray[i-1:i+2])
        if score is not None:
            samples.append((pts[i],score))
    result=dict(turn=turn,samples=len(samples),rise=0.,settle=0.,quiet=False,early=False)
    if len(samples)<6 or len(samples)<.4*len(pts):
        if turn is not None:
            return result
        raise ValueError('Too few reliable points after camera motion')
    times,values=np.asarray(samples).T
    peak_window=np.abs(times-at)<=.32
    if not np.any(peak_window):
        raise ValueError('No usable movement around the action')
    # Keep a rise or fall only if it spans several pictures. A one-frame spike
    # and a smooth camera pan alone should never request extra time.
    levels=np.convolve(np.pad(values,1,mode='edge'),np.ones(3)/3,mode='valid')
    peak=int(np.argmax(np.where(peak_window,levels,-1)))
    time=times[peak]
    result.update(peak=round(float(levels[peak]),3),peak_time=round(float(time),5))
    # Smoothing can spread one impulse across several scores, especially at a
    # boundary. Require two real observations close to the proposed peak.
    nearby=(abs(times-time)<=.12) & (values>=levels[peak]/2)
    if levels[peak]>=.28 and np.count_nonzero(nearby)<2:
        return result
    result['early']=bool(levels[peak]>=.65 and time-pts[0]<.25)
    for name,side in [('rise',times<time-.12),('settle',times>time+.12)]:
        if side.sum()>=2:
            delta=levels[peak]-np.median(levels[side])
            result[name]=round(float(max(0,delta)),3)
    # A steady shot still needs visible life. Reject a run of identical pictures.
    moving=sum(cv2.mean(cv2.absdiff(a,b))[0]>.35 for a,b in zip(gray,gray[1:]))
    if np.quantile(levels,.85)<.15 and np.median(stats[:,2])<.65 and moving>=len(gray)//2:
        # A steady pan may have no residual subject motion. It is still a moving view.
        travel=[cv2.phaseCorrelate(a.astype('f'),b.astype('f')) for a,b in zip(gray,gray[1:])]
        stable=[np.linalg.norm(shift) for shift,confidence in travel if confidence>.15]
        result['quiet']=bool(len(stable)>=len(gray)//2 and np.median(stable)<1.2)
    return result


def _schedule(shot,row):
    lo,hi,speed=studio.bounds(row,shot)
    if not lo-.00001<=shot['camera']<=hi+.00001 or speed!=shot['speed']:
        raise ValueError('Insufficient footage around the action')
    curve=finish.curve(shot,row,speed)
    goal=moments._schedule(shot,curve,shot['camera'],row['fps']<34)
    return lo,hi,goal


def _inspect(shot,row,goal):
    # At ~15 samples/s, inspect at most 2.3 s of original footage, upright
    # and inside the selected field of view. Exclude action outside this shot.
    at=shot['camera']
    span=min(1.15,max(at-goal[0],goal[-1]-at)+.16)
    frames,pts=motion.read_window(row,at,span)
    seen=(pts>=goal[0]) & (pts<=goal[-1])
    return observe(moments._crop(frames[seen],shot),pts[seen],at)


def _proposal(left,right,mode):
    if mode=='anticipate':
        if right.get('turn') is not None:
            return -14,'Give the visible head turn a longer approach'
        if right['early']:
            return -15,'Show more of the approach to an early movement peak'
        if right['rise']>=.28:
            return -round(7+8*right['rise']),'Enter earlier as local movement builds'
    else:
        if left.get('turn') is not None:
            return 15,'Stay with the face after the head turns'
        if left['settle']>=.28:
            return round(7+8*left['settle']),'Let the movement settle before cutting'
        if left['quiet'] and not right['quiet'] and not right['early']:
            return 10,'Hold the quiet view before the next movement'
        if right['quiet'] and not left['quiet']:
            return -10,'Give the incoming quiet view more time'
    return 0,'Keep the planned edge. No clear reason to move it'


def _locked(shot,cut):
    return (cut.get('grid') or cut.get('locked') or moments.layered(shot,cut)
            or 'music_beat' in shot or (shot.get('evidence') or {}).get('method')=='Manual cue'
            or any(shot.get(k) for k in ('locked','moment_locked','pacing_locked','timing_locked')))


def _check_edge(shot,row,clock,signal):
    lo,hi,goal=_schedule(shot,row)
    event=signal.get('turn')
    if event is None and max(signal['rise'],signal['settle'])>=.28:
        event=signal.get('peak_time')
    if event is not None and not goal[0]<=event<=goal[-1]:
        raise ValueError('Would trim visible movement')
    error,selected=moments._check(clock,goal,shot.get('camera_window',(0,row['duration'])),cue=shot['camera'])
    if selected!=signal['native_cue']:
        raise ValueError('Would select a different camera frame at the cue')
    shot.update(minimum=lo,maximum=hi)
    return error


def _roll(pair,shift,signals,clocks,assets,original):
    left,right=pair
    old=left['end']
    # Leave room on both sides of both action marks. Never drain a short
    # middle shot by donating its head and tail to separate neighbours.
    donor=0 if shift<0 else 1
    minimum=max(18,round(original[donor]*.67))
    for n in range(abs(shift),4,-1):
        new=old+(-n if shift<0 else n)
        if new-left['cue']<7 or right['cue']-new<6:
            continue
        proposal=[dict(left,end=new),dict(right,start=new)]
        if proposal[donor]['end']-proposal[donor]['start']<minimum:
            continue
        try:
            errors=[_check_edge(s,assets[s['asset']],clock,signal)
                    for s,clock,signal in zip(proposal,clocks,signals)]
        except ValueError:
            continue
        return proposal, max(errors)
    return None,None


def refine(cut,assets,mode):
    """Review the current draft once. Preserve every source, camera cue and cue frame."""
    if mode not in ('anticipate','linger'):
        raise ValueError('Unknown pacing direction')
    shots=cut['shots']
    if not shots or shots[0]['start']!=0 or any(
            not s['start']<=s['cue']<s['end'] or (i and s['start']!=shots[i-1]['end'])
            for i,s in enumerate(shots)):
        raise ValueError('Pacing needs contiguous shots and action markers')
    previous=cut.get('pacing_report')
    if previous and previous['mode']==mode:
        return previous
    # An edit after a pacing pass invalidates the analysis. Keep previously
    # changed edges fixed so later checks do not keep shortening their neighbours.
    baseline=cut.setdefault('pacing_edges',[s['start'] for s in shots]+[shots[-1]['end']])
    lengths=np.diff(baseline)
    records=[]
    clocks={}
    for i,s in enumerate(shots):
        info=dict(before=s['end']-s['start'],camera=s['camera'],cue=s['cue'])
        records.append(info)
        if _locked(s,cut):
            info.update(status='protected',reason='Kept a locked, manual, layered or beat-timed shot.')
            continue
        try:
            row=assets[s['asset']]
            if row['id']!=s['asset']:raise ValueError('Recording mismatch')
            _,_,goal=_schedule(s,row)
            clock=moments._clock(row,goal[0]-.8,goal[-1]+.8)
            _,native=moments._check(clock,goal,s.get('camera_window',(0,row['duration'])),cue=s['camera'])
            signal=_inspect(s,row,goal)
            signal=dict(signal,native_cue=native)
            clocks[i]=clock
            reason=('Visible head turn.' if signal['turn'] is not None else
                    'Quiet, moving view.' if signal['quiet'] else 'Checked movement around the action.')
            info.update(status='kept',reason=reason,signal=signal)
        except (ImportError,OSError,RuntimeError,ValueError,KeyError,IndexError,cv2.error) as exc:
            info.update(status='unavailable',reason=str(exc) if type(exc) is ValueError
                        else 'Could not inspect the camera footage.')
    edges=[]
    for i in range(len(shots)-1):
        old=shots[i]['end']
        edge=dict(before=old,after=old)
        edges.append(edge)
        if i not in clocks or i+1 not in clocks or old!=baseline[i+1]:
            edge.update(reason='Protected, previously adjusted or unchecked neighbour')
            continue
        signals=[r['signal'] for r in records[i:i+2]]
        shift,reason=_proposal(*signals,mode)
        edge.update(reason=reason)
        if not shift:continue
        pair,error=_roll(shots[i:i+2],shift,signals,[clocks[i],clocks[i+1]],assets,lengths[i:i+2])
        if pair is None:
            edge.update(reason='Kept the original cut to protect movement, source timing or a short shot')
            continue
        shots[i:i+2]=pair
        edge.update(after=pair[0]['end'],max_error_ms=error)
        for r in records[i:i+2]:
            r['status']='adjusted'
            r['reason']+=f" {reason}. Cut {old} → {edge['after']}."
    for r,s in zip(records,shots):
        r.update(after=s['end']-s['start'])
    changed=sum(e['before']!=e['after'] for e in edges)
    unchecked=sum(r['status']=='unavailable' for r in records)
    summary=(f"{mode.capitalize()} · Moved {changed} of {len(edges)} cuts. Action frames and duration kept."
             if not cut.get('grid') else 'Every beat kept all cut times locked.')
    return dict(mode=mode,summary=summary,changed=changed,unavailable=unchecked,shots=records,edges=edges)
