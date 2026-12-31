"""Create the matched, private camera pool for the 05A opening experiment."""
from contextlib import closing
from fractions import Fraction
from pathlib import Path
from time import perf_counter
import hashlib
import json
import math
import sqlite3

import av
import cv2
import numpy as np

import cinema
import cinema_video
import director
import director_motion as motion
import director_story as story
import director_studio as studio
import director_taste as taste
import footage

SLOT = dict(start=0, end=75, cue=38)


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write(path, value):
    body = json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False)
    with path.open('x', encoding='utf8') as stream:
        stream.write(body + '\n')


def read(path):
    return Path(path).read_text(encoding='utf-8-sig')


def events(path):
    """A read-only snapshot. The production helper also creates its schema."""
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute(
            "SELECT * FROM feedback WHERE scope='travel' AND undone=0 ORDER BY id")]


def prior_numbers(root, rows):
    by_id = {r['id']: r['num'] for r in rows}
    used = {r['num'] for r in rows if r.get('usage') or
            any(m['basis'] in ('manual', 'edit') for m in r['moments'])}

    def visit(data):
        if isinstance(data, list):
            for item in data:
                visit(item)
        if isinstance(data, dict):
            for key, value in data.items():
                if key in ('num', 'number') and type(value) is int:
                    used.add(value)
                if key in ('asset', 'id') and isinstance(value, str) and value in by_id:
                    used.add(by_id[value])
                if key not in ('alternatives', 'options', 'related'):
                    visit(value)

    projects = root/'work/director/studio'
    packages = root/'output/premiere'
    for path in projects.glob('*/project.json'):
        visit(json.loads(read(path))['cuts'])
    for paths in [projects.rglob('source-map.json'), packages.rglob('source-map.json'),
                  packages.rglob('Sources.json')]:
        for path in paths:
            visit(json.loads(read(path)))
    return used


def validate(design, rows, blocked):
    if len(design['sections']) != 6 or design['min_openers'] != 3:
        raise ValueError('05A requires six groups of at least three openers')
    assigned = {}
    seen = set()
    for group, scene in enumerate(design['sections'] + design.get('reserve', [])):
        if not 3 <= len(scene['pool']) <= 5:
            raise ValueError('Use 3 to 5 openers')
        if scene['movement'] not in ('action','quiet','free') or scene['handoff'] not in ('free','continue','contrast'):
            raise ValueError('Invalid movement or cut instruction')
        if any(not scene[k].strip() for k in ('purpose','query','reveal')):
            raise ValueError('Brief is incomplete')
        kinds = set()
        for n in [*scene['pool'], scene['second']]:
            r = rows[n]
            if r['id'] in seen or n in blocked or not story.camera_source(r):
                raise ValueError(f'Repeated, excluded or previously used recording #{n}')
            seen.add(r['id'])
            assigned[n] = group
            w, h, _ = cinema_video.geometry(r)
            if (w, h) != (2160, 3840) or r['fps'] < 48:
                raise ValueError(f'Expected a high-rate upright 4K recording for #{n}')
            kinds.add((r['transfer'], r['fps'] >= 90))
        if len(kinds) != 1:
            raise ValueError('Match camera rate class and colour within a group')
    for n, group in assigned.items():
        for rel in rows[n]['related']:
            other = rel['num']
            if rel.get('score',0) > .9 and (other in blocked or assigned.get(other, group) != group):
                raise ValueError(f'Recording #{n} is related to a used or excluded take')


def order(group, tail, index):
    """Ask Director to choose the full sequence, including the fixed second shot."""
    remaining = list(group)
    ranked = []
    while remaining:
        best, _ = story.choose([remaining, [tail]], index)
        asset = best['row']['id']
        ranked.append(best)
        remaining = [c for c in remaining if c['row']['id'] != asset]
    return ranked


