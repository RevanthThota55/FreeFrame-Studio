"""Frame-accurate stereo sound beds and picture-synchronous spot effects."""
from pathlib import Path
import numpy as np
from cinema import decode_sound
import subprocess as sp
RATE=48000

def process(path,start,seconds,low,high):
    if not 0<low<high<RATE//2:raise ValueError('Invalid pass band')
    cmd=['ffmpeg','-nostdin','-v','error','-threads','1','-filter_threads','1','-ss',str(start),'-i',str(path),
        '-vn','-t',str(seconds),'-af',f'aresample={RATE},highpass=f={low},lowpass=f={high}',
        '-ar',str(RATE),'-ac','2','-f','f32le','-']
    return np.frombuffer(sp.check_output(cmd),np.float32).reshape(-1,2)

def layer(bed,wave,start,peak,stop,level,hold=0,reverse=False):
    """Place a real recording between exact samples. A raised-cosine envelope preserves smooth tails."""
    if not 0<=start<peak<=peak+hold<stop<=len(bed):raise ValueError('Sound outside timeline')
    if len(wave)<stop-start:raise ValueError('Too little source audio')
    wave=wave[:stop-start].astype(np.float64)
    if reverse:wave=wave[::-1]
    rms=np.sqrt(np.mean(wave**2))
    if rms<1e-6:raise ValueError('Silent audio')
    env=np.ones(len(wave))
    env[:peak-start]=np.sin(np.linspace(0,np.pi/2,peak-start,endpoint=False))**2
    env[peak+hold-start:]=np.cos(np.linspace(0,np.pi/2,stop-peak-hold))**2
    bed[start:stop]+=wave*env[:,None]*min(10**(level/20)/rms,.35/np.max(abs(wave)))

def wav(path,data):
    if not np.isfinite(data).all() or np.max(abs(data))>=1:raise ValueError('Invalid mix or overload')
    sp.run(['ffmpeg','-v','error','-f','f32le','-ar',str(RATE),'-ac','2','-i','pipe:0',
             '-c:a','pcm_s24le','-y',str(path)],check=True,input=np.array(data,dtype='<f4').tobytes())

def mix(music,events,out,frames,fps=30,prefix=''):
    """Print the soundtrack and event stems using an optional project name."""
    n=round(frames*RATE/fps)
    stereo=decode_sound(music,RATE,2)[:n]
    if len(stereo)!=n:raise ValueError('Soundtrack shorter than edit')
    stems={}
    for ev in events:
        a,b,c,d=(round(ev.get(key,0)*RATE/fps) for key in ('start','peak','end','hold'))
        sound=process(ev['source'],ev['at'],(c-a)/RATE+.05,ev['highpass'],ev['lowpass'])
        stem=stems.setdefault(ev['track'],np.zeros((n,2)))
        layer(stem,sound,a,b,c,ev['rms'],hold=d,reverse=ev.get('reverse',False))
    for name,a in stems.items():wav(out/(name+'.wav'),a)
    wav(out/(prefix+'Music.wav'),stereo)
    master=stereo+sum(stems.values())
    wav(out/(prefix+'Reference Mix.wav'),master)
    return stems,master
