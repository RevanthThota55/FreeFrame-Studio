"""Experiment 06. Compare complete paths through Director's per-shot shortlists."""
from dataclasses import dataclass
import math
from pathlib import Path

import numpy as np

import director_story as story

# Relative evidence on the existing local image index. These are editorial cues,
# not object detections. Never compare scores from different model revisions.
VIEWS = (
    'a wide establishing view of a place with the surroundings in view',
    'a close view of an object or a small detail',
    'a person or thing in motion, action is clearly visible',
    'a quiet still view at the end of a journey',
)
MIN_GAIN = .35
WIDTH = 16


@dataclass(frozen=True)
class Take:
    choice: dict
    match: dict
    key: int
    subject: float
    scale: float
    movement: float
    light: float
    merit: float
    original: bool

    @property
    def asset(self):
        return self.choice['asset']


def purpose(i, n, style):
    if i == 0:
        return 'Open on action' if style == 'pulse' else 'Establish the place'
    if i == n - 1:
        return 'Give the ending room'
    return 'Bring the action closer'


def _take(choice, match, index, query, views, original):
    ids = index.by_num[choice['num']]
    k = int(ids[np.argmin(np.abs(np.asarray(index.pts)[ids] - choice['camera']))])
    wide, detail, movement, quiet = map(float, views[:, k])
    light = story.nearest(match['row'], choice['camera'])['luma'] / 255
    # Relative cues averaged over a fixed range so tiny differences stay tiny.
    scale = max(-1., min(1., (wide-detail) / .025))
    drive = max(-1., min(1., (movement-quiet) / .025))
    if not all(map(math.isfinite, [wide, detail, movement, quiet, light, query[k], match['score']])):
        raise ValueError('Invalid sequence evidence. Refresh the visual index.')
    return Take(choice, match, k, float(query[k]), scale, drive, light, match['score'], original)


def _options(planner, shot, views, reserved, used):
    # Reuse Director's exact shortlist, including trim limits, personal preferences
    # and the visual model already loaded by Story.plan. No new archive scan.
    choices = [shot, *shot['alternatives']]
    ids = {c['asset'] for c in choices}
    matches = {r['row']['id']: r for r in planner.group(shot) if r['row']['id'] in ids}
    query = planner.index.scores(shot['query'])
    if shot['asset'] not in matches:
        raise ValueError('The sequence no longer matches the indexed recordings')
    base = _take(shot, matches[shot['asset']], planner.index, query, views, True)
    yield base
    if ('pinned' in shot or 'pinned_time' in shot or shot.get('moment_locked')
            or shot.get('camera_window') or shot.get('framing') or shot.get('locked')
            or (shot.get('evidence') or {}).get('method') in ('Pinned moment','Reviewed in motion','Reviewed cue')
            or base.match['source'].startswith('Reviewed')):
        return
    for choice in choices[1:]:
        asset = choice['asset']
        if asset in reserved or asset in used or asset not in matches:
            continue
        r = matches[asset]
        if not any(Path(p).is_file() for p in r['row']['paths']):
            continue
        alt = _take(choice, r, planner.index, query, views, False)
        # Keep literal brief terms, the nearest visual sample, technical quality
        # and existing preference evidence within bounds.
        if (not set(base.match['item']['matches']).issubset(r['item']['matches'])
                or alt.subject < base.subject - .020
                or alt.merit < base.merit - 2
                or r['quality'] < base.match['quality'] - .12
                or r['item']['parts']['personal'] < base.match['item']['parts']['personal'] - .6):
            continue
        yield alt


def _position(take, base, i, n, style):
    if i == 0:
        fit = take.movement if style == 'pulse' else take.scale
    elif i == n - 1:
        fit = .55 * take.scale - .65 * take.movement
    else:
        fit = .75 * take.movement - .45 * take.scale
    # Reward a closer subject match. Spend only a small amount of Director's
    # original score for visual progression, with a fixed cost for each change.
    return (fit + .52 * (take.merit - base.merit) + 16 * (take.subject - base.subject)
            - (.32 if not take.original else 0))


def _edge(a, b, similarity, same_chapter):
    if a is None:
        return 0.
    # Prefer a change in scale within a related scene. Guard against a jump to
    # unrelated imagery or a sudden light change inside a single chapter.
    proximity = max(0., similarity - .79) * 14
    disruption = (max(0., .49 - similarity) * 3 +
                  max(0., abs(a.light - b.light) - .23) * 3) if same_chapter else 0.
    return .58 * min(1., abs(a.scale - b.scale)) - proximity - disruption