def refine(item, query):
    # Same cue policy as director_story.refine without writing to motion-peaks.
    row = item['row']
    chosen = studio.choice(row, SLOT, item['time'])
    at = chosen['camera']
    method = item['source'] if abs(item['time']-item['at']) < .01 else 'Adjusted for trim'
    pictures, times = motion.read_window(row, at)
    best = motion.rank(motion.measurements(pictures), times, at, query,
                       chosen['minimum'], chosen['maximum'])[0]
    if (best['tracked'] and method not in ('Pinned moment','Reviewed in motion')
            and (method != 'Reviewed cue' or abs(best['at']-at) < .28)):
        chosen = studio.choice(row, SLOT, best['at'])
    return chosen['camera'], dict(initial=at, method=method, proposed=best,
                                  sampled=[float(times[0]), float(times[-1])])


def check_times(actual, goal):
    times = np.asarray(actual, dtype=float)
    if (times.shape != (75,) or not np.isfinite(times).all() or
            np.any(np.diff(times) <= 0) or np.max(np.abs(times-goal)) > .024001):
        raise ValueError('The shot needs 75 distinct camera pictures within 24 ms of target')


def packet_times(path, goal):
    """Check the ideal schedule and retain the camera clock for the delivered frames."""
    with av.open(str(path)) as source:
        stream = source.streams.video[0]
        if stream.start_time != 0:
            raise ValueError('Need a zero-start camera clock')
        tick = stream.time_base
        source.seek(max(0, int((goal[0]-.08)/stream.time_base)), stream=stream)
        pts = []
        for packet in source.demux(stream):
            if packet.pts is None:
                continue
            pts.append(float(packet.pts*stream.time_base))
            if packet.dts is not None and packet.dts*stream.time_base > goal[-1]+.1:
                break
    pts = np.sort(pts)
    selected = pts[cinema.closest_frames(pts, goal)]
    check_times(selected, goal)
    return pts, tick, selected


def delivered_times(pts, tick, goal, rendered):
    """Undo Studio's rounded seek offset before looking up the actual source pictures."""
    check_times(rendered, goal)
    start = Fraction(round(cinema_video.proxy_start(goal) * 1_000_000), 1_000_000)
    # Both source_args and studio_camera seek in whole stream ticks. A small
    # offset can change which neighbour is selected near a frame midpoint.
    offset = int(start / tick + Fraction(1, 2)) * tick - start
    corrected = np.asarray(rendered, dtype=float) + float(offset)
    actual = pts[cinema.closest_frames(pts, corrected)]
    if np.max(np.abs(actual - corrected)) > .000002:
        raise ValueError('Rendered time does not match a camera picture')
    check_times(actual, goal)
    return actual


def prepare_one(item, query, target, speed):
    t = perf_counter()
    row = item['row'].copy()
    path = next((Path(p) for p in row['paths'] if Path(p).is_file()), None)
    if path is None:
        raise ValueError('Camera offline')
    row['paths'] = [str(path)]
    at, timing = refine(dict(item, row=row), query)
    shot = dict(SLOT, num=row['num'], source_time=at, speed=[[0,speed],[1,speed]],
                zoom=1.012, stabilize=.65, look='eq=contrast=1.015:gamma=1.08:saturation=1.045',
                npl=565, peak=9, tonemap='reinhard:param=0.5')
    goal = cinema.schedule(shot)
    pts, tick, nearest = packet_times(path, goal)
    target.mkdir()
    movie = target/'shot.mp4'
    prepared = cinema_video.render_auto(row, shot, target, movie)
    native = delivered_times(pts, tick, goal, prepared['pts'])
    movement = director_review_shot(movie)
    if movement['errors']:
        raise ValueError(', '.join(movement['errors']))
    out = dict(num=row['num'], id=row['id'], file=str(movie), sha256=digest(movie),
               elapsed=round(perf_counter()-t,3), score=item['score'], timing=timing,
               native_pts=native.round(6).tolist(), nearest_pts=nearest.round(6).tolist(),
               prepared=prepared, motion_check=movement)
    write(target/'camera.json', out)
    print('Checked', row['num'], 'at', at, prepared['camera_engine'], out['elapsed'], 's', flush=True)
    return out


