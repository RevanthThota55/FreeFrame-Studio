"""05A+ experimental comparison of two-shot openings, separate from Director.

Each column is evidence about a brief. None is trained on viewer votes.
The previous controlled trial supplies technical warnings and timing checks.
"""
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np

import director_semantic as semantic
import opener_select as original


RULE = '05A-plus-1'
# Columns are subject, setup and reveal, movement, framing.
WEIGHTS = {'story': (.25, .45, .05, .25),
           'action': (.22, .18, .40, .20),
           'composition': (.22, .20, .08, .50)}
UNITS = np.array([.022, .34, .45, .24])
LABELS = ('subject', 'story', 'movement', 'composition')
FRAMING = ('a clear view of the subject, balanced composition and an uncluttered background',
           'an obstructed view with distractions cutting across the subject')


def signature():
    """Bind the treatment and the code that feeds it to a saved decision."""
    code = sha256()
    for name in ('opener_plus', 'opener_select', 'opener_trial', 'opener_prepare',
                 'director_semantic', 'director_story'):
        source = Path(__file__).with_name(name + '.py')
        code.update(name.encode() + b'\0' + source.read_bytes().replace(b'\r\n', b'\n'))
    return code.hexdigest()


def _spatial(gray):
    """How concentrated and clear of the frame edges is sustained local contrast?

    This is a framing cue only. A central, left or right subject can score well.
    Fog or empty skies give no evidence. Do not measure sharpness by texture.
    """
    small = cv2.resize(gray, (54, 96), interpolation=cv2.INTER_AREA).astype(np.float32)
    low = cv2.GaussianBlur(small, (0, 0), 1.25)
    mass = np.maximum(np.abs(low - cv2.GaussianBlur(low, (0, 0), 5.)) - 4., 0)
    if float(mass.mean()) < .85:
        return None
    grid = mass.reshape(12, 8, 9, 6).sum(axis=(1, 3))
    prop = grid / grid.sum()
    inside = float(prop[1:-1, 1:-1].sum())
    # The strongest two by three patch can be anywhere inside the picture.
    peak = float(cv2.boxFilter(prop, -1, (2, 3), normalize=False,
                               borderType=cv2.BORDER_CONSTANT).max())
    return float(np.clip(.65 * inside + .35 * min(1., peak * 3.), 0., 1.))


def _texture(y):
    """Map coarse blocks to their stronger local gradients for tracking lens occlusion."""
    smooth = cv2.GaussianBlur(y, (3, 3), .65)
    gx, gy = (cv2.Sobel(smooth,cv2.CV_32F,i,1-i,ksize=3,scale=.125) for i in (0,1))
    grid = cv2.magnitude(gx,gy).reshape(32,12,18,12)
    return np.percentile(grid,85,axis=(1,3))


def _soft_edge(grids):
    """Largest fraction of the frame losing detail in one soft region touching an edge."""
    typical = np.percentile(grids, 80, axis=0)
    areas = []
    for grid in grids:
        faded = ((grid < 2.5) & (grid < .28 * typical) & (typical >= 5)).astype(np.uint8)
        joined = cv2.morphologyEx(faded, cv2.MORPH_CLOSE, np.ones((3,3),np.uint8))
        _, labels = cv2.connectedComponents(joined)
        edge = np.unique(np.r_[labels[0], labels[-1], labels[:,0], labels[:,-1]])
        areas.append(max([float(np.mean((labels==k) & (faded!=0))) for k in edge if k] or [0.]))
    return areas


def _tracking(a, b, points):
    opts = dict(winSize=(15, 15), maxLevel=2)
    y, ok, err = cv2.calcOpticalFlowPyrLK(a, b, points, None, **opts)
    back, found, _ = cv2.calcOpticalFlowPyrLK(b, a, y, None, **opts)
    valid = ((ok.ravel() == 1) & (found.ravel() == 1) & (err.ravel() < 21)
             & (np.linalg.norm(back[:, 0] - points[:, 0], axis=1) < .8))
    return y[:, 0], valid


