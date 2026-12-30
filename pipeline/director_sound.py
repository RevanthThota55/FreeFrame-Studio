"""Opt-in, editable location and accent stems from the owner's curated recordings."""
from pathlib import Path
import re
import numpy as np
import cinema
import cinema_mix
import footage
from director_vision import HOME

PROFILE = HOME / 'field.json'


def events(shots, palette):
    """Use the action, not the previous edit's position, to time each sound."""
    out = []
    for i,shot in enumerate(shots):
        words = set(re.findall('[a-z]+', (shot['description']+' '+shot['name']).lower()))
        for track in ('Location', 'Accents'):
            sound = next((v for v in palette if v['track']==track and words.intersection(v['terms'])), None)
            if sound is None:
                continue
            cue = shot['cue']
            start = max(shot['start'], cue-sound['lead'])
            end = min(shot['end'], start+sound['length'])
            if track=='Location' and shot.get('finish',{}).get('sound')=='bridge':
                # Carry location sound across an edit and keep the accent pinned to the action.
                start=max(0,shot['start']-8, min(start, cue-sound['lead']-9))
                end=min(shots[-1]['end'],shot['end']+10,start+sound['length'])
                if out and any(e['name']==sound['name'] and e['end']>=start for e in out[-3:]):
                    continue
            if start < cue < end-1:
                out.append(dict(sound, start=start, peak=cue, end=end, shot=shot['num']))
    return out


def build(home, shots, music):
    import qa
    plan = events(shots, footage.load(PROFILE))
    if not plan:
        return [music], music
    stems = {'Music':cinema.decode_sound(music,48000,2).astype(float)}
    for ev in plan:
        stem = stems.setdefault(ev['track'], np.zeros_like(stems['Music']))
        a,b,c = [ev[k]*1600 for k in ('start','peak','end')]
        wave = cinema_mix.process(ev['source'],ev['at'],(c-a)/48000+.04,ev['highpass'],ev['lowpass'])
        cinema_mix.layer(stem,wave,a,b,c,ev['rms'],reverse=ev.get('reverse',False))
    bridge_cues={s['cue'] for s in shots if s.get('finish',{}).get('sound')=='bridge'}
    if bridge_cues:
        # Gently clear space for a foreground sound using a sample-aligned cosine envelope.
        duck=np.zeros(len(stems['Music']))
        for event in plan:
            if event['track']!='Accents' or event['peak'] not in bridge_cues:continue
            center=event['peak']*1600
            a,b=max(0,center-9600),min(len(duck),center+14400)
            shape=np.r_[np.sin(np.linspace(0,np.pi/2,center-a,endpoint=False))**2,
                        np.cos(np.linspace(0,np.pi/2,b-center))**2]
            duck[a:b]=np.maximum(duck[a:b],shape)
        stems['Music']*=10**(-1.4*duck[:,None]/20)
    mix = sum(stems.values())
    mixfile = home/'reference.wav'
    gain = min(1., .9/max(.001,np.max(abs(mix))))
    cinema_mix.wav(mixfile,mix*gain)
    levels = qa.ffmpeg_scan(mixfile,hw=False)
    if levels['tp'] is None or levels['lufs'] is None:
        raise ValueError('Cannot measure location mix')
    gain *= 10**(min(-14.3-levels['lufs'],-1.7-levels['tp'])/20)
    paths = []
    for name in ('Music','Location','Accents'):
        if name in stems:
            paths.append(home/(name+'.wav'))
            cinema_mix.wav(paths[-1],stems[name]*gain)
    cinema_mix.wav(mixfile,mix*gain)
    footage.write(home/'sound-plan.json',plan)
    return paths,mixfile
