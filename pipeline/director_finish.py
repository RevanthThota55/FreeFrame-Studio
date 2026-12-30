"""Cinematic finishing choices. Preserve original timing and never grade a prior master."""
from pathlib import Path
import numpy as np
import cinema
import cinema_video as cv
import director_review as review
import footage

BASE = dict(color='classic', strength=75, motion='steady', transition='cut', sound='straight')
OPTIONS = {'color':('classic','neutral','honey','slate'), 'motion':('steady','arrive','leave','pulse'),
           'transition':('cut','auto','dip'), 'sound':('straight','bridge')}


def settings(shot):
    values = dict(BASE, **shot.get('finish',{}))
    if set(values)!=set(BASE) or any(values[k] not in allowed for k,allowed in OPTIONS.items()):
        raise ValueError('Unknown finishing option')
    if type(values['strength']) is not int or not 0<=values['strength']<=100:
        raise ValueError('Look strength must be 0 to 100')
    return values


def curve(shot,row,base):
    """Speed is camera seconds per timeline second. Hold the cue across a smooth ramp."""
    mode=settings(shot)['motion']
    fixed=[[0,base],[1,base]]
    if mode=='steady':
        return fixed
    if row['fps']<48:
        raise ValueError('Choose a 48 fps or faster recording for a ramp. This shot uses half-speed interpolation.')
    duration=shot['end']-shot['start']
    anchor=(shot['cue']-shot['start'])/duration
    slow=max(32/row['fps'], min(.32,base))
    fast=min(1.,max(.88,slow+.18))
    if mode in ('arrive','pulse') and anchor<.18 or mode in ('leave','pulse') and anchor>.82:
        raise ValueError('Move the cut to leave more room around the action')
    a,b=anchor*.76,anchor+(1-anchor)*.24
    if mode=='arrive':
        knots=[[0,fast],[a,slow],[1,slow]]
    elif mode=='leave':
        knots=[[0,slow],[b,slow],[1,fast]]
    else:
        knots=[[0,fast],[a,slow],[b,slow],[1,fast]]
    # Contract the fast ends if a short recording has insufficient handles.
    for scale in (1,.75,.5,.25):
        candidate=[[x,slow+(v-slow)*scale] for x,v in knots]
        try:
            pts=cinema.schedule(dict(shot,speed=candidate,source_time=shot['camera']))
        except ValueError:
            continue
        if pts[0]>=.035 and pts[-1]<=row['duration']-.04:
            return candidate
    raise ValueError('The ramp needs more original camera footage around this action')


def base_grade(row,shot):
    if settings(shot)['color']=='classic':
        return {}
    if row['transfer']=='HLG':
        return dict(tonemap='reinhard:param=0.5',npl=565,peak=9)
    if row['transfer']=='Rec.709':
        return {}
    raise ValueError('Confirm the transfer profile before grading')


def sample(frames):
    """Small Rec.709 display proxies. Exclude the blurred extensions of wide shots in caller."""
    y=frames.astype(np.float32)@[.0722,.7152,.2126]
    return dict(zip(('low','mid','high'),np.percentile(y,[5,50,98]).round(2).tolist()))


def lumetri(shot,levels):
    """Conservative creative pass after the technical HLG transform. No second tone map."""
    opts=settings(shot)
    k=opts['strength']/100
    if opts['color']=='classic' or k==0:
        return {}
    temp,tint,sat,contrast={'neutral':(0,0,2,3),'honey':(6,1,4,5),'slate':(-5,1,-3,6)}[opts['color']]
    # Preserve fire and the warmth already in sunset. Avoid opening the night sky.
    highlights=-min(18,max(0,(levels['high']-205)*.46))
    shadows=6 if levels['low']<35 else 1
    if levels['mid']<55:
        contrast=1
        shadows=3
    if levels['mid']>168:
        contrast=2
    if temp>0 and any(s in shot['description'].lower() for s in ('sunset','flame','lamp','golden')):
        temp*=.45
    return dict(Temperature=round(k*temp,2),Tint=round(k*tint,2),Saturation=round(100+k*sat,2),
                Highlights=round(highlights*k,2),Shadows=round(shadows*k,2),Contrast=round(contrast*k,2))


