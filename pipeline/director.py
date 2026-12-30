"""FreeFrame director. Rank library moments, shape a story to local audio and review a cut."""
import argparse
import json
import math
from pathlib import Path

import numpy as np

import cinema
import director_taste as taste
from director_vision import HOME, read_rows, scan
import footage

# These are editable starting briefs. Aesthetic intent comes from the brief,
# never from a claim about how a recording or a person feels.
BRIEFS = {
    'memory': [
        ('threshold', 'city travel room', 'doorway morning river'),
        ('gesture', 'portrait people water', 'hand seated boat turned'),
        ('reflection', 'water detail shore', 'ripples sun warm water'),
        ('gathering', 'ritual temple night', 'smoke petals light'),
        ('release', 'ritual people', 'priest lamp lift flame'),
        ('return', 'portrait walk shore', 'white shirt hair sea'),
        ('stillness', 'sunset land', 'sun silhouette sand')],
    'journey': [
        ('departure', 'road travel', 'empty mountain road mist'),
        ('traveller', 'ride walk portrait', 'red passenger turns'),
        ('ascent', 'land road', 'valley snow sun peaks'),
        ('crossing', 'water city temple', 'river waterfall steps'),
        ('arrival', 'ritual', 'yellow petals lamp priest'),
        ('companion', 'walk portrait shore', 'dog cliff ocean'),
        ('horizon', 'sunset land', 'sun silhouette water')],
    'pulse': [
        ('launch', 'ride road', 'rider helmet motion'),
        ('rush', 'road travel ride', 'bridge curves rock valley'),
        ('colour', 'land sky water', 'flags wind bright'),
        ('impact', 'water sport', 'splash waterfall'),
        ('crescendo', 'ritual', 'smoke petals flame lift'),
        ('break', 'walk shore', 'surf wave rocks'),
        ('coda', 'sunset portrait', 'gold sun sea')],
}
PROFILE = dict(framing='medium or wide, retain surroundings', movement='gentle slow motion',
               canvas='upright 9:16', protect=['petals', 'lamp lift', 'hair sweep'],
               source='Explicit instructions, project AGENTS.md')
STOP = set('the for and of a an to in at is up or by with from through into this as on near'.split())


def catalogue(rows, signals):
    result = []
    for r in rows:
        frames = signals[r['id']]['frames']
        for m in r['moments']:
            center = (m['start']+m['end'])/2
            f = min(frames, key=lambda x: abs(x['t']-center))
            text = r['description']+' '+m['label']
            portrait = r['orientation']=='Portrait'
            wide = not portrait and r['role'] in ('ride','portrait','people','walk')
            result.append(dict(asset=r['id'], num=r['num'], role=r['role'], start=m['start'],
                end=m['end'], description=r['description'], label=m['label'], basis=m['basis'],
                fps=r['fps'], duration=r['duration'], transfer=r['transfer'],
                terms=set(footage.words(text))-STOP, pick=r['pick'], signal=f,
                composition='wide panel' if wide else 'full height' if portrait else 'check crop',
                related={s['num'] for s in r['related'] if s.get('score',0)>.9}))
    return result


def load_pool():
    signals = footage.load(HOME/'signals.json', {})
    rows = read_rows()
    if not rows or any(r['id'] not in signals for r in rows):
        raise ValueError('Refresh with vw director scan first')
    return catalogue(rows, signals)


def musical_map(samples, rate=24000):
    samples = np.asarray(samples).ravel()
    if not len(samples) or not np.isfinite(samples).all() or np.max(abs(samples))<1e-5:
        raise ValueError('Supply audible local audio')
    cues = cinema.analyze(samples, rate)
    n = round(cues['duration']*30)
    if n < 90:
        raise ValueError('Use at least three seconds')
    # 500 ms relative levels and onset density. Sparse passages need room to breathe.
    levels = []
    for frame in range(0, n, 15):
        w = samples[round(frame*rate/30):round((frame+15)*rate/30)]
        db = 20*np.log10(max(1e-7,float(np.sqrt(np.mean(w.astype(float)**2)))))
        strength = sum(min(a['strength'],2) for a in cues['attacks'] if frame<=a['frame']<frame+15)
        levels.append([frame, round(float(db),2), round(strength,3)])
    x = np.array(levels, dtype=float)[:,1:]
    lo,hi = np.percentile(x,[10,90],axis=0)
    energy = np.clip((x-lo)/np.maximum([4,1],hi-lo),0,1) @ [.45,.55]
    cues['envelope'] = [dict(frame=f, db=db, attacks=s, drive=round(float(e),3))
                        for (f,db,s),e in zip(levels,energy)]
    density = len(cues['attacks'])/cues['duration']
    cues['character'] = 'sparse' if density<1.4 else 'driving' if density>3.5 else 'flowing'
    cues['frames'] = n
    return cues


