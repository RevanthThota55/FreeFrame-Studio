"""Generate discrete upright 30 fps camera selects using presentation timestamps."""
from pathlib import Path
import json,subprocess as sp, re, math, os
from cinema import schedule,closest_frames
import numpy as np

FF=['ffmpeg','-nostdin','-hide_banner','-threads','2','-filter_threads','1','-filter_complex_threads','1']
COLOR=['-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-color_range','tv']
def run(args, cwd=None):
    proc=sp.run([str(s) for s in args],capture_output=True,cwd=cwd)
    err=proc.stderr.decode(errors='replace')
    if proc.returncode:raise RuntimeError(err[-2400:])
    return proc.stdout,err

def geometry(row):
    rot=(row['rotation']+row['turn'])%360
    w,h=row['width'],row['height']
    if rot%180:w,h=h,w
    return w,h,{0:'',90:'transpose=cclock,',180:'vflip,hflip,',270:'transpose=clock,'}[rot]

def source_args(row,start):
    return FF+['-ss',f'{start:.6f}','-display_rotation:v:0','0','-noautorotate','-i',row['paths'][0],
               '-map','0:v:0','-an','-sn','-dn']

def proxy_start(goal):
    return round(max(0,goal[0]-.07),6)

def proxy_paths(row,work,goal):
    begin=proxy_start(goal)
    key=work/f"proxy{row['num']}_{begin:.6f}_{goal[-1]:.6f}"
    return begin,key.with_name(key.name+'.json'),key.with_name(key.name+'.gray')