def _evaluate(groups, chapters, style, index):
    """Compare at most WIDTH partial paths, with the unchanged path always available."""
    cache = {}

    def cosine(a,b):
        key=(a.key,b.key)
        if key not in cache:
            cache[key]=float(np.dot(index.features[a.key], index.features[b.key]))
            if not math.isfinite(cache[key]):
                raise ValueError('Invalid visual similarity')
        return cache[key]

    def extend(path, item, i):
        if any(t.asset == item.asset for t in path):
            return None
        # Never introduce a duplicate, even of a later pin. Retain the original
        # path when the nearest sample differs from the original retrieval key.
        for t in path:
            if item.original and t.original:
                continue
            retrieval = float(np.dot(index.features[t.match['key']], index.features[item.match['key']]))
            if not math.isfinite(retrieval) or max(cosine(t,item),retrieval) >= .965:
                return None
        prev=path[-1] if path else None
        total=_position(item, groups[i][0], i, len(groups), style)
        if prev:
            total+=_edge(prev,item,cosine(prev,item),chapters[i-1] == chapters[i])
        return total

    beam=[(0., ())]
    for i,options in enumerate(groups):
        next_paths=[]
        baseline=None
        for score,path in beam:
            for item in options:
                delta=extend(path,item,i)
                if delta is None:
                    continue
                entry=(score+delta, path+(item,))
                next_paths.append(entry)
                if item.original and all(t.original for t in path):
                    baseline=entry
        if baseline is None:
            raise ValueError('Expected distinct recordings in the original sequence')
        ordered=sorted(next_paths, key=lambda p: -p[0])
        beam=ordered[:WIDTH]
        if all(entry is not baseline for entry in beam):
            beam[-1]=baseline
    best=beam[0]
    gain=best[0]-baseline[0]
    if gain < MIN_GAIN:
        best=baseline
        gain=0.
    def adjacent(path):
        return [round(cosine(a,b),4) for a,b in zip(path,path[1:])]
    return best[1], round(gain,4), adjacent(baseline[1]), adjacent(best[1])


def _explain(i, take, base, purpose, before, after):
    if take.original:
        if 'pinned' in take.choice or 'pinned_time' in take.choice:
            return 'Kept the requested recording.'
        if take.match['source'].startswith('Reviewed'):
            return 'Kept the reviewed moment.'
        return f'{purpose}. Kept the original choice.'
    if any(before[j] - after[j] >= .035 for j in (i-1,i) if 0 <= j < len(before)):
        return f'{purpose}. Swapped #{base.choice["num"]} for a less repetitive view.'
    if take.scale > base.scale + .12:
        detail='a wider view of the setting'
    elif take.movement > base.movement + .12:
        detail='a stronger action cue'
    elif take.movement < base.movement - .12:
        detail='a quieter view'
    elif take.scale < base.scale - .12:
        detail='a closer view'
    else:
        detail='a closer fit to the surrounding shots'
    return f'{purpose}. Swapped #{base.choice["num"]} for {detail}.'


def refine(planner, cut, prior=()):
    """Re-select only the recording in a fresh draft. Never edit a saved cut."""
    shots=cut['shots']
    if cut.get('revision') != 0 or not shots or cut.get('key') not in ('memory','journey','pulse'):
        raise ValueError('Sequence planning requires a new storyboard')
    if len(shots)==1:
        return dict(summary='One shot. No sequence to compare.',changed=0,shots=[])
    views=np.stack([planner.index.scores(prompt) for prompt in VIEWS])
    reserved={s['asset'] for s in shots}
    groups=[]
    for i,shot in enumerate(shots):
        used={c['shots'][i]['asset'] for c in prior} if 'music_beat' in shot else set()
        groups.append(list(_options(planner,shot,views,reserved,used)))
    path,gain,before,after=_evaluate(groups,[s['chapter'] for s in shots],cut['key'],planner.index)
    selected={t.asset for t in path}
    records=[]
    changed=0
    for i,(slot,take) in enumerate(zip(shots,path)):
        base=groups[i][0]
        task=purpose(i,len(shots),cut['key'])
        records.append(dict(index=i, purpose=task, before=slot['num'], after=take.choice['num'],
                            reason=_explain(i,take,base,task,before,after),
                            subject_before=round(base.subject,4),subject_after=round(take.subject,4)))
        if not take.original:
            changed+=1
            r=take.match
            alternatives=[{k:slot[k] for k in take.choice},*slot['alternatives']]
            slot.update(take.choice)
            slot['alternatives']=alternatives
            slot['evidence']=dict(method=r['source'] if abs(take.choice['camera']-r['at'])<.01 else 'Adjusted for trim',
                                  checked_at=slot['camera'],visual=round(r['visual'],4),
                                  terms=r['item']['matches'],quality=r['quality'],
                                  personal=r['item']['parts']['personal'],
                                  traits=planner.model.explain(r['c']))
        if gain:
            slot['alternatives']=[a for a in slot['alternatives'] if a['asset'] not in selected][:3]
            penalty=story.repeat_penalty(dict(take.match,pinned='pinned' in slot),
                                         [x.match for x in path[:i]],planner.index)
            slot['evidence']['variety']=round(penalty,3)
    return dict(changed=changed, summary=f'{changed} of {len(shots)} recordings changed. Cut times kept.',
                gain=gain, adjacent_before=before, adjacent_after=after, shots=records)
