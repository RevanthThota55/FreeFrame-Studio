"""Compare final frames with prepared selects and action anchors, separately from taste."""
import json
from pathlib import Path

import cv2
import numpy as np

import cinema
import cinema_timeline as ct
from cinema_video import FF, run
from director_vision import Faces
import footage


def sync(rendered, reference, rate=12000):
    """Find local waveform lag in overlapping windows. Reject missing or silent evidence."""
    pad = rate//10
    rows = []
    if abs(len(rendered)-len(reference))>rate//30:
        raise ValueError('Mix duration differs from decoded output')
    for i in range(pad, len(reference)-rate-pad+1, rate//2):
        ref = reference[i:i+rate].astype(float)
        if ref.std()<1e-5:
            continue
        x = rendered[i-pad:i+rate+pad].astype(float)
        z = np.correlate(x, ref-ref.mean(), 'valid')
        sums = np.r_[0, np.cumsum(x*x)]
        energy = sums[rate:]-sums[:-rate]
        j = int(np.argmax(z / np.sqrt(np.maximum(energy,1e-12))))
        corr = np.corrcoef(ref,x[j:j+rate])[0,1] if energy[j]>1e-9 else 0.
        rows.append(dict(at=round(i/rate,3), lag_ms=round((j-pad)*1000/rate,3),
                         correlation=round(float(corr) if np.isfinite(corr) else 0.,5)))
    if not rows:
        raise ValueError('Cannot verify silent audio')
    return rows


def decode(file, w=180, h=320):
    raw = run(FF+['-v','error','-xerror','-i',file,'-map','0:v:0','-an','-vf',
                  f'scale={w}:{h}:flags=area,format=bgr24','-threads','1',
                  '-fps_mode','passthrough','-f','rawvideo','-'])[0]
    return np.frombuffer(raw,np.uint8).reshape(-1,h,w,3)


def movement(gray):
    return np.abs(np.diff(gray.astype(np.float32),axis=0)).mean(axis=(1,2))


def motion_evidence(source,rendered):
    """Verify each pair by the spatial pattern of change, beyond decoder noise."""
    if source.shape!=rendered.shape or len(source)!=3:
        raise ValueError('Three consecutive source and output frames required')
    result=[]
    for i in (0,1):
        a=source[i+1].astype(np.float32)-source[i]
        b=rendered[i+1].astype(np.float32)-rendered[i]
        corr=float(np.corrcoef(a.ravel(),b.ravel())[0,1]) if min(a.std(),b.std())>.001 else 0.
        change=float(np.abs(b).mean())
        area=float((np.abs(b)>3).mean())
        result.append(dict(correlation=round(corr,4),change=round(change,4),area=round(area,5),
                           confirmed=corr>.55 and change>.25 and area>.005))
    return result


def wide_motion(video,shot,frames):
    """Full-size second pass on the 1080x608 picture, excluding blurred padding."""
    def window(path,frame):
        raw=run(FF+['-v','error','-xerror','-ss',f'{frame/30:.9f}','-i',path,
                    '-map','0:v:0','-an','-vf','crop=1080:608:0:656,format=gray',
                    '-frames:v','3','-fps_mode','passthrough','-threads','1','-f','rawvideo','-'])[0]
        return np.frombuffer(raw,np.uint8).reshape(3,608,1080)
    gray=np.stack([cv2.cvtColor(f,cv2.COLOR_BGR2GRAY) for f in frames])
    delta=movement(gray)
    flags=np.flatnonzero((delta[:-1]<.11)&(delta[1:]<.11))
    if len(flags)>4:return []  # extended freeze remains a hard failure
    checks=[]
    for k in flags:
        at=shot['start']+int(k)
        pairs=motion_evidence(window(shot['file'],int(k)),window(video,at))
        checks.append(dict(start=at,pairs=pairs,confirmed=all(t['confirmed'] for t in pairs)))
    return checks


def analyze_shot(frames, boxes, fade=0):
    """All-frame low-res checks. Face detector reports relative sizes, not identities."""
    if len(frames)<2:
        raise ValueError('Need at least two frames per shot')
    gray = np.stack([cv2.cvtColor(a,cv2.COLOR_BGR2GRAY) for a in frames])
    core = gray[:max(2,len(gray)-fade)]
    delta = movement(core)
    d = max(.35, float(np.median(delta)))
    edges = [core[:,:3],core[:,-3:],core[:,:,:3],core[:,:,-3:]]
    black = [float(np.mean(np.percentile(edge,95,axis=(1,2))<9)) for edge in edges]
    clipped = float(np.percentile((core>=250).mean(axis=(1,2)),90))
    faces = [f for group in boxes for f in group]
    largest = max([f[2] for f in faces],default=0.)
    cropped = any(w>.14 and min(x,y,1-x-w,1-y-h)<.012 for x,y,w,h in faces)
    # A one-frame excursion that returns to nearly its previous picture.
    jumps = np.abs(core[2:].astype(float)-core[:-2]).mean(axis=(1,2))
    # Frames on either side are two time steps apart during steady motion.
    pop = (np.minimum(delta[1:],delta[:-1])>max(11,3.5*d)) & (jumps<2.5*d)
    errors, notes = [], []
    if black[0]>.85 and black[1]>.85 or black[2]>.85 and black[3]>.85:
        errors.append('opposite black edges')
    if np.any((delta[1:]<.11)&(delta[:-1]<.11)):
        errors.append('frozen frames')
    if np.any(pop):
        errors.append('single frame flash or jump')
    if delta.max()>max(13,5*d):
        notes.append('abrupt movement within shot')
    if clipped>.08:
        notes.append('bright areas may lack detail')
    if largest>.38:
        notes.append('large face, consider wide panel')
    if cropped:
        notes.append('face near crop boundary')
    if np.median(core)<22:
        notes.append('check shadow detail')
    return dict(min_change=round(float(delta.min()),3), peak_change=round(float(delta.max()),3),
                peak_frame=int(np.argmax(delta))+1, clipped=round(clipped,4),
                max_face_width=largest, errors=errors, notes=notes)


def cue_check(shot, attacks):
    a,b,k = shot['start'],shot['end'],shot['cue']
    pts = np.asarray(shot['pts'])
    if not (a<=k<b and len(pts)==b-a and np.isfinite(pts).all() and (np.diff(pts)>0).all()):
        raise ValueError('Invalid camera timing for '+shot['name'])
    actual = int(np.argmin(abs(pts-shot['source_time'])))+a
    t = min((x['time'] for x in attacks),key=lambda t:abs(t-actual/30),default=None)
    return dict(cue=k, nearest_camera_frame=actual, source_delta_ms=round(float(pts[k-a]-shot['source_time'])*1000,3),
                accent_delta_ms=round((actual/30-t)*1000,3) if t is not None else None,
                mean_speed=round(float(np.mean(np.diff(pts)))*30,3))


def picture_mae_numpy(original,reference):
    """Original calculation, retained for the benchmark and non-byte inputs."""
    return abs(original.astype(float)-reference).mean(axis=(1,2,3))


def picture_mae(original,reference):
    """Mean absolute BGR difference for each aligned frame in a batch."""
    if not (type(original) is np.ndarray and type(reference) is np.ndarray
            and original.dtype==reference.dtype==np.uint8 and original.ndim==4
            and original.shape==reference.shape and original.shape[-1]==3 and original.size):
        return picture_mae_numpy(original,reference)
    # L1 sums byte differences directly, avoiding full-batch floating-point copies.
    return np.fromiter((cv2.norm(a,b,cv2.NORM_L1)/a.size for a,b in zip(original,reference)),
                       dtype=np.float64,count=len(original))


def compare_graded(original,reference):
    """Allow a single bounded channel correction across the shot, never a spatial or time shift."""
    raw=picture_mae(original,reference)
    # Fit on a sparse sample of the entire shot. Evaluate against every pixel of every frame.
    a=original[:,::6,::6].reshape(-1,3).astype(float)
    b=reference[:,::6,::6].reshape(-1,3).astype(float)
    gain,offset=[],[]
    for i in range(3):
        x=a[:,i]
        y=b[:,i]
        slope=np.mean((x-x.mean())*(y-y.mean()))/max(1e-6,x.var())
        slope=float(np.clip(slope,.85,1.15)) if x.std()>8 else 1.
        gain.append(slope)
        offset.append(float(np.clip(y.mean()-x.mean()*slope,-12,12)))
    corrected=np.clip(original.astype(float)*gain+offset,0,255)
    residual=abs(corrected-reference).mean(axis=(1,2,3))
    return raw,residual


def accent_note(delta_ms,location_sound=False):
    if delta_ms is not None and abs(delta_ms)<=33.334:
        return None
    if location_sound:
        if delta_ms is None:
            return 'no distinct change detected in the location sound'
        return f'action cue {abs(delta_ms):.0f} ms from the nearest change in location sound'
    return 'action cue away from musical attack'


def review_cut(video, shots, mix, music, out, native_grade=False, *, location_sound=False):
    n = shots[-1]['end']
    info = json.loads(run(['ffprobe','-v','error','-show_streams','-of','json',video])[0])['streams']
    ct.check_render(dict(size=[1080,1920],frames=n,fps=30),info)
    if any(s.get('rotation') for s in info[0].get('side_data_list',[])) or info[0].get('sample_aspect_ratio')!='1:1':
        raise ValueError('Check display rotation or pixel aspect')
    if any(info[0].get(k)!='bt709' for k in ('color_primaries','color_transfer','color_space')):
        raise ValueError('Missing Rec.709 tags')
    face = Faces()
    pixels = decode(video)
    if len(pixels)!=n:
        raise ValueError('Decode count mismatch')
    def mono(f):
        return cinema.decode_sound(f,12000,1)[:,0]
    syncs = sync(mono(video),mono(mix))
    cues = cinema.analyze(cinema.decode_sound(music)[:,0])
    if abs(cues['duration']-n/30)>.001:
        raise ValueError('Music length mismatch')
    errors = []
    if any(abs(r['lag_ms'])>1 or r['correlation']<.97 for r in syncs):
        errors.append('soundtrack drift or mismatch')
    checks = []
    prev = 0
    for s in shots:
        a,b = s['start'],s['end']
        if a!=prev or not a<b<=n:
            raise ValueError('Shot gap or overlap')
        prev = b
        frames = pixels[a:b]
        indices = sorted(set(range(0,len(frames),4)) | {s['cue']-a,len(frames)-1})
        boxes = [face(frames[i]) for i in indices]
        result = analyze_shot(frames,boxes,s.get('fade_out',0))
        if 'frozen frames' in result['errors'] and s.get('center_file'):
            evidence=wide_motion(video,s,frames)
            result['full_resolution_motion']=evidence
            if evidence and all(t['confirmed'] for t in evidence):
                result['errors'].remove('frozen frames')
                result['notes'].append('slow movement confirmed against full-size wide source')
        result.update(cue_check(s,cues['attacks']))
        # A full-shot V2 replacement has its own reference. Verify every visible frame.
        original = decode(s.get('composite',s['file']),90,160)
        if len(original)!=b-a:
            raise ValueError('Mismatched prepared duration '+s['name'])
        reference = np.stack([cv2.resize(f,(90,160),interpolation=cv2.INTER_AREA) for f in frames])
        if native_grade and s.get('lumetri'):
            raw,mae=compare_graded(original,reference)
            result['native_color_difference']=round(float(raw.max()),3)
            if raw.max()>15:result['errors'].append('unexpected grade change')
        else:
            mae = picture_mae(original,reference)
        result['worst_picture_difference'] = round(float(mae.max()),3)
        if mae.max()>6:
            result['errors'].append('wrong picture or overlay')
        if abs(result['source_delta_ms'])>33.334 or abs(result['nearest_camera_frame']-s['cue'])>1:
            result['errors'].append('camera cue moved')
        note=accent_note(result['accent_delta_ms'],location_sound)
        if note:
            result['notes'].append(note)
        if result['mean_speed']>=1.001:
            result['notes'].append('fast playback')
        if a:
            left = pixels[max(0,a-3):a].astype(float).mean(axis=(0,1,2))
            right = frames[:3].astype(float).mean(axis=(0,1,2))
            result['luma_step'] = round(float(abs((left-right)@[.114,.587,.299])),2)
            result['chroma_step'] = round(float(np.ptp(left-right)),2)
            result['cut_delta_ms'] = round(min((abs(a/30-x['time'])*1000 for x in cues['attacks']),default=1e6),3)
            if result['luma_step']>88 or result['chroma_step']>52:
                result['notes'].append('inspect contrast or hue across cut')
        result.update(name=s['name'],num=s['num'],start=a,end=b,
                      alternatives=[x['num'] for x in s.get('alternatives',[])])
        checks.append(result)
        errors.extend(s['name']+': '+e for e in result['errors'])
    report = dict(video=str(Path(video).resolve()),frames=n,sync=syncs,checks=checks,errors=errors,
                  note='Review flags are heuristic. Cue timing compares annotated camera events, not inferred intent.')
    if any('music_beat' in s for s in shots):
        import director_beats
        report['beat_sync']=director_beats.audit(shots,pixels)
    footage.write(out,report)
    print(Path(video).stem,n,'frames,',len(syncs),'audio windows, notes:',
          [(r['name'],r['notes']) for r in checks if r['notes']],flush=True)
    if errors:
        raise ValueError(str(errors))
    return report
