"""Local Studio production. Planning never calls an editor or a rendering worker."""
import argparse
import json
import math
from pathlib import Path

import director_reference as reference
import director_story as story
import director_studio as studio
import footage


def assess(project, cut, model, assets):
    studio.beats.validate(cut, project['offset'], project['frames'])
    cursor = 0
    seen = set()
    scores = []
    reasons = []
    guide_path = None
    if project.get('reference'):
        guide_path = dict(reference.guides()).get(project['reference'])
        if guide_path is None:
            raise ValueError('Reference unavailable')
    for s in cut['shots']:
        key = s['asset']
        row = assets[key]
        if key in seen or model.votes.get(key) == -1:
            raise ValueError('Repeated or excluded recording')
        seen.add(key)
        if guide_path and any(Path(p).is_file() and guide_path.samefile(p) for p in row['paths']):
            raise ValueError('Reference cannot be used as camera footage')
        if not story.camera_source(row) or not any(Path(p).is_file() for p in row['paths']):
            raise ValueError(f"Missing original #{s['num']}")
        if s['start'] != cursor or not cursor <= s['cue'] < s['end']:
            raise ValueError('Gap, overlap or misplaced action')
        cursor = s['end']
        lo, hi, speed = studio.bounds(row, s)
        if not lo-.001 <= s['camera'] <= hi+.001:
            raise ValueError('Insufficient camera handles')
        studio.finish.curve(s, row, speed)
        e = s['evidence']
        quality = story.quality(row['samples'], s['camera'], s.get('guide_light'))
        score = quality + 2*e['visual'] + .12*e['personal'] - .05*abs(e['variety'])
        if not math.isfinite(score):
            raise ValueError('Invalid camera evidence')
        scores.append(score)
        if quality < 0:
            reasons.append(f"Inspect exposure or sharpness on #{s['num']}")
    if not scores or cursor != project['frames']:
        raise ValueError('Incomplete timeline')
    return dict(style=cut['key'], score=round(sum(scores)/len(scores), 4),
                shots=len(scores), notes=reasons)


def verify(home, project, cut):
    result = footage.load(home/'result.json')
    report = footage.load(home/'verification.json')
    n = project['frames']
    if (result['key'] != home.name or result['revision'] != cut['revision']
            or result['style'] != cut['key'] or report['errors'] or result['frames'] != n
            or report['frames'] != n or not report['sync'] or not result['checks']
            or not Path(report['video']).is_file() or studio.media(report['video']) != result['file']):
        raise ValueError('Delivery evidence missing or inconsistent')
    # The QA contact sheet is a review aid. Require a substantive check as well.
    checks_run = [r for r in result['checks']
                  if not (r.get('level') == 'INFO' and r.get('check') == 'sheet')]
    if not checks_run or any(r.get('level') not in ('PASS','WARN') for r in checks_run):
        raise ValueError('Failed delivery checks')
    timeline = footage.load(home/'timeline.json')
    sources = footage.load(home/'source-map.json')
    tracks = studio.cinema_timeline.validate(timeline)
    options=cut.get('creative',{})
    if options.get('independent_cuts') and not (result.get('independent_cuts') and report.get('independent_cuts')):
        raise ValueError('Independent shot starts were not verified')
    if options.get('soundscape'):
        info=footage.load(home/'soundscape.json')
        printed=[(Path(c['file']),c['start'],c['end']) for c in timeline['clips'] if c['track'].startswith('A')]
        if (not info or info!=report.get('soundscape_report') or info!=result.get('soundscape_report')
                or info.get('samples')!=1600*n or info.get('frames')!=n or not info.get('stems')
                or printed!=[(home/(name+'.wav'),0,n) for name in info['stems']]):
            raise ValueError('Camera soundscape delivery does not match the checked stems')
    if (timeline['frames'] != n or any(len(items) != len(cut['shots'])
            for items in (sources,tracks['V1'],timeline['markers'])) or any(
                any(r[k] != s[k] for k in ('asset','num','start','end','cue'))
                or r['source_time'] != s['camera'] or clip['file'] != r['file']
                or (clip['start'],clip['end']) != (s['start'],s['end'])
                or marker['frame'] != s['start' if cut.get('grid') else 'cue']
                for r,s,clip,marker in zip(sources,cut['shots'],tracks['V1'],timeline['markers']))):
        raise ValueError('Timeline or source mismatch')
    if any(not Path(c['file']).is_file() for c in timeline['clips']):
        raise ValueError('Offline timeline media')
    for w in report['sync']:
        if not (abs(w['lag_ms']) <= 1 and .97 <= w['correlation'] <= 1.00001):
            raise ValueError('Soundtrack mismatch')
    checks = report['checks']
    if (len(checks) != len(cut['shots']) or any(
            r['errors'] or any(r[k] != s[k] for k in ('num','start','end'))
            for r,s in zip(checks,cut['shots']))):
        raise ValueError('Shot verification mismatch')
    if cut.get('grid') and report.get('beat_sync',{}).get('cuts') != len(checks)-1:
        raise ValueError('Missing beat verification')
    warnings = [r['msg'] for r in result['checks'] if r['level']=='WARN']
    return dict(video=report['video'], windows=len(report['sync']), notes=result['notes']+warnings,
                export=home.name, timeline=str(home/'timeline.json'))