def _gesture(a, b, c):
    """Track a group of points over three pictures. Subtract camera drift, zoom and roll."""
    points = cv2.goodFeaturesToTrack(b, 180, .012, 5)
    if points is None or len(points) < 16:
        return None
    prev, left = _tracking(b, a, points)
    after, right = _tracking(b, c, points)
    keep = left & right
    p = points[keep, 0]
    if len(p) < 16 or np.any(np.ptp(p, axis=0) < np.array(b.shape[::-1]) * .32):
        return None

    def residual(other):
        model, inliers = cv2.estimateAffinePartial2D(p, other[keep], method=cv2.RANSAC,
                                                    ransacReprojThreshold=.85, maxIters=250)
        if model is None or inliers.sum() < .45 * len(p):
            return None
        return other[keep] - (p @ model[:, :2].T + model[:, 2])

    before, onward = residual(prev), residual(after)
    if before is None or onward is None:
        return None
    # Independent noise jitters. Physical points typically move the same way
    # into and out of the middle sample, with neighbours that agree.
    velocity = (onward - before) * .5
    speed = np.linalg.norm(velocity, axis=1)
    active = (speed >= .42) & ((-before * onward).sum(axis=1) > .025)
    # Track the whole camera, but do not credit bystanders, phones and
    # passing objects confined to the margins as the main gesture.
    x, y = (p / np.array(b.shape[::-1])).T
    active &= (x > .10) & (x < .90) & (y > .12) & (y < .80)
    if active.sum() < 3:
        return 0.
    xy = p[active]
    unit = velocity[active] / speed[active, None]
    near = np.linalg.norm(xy[:, None] - xy[None, :], axis=-1) <= 46
    supported = (near & ((unit @ unit.T) > .6)).sum(axis=1) >= 3
    # Saturate early so a crowd or large pan gets no bonus for more motion.
    return min(1., float(supported.sum()) / max(5., .095 * len(p)))


def _coverage(samples):
    valid = [v for v in samples if v is not None]
    if len(valid) < .60 * len(samples):
        return None
    return float(np.mean(valid))


def motion_and_frame(stream):
    """Collect evidence without retaining the full resolution film in memory."""
    spatial, activity, texture = [], [], []
    window = []

    def observe():
        for i, gray in enumerate(stream):
            if i in original.SAMPLES:
                spatial.append(_spatial(gray))
                texture.append(_texture(cv2.resize(gray, (216,384), interpolation=cv2.INTER_AREA)))
            if i % 3 == 0:
                window.append(cv2.resize(gray, (216, 384), interpolation=cv2.INTER_AREA))
                if len(window) == 3:
                    activity.append(_gesture(*window))
                    window.pop(0)
            yield gray

    inspection = original._measure(observe())
    areas = inspection['soft_edge'] = _soft_edge(texture)
    if any(min(u,v) >= .05 for u,v in zip(areas, areas[1:])):
        inspection['warnings'].append('Inspect a soft region entering from the edge')
    return inspection, spatial, activity

