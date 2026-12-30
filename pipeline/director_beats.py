"""Beat-locked cuts. Times in the song are absolute, frame boundaries relative to its first beat."""
import hashlib
import math
import sys
from threading import Lock

import numpy as np

import cinema
import footage

TOOLS = footage.ROOT/'models'/'beat-tools'
WEIGHTS = TOOLS/'final0.ckpt'
DIGEST = '8c328b45f59d8dd3dff219253ff6a8d6482be57d0133a29140e2febbf8eb8331'
_lock = Lock()


def ready():
    return WEIGHTS.is_file() and (TOOLS/'beat_this'/'inference.py').is_file()


def track(path, start, seconds):
    """Include context for tempo and phase. Never let the model fetch a fallback."""
    if not ready():
        raise ValueError('Install the local beat tools before using Every beat.')
    origin=max(0,math.floor(start)-19)
    length=max(55,math.ceil(start+seconds-origin)+16)
    audio=cinema.decode_sound(path,22050,1,origin,length).ravel()
    if len(audio)<round((start+seconds-origin)*22050)-22:
        raise ValueError('The selected section runs past the end of the recording')
    if not np.isfinite(audio).all() or np.max(np.abs(audio))<1e-5:
        raise ValueError('Choose audible music with a clear pulse')
    with _lock:
        with WEIGHTS.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=DIGEST:
                raise ValueError('Unexpected local beat model. Check the setup.')
        if str(TOOLS) not in sys.path:
            sys.path.insert(0,str(TOOLS))
        import torch
        from beat_this.inference import Audio2Beats
        previous=torch.get_num_threads()
        try:
            torch.set_num_threads(min(previous,2))
            model=Audio2Beats(checkpoint_path=str(WEIGHTS),device='cpu',dbn=False)
            beats,bars=model(audio.copy(),22050)
        finally:
            torch.set_num_threads(previous)
    grid=boundaries(beats+origin,bars+origin,start,seconds)
    grid['audio_sha256']=hashlib.sha256(audio).hexdigest()
    grid['context']=[origin,length]
    return grid


def boundaries(beats,bars,start,seconds):
    """Snap both endpoints and round each absolute position exactly once. Preserve tempo changes."""
    times=np.asarray(beats,dtype=float)
    if (times.ndim!=1 or len(times)<3 or not np.isfinite(times).all() or (np.diff(times)<=0).any()):
        raise ValueError('Cannot establish the beat order')
    left=int(np.argmin(abs(times-start)))
    right=int(np.argmin(abs(times-start-seconds)))
    selected=times[left:right+1]
    if len(selected)<3 or max(abs(selected[0]-start),abs(selected[-1]-start-seconds))>.65:
        raise ValueError('Choose a section with a clear beat at both ends')
    intervals=np.diff(selected)
    typical=float(np.median(intervals))
    if np.any(intervals<.65*typical) or np.any(intervals>1.45*typical):
        raise ValueError('An extra or missing beat is likely. Try a steadier section.')
    frames=np.rint((selected-selected[0])*30).astype(int)
    if frames[-1]<90 or frames[-1]>900 or min(np.diff(frames))<9:
        raise ValueError('Choose 3 to 30 seconds of complete beats at 200 BPM or slower')
    if len(frames)>65:
        raise ValueError('Use a shorter section with up to 64 complete beats')
    return dict(tracker='Beat This! final0',offset=round(float(selected[0]),6),
                bpm=round(60/np.mean(intervals).item(),2),frames=frames.tolist(),
                times=np.round(selected-selected[0],6).tolist(),
                downbeats=[i for i,t in enumerate(selected[:-1]) if any(abs(t-b)<.011 for b in bars)])


def decorate(slots,grid):
    for i,s in enumerate(slots):
        s.update(music_beat=grid['times'][i],next_beat=grid['times'][i+1],
                 downbeat=i in grid['downbeats'])
    return slots


def validate(cut,offset,frames):
    grid=cut.get('grid')
    shots=cut['shots']
    if not grid:
        if any('music_beat' in s for s in shots):
            raise ValueError('Missing beat grid')
        return
    times=grid['times']
    if (len(shots)+1!=len(times) or grid['offset']!=offset or times[0]!=0
            or grid['frames']!=[round(t*30) for t in times] or grid['frames'][-1]!=frames):
        raise ValueError('Beat grid changed. Create a new draft.')
    for i,s in enumerate(shots):
        if ([s['start'],s['end']]!=grid['frames'][i:i+2] or
                [s.get('music_beat'),s.get('next_beat')]!=times[i:i+2] or
                s.get('finish',{}).get('transition','cut')!='cut'):
            raise ValueError('Each beat must start a new shot with a hard cut')


def audit(shots,pixels):
    """Find the visible picture change independently of the marker, within two frames of each beat."""
    cuts=[]
    for index,s in enumerate(shots):
        a,b=s['start'],s['end']
        if ('music_beat' not in s or 'next_beat' not in s or
                abs(s['music_beat']*30-a)>.500001 or abs(s['next_beat']*30-b)>.500001 or
                s.get('dip_in') or s.get('dip_out')):
            raise ValueError('Picture is off the beat grid')
        if not index:
            if a!=0 or s['music_beat']!=0:raise ValueError('Missing opening beat')
            continue
        if shots[index-1]['next_beat']!=s['music_beat'] or shots[index-1]['end']!=a:
            raise ValueError('Missing beat interval')
        change=np.abs(np.diff(pixels[a-3:a+3].astype(np.float32),axis=0)).mean(axis=(1,2,3))
        observed=a-2+int(change.argmax())
        if observed!=a or change[2]<3 or change[2]<1.3*np.median(change):
            raise ValueError(f'No clear picture change at beat {index+1} (frame {a}). Check the two takes.')
        cuts.append(dict(beat=index+1,frame=observed,time=s['music_beat'],
                         delta_ms=round(1000*(observed/30-s['music_beat']),3),
                         change=round(float(change[2]),2)))
    return dict(beats=len(shots),cuts=len(cuts),worst_ms=max(abs(c['delta_ms']) for c in cuts),
                median_ms=float(np.median([abs(c['delta_ms']) for c in cuts])),events=cuts)
