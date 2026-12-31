"""05B. Check and refine source cues without changing recordings or timeline frames."""
from fractions import Fraction
from pathlib import Path
import re

import cv2
import numpy as np

import cinema
import cinema_video as video
import director_finish as finish
import director_motion as motion
import director_studio as studio
from cinema_motion import camera_times
from opener_plus import _gesture


# Camera seconds. Stay in the neighbourhood of the retrieved event.
RADIUS = .70
ACTION = re.compile(r'walk|runn?ing|\brun\b|rid(?:e|ing)|jump|action|turn|lift|rais|throw|'
                    r'fall|petal|confetti|crash|splash|break(?:ing)? waves?|wave|rush|dance|pour|wind\b')
PROTECTED = {'Pinned moment', 'Reviewed in motion', 'Reviewed cue', 'Manual cue'}


def layered(shot, cut=None):
    """A tracked plate, panel or overlay can depend on the initial cue and finish."""
    cut = cut or {}
    return bool(cut.get('treatment') in ('adaptive', 'river-lift') or cut.get('flight')
                or shot.get('framing', {}).get('panels')
                or any(item.get(key) for item in (cut, shot)
                       for key in ('overlay', 'overlays', 'layers', 'composite')))


def locked(shot, cut=None):
    """A pinned recording can still have an automatic time. A pinned time cannot."""
    evidence = shot.get('evidence') or {}
    return bool(layered(shot, cut) or shot.get('moment_locked') or shot.get('locked')
                or shot.get('pinned_time') is not None or evidence.get('method') in PROTECTED
                or evidence.get('initial_method') in PROTECTED)


def _clock(row, first, last):
    """Read a bounded run of original packet timestamps, sorted into display order."""
    import av

    path = next((p for p in row['paths'] if Path(p).is_file()), None)
    if path is None:
        raise ValueError('Camera original offline')
    with av.open(str(path)) as source:
        if not source.streams.video:
            raise ValueError('No camera video')
        stream = source.streams.video[0]
        tick = stream.time_base
        if not tick or stream.start_time != 0:
            raise ValueError('Need a zero-start camera clock')
        source.seek(max(0, int((first - .12) / tick)), stream=stream)
        times = []
        for packet in source.demux(stream):
            if packet.pts is not None:
                times.append(float(packet.pts * tick))
            if packet.dts is not None and packet.dts * tick > last + .12:
                break
    times = np.sort(times)
    if not len(times) or np.any(np.diff(times) <= 0):
        raise ValueError('Invalid camera timestamps')
    return times, tick


def _schedule(shot, curve, at, half):
    spec = dict(shot, source_time=at, speed=curve)
    target = cinema.schedule(spec)
    return camera_times(spec, target)[0] if half else target


def _check(clock, goal, bounds, *, cue=None):
    """Both the original and Studio seek clocks must advance and fit the source window."""
    pts, tick = clock
    start = video.proxy_start(goal)
    # Studio seeks to the nearest whole stream tick. Match blood_prepare.studio_camera
    # and FFmpeg showinfo rather than trusting ideal frame arithmetic at a midpoint.
    seek = Fraction(round(start * 1_000_000), 1_000_000)
    offset = float(int(seek / tick + Fraction(1, 2)) * tick)
    times = pts[(pts >= start) & (pts <= goal[-1] + .06)]
    if not times.size or times[-1] < goal[-1]:
        raise ValueError('Missing camera tail')
    relative = times - offset
    reported = np.array([float(format(t, '.6g' if t < 1 else '.6f')) for t in relative]) + start
    error = 0.
    for clock_times in (times, reported):
        chosen = cinema.closest_frames(clock_times, goal)
        actual = times[chosen]
        if actual[0] < bounds[0] or actual[-1] >= bounds[1]:
            raise ValueError('Camera window exceeded')
        error = max(error, float(np.max(abs(actual - goal))),
                    float(np.max(abs(clock_times[chosen] - goal))))
        if error > .024:
            raise ValueError('Camera timing error exceeds 24 ms')
    error=round(1000 * error, 3)
    if cue is not None:
        # The second pass uses Studio's seek clock. Return the underlying
        # camera sample at the event so a cut roll can keep that same picture.
        return error, float(actual[np.argmin(abs(goal-cue))])
    return error


def _crop(frames, shot):
    """Approximate the selected field of view before tracking. Ignore blurred extensions."""
    h, w = frames.shape[1:3]
    framing = shot.get('framing', {})
    cx, cy = framing.get('center', (.5, .5))
    aspect = w / h if shot.get('wide') and 'center' not in framing else 9 / 16
    zoom = framing.get('zoom', 1.012)
    cw, ch = int(min(w, h * aspect) / zoom), int(min(h, w / aspect) / zoom)
    if min(cw, ch) < 24:
        raise ValueError('Too little tracking area')
    x = int(np.clip(round(w * cx - cw / 2), 0, w - cw))
    y = int(np.clip(round(h * cy - ch / 2), 0, h - ch))
    return frames[:, y:y+ch, x:x+cw]