def director_review_shot(movie):
    import director_review
    frames = director_review.decode(movie)
    if len(frames) != 75:
        raise ValueError('Invalid prepared frame count')
    return director_review.analyze_shot(frames, [])

def prepare_group(planner, scene, folder):
    folder.mkdir()
    tail_n = scene['second']
    group = planner.group(dict(SLOT, query=scene['query']))
    tail = next((c for c in planner.group(dict(SLOT, query=scene['reveal']))
                 if c['row']['num'] == tail_n), None)
    skips = []
    if tail is None:
        return dict(excluded=[dict(num=tail_n, reason='The second shot failed the existing filter')])
    speed = .37 if tail['row']['fps'] >= 90 else 32/60
    # Filter in Director order, retaining its stable tie-breaks.
    options = [c for c in group if c['row']['num'] in scene['pool']
               and math.isfinite(story.repeat_penalty(tail, [c], planner.index))]
    eligible_nums = {c['row']['num'] for c in options}
    for n in scene['pool']:
        if n not in eligible_nums:
            skips.append(dict(num=n,reason='Ineligible for the requested sequence'))
    ranked = order(options,tail,planner.index)
    planned = [c['row']['num'] for c in ranked]
    shots = {}
    for item in [tail, *ranked]:
        n = item['row']['num']
        try:
            q = scene['reveal'] if n == tail_n else scene['query']
            shots[n] = prepare_one(item,q,folder/str(n),speed)
        except (ValueError, RuntimeError, OSError) as exc:
            print('Excluded', n, str(exc)[:250], flush=True)
            skips.append(dict(num=n,reason=str(exc)[:500]))
            if n == tail_n:
                break
    eligible = [item for item in options if item['row']['num'] in shots]
    final = order(eligible,tail,planner.index)
    return dict(ordered=[shots[c['row']['num']] for c in final], second=shots.get(tail_n),
                planned=planned, excluded=skips, speed=speed)


def prepare(config, home):
    design = json.loads(read(config))
    rows = director.read_rows()
    pool = director.load_pool()
    snapshot = events(taste.DB)
    model = taste.Taste(snapshot,pool)
    blocked = prior_numbers(footage.ROOT,rows) | set(design.get('excluded',[]))
    blocked.update(r['num'] for r in rows if r['id'] in model.votes)
    validate(design,{r['num']:r for r in rows},blocked)
    planner = story.Story({r['id']:r for r in rows},pool,model)
    audio = Path(design['audio']).resolve(strict=True)
    if not audio.is_file():
        raise ValueError('Missing approved local soundtrack')
    home.mkdir(parents=True,exist_ok=False)
    frozen = dict(design=design, source=digest(config), audio_hash=digest(audio),
                  excluded=sorted(blocked), preferences=[e['id'] for e in snapshot],
                  index=digest(story.semantic.INDEX))
    write(home/'frozen.json',frozen)
    chosen = []
    failed = []
    for i, scene in enumerate(design['sections']+design.get('reserve',[]),1):
        folder = home/f'pool-{i:02d}'
        print('Preparing pool',i,scene['purpose'],flush=True)
        result = prepare_group(planner, scene, folder)
        result.update(brief=scene, pool=i)
        write(folder/'pool.json',result)
        if len(result.get('ordered', [])) >= 3:
            chosen.append(i)
        else:
            failed.append(i)
        if len(chosen) == 6:
            break
    if events(taste.DB) != snapshot:
        raise RuntimeError('Preferences changed during preparation')
    if len(chosen) != 6:
        raise ValueError('Insufficient valid groups, check the preparation records')
    write(home/'prepared.json',dict(chosen=chosen,failed=failed,
           pools={str(i):digest(home/f'pool-{i:02d}'/'pool.json') for i in chosen},
           frozen=digest(home/'frozen.json')))
    print('Ready',chosen,'Excluded groups',failed,flush=True)