def _chunks(values):
    n = len(values)
    return [values[i*n//3:(i+1)*n//3] for i in range(3)]


def _movement(values, intent):
    if intent == 'free':
        return None
    strength = _coverage(values)
    if strength is None:
        return None
    return strength if intent == 'action' else 1. - strength


def _profile(item, tail, framing, brief):
    """Score each third against the brief and the *actual start* of the follow-up."""
    x = item['features']
    subject, reveal = np.asarray(item['subject']), np.asarray(item['reveal'])
    align = x @ framing.T
    positive = np.clip(.5 + (align[:, 0] - align[:, 1]) / .06, 0., 1.)
    check, spatial, activity = motion_and_frame(original._frames(item))
    # Reward setup followed by a legible change, with a smaller reward for
    # maintaining a visual connection. A repeated shot has no reveal.
    onset = tail['features'][:3]
    related = (x @ onset.T).mean(axis=1)
    payoff = float(np.mean(tail['reveal'][:3]))
    setup = np.clip(.5 + (subject - reveal) / .060, 0., 1.)
    gain = np.clip((payoff - reveal) / .05, 0., 1.)
    connection = np.clip((related - .35) / .40, 0., 1.)
    novelty = np.clip((.98 - related) / .20, 0., 1.)
    change = (.3 * setup + .45 * gain + .25 * connection) * novelty

    parts = []
    for i, (area, activity_part) in enumerate(zip(_chunks(spatial), _chunks(activity))):
        block = slice(i*5, i*5+5)
        space = _coverage(area)
        framing_score = (.60 * float(np.median(positive[block])) +
                         .40 * (space if space is not None else .5))
        parts.append([float(np.median(subject[block])), float(np.median(change[block])),
                      _movement(activity_part, brief['movement']), framing_score])
    overall = [float(np.quantile(subject,.3) * .45 + np.mean(subject[:6]) * .55),
               float(.5 * np.mean(change) + .5 * np.mean(change[-3:])),
               _movement(activity, brief['movement']),
               float(np.median([p[3] for p in parts]))]
    return dict(id=item['id'], parts=parts, overall=overall,
                diagnostics=dict(subject=subject.tolist(), reveal=reveal.tolist(),
                                 second_onset_match=payoff, link=related.tolist(),
                                 framing=positive.tolist(), spatial=spatial, activity=activity),
                warnings=check['warnings'], technical=check)


def _difference(a, b):
    """Use fixed scales. Unknown tracking on either side contributes zero."""
    return np.clip([0. if x is None or y is None else (x-y)/unit
                    for x, y, unit in zip(a, b, UNITS)], -1., 1.)


def compare(reference, candidate, focus):
    """Look for a sustained creative gain even when the reference passed."""
    weights = np.array(WEIGHTS[focus])
    delta = _difference(candidate['overall'], reference['overall'])
    thirds = np.stack([_difference(a,b) for a,b in zip(candidate['parts'], reference['parts'])])
    if candidate['overall'][2] is None or reference['overall'][2] is None:
        thirds[:, 2] = 0.
    evidence = .60 * delta + .40 * np.median(thirds,axis=0)
    contribution = evidence * weights
    ahead = int(np.count_nonzero(thirds @ weights > .025))
    value = float(contribution.sum())
    veto = []
    if candidate['overall'][0] < reference['overall'][0] - .030:
        veto.append('subject loss')
    if set(candidate['warnings']) - set(reference['warnings']):
        veto.append('new technical warning')
    if value < .085 or ahead < 2:
        veto.append('not enough sustained improvement')
    return dict(gain=round(value,6), thirds_ahead=ahead, veto=veto,
                contributions=dict(zip(LABELS, contribution.round(6).tolist())))


def rank(reviews, brief):
    if brief['focus'] not in WEIGHTS or not 3 <= len(reviews) <= 5:
        raise ValueError('Expected three to five openings with a declared focus')
    first = reviews[0]
    for shot in reviews:
        shot['comparison'] = compare(first, shot, brief['focus'])
    allowed = [v for v in reviews[1:] if not v['comparison']['veto']]
    best = max(allowed, key=lambda v:v['comparison']['gain'], default=first)
    if best is first:
        reasons = ['No other opening cleared the checks for a sustained improvement without a new drawback.']
    else:
        labels = dict(subject='The opening matched the scene description more consistently.',
                      story='The opening set up a more distinct reveal in the next shot.',
                      movement=('More groups of points moved together after allowing for the camera.'
                                if brief['movement']=='action' else 'The scene had less independent movement.'),
                      composition='The framing checks favoured a clearer view with fewer distractions.')
        gains = best['comparison']['contributions']
        reasons = [labels[k] for k in sorted(gains, key=gains.get, reverse=True) if gains[k] > .02][:2]
        reasons.append('The new opening led on the combined checks in '
                       + str(best['comparison']['thirds_ahead']) + ' of 3 parts of the shot.')
    return dict(rule=RULE, winner=best['id'], baseline=first['id'], reasons=reasons,
                focus=brief['focus'], candidates=reviews, sample_frames=list(original.SAMPLES))


def evaluate(ordered, second, brief):
    if brief['movement'] not in ('action','quiet','free'):
        raise ValueError('Unknown movement instruction')
    items = [*ordered, second]
    if (len({r['id'] for r in items}) != len(items) or
            len({Path(r['file']).resolve() for r in items}) != len(items)):
        raise ValueError('The opening and second shot need distinct recordings')
    for item in items:
        original._phrases(item)
        x = np.asarray(item['features'])
        if (x.ndim != 2 or x.shape[0] != 15 or not np.isfinite(x).all()
                or not np.allclose(np.linalg.norm(x, axis=1),1., atol=1e-4)):
            raise ValueError('Invalid picture features')
    framing = np.stack([semantic.text_vector(t) for t in FRAMING])
    reviews = [_profile(item,second,framing,brief) for item in ordered]
    return dict(rank(reviews,brief), second=dict(id=second['id'], onset=second['reveal'][:3]))

