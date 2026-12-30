"""Evidence-based story search across known clips and previously unlabelled camera times."""
import math
import re
from pathlib import PureWindowsPath

import numpy as np

import director
import director_reference as ref
import director_semantic as semantic
import footage


def chapters(prompt):
    text=re.sub(r'(?i)^.*?\b(?:starts?|opens?|begins?)\s+(?:with|on)\s+', '', prompt.strip())
    text=re.split(r'(?i)[.!?]\s+(?:keep|make|use|let)\b',text,maxsplit=1)[0]
    text=re.sub(r'(?i)\b(?:and\s+)?(?:builds?|ends?|closes?|finishes?|moves?)\s+(?:with|on|into|at)\s+', ' > ',text)
    parts=[s.strip(' .–-') for s in re.split(r'\s*(?:[>,;\n→]|(?:\band\s+)?\bthen\b)\s*',text,flags=re.I)]
    parts=[re.split(r'(?i)\.\s+(?:keep|make|use|let)\b',s)[0] for s in parts if s and s.lower()!='and']
    if len(parts)>24:raise ValueError('Use at most 24 story beats.')
    return parts


def camera_source(row):
    """Retain derivatives in the library, keep labelled exports out of automated story cuts."""
    if re.search(r'\b(?:render|montage|older edit|existing edit|reel export)\b',row['description'],re.I):
        return False
    return any(not re.search(r'(?:^|[_ -])(?:export|montage|render|edited)(?:$|[_ .-])',
                             PureWindowsPath(p).name,re.I) for p in row['paths'])


def supporting_scenes(text,count):
    """Build approach and exit shots for a broad chapter, retaining its requested action once."""
    if count<=1:return [text]
    options=[
        (r'petal|harathi|aarti|ritual|spiritual|ceremony|priest',
         ['wide river boat approaching the evening ceremony','temple crowd and lights at night',
          'priest raising incense smoke','priest lifting a flaming lamp overhead','lights reflected on river at night'],.54),
        (r'sunset|dusk|twilight',
         ['waves breaking on the shore','quiet cliff path above the sea','silhouettes walking on wet sand',
          'shoreline at dusk with gentle waves'],1.),
        (r'mountain|snow|peaks|misty',
         ['mist on mountains above a valley','empty mountain road in clouds','prayer flags in the wind',
          'river waterfall through mountain rocks'],0.),
        (r'coast|cliff|sea\b|beach|ocean',
         ['forest headland above the sea','waves breaking on rocks','walker on a cliff above the ocean'],.6),
        (r'motorcycle|bike|rider',
         ['empty road mountain valley','motorcycle handlebars around a bend','red passenger on a motorcycle'],.6),
        (r'boat|riverfront|ghat',
         ['steps down to the river','wooden boat bow on the river','hand over water from boat',
          'temples on the river bank','river lights at dusk'],.5)]
    for pattern,sequence,where in options:
        if not re.search(pattern,text,re.I):continue
        k=round((count-1)*where)
        scenes=[sequence[round((len(sequence)-1)*i/max(1,count-2))] for i in range(count-1)]
        scenes.insert(k,text)
        return scenes
    return [text]*count