def proxy(row,shot,work,goal=None):
    w,h,rotate=geometry(row)
    pw,ph=(576,324) if w>h else (324,576)
    if abs(pw/ph-w/h)>.02:raise ValueError('Expected a 16:9 or 9:16 recording')
    if goal is None:goal=schedule(shot)
    if goal[-1]>=row['duration']:raise ValueError('Insufficient tail')
    begin,record,raw=proxy_paths(row,work,goal)
    if not raw.exists() or not record.exists():
        sw,sh=(ph,pw) if row['width']!=w else (pw,ph)
        vf=f'showinfo=checksum=0,scale={sw}:{sh}:flags=fast_bilinear,format=gray,'+rotate.rstrip(',')
        data,log=run(source_args(row,begin)+['-t',f'{goal[-1]-begin+.06:.6f}','-vf',vf.rstrip(','),
            '-fps_mode','passthrough','-threads','1','-f','rawvideo','-'])
        times=[float(t)+begin for t in re.findall(r'\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:\s*([0-9.eE+-]+)',log)]
        if len(data)%(pw*ph) or len(times)<len(data)//(pw*ph):raise ValueError('Missing decoded times')
        raw.write_bytes(data)
        record.write_text(json.dumps(times[:len(data)//(pw*ph)]))
    times=np.array(json.loads(record.read_text()))
    pixels=np.memmap(raw,dtype=np.uint8,mode='r').reshape(-1,ph,pw)
    indices=closest_frames(times,goal)
    if len(times)!=len(pixels) or max(abs(times[indices]-goal))>.024:raise ValueError('Source timing discrepancy')
    return begin,goal,indices,times[indices],pixels[indices]

def smooth(a,sigma):
    width=math.ceil(3*sigma)
    x=np.arange(-width,width+1)
    kernel=np.exp(-.5*(x/sigma)**2)
    return np.stack([np.convolve(np.pad(col,width,mode='edge'),kernel/kernel.sum(),mode='valid') for col in np.asarray(a).T],axis=1)

def track(frames,box=None,*,initial=None):
    """Translation from forward/backward checked feature flow. A box follows the chosen subject."""
    import cv2
    cv2.setNumThreads(1)
    h,w=frames.shape[1:]
    path=[np.zeros(2) if initial is None else np.asarray(initial)];counts=[]
    for a,b in zip(frames,frames[1:]):
        mask=np.zeros((h,w),np.uint8)
        if box:
            x,y,bw,bh=np.array(box)*[w,h,w,h]
            x,y=(np.array([x,y])+path[-1]).astype(int)
            mask[max(0,y):min(h,int(y+bh)),max(0,x):min(w,int(x+bw))]=255
        else:mask[h//9:8*h//9,w//12:11*w//12]=255
        old=cv2.goodFeaturesToTrack(a,100,.016,5,mask=mask,blockSize=5)
        delta=np.zeros(2);count=0
        if old is not None and len(old)>=5:
            new,ok,_=cv2.calcOpticalFlowPyrLK(a,b,old,None,winSize=(21,21),maxLevel=3)
            back,ok2,_=cv2.calcOpticalFlowPyrLK(b,a,new,None,winSize=(21,21),maxLevel=3)
            valid=(ok.ravel()>0)&(ok2.ravel()>0)&(np.linalg.norm(back-old,axis=2).ravel()<1.5)
            vectors=(new-old)[valid,0]
            if len(vectors)>=4:
                center=np.median(vectors,axis=0)
                close=vectors[np.linalg.norm(vectors-center,axis=1)<4]
                if len(close)>=4 and np.linalg.norm(center)<36:
                    delta=np.median(close,axis=0)
                    count=len(close)
        path.append(path[-1]+delta)
        counts.append(count)
    return np.array(path),counts

def size(shot):
    ow,oh=shot.get('frame_size',[1080,1920])
    if not all(isinstance(i,int) and i>0 and i%2==0 for i in (ow,oh)):
        raise ValueError('Expected positive even output dimensions')
    return ow,oh

SMOOTH_SIGMA=5.2

def framing(row,shot,frames,*,tracking=None):
    w,h,_=geometry(row)
    ph,pw=frames.shape[1:]
    ow,oh=size(shot)
    div=math.gcd(ow,oh)
    u,v=ow//div,oh//div
    unit=int(min(w/u,h/v)/shot.get('zoom',1))//2*2
    cw,ch=unit*u,unit*v
    if unit<=0 or cw>w or ch>h:raise ValueError('Invalid crop')
    hold=np.array(shot.get('center',[.5,.5]))*[w,h]-[cw/2,ch/2]
    motion,counts=track(frames,shot.get('box')) if tracking is None else tracking
    trend=smooth(motion,SMOOTH_SIGMA)
    jitter=motion-trend
    follow=shot.get('follow',.65 if shot.get('box') else 0)
    change=(shot.get('stabilize',.75)*jitter+follow*(trend-trend[0]))*[w/pw,h/ph]
    xy=(np.clip(np.rint((hold+change)/2)*2,0,[w-cw,h-ch])).astype(int)
    return cw,ch,xy,dict(flow_inliers=counts,flow_path=motion.round(3).tolist(),rms_shake_px=round(float(np.sqrt(np.mean(jitter**2))),3))

def grade(row,shot):
    s=''
    if row['transfer']=='HLG':
        peak=shot.get('peak',3)
        npl=shot.get('npl',350)
        alg=shot.get('tonemap','mobius:param=0.22')
        s+=f'zscale=t=linear:npl={npl},format=gbrpf32le,zscale=p=bt709,tonemap={alg}:desat=1:peak={peak},zscale=t=bt709:m=bt709:r=tv,'
    elif row['transfer']!='Rec.709':
        raise ValueError('Review unknown profile before grading')
    return s+'format=yuv420p,'+shot.get('look','eq=contrast=1.025:saturation=1.05')

def finish_filters(row,shot,count):
    ow,oh=size(shot)
    vf=f'scale={ow}:{oh}:flags=lanczos,setsar=1,'+grade(row,shot)+',format=yuv420p'
    if shot.get('fade_out'):
        fade=shot['fade_out']
        vf+=f',fade=t=out:start_frame={count-fade}:nb_frames={fade}'
    return vf

def shot_encoder(output):
    return ['-c:v','libx264','-threads','2','-preset','veryfast','-crf','12','-g','15','-bf','2',*COLOR,'-movflags','+faststart','-y',output]

def render_auto(row,shot,work,output):
    """Use OpenCV on fresh UHD portrait selects. Preserve the original renderer for other jobs."""
    if output.exists():
        raise FileExistsError(output)

    def core(reason):
        return dict(render(row,shot,work,output),camera_engine='core',camera_reason=reason)

    if (shot.get('half_step') or shot.get('box') or size(shot)!=(1080,1920)
            or (row['width'],row['height']) not in ((3840,2160),(2160,3840))
            or row.get('fps',0)<48 or not 1<=shot['end']-shot['start']<=300):
        return core('standard shot')
    _,record,raw=proxy_paths(row,work,schedule(shot))
    if record.is_file() and raw.is_file():
        return core('cached tracking pictures')

    try:
        import blood_prepare as prep
    except ImportError:
        return core('single-pass tools unavailable')
    try:
        camera=prep.probe(row['paths'][0],row['turn'])
        # The fast path has only been verified for these source profiles.
        supported=(camera['chroma']=='left'
                   and (camera['transfer'],camera['pix_fmt']) in (('Rec.709','yuv420p'),('HLG','yuv420p10le'))
                   and all(camera[key]==row[key] for key in ('width','height','transfer'))
                   and (camera['rotation']-row['rotation'])%360==0)
        if supported:
            info=prep.prepare(camera,shot,output,engine='opencv',decoder=prep.studio_camera)
            info['max_error_ms']=round(info['max_error_ms'],2)
            return dict(shot,source=row['paths'][0],asset=row['id'],file=str(output),
                        camera_engine='opencv',**info)
    except (ValueError,RuntimeError,OSError,KeyError,TypeError,AttributeError,prep.cv2.error) as error:
        # Preparation publishes only a checked MP4. Never replace a file that appeared meanwhile.
        if output.exists():
            raise
        return core('single-pass preparation failed ('+type(error).__name__+')')
    return core('unverified camera profile')

def select_expression(indices):
    """Keep FFmpeg's expression tree shallow for long or extended shots."""
    terms=[f'eq(n,{n})' for n in indices]
    if len(terms)>100:
        # A flat sum beyond 100 terms can fail parsing before decoding starts.
        # A balanced sum tests exactly the same individual camera frame numbers.
        while len(terms)>16:
            terms=['('+'+'.join(terms[i:i+16])+')' for i in range(0,len(terms),16)]
    return '+'.join(terms)


def render(row,shot,work,output):
    w,h,rotate=geometry(row)
    ow,oh=size(shot)
    pad=0
    goal=schedule(shot)
    half=shot.get('half_step',False)
    if half:
        from cinema_motion import camera_times, double_rate
        native,pad=camera_times(shot,goal)
    else:native=goal
    start,_,indices,times,frames=proxy(row,shot,work,native)
    cw,ch,xy,metrics=framing(row,shot,frames)
    command=work/(output.stem.replace(' ','_')+'.txt')
    command.write_text(''.join(f'{max(0,(i-.4)/30):.6f} crop@v x {x}, crop@v y {y};\n' for i,(x,y) in enumerate(xy)))
    choose=select_expression(indices)
    vf=(f"select='{choose}',settb=1/30,setpts=N,"+rotate+f'sendcmd=f={command.name},'
        f'crop@v={cw}:{ch}:{xy[0,0]}:{xy[0,1]},'+finish_filters(row,shot,len(indices)))
    raw_args=source_args(row,start)+['-v','error','-t',f'{len(indices)/30:.8f}','-vf',vf,'-map_metadata','-1',
        '-frames:v',len(indices),'-r','30','-fps_mode','cfr']
    encode=shot_encoder(output)
    if half:
        raw=run(raw_args+['-threads','1','-f','rawvideo','-'],cwd=work)[0]
        double_rate(raw,ow,oh,len(indices),pad,len(goal),FF,encode)
        metrics['native_pts']=times.round(6).tolist()
        metrics['first_frame_interpolated']=bool(pad)
        times=np.interp(np.arange(len(goal))+pad,2*np.arange(len(times)),times)
    else:
        run(raw_args+encode,cwd=work)
    info=json.loads(run(['ffprobe','-v','error','-show_streams','-of','json',output])[0])['streams'][0]
    if (info['width'],info['height'],info['r_frame_rate'],int(info['nb_frames']))!=(ow,oh,'30/1',len(goal)) or any(d.get('rotation') for d in info.get('side_data_list',[])):
        raise ValueError(f'Verify size and orientation of {output}')
    return dict(**shot,source=row['paths'][0],asset=row['id'],file=str(output),crop_size=[cw,ch],crop_xy=xy.tolist(),
                pts=times.round(6).tolist(),max_error_ms=round(float(1000*np.max(abs(times-goal))),2),**metrics)