def produce(title, music, prompt, duration, *, start=0, style=None, guide=None,
            scope='travel', every_beat=False, field=False, palette=None, execute=False,
            sequence=False, moments=False, continuity=False, pacing=None,
            soundscape=False, independent_cuts=False):
    if guide and style not in (None,'journey'):
        raise ValueError('A guide requires Journey')
    if palette and not every_beat:
        raise ValueError('Adaptive palettes require --every-beat')
    if every_beat and field and not palette:
        raise ValueError('Supply --palette with auditioned local sounds for beat mode')
    field = field or bool(palette)
    only = 'journey' if guide else style
    project,cues,model,assets = studio.generate(
        title,music,start,duration,prompt,field,True,guide,every_beat,
        draft_only=True,scope=scope,only=only,sequence=sequence,moments=moments,continuity=continuity,
        pacing=pacing,soundscape=soundscape,independent_cuts=independent_cuts)
    audit = dict(scope=scope, decisions=project['decisions'], preferred=model.style,
                 candidates=[], rejected=project['rejected'], status='planned')
    valid = []
    for cut in project['cuts']:
        try:
            review = assess(project,cut,model,assets)
        except ValueError as exc:
            audit['rejected'].append(dict(style=cut['key'],reason=str(exc)))
            continue
        audit['candidates'].append(review)
        valid.append((review,cut))
    if not valid:
        raise ValueError(f"No valid direction: {audit['rejected']}")
    review,cut = max(valid,key=lambda pair:(pair[0]['style']==model.style,pair[0]['score']))
    audit.update(selected=cut['key'], notes=review['notes'][:])
    if cut.get('creative'):
        audit['options']=cut['creative']
        if sequence:
            audit['sequence_report']=cut['sequence_report']
    if execute:
        studio.refine(cut,assets,field=field)
        if moments:
            audit['moment_report']=cut['moment_report']
        if pacing:
            audit['pacing_report']=cut['pacing_report']
    if guide:
        audit['match'] = reference.match(cut['shots'],project['guide'],every_beat)
    if every_beat:
        cut['treatment']='adaptive'
        if palette:
            sounds=footage.load(Path(palette))
            required={'track','asset','terms','name','lead','length','hold','at','rms','highpass','lowpass'}
            if not isinstance(sounds,list) or not sounds or any(
                    not isinstance(r,dict) or not required.issubset(r) or r['asset'] not in assets
                    or r['track'] not in ('Location','Accents') for r in sounds):
                raise ValueError('Invalid adaptive sound palette')
            cut['palette']=sounds
    final = assess(project,cut,model,assets)
    audit['notes'] = final['notes']
    if not execute and (moments or continuity):
        audit['notes'].append('Camera timing and colour checks run only with --execute.')
    if not execute and (pacing or soundscape or independent_cuts):
        audit['notes'].append('Pacing, location mixing and revision-ready encoding run only with --execute.')
    if audit.get('pacing_report',{}).get('unavailable'):
        audit['notes'].append('Inspect unchecked shots in the pacing report.')
    if audit.get('moment_report',{}).get('unavailable'):
        audit['notes'].append('Inspect unchecked camera cues in the moment report.')
    audit['selection'] = [dict(number=s['num'],frame=s['start'],cue=s['cue'],
                               personal=s['evidence']['personal'],traits=s['evidence']['traits'])
                          for s in cut['shots']]
    if not execute:
        return audit
    project.update(cuts=[cut],scope=scope)
    root = studio.folder(project['id'])
    root.mkdir(parents=True,exist_ok=False)
    footage.write(root/'cues.json',cues)
    footage.write(root/'project.json',project)
    audit.update(project=project['id'],status='producing')
    log = root/'production.json'
    footage.write(log,audit)
    try:
        key = studio.snapshot(project,cut['key'],cut['revision'])
        audit['export']=key
        studio.worker(project['id'],key)
        home = root/'exports'/key
        delivery = verify(home,project,cut)
        audit['delivery']=delivery
        if continuity:
            audit['continuity_report']=footage.load(home/'continuity.json')
        if soundscape:
            audit['soundscape_report']=footage.load(home/'soundscape.json')
        audit['notes'].extend(delivery['notes'])
        if every_beat:
            audit['creative']=footage.load(home/'creative-review.json')
            audit['notes'].extend(r['reason'] for r in audit['creative']['inspect'])
        audit['status']='review' if audit['notes'] else 'verified'
    except Exception as exc:
        audit.update(status='failed',error=str(exc))
        raise
    finally:
        footage.write(log,audit)
    return audit