def choose_dips(shots,stats):
    """Find sparse changes of light with enough frames on both sides of the boundary."""
    fixed,automatic=[],[]
    for i in range(1,len(shots)):
        prev,s=shots[i-1:i+1]
        mode=settings(s)['transition']
        if mode=='cut':continue
        room=min(prev['end']-1-prev['cue'],s['cue']-s['start'])
        if room<5:
            if mode=='dip':raise ValueError('A dip needs five frames clear of both actions')
            continue
        change=stats[i-1]['exit']-stats[i]['entry']
        if mode=='dip':
            fixed.append(i)
        elif change>=33 and min(prev['end']-prev['start'],s['end']-s['start'])>=26:
            automatic.append((change,i))
    chosen=fixed[:]
    for _,i in sorted(automatic,reverse=True):
        if all(abs(shots[i]['start']-shots[j]['start'])>=225 for j in chosen):
            chosen.append(i)
    return sorted(chosen)


def finish(home,planned,shots):
    """Render only selected edit edges. The creative grade remains a native Lumetri effect."""
    if not any(s.get('finish') for s in planned):return
    stats=[]
    for s,r in zip(planned,shots):
        pixels=review.decode(r['file'],90,160)
        if len(pixels)!=r['end']-r['start']:raise ValueError('Select has incorrect duration')
        if r.get('center_file'):pixels=pixels[:,55:105]
        levels=sample(pixels[::3])
        levels.update(entry=sample(pixels[:3])['mid'],exit=sample(pixels[-3:])['mid'])
        stats.append(levels)
        r['finish']=settings(s)
        r['lumetri']=lumetri(s,levels)
        r['levels']=levels
    dips=choose_dips(planned,stats)
    for i,r in enumerate(shots):
        filt=[]
        if i in dips:
            # A single black frame at the boundary, never an extended black hold.
            filt.append('fade=t=in:s=0:n=4')
            r['dip_in']=4
        if i+1 in dips:
            filt.append(f"fade=t=out:s={r['end']-r['start']-4}:n=4")
            r['dip_out']=4
        if filt:
            target=home/f'edge-{i+1:02}.mp4'
            cv.run(cv.FF+['-v','error','-i',r['file'],'-an','-vf',','.join(filt),'-c:v','libx264',
                   '-threads','2','-preset','veryfast','-crf','12','-pix_fmt','yuv420p',*cv.COLOR,'-n',target])
            r.update(before_edge=r['file'],file=str(target))
    footage.write(home/'finishing.json',dict(dips=[shots[i]['start'] for i in dips],shots=[
        {k:s[k] for k in ('name','num','start','end','cue','speed','finish','levels','lumetri')} for s in shots]))


def native(tool,sid,shots,read_only=False):
    from cinema_grade import grade
    if not any(r.get('lumetri') for r in shots):return []
    actual=tool('list_sequence_tracks',sequenceId=sid)
    clips=actual['videoTracks'][0]['clips']
    if len(clips)!=len(shots):raise ValueError('Unexpected number of video clips')
    overlays=[s for s in shots if s.get('composite')]
    top={}
    if overlays:
        upper=next((t['clips'] for t in actual['videoTracks'] if t['index']==1),[])
        if len(upper)!=len(overlays):raise ValueError('Expected the checked V2 composites')
        for clip,r in zip(upper,overlays):
            if (clip['name']!=Path(r['composite']).name or round(clip['startTime']*30)!=r['start']
                    or round(clip['endTime']*30)!=r['end']):raise ValueError('Composite timing changed')
            top[r['start']]=clip['id']
    records=[]
    for clip,r in zip(clips,shots):
        if clip['name']!=Path(r['file']).name or round(clip['startTime']*30)!=r['start']:
            raise ValueError('Source alignment changed. Grade cancelled.')
        if r.get('lumetri'):
            values=grade(tool,clip['id'],r['lumetri'],read_only=read_only)
            records.append(dict(id=clip['id'],camera=r['num'],name=r['name'],values=values))
            if r['start'] in top:
                cid=top[r['start']]
                records[-1]['overlay']=dict(id=cid,values=grade(tool,cid,r['lumetri'],read_only=read_only))
    return records