def schedule(cues,style,prompt,guide):
    slow=re.search(r'\b(?:slow|slower|unhurried|lingering)\b',prompt,re.I)
    slots=director.pacing(cues,style,1.3 if slow else 1.)
    if guide and style=='journey' and not cues.get('grid'):
        slots=ref.guide_slots(cues,guide) or slots
    parts=chapters(prompt)
    if not parts:raise ValueError('Describe a scene or a sequence of scenes.')
    if cues.get('grid') and len(parts)>len(slots):
        raise ValueError('More scenes than complete beats. Shorten the story or extend the music.')
    while len(slots)<len(parts):
        k=max(range(len(slots)),key=lambda i:slots[i]['end']-slots[i]['start'])
        a,b=slots[k]['start'],slots[k]['end']
        if b-a<36:raise ValueError('More scenes than available shots. Extend the music or shorten the brief.')
        mid=(a+b)//2
        slots[k:k+1]=[dict(start=x,end=y,cue=(x+y)//2,cue_type='hold') for x,y in [(a,mid),(mid,b)]]
    order=[round(i*(len(parts)-1)/max(len(slots)-1,1)) for i in range(len(slots))]
    expanded={j:iter(supporting_scenes(parts[j],order.count(j))) for j in set(order)}
    for s,j in zip(slots,order):
        text=next(expanded[j])
        s['brief_scene']=parts[j]
        s['beat']=text[:54].capitalize()
        s['query']=text
        s['chapter']=j+1
        if guide and style=='journey':
            mid=(s['start']+s['end'])/2/cues['frames']*guide['frames']
            segment=next(m for m in guide['segments'] if m['start']<=mid<m['end'])
            s.update(guide_light=segment['light'],guide_motion=segment['movement'])
    # A leading library number pins one take to this chapter. Keep its surrounding
    # coverage open and reserve the pinned take even if a prior scene matches it.
    pins=set()
    for j,part in enumerate(parts):
        match=re.match(r'^#(\d+)\b',part)
        if not match:continue
        num=int(match[1])
        positions=[i for i,x in enumerate(order) if x==j and slots[i]['query']==part]
        if num in pins or not positions:
            raise ValueError('Use each camera number once and allow one shot per pinned scene.')
        selected=slots[positions[len(positions)//2]]
        selected['pinned']=num
        suffix=part[match.end():]
        if suffix.startswith('@'):
            t=re.match(r'^@([0-9]+(?:\.[0-9]+)?)(?:\s|$)',suffix)
            if not t:raise ValueError('Use a camera number and time in seconds, like #204@38.')
            selected['pinned_time']=float(t[1])
        for i in positions:
            slots[i]['query']=re.sub(r'^#\d+(?:@[\d.]+)?\s*','',part) or 'camera shot'
            slots[i]['beat']=slots[i]['query'][:54].capitalize()
        pins.add(num)
    return slots


def anchor(row,t,query):
    """Prefer a checked action when the query names it. Otherwise use the relevant sample."""
    words=set(footage.words(query))-director.STOP
    moments=[m for m in row['moments'] if m.get('source_cue') is not None and m['basis']=='manual']
    def value(m):
        overlap=len(words.intersection(footage.words(m['label'])))
        distance=abs(m['source_cue']-t)
        return overlap-.09*distance
    if moments:
        best=max(moments,key=value)
        if value(best)>.3 or abs(best['source_cue']-t)<1.2:
            return best['source_cue'],'Reviewed cue'
    return t,'Visual match'


def quality(samples,at,light=None):
    pos=min(range(len(samples)),key=lambda i:abs(samples[i]['t']-at))
    s=samples[pos]
    sharp=min(1,math.log1p(max(0,s['detail']))/6)
    exposure=s['luma']/255
    stability=1-min(1,abs(samples[max(0,pos-1)]['luma']-samples[min(len(samples)-1,pos+1)]['luma'])/110)
    risk=max(0,(.08-exposure)*8,(exposure-.90)*8)
    return round(float(.47*sharp+.28*stability-.8*risk-(.9*abs(exposure-light) if light is not None else 0)),3)


def candidates(pool,model,index,rows,query,visual=None):
    if visual is None:visual=index.scores(query)
    base=director.ranking(pool,dict(query=query,start=0,end=30),model)
    out=[]
    for item in base:
        c=item['candidate']
        row=rows[c['asset']]
        ids=index.by_num[row['num']]
        k=int(ids[np.argmax(visual[ids])])
        at,source=anchor(row,float(index.pts[k]),query)
        subject=item['parts']['subject']
        out.append(dict(row=row,c=c,key=k,at=at,source=source,visual=float(visual[k]),
                        combined=float(visual[k])+.013*subject,item=item))
    return sorted(out,key=lambda x:-x['combined'])


def search(rows,pool,model,query,index=None):
    index=index or semantic.current().validate(rows.values())
    ranked=candidates(pool,model,index,rows,query)
    # A short, exact description is stronger than resemblance alone. Reserve two
    # positions for the label search, leaving the first visual hit in place.
    labelled=sorted(ranked,key=lambda r:(-r['item']['score'],r['row']['num']))
    order=interleave([r['row']['num'] for r in ranked],[r['row']['num'] for r in labelled])
    by_num={r['row']['num']:r for r in ranked}
    ranked=[by_num[n] for n in order]
    return [dict(asset=r['row']['id'],num=r['row']['num'],camera=r['at'],
                 seconds=round(r['row']['duration'],1),role=r['row']['role'],description=r['row']['description'],
                 image='/media/'+(footage.LIB/nearest(r['row'],r['at'])['url']).relative_to(footage.ROOT).as_posix(),
                 match=r['source']) for r in ranked[:36]]


def interleave(combined,labelled):
    return list(dict.fromkeys([*combined[:1],*labelled[:2],*combined[1:]]))


def nearest(row,at):
    return min(row['samples'],key=lambda s:abs(s['t']-at))


def repeat_penalty(c,seen,index):
    """Check the whole path, including non-neighbours. Preserve related but distinct performances."""
    if not seen:return 0
    similar=max(float(np.dot(index.features[c['key']],index.features[s['key']])) for s in seen)
    if similar>=.965 and not c.get('pinned'):return math.inf
    related=any(s['c']['num'] in c['c']['related'] or c['c']['num'] in s['c']['related'] for s in seen)
    return max(0,similar-.845)*24+1.1*related+.32*(seen[-1]['c']['role']==c['c']['role'])


def choose(groups,index,width=12):
    beam=[(0.,[],set())]
    for i,choices in enumerate(groups):
        step=[]
        for prior,path,used in beam:
            accepted=0
            for c in choices:
                asset=c['c']['asset']
                if asset in used:continue
                cost=repeat_penalty(c,path,index)
                if not math.isfinite(cost):continue
                step.append((prior+c['score']-cost,path+[dict(c,penalty=round(cost,3))],used|{asset}))
                accepted+=1
                if accepted==8:break
        if not step:raise ValueError(f'No distinct camera take for shot {i+1}. Try a shorter cut or a broader scene.')
        beam=sorted(step,key=lambda x:-x[0])[:width]
    return beam[0][1]


def beat_preference(row,style):
    """Break close visual matches in favour of readable gestures, setting or motion."""
    text=row['description'].lower()
    if style=='memory':
        return 1.6*bool(re.search(r'\b(person|passenger|rider|hand|walker|shirt|seated|profile|turns?)\b',text))
    if style=='pulse':
        return 1.4*bool(re.search(r'\b(turns?|moves?|running|riding|lifts?|falling|raises?|breaking|spray|wind|crossing|waves?)\b',text))
    return 1.1*bool(re.search(r'\b(wide|valley|shore|path|ridge|mountains?|river|cliff|horizon|sky)\b',text))


class Story:
    def __init__(self,assets,pool,model,guide=None,index=None):
        self.assets=assets
        self.pool=pool
        self.model=model
        self.guide=guide
        self.index=index or semantic.current().validate(assets.values())
        self.cache={}

    def group(self,slot):
        import director_studio as films
        query=slot['query']
        if query not in self.cache:
            self.cache[query]=candidates(self.pool,self.model,self.index,self.assets,query)
        group=[]
        for r in self.cache[query]:
            row=r['row']
            if not camera_source(row):continue
            try:lo,hi,speed=films.bounds(row,slot)
            except ValueError:continue
            at=min(hi,max(lo,r['at']))
            if slot.get('pinned')==row['num']:
                if 'pinned_time' in slot:
                    at=slot['pinned_time']
                    if not lo<=at<=hi:
                        raise ValueError(f"Choose a time between {lo:.2f} and {hi:.2f}s for #{row['num']}.")
                    r=dict(r,at=at,source='Pinned moment')
                elif r['source']=='Visual match' and row.get('at') is not None:
                    at=min(hi,max(lo,row['at']))
                    r=dict(r,at=at,source='Library cue')
                ids=self.index.by_num[row['num']]
                key=int(ids[np.argmin(np.abs(np.asarray(self.index.pts)[ids]-at))])
                r=dict(r,key=key)
            light=slot.get('guide_light')
            c=r['c']
            parts=r['item']['parts']
            # Global prompts can include broad subjects. Keep visual alignment dominant.
            q=quality(row['samples'],at,light)
            merit=62*r['combined']+parts['personal']+.6*parts['editorial']+.68*parts['slow']+parts['risk']
            merit+=q+.35*parts['framing']-.3*min(3,abs(at-r['at']))
            if re.search(r'\b(spiritual|devotional)\b',query,re.I) and c['role'] in ('ritual','temple'):
                merit+=1.9
            if re.search(r'\b(sunset|dusk|twilight)\b',query,re.I) and c['role']=='sunset':
                merit+=1.5
            if row['fps']<48:merit-=.55
            group.append(dict(r,score=round(merit,3),time=at,quality=q))
        return sorted(group,key=lambda r:-r['score'])

    def plan(self,cues,style,prompt,prior=()):
        import director_studio as films
        slots=schedule(cues,style,prompt,self.guide)
        pins={s['pinned'] for s in slots if 'pinned' in s}
        groups=[]
        for i,s in enumerate(slots):
            options=self.group(s)
            if 'pinned' in s:
                options=[dict(o,pinned=True) for o in options if o['row']['num']==s['pinned']]
                if not options:
                    raise ValueError(f"Cannot use camera #{s['pinned']} for this scene. Check the library number and duration.")
            else:
                options=[o for o in options if o['row']['num'] not in pins]
                if cues.get('grid'):
                    # Choose a different angle when several are comparably relevant.
                    reused={c['shots'][i]['asset'] for c in prior}
                    options=[dict(o,score=o['score']+beat_preference(o['row'],style)
                                  -1.7*(o['row']['id'] in reused)) for o in options]
                    options.sort(key=lambda o:-o['score'])
            groups.append(options)
        if pins:
            # Do not spend the opening on a near duplicate of a later pinned take.
            fixed=[group[0] for group in groups if group and group[0].get('pinned')]
            groups=[[o for o in group if o.get('pinned') or
                     math.isfinite(repeat_penalty(o,fixed,self.index))] for group in groups]
        path=choose(groups,self.index)
        used={r['row']['id'] for r in path}
        shots=[]
        for s,r,choices in zip(slots,path,groups):
            row=r['row']
            selection=films.choice(row,s,r['time'])
            evidence=dict(method=r['source'] if abs(r['time']-r['at'])<.01 else 'Adjusted for trim',
                          visual=round(r['visual'],4),terms=r['item']['matches'],quality=r['quality'],
                          variety=r['penalty'],checked_at=selection['camera'])
            evidence['personal']=r['item']['parts']['personal']
            evidence['traits']=self.model.explain(r['c']) if hasattr(self.model,'explain') else {}
            alt=[a for a in choices if a['row']['id'] not in used][:3]
            shot=dict(s,**selection,name=s['beat'],evidence=evidence,
                      alternatives=[films.choice(a['row'],s,a['time']) for a in alt])
            shots.append(shot)
        return shots


def refine(cut,assets,finish=True,field=True):
    """Check a single draft cut in motion. No library writes or preference changes."""
    import director_motion
    import director_studio as films
    import director_finish
    for i,shot in enumerate(cut['shots']):
        row=assets[shot['asset']]
        lo,hi,_=films.bounds(row,shot)
        print('Motion',i+1,shot['name'],row['num'],shot['camera'],flush=True)
        report=director_motion.find(row,shot,shot['camera'],shot['query'],lo,hi,shot.get('guide_motion'))
        best=report['choices'][0]
        evidence=shot.setdefault('evidence',dict(method='Current cue',terms=[],checked_at=shot['camera']))
        evidence['sampled']=report['samples']
        evidence['initial']=shot['camera']
        evidence['initial_method']=evidence['method']
        # Keep reviewed markers when motion tracking is poor or proposes a distant event.
        if best['tracked'] and evidence['method'] not in ('Reviewed in motion','Pinned moment') and (evidence['method']!='Reviewed cue' or abs(best['at']-shot['camera'])<.28):
            shot.update(films.choice(row,shot,best['at']))
            shot['image']=best['image']
            evidence.update(checked_at=shot['camera'],method=best['kind'],motion=best)
        if finish and not shot.get('finish'):
            text=shot['query'].lower()
            color='honey' if re.search(r'sun|fire|lamp|gold|petal',text) else 'slate' if re.search(r'snow|mist|fog',text) else 'neutral'
            shot['finish']=dict(color=color,strength=65,motion='steady',sound='bridge' if field else 'straight',transition='auto' if i and not cut.get('grid') else 'cut')
            if row['fps']>=48 and re.search(r'fall|lift|petal|wind|wave|raise|waterfall|rise|turn',text):
                shot['finish']['motion']='arrive'
                try:director_finish.curve(shot,row,shot['speed'])
                except ValueError:shot['finish']['motion']='steady'
        director_finish.curve(shot,row,shot['speed'])
        print('Selected',shot['camera'],evidence['method'],flush=True)
