"""Cinematic location mix for the river and ceremony edit. Each cue follows its picture."""
from pathlib import Path

import numpy as np

import cinema
import cinema_mix
import footage


def plan(shots,library):
    marks={s['num']:s['start'] for s in shots}
    end=shots[-1]['end']
    if not all(k in marks for k in (213,388,342,335,322,355,3,2,20)):
        raise ValueError('Location cues need the ride, the doorway, the ceremony and the shore')
    sky=next(s['start'] for s in shots if s['num']==283 and s['camera']>20)
    dog=next(s['start'] for s in shots if s['num']==429 and s['camera']<16)
    bridge,road,door,boat,night,flowers,fire,coast,sea,sun=[marks[k] for k in (213,388,342,335,322,355,3,287,2,20)]
    out=[]
    def cue(label,num,t0,start,peak,release,endframe,level,low,high,accent=False,reverse=False,echo=False):
        if not 0<=start<peak<=release<endframe<=end:raise ValueError('Check cue timing for '+label)
        src=next(p for p in library[num]['paths'] if Path(p).is_file())
        out.append(dict(name=label,source=src,camera=num,shot=num,at=t0,start=start,peak=peak,hold=release-peak,
                        end=endframe,rms=level,highpass=low,lowpass=high,track='Accents' if accent else 'Location',
                        reverse=reverse,echo=echo))
    cue('Road rush',395,2.05,0,4,bridge-2,bridge+9,-26.5,98,4000)
    cue('Steel crossing',388,10,bridge-5,bridge+1,road+2,road+11,-29,95,1250)
    cue('Joint under the wheel',204,37.34,bridge-1,bridge,bridge+1,bridge+5,-25.5,65,540,True)
    cue('Rider passes',1,23.04,road+4,road+19,road+26,road+50,-29,135,3500)
    cue('Valley air',388,10.2,road+29,road+43,road+48,min(door+4,road+80),-34,110,1200)
    if door-road>90:cue('Wind off the pass',395,2.18,road+61,road+78,road+81,door-12,-34,140,3000)
    if 19 in marks:
        cue('Water before the falls',19,1.50,marks[19]-10,marks[19]+5,door-4,door+13,-28.5,150,6700)
    cue('Water through stone',439,1.2,boat-25,boat-9,boat-3,boat+12,-29,185,7800)
    cue('Boat engine',335,4.3,boat-11,boat+3,boat+14,min(boat+45,night+2),-29,55,1150)
    if night-boat>47:cue('Boat passes',331,6.02,boat+24,boat+42,night-10,night+4,-31,75,980)
    # A short isolated strike from the actual ceremony, before the vocal entry.
    cue('Bell before the lights',355,0,night-6,night-5,night-4,night+26,-30,2700,10500,True,echo=True)
    cue('Air before the throw',19,1.58,flowers-11,flowers+1,flowers+2,flowers+10,-31,1900,9800,True,reverse=True)
    cue('Fire over the cut',439,1.3,fire-7,fire+5,fire+9,sky+10,-27.5,140,3100,True,reverse=True)
    cue('Wind on the ridge',429,13.60,sky-8,sky+5,sky+12,sky+27,-31,145,5600)
    cue('Trail step',429,14.76,dog+1,dog+9,dog+13,dog+19,-25.5,95,5400,True)
    cue('Distant tide',287,11.16,dog+4,dog+17,dog+23,dog+52,-33,145,1600)
    cue('Shore break',439,1.20,coast-10,coast+2,coast+14,coast+42,-25.8,95,6300)
    cue('Foam',2,6.0,sea-10,sea+9,sea+17,min(sea+46,end-3),-28,140,7800)
    cue('Final wash',20,5.00,sun-6,sun+6,end-7,end,-25,125,5300)
    return out


def build(home,shots,music,library,*,events=None):
    import qa
    if events is None:events=plan(shots,library)
    if not events:return [music],music
    base=cinema.decode_sound(music,48000,2).astype(float)
    n=shots[-1]['end']*1600
    if base.shape!=(n,2):raise ValueError('Invalid music length')
    stems={'Music':base,'Location':np.zeros_like(base),'Accents':np.zeros_like(base)}
    duck=np.zeros(n)
    for event in events:
        a,b,c,d=[event[k]*1600 for k in ('start','peak','end','hold')]
        seconds=.136 if event['echo'] else (c-a)/48000+.015
        wave=cinema_mix.process(event['source'],event['at'],seconds,event['highpass'],event['lowpass'])
        if event['echo']:
            # Stagger the stereo reflections. Only the actual recorded strike feeds the tail.
            sample=wave.copy()
            sample[-960:]*=np.linspace(1,0,960)[:,None]
            padded=np.zeros((c-a,2))
            padded[:len(sample)]=sample
            for j,delay in enumerate([.037,.071,.095,.143,.193,.241,.308,.385,.472,.59,.72,.81]):
                shift=round(48000*delay)
                padded[shift:shift+len(sample)]+=sample[:,::(-1 if j%2 else 1)]*(.47*.82**j)
            wave=padded
        cinema_mix.layer(stems[event['track']],wave,a,b,c,event['rms'],hold=d,reverse=event['reverse'])
        if event['track']=='Accents' or a==0 or c==n:
            level=2.4 if a==0 or c==n else 1.5
            lo=max(0,b-9400)
            hi=min(n,b+d+16600)
            curve=np.r_[np.sin(np.linspace(0,np.pi/2,b-lo,endpoint=False))**2,np.ones(d),
                         np.cos(np.linspace(0,np.pi/2,hi-b-d))**2]
            duck[lo:hi]=np.maximum(duck[lo:hi],curve*level)
    base*=10**(-duck[:,None]/20)
    combined=sum(stems.values())
    gain=.85/max(.85,*[np.max(abs(y)) for y in [combined,*stems.values()]])
    ref=home/'reference.wav'
    cinema_mix.wav(ref,combined*gain)
    levels=qa.ffmpeg_scan(ref,hw=False)
    adjust=min(-14.35-levels['lufs'],-1.75-levels['tp'])
    gain*=10**(adjust/20)
    files=[]
    for key,y in stems.items():
        p=home/(key+'.wav')
        cinema_mix.wav(p,y*gain)
        files.append(p)
    cinema_mix.wav(ref,combined*gain)
    footage.write(home/'sound-plan.json',events)
    return files,ref