def pacing(cues, style, length_factor=1.0):
    """Variable-length shots on attacks. Fall back to a neutral grid in quiet sections."""
    n = cues['frames']
    goal = {'memory':57,'journey':43,'pulse':30}[style]*length_factor
    starts = [0]
    if cues.get('grid'):
        starts=cues['grid']['frames'][:-1]
    while not cues.get('grid'):
        a = starts[-1]
        drive = cues['envelope'][a//15]['drive']
        length = round(goal*(1.28-.55*drive))
        if n-a < length+max(18, goal*.55):
            break
        hits = [v for v in cues['attacks'] if a+max(18,.67*length)<=v['frame']<=min(a+1.33*length,n-18)]
        def quality(h):
            f = h['frame']
            change = any(abs(f-30*t)<=4 for t in cues['section_changes'])
            return h['strength']+.45*change-2.8*abs(f-a-length)/length
        starts.append(max(hits,key=quality)['frame'] if hits else a+length)
    template = BRIEFS[style]
    result = []
    for i, (a,b) in enumerate(zip(starts, starts[1:]+[n])):
        k = round((len(template)-1)*i/max(1,len(starts)-1))
        name, roles, query = template[k]
        inside = [h for h in cues['attacks'] if a+4<=h['frame']<b-3]
        hit = max(inside,key=lambda h:h['strength']-.9*abs((h['frame']-a)/(b-a)-.58),default=None)
        result.append(dict(start=a,end=b,beat=name,roles=roles,query=query,
                           cue=hit['frame'] if hit else (a+b)//2,
                           cue_type='attack' if hit else 'hold'))
    if cues.get('grid'):
        from director_beats import decorate
        return decorate(result,cues['grid'])
    return result


def ranking(pool, slot, model, prompt=''):
    """Score concrete evidence. No credit for being in an old cut."""
    roles = slot.get('roles','').split()
    terms = set(footage.words(slot.get('query','')))-STOP
    aliases = set(footage.words(footage.expand(slot.get('query',''))))-terms
    theme = set(footage.words(prompt))-STOP
    need = (slot['end']-slot['start'])/30
    best = {}
    for c in pool:
        pref = model.score(c)
        f = c['signal']
        if not math.isfinite(pref) or c['duration'] < need*.5 or c['transfer'] not in ('HLG','Rec.709'):
            continue
        matches = c['terms'] & terms
        role = not roles or c['role'] in roles
        if not role and not matches:
            continue
        if f['face']>.48 or f['clipped']>.28:
            continue
        parts = dict(role=2.4 if role else 0, subject=1.45*len(matches)+.34*min(3,len(aliases&c['terms'])),
                     theme=.95*len(theme&c['terms']), editorial=.72*int(c['pick']), personal=pref,
                     action=.25 if c['basis'] in ('manual','candidate') else 0,
                     slow=.75 if c['fps']>=55 else -.55, framing=.55 if c['composition']=='full height' else 0,
                     risk=-3.5*max(f['face']-.18,0)-2.5*f['clipped']-.55*(f['detail']<12))
        score = round(sum(parts.values()),3)
        rec = dict(candidate=c, score=score, parts=parts, matches=sorted(matches))
        if c['asset'] not in best or best[c['asset']]['score']<score:
            best[c['asset']] = rec
    return sorted(best.values(),key=lambda r:(-r['score'], r['candidate']['num']))


def describe(r):
    c = r['candidate']
    return dict(num=c['num'], asset=c['asset'], description=c['description'], role=c['role'],
                range=[c['start'], c['end']], label=c['label'], framing=c['composition'],
                score=r['score'], matched=r['matches'], factors=r['parts'],
                slow='native' if c['fps']>=55 else 'check interpolation',
                sample_at=c['signal']['t'])


def select(pool, slots, model, prompt='', options=None, width=20):
    """Beam search with distinct sources and continuity penalties.

    Optional pools contain camera-checked options per slot. Alternates are always
    discovered across the index and are proposals, never silently inserted.
    """
    ranked = [ranking(pool,s,model,prompt) for s in slots]
    beam = [(0., [], set())]
    for i, choices in enumerate(ranked):
        if options is not None:
            choices = [r for r in choices if r['candidate']['num'] in options[i]]
        next_beam = []
        for total, chosen, used in beam:
            prev = chosen[-1]['candidate'] if chosen else None
            seen = 0
            for r in choices:
                c = r['candidate']
                if c['num'] in used:
                    continue
                penalty = 1.4*bool(c['related']&used)
                if prev:
                    delta = np.mean(np.abs(np.array(c['signal']['signature'])-prev['signal']['signature']))
                    penalty += 2.0*(delta<.07)+.45*(prev['role']==c['role'])
                next_beam.append((total+r['score']-penalty,chosen+[dict(r,penalty=round(float(penalty),3))],used|{c['num']}))
                seen += 1
                if seen==10:
                    break
        if not next_beam:
            raise ValueError(f'No eligible fresh source for slot {i+1} ({slots[i]["beat"]}). Review constraints.')
        beam = sorted(next_beam,key=lambda b:-b[0])[:width]
    _, chosen, used = beam[0]
    result = []
    for s, r, choices in zip(slots, chosen, ranked):
        alt = [describe(a) for a in choices if a['candidate']['num'] not in used][:3]
        result.append(dict(**s, selection=describe(r), variety_penalty=r['penalty'], alternatives=alt))
    return result


def make_plan(audio, out, style=None, prompt='', scope='travel', start=0., duration=None):
    if out.exists():
        raise FileExistsError(out)
    if not math.isfinite(start) or start<0 or (duration is not None and
            (not math.isfinite(duration) or duration<3)):
        raise ValueError('Use a nonnegative start and at least three seconds of music')
    pool = load_pool()
    model = taste.Taste(taste.history(scope=scope),pool)
    music = musical_map(cinema.decode_sound(audio,start=start,duration=duration))
    if duration is not None and abs(music['duration']-duration)>.001:
        raise ValueError('The requested excerpt runs past the end of the recording')
    music['source_start'] = start
    direction = style or model.style or 'journey'
    slots = pacing(music,direction)
    result = dict(style=direction, profile=PROFILE, prompt=prompt, audio=str(audio.resolve()),
                  status='Review source motion, crop and sound before conforming', music=music,
                  decisions=[e['id'] for e in model.events], story=select(pool,slots,model,prompt))
    footage.write(out,result)
    print(direction, music['character'], len(slots), 'shots',out.resolve())


def main(argv=None):
    footage.lower_priority()
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='op',required=True)
    sub.add_parser('scan')
    sub.add_parser('index-moments',help='Index upright frames for offline visual and story search')
    export = sub.add_parser('studio-export',help='Conform one queued Studio snapshot')
    export.add_argument('project')
    export.add_argument('key')
    direct=sub.add_parser('studio-direct',help='Direct a fresh beat-locked edit from a checked Studio export')
    direct.add_argument('project')
    direct.add_argument('key')
    direct.add_argument('--title',required=True)
    direct.add_argument('--group',action='append',default=[],help='Interchangeable shots, one-based and comma separated')
    direct.add_argument('--palette',type=Path,help='Auditioned location sounds')
    direct.add_argument('--flight',type=Path,help='Reviewed Blender flight profile for these exact camera selects')
    for operation in ('studio-premiere','studio-verify','studio-resolve'):
        delivery = sub.add_parser(operation)
        delivery.add_argument('project')
        delivery.add_argument('key')
    compare = sub.add_parser('compare')
    compare.add_argument('manifest',type=Path)
    compare.add_argument('--build',action='store_true')
    plan = sub.add_parser('plan')
    plan.add_argument('audio',type=Path)
    plan.add_argument('--start',type=float,default=0.,help='Start in original audio seconds')
    plan.add_argument('--duration',type=float,help='Length of the reel in seconds')
    plan.add_argument('--style',choices=taste.STYLES)
    plan.add_argument('--prompt',default='')
    plan.add_argument('--out',type=Path,required=True)
    feedback = sub.add_parser('vote')
    feedback.add_argument('action',choices=['keep','avoid','replace','style'])
    feedback.add_argument('subject')
    feedback.add_argument('other',nargs='?')
    feedback.add_argument('--reason',default='')
    sub.add_parser('history')
    sub.add_parser('undo').add_argument('id',type=int)
    review = sub.add_parser('review')
    review.add_argument('video',type=Path)
    review.add_argument('shots',type=Path)
    review.add_argument('--mix',type=Path,required=True)
    review.add_argument('--music',type=Path,required=True)
    review.add_argument('--out',type=Path,required=True)
    for name in ('history','undo','vote','plan'):
        sub.choices[name].add_argument('--scope',default='travel')
    a = p.parse_args(argv)
    if a.op=='scan':
        return scan()
    if a.op=='index-moments':
        import director_semantic
        scan()
        return director_semantic.build()
    if a.op=='studio-export':
        from director_studio import worker
        return worker(a.project,a.key)
    if a.op=='studio-direct':
        from director_adaptive import create
        return create(a.project,a.key,a.title,[[int(v)-1 for v in g.split(',')] for g in a.group],a.palette,a.flight)
    if a.op=='studio-resolve':
        from director_resolve import deliver
        return deliver(a.project,a.key)
    if a.op in ('studio-premiere','studio-verify'):
        from director_premiere import send, verify
        return (send if a.op=='studio-premiere' else verify)(a.project,a.key)
    if a.op=='compare':
        from director_compare import build, launch
        return (build if a.build else launch)(a.manifest.resolve())
    if a.op=='review':
        from director_review import review_cut
        return review_cut(a.video,footage.load(a.shots),a.mix,a.music,a.out)
    if a.op=='plan':
        return make_plan(a.audio,a.out,a.style,a.prompt,a.scope,a.start,a.duration)
    if a.op=='history':
        print(json.dumps(taste.history(scope=a.scope),indent=2))
    elif a.op=='undo':
        taste.undo(a.id,scope=a.scope)
    else:
        ids = {str(r['num']):r['id'] for r in read_rows()}
        def resolve(value):
            if value not in ids:
                p.error('Unknown library number')
            return ids[value]
        print('Decision',taste.record(a.action,a.subject if a.action=='style' else resolve(a.subject),
                                     resolve(a.other) if a.other else None,a.reason,scope=a.scope))


if __name__=='__main__':
    main()