def _activity(row, shot):
    # Reuse the three-frame camera compensation from 05A+. Score movement only.
    # A sharp texture or a bright frame alone cannot win this comparison.
    frames, pts = motion.read_window(row, shot['camera'], span=RADIUS + .42)
    cropped = _crop(frames, shot)
    stats = motion.measurements(cropped)
    gray = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in cropped]
    values = []
    for i in range(1, len(gray)-1):
        if np.any(np.diff(pts[i-1:i+2]) > .12):
            continue
        gesture = _gesture(*gray[i-1:i+2])
        if gesture is None or not stats[i, 8]:
            continue
        # Penalise sudden changes in global motion and blown highlights.
        jitter = min(1., stats[i, 2] / 4)
        clipping = min(1., stats[i, 1] * 7)
        values.append((pts[i], gesture, jitter, clipping))
    return values


def _score(values, at, goal):
    # At least three neighbouring observations with support on each side of the cue.
    # Do not borrow a gesture that would be trimmed out of the shot.
    nearby = [v for v in values if abs(v[0]-at) <= .15 and goal[0] + .055 <= v[0] <= goal[-1] - .055]
    if len(nearby) < 3 or nearby[0][0] >= at or nearby[-1][0] <= at:
        return None
    t, movement, shake, clip = np.asarray(nearby).T
    if np.max(np.diff(t)) > .14:
        return None
    value = .6 * np.median(movement) + .4 * np.average(movement, weights=.18-abs(t-at))
    value -= .30 * np.mean(shake) + .35 * np.mean(clip)
    return round(float(value), 4)


def _choose(shot, row):
    lo, hi, base = studio.bounds(row, shot)
    curve = finish.curve(shot, row, base)
    at = shot['camera']
    half = row['fps'] < 34
    goal = _schedule(shot, curve, at, half)
    clock = _clock(row, goal[0] - RADIUS, goal[-1] + RADIUS)
    window = shot.get('camera_window', (0, row['duration']))
    report = dict(before=at, after=at, native_frames=len(goal), candidates=0)

    def candidate(t):
        t = round(float(t), 5)
        if not lo <= t <= hi or abs(t-at) > RADIUS + 1e-6:
            raise ValueError('Outside the camera handles')
        # The ramp solver may contract fast ends near a recording boundary.
        if finish.curve(dict(shot, camera=t), row, base) != curve:
            raise ValueError('Would change the speed curve')
        targets = _schedule(shot, curve, t, half)
        err = _check(clock, targets, window)
        report['candidates'] += 1
        return t, err, targets

    try:
        _, error, _ = candidate(at)
    except ValueError as invalid:
        report['failure'] = str(invalid)
        # Repair first. The smallest passing offset on this grid retains the
        # original event better than jumping to a different action.
        for step in range(1, round(RADIUS * 240) + 1):
            for sign in (-1, 1):
                try:
                    t, error, _ = candidate(at + sign * step / 240)
                except ValueError:
                    continue
                return dict(report, status='repaired', after=t, error_ms=error,
                            reason='Shifted to distinct camera frames at the same speed')
        return dict(report, status='unavailable', reason='No playable cue nearby at this speed')

    report.update(status='kept', error_ms=error, reason='Original cue plays cleanly')
    query = (shot.get('query') or '').lower()
    if not ACTION.search(query):
        return report
    values = _activity(row, shot)
    current = _score(values, at, goal)
    if current is None:
        return dict(report, reason='Too little tracked action around the cue')
    report.update(score_before=current, score_after=current)
    best = current + .16
    for t, *_ in values:
        try:
            t, error, targets = candidate(t)
        except ValueError:
            continue
        score = _score(values, t, targets)
        if score is None or score < .35 or score - .28 * abs(t-at) <= best:
            continue
        best = score - .28 * abs(t-at)
        report.update(status='action', after=t, score_after=score, error_ms=error,
                      reason='More sustained movement around the cue after camera compensation')
    return report


def refine(cut, assets):
    """Move only automatic camera cues. Return JSON-safe decisions, including holds."""
    decisions = []
    for index, shot in enumerate(cut['shots']):
        info = dict(index=index, before=shot['camera'], after=shot['camera'])
        if locked(shot, cut):
            info.update(status='protected', reason='Kept a pinned, reviewed, locked or layered shot')
        else:
            try:
                row = assets[shot['asset']]
                if row['id'] != shot['asset']:
                    raise ValueError('Recording mismatch')
                info.update(_choose(shot, row))
                if info['status'] in ('repaired', 'action'):
                    picked = studio.choice(row, shot, info['after'])
                    if picked['camera'] != info['after']:
                        raise ValueError('Trim clamped the camera time')
                    evidence = dict(shot.get('evidence') or {})
                    evidence.pop('motion', None)
                    evidence.update(checked_at=picked['camera'], moment=info.copy(),
                                    method='Playable moment' if info['status']=='repaired' else 'Sustained action')
                    shot.update(camera=picked['camera'], image=picked['image'], evidence=evidence)
            except (ImportError, OSError, RuntimeError, ValueError, KeyError, IndexError, cv2.error) as exc:
                info.update(status='unavailable', after=shot['camera'],
                            reason=str(exc) if type(exc) is ValueError else 'Could not inspect original footage')
            if info['status'] == 'unavailable':
                info['reason'] = 'No proposed change applied. ' + info['reason']
        decisions.append(info)
    counts = {key: sum(d['status'] == key for d in decisions)
              for key in ('action', 'repaired', 'kept', 'unavailable', 'protected')}
    summary = (f"{counts['repaired']} timing repairs, {counts['action']} action changes, "
               f"{counts['kept']} kept, {counts['protected']} protected, {counts['unavailable']} unchecked")
    return dict(summary=summary, changed=counts['action'] + counts['repaired'], shots=decisions, **counts)
