"""Half-speed camera motion and full-bleed portrait layouts with a wide center."""
import subprocess
import numpy as np


def camera_times(shot, goal):
    """Reserve a real frame for the anchor. Pad with one neighbour when needed."""
    if len(goal)<2 or not np.allclose(np.diff(goal),1/60,atol=1e-8):
        raise ValueError('Half-step interpolation expects constant half speed at 30 fps')
    if shot.get('fade_out'):
        raise ValueError('Apply fades after interpolation')
    pad=(shot['cue']-shot['start'])%2
    times=goal[0]+(np.arange(0,len(goal)+pad+1,2)-pad)/60
    if times[0]<0:
        raise ValueError('No headroom for a midpoint')
    return times,pad


def midpoint(a,b,w,h):
    """Estimate a single intermediate YUV420 picture with bidirectional flow."""
    import cv2
    cv2.setNumThreads(1)
    if a.size!=w*h*3//2 or b.size!=a.size:
        raise ValueError('Unexpected camera buffer')
    # Estimate motion at half size using the luma plane. Work at chroma resolution
    # for the colour planes and never convert the finished grade to RGB.
    small=(w//2,h//2)
    def y(pixels):
        return cv2.resize(pixels[:w*h].reshape(h,w),small,interpolation=cv2.INTER_AREA)
    l,r=y(a),y(b)
    flow=cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    f=flow.calc(l,r,None)
    g=flow.calc(r,l,None)
    # Invert source-to-target motion twice. Large disocclusions prefer one
    # source over two displaced edges.
    def coords(w,h):
        ys,xs=np.mgrid[:h,:w].astype(np.float32)
        return np.dstack((xs,ys))
    def sample(data,xy):
        return cv2.remap(data,xy,None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
    grid=coords(*small)
    def invert(vec):
        return -.5*sample(vec,grid-.5*vec)
    dl,dr=invert(f),invert(g)
    consistency=np.linalg.norm(dl+dr,axis=2)
    deviation=np.clip((consistency-.5)/3,0,1)*.45
    prefer_left=np.linalg.norm(dl,axis=2)<np.linalg.norm(dr,axis=2)
    weight=cv2.GaussianBlur(.5+deviation*prefer_left*2-deviation,(5,5),.8)
    result=np.empty_like(a)
    for scale,offset,count in [(2,0,w*h),(1,w*h,w*h//4),(1,w*h*5//4,w*h//4)]:
        W,H=w*scale//2,h*scale//2
        def expand(x):return x if scale==1 else cv2.resize(x,(W,H),interpolation=cv2.INTER_LINEAR)
        def warp(source,disp):
            image=source[offset:offset+count].reshape(H,W)
            return sample(image,base+expand(disp)*scale)
        base=grid if scale==1 else coords(W,H)
        left,right=warp(a,dl),warp(b,dr)
        alpha=expand(weight)
        result[offset:offset+count]=np.rint(left*alpha+right*(1-alpha)).astype(np.uint8).ravel()
    return result


def double_rate(raw,w,h,n,pad,length,ff,encode):
    frames=np.frombuffer(raw,np.uint8).reshape(n,w*h*3//2)
    cmd=ff+['-v','error','-f','rawvideo','-pix_fmt','yuv420p','-s',f'{w}x{h}',
            # The graded SDR frames lose their display metadata at the raw pipe.
            '-r','30','-i','pipe:0','-an','-vf',
            'setsar=1,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709',
            '-frames:v',length]+encode
    with subprocess.Popen([str(a) for a in cmd],stdin=subprocess.PIPE) as proc:
        try:
            for i in range(pad,pad+length):
                j=i//2
                frame=frames[j] if i%2==0 else midpoint(frames[j],frames[j+1],w,h)
                proc.stdin.write(frame.tobytes())
        finally:
            proc.stdin.close()
        if proc.wait():raise RuntimeError('Failed to encode interpolated shot')


def stack(top,center,bottom,output):
    """Keep the horizon upright. Require frame-matched, silent, 30 fps selects."""
    import json
    from cinema_video import run, FF, COLOR
    args=FF+['-v','error','-xerror']
    count=None
    for p,h in [(top,592),(center,720),(bottom,592)]:
        stream=json.loads(run(['ffprobe','-v','error','-show_streams','-of','json',p])[0])['streams']
        if len(stream)!=1:raise ValueError('Expected silent selects')
        v=stream[0]
        if count is None:count=int(v['nb_frames'])
        if (v['width'],v['height'],v['avg_frame_rate'],int(v['nb_frames']))!=(1080,h,'30/1',count):
            raise ValueError('Panel size or timing mismatch')
        args+=['-threads','1','-i',p]
    vf=('[0:v]pad=1080:600:0:0:color=0x121212[a];'
        '[2:v]pad=1080:600:0:8:color=0x121212[b];'
        '[a][1:v][b]vstack=inputs=3:shortest=1,setsar=1[v]')
    run(args+['-filter_complex',vf,'-map','[v]','-an','-map_metadata','-1','-r','30',
              '-frames:v',count,'-c:v','libx264','-crf','12','-preset','veryfast',
              '-threads','2','-g','15','-pix_fmt','yuv420p',*COLOR,'-movflags','+faststart','-n',output])