def main(argv):
    parser=argparse.ArgumentParser(description='Plan a Studio film. Only --execute produces media.')
    parser.add_argument('--guides',action='store_true',help='List local guide IDs')
    parser.add_argument('--title',default='Studio film')
    parser.add_argument('--music',help='Local Studio music name or absolute path under music')
    parser.add_argument('--prompt')
    parser.add_argument('--duration',type=float,default=15)
    parser.add_argument('--start',type=float,default=0)
    parser.add_argument('--scope',default='travel')
    parser.add_argument('--style',choices=studio.STYLES)
    parser.add_argument('--guide',help='Local guide ID, selects Journey')
    parser.add_argument('--every-beat',action='store_true')
    parser.add_argument('--field',action='store_true')
    parser.add_argument('--sequence',action='store_true',help='Compare neighbouring views while planning the story')
    parser.add_argument('--moments',action='store_true',help='Check automatic camera cues during --execute')
    parser.add_argument('--continuity',action='store_true',help='Balance compatible shots on export, skipping layered treatments')
    parser.add_argument('--pacing',choices=('anticipate','linger'),
                        help='Allow extra time before or after camera actions during --execute. Beat locks take priority.')
    parser.add_argument('--soundscape',nargs='?',const=True,default=False,type=Path,metavar='PROFILE',
                        help='Replace the timing track with reviewed location sound. The local JSON profile can restrict eligible scenes.')
    parser.add_argument('--independent-cuts',action='store_true',
                        help='Encode each main shot with an independent start for precise later revisions')
    parser.add_argument('--palette',type=Path,help='Auditioned adaptive sound palette for beat mode')
    parser.add_argument('--execute',action='store_true')
    args=vars(parser.parse_args(argv))
    if args.pop('guides'):
        for key,path in reference.guides():
            print(key,path)
        return
    if not args['music'] or not args['prompt'] or not args['prompt'].strip():
        parser.error('Supply --music and --prompt')
    print(json.dumps(produce(**args),indent=2,allow_nan=False))
