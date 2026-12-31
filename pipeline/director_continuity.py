"""Opt-in continuity pass on Director's silent, display-ready Rec.709 selects.

Every accepted adjustment is static for the whole shot. The source map points
to the checked select before the timeline is written. Camera originals, edit
points, native look settings and sound stay independent.
"""
from fractions import Fraction
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

import av
import cv2
import numpy as np

import cinema_video as cv


_MOOD = re.compile(r'\b(sunset|sunrise|first light|last light|twilight|night|dusk|dawn|fire|flames?|'
                   r'lamps?|candles?|fireworks|neon|silhouettes?|golden hour|blue hour|backlit|'
                   r'low[ -]key|high[ -]key|candlelight|moonlight)\b', re.I)
_RATE = 30
_SIZE = (1080, 1920)


class Unsupported(ValueError):
    """The picture falls outside the tested colour or timing contract."""


def _picture(frame, wide):
    """Read co-located code values directly, avoiding a second RGB conversion."""
    channels = []
    for i, plane in enumerate(frame.planes):
        samples = np.frombuffer(plane, np.uint8).reshape(plane.height, plane.line_size)[:, :plane.width]
        scale = 2 if i else 1
        if wide:
            # Visible horizontal band between the two blurred extensions.
            samples = samples[656//scale:1264//scale]
        channels.append(samples[6//scale::12//scale, 6//scale::12//scale])
    return np.stack(channels, axis=-1).reshape(-1, 3)


def _decode(path, count, wide):
    """Keep only a sparse regular grid, checking every single decoded timestamp."""
    with av.open(str(path)) as source:
        if len(source.streams) != 1 or len(source.streams.video) != 1:
            raise Unsupported('Expected a silent camera select')
        stream = source.streams.video[0]
        stream.thread_count = 1
        if ((stream.width, stream.height) != _SIZE or stream.pix_fmt != 'yuv420p' or
                (stream.color_range, stream.color_primaries, stream.colorspace, stream.color_trc)
                != (1, 1, 1, 1)):
            raise Unsupported('Requires limited-range 8-bit Rec.709 portrait media')
        if stream.sample_aspect_ratio != 1 or stream.average_rate != _RATE:
            raise Unsupported('Expected square pixels and 30 fps')
        pictures = []
        for i, frame in enumerate(source.decode(stream)):
            if (i >= count or frame.is_corrupt or frame.pts is None or frame.rotation or
                    (frame.width, frame.height) != _SIZE or frame.format.name != 'yuv420p' or
                    frame.pts * frame.time_base != Fraction(i, _RATE) or
                    frame.duration * frame.time_base != Fraction(1, _RATE)):
                raise Unsupported('Unexpected timing, rotation or damaged picture')
            pictures.append(_picture(frame, wide))
        if len(pictures) != count:
            raise Unsupported('Select duration differs from the cut')
        return np.stack(pictures)


def _profile(pixels):
    """Summarise both sides of the shot and its palette, weighting each frame equally."""
    means = pixels.mean(axis=1)
    sample = pixels[::max(1, len(pixels)//12)].reshape(-1, 3).astype(np.float32)
    neutral = sample[(np.max(abs(sample[:, 1:] - 128), axis=1) <= 10) &
                     (sample[:, 0] > 48) & (sample[:, 0] < 208)]
    # Smooth bin boundaries so a small colour correction does not switch a scene.
    hist = cv2.calcHist([sample.reshape(-1, 1, 3)], [1, 2], None, [64, 64], [0, 256, 0, 256])
    return dict(entry=means[:3].mean(axis=0), exit=means[-3:].mean(axis=0),
                mean=means.mean(axis=0), movement=np.ptp(means, axis=0),
                quantiles=np.percentile(sample, [15, 50, 85], axis=0),
                neutral=neutral[:, 1:].mean(axis=0) if len(neutral) >= .12*len(sample) else None,
                palette=cv2.GaussianBlur(hist/hist.sum(), (13, 13), 2))


def _difference(left, right):
    return left['exit'] - right['entry']


def _proposal(left, right):
    """Require agreement between the cut and the full shot before matching it."""
    gap = _difference(left, right)
    average = left['mean'] - right['mean']
    for scene in (left, right):
        if not 60 <= scene['mean'][0] <= 194:
            return None, 'Preserved low or high key lighting'
        if np.any(scene['movement'] > [16, 6, 6]):
            return None, 'Light or composition changes within a shot'
    if (np.any(abs(gap) > [23, 7, 7]) or
            np.any(abs(left['quantiles'] - right['quantiles']) > [32, 13, 13]) or
            np.minimum(left['palette'], right['palette']).sum() < .68):
        return None, 'Different light or palette'

    # Work in limited-range Y, Cb, Cr code values. Protect darks and whites.
    shift = [0, 0, 0]
    if abs(gap[0]) >= 4 and abs(average[0]) >= 3 and gap[0]*average[0] > 0:
        shift[0] = int(np.clip(np.rint(.5*gap[0]), -6, 6))
    # Only move a colour channel when low-chroma midtones support the same direction.
    if left['neutral'] is not None and right['neutral'] is not None:
        cast = left['neutral'] - right['neutral']
        for j in (1, 2):
            sign = np.sign(cast[j-1])
            if abs(cast[j-1]) >= 2 and gap[j]*sign >= 1.5 and average[j]*sign >= 1:
                shift[j] = int(sign)
    return (shift, '') if any(shift) else (None, 'Close match or inconsistent evidence')


def _render(path, target, shift):
    """One smooth roll-off per component, static through the entire clip."""
    filters = []
    for channel, move in zip('yuv', shift):
        if move:
            mask = ('clip((val-26)/40,0,1)*clip((225-val)/42,0,1)' if channel == 'y'
                    else 'clip((26-abs(val-128))/15,0,1)')
            filters.append(f"{channel}='floor(val+0.5+({move})*{mask})'")
    cv.run(cv.FF + ['-v','error','-xerror','-i',path,'-an','-vf','lutyuv=' + ':'.join(filters),
                    '-c:v','libx264','-threads','1','-preset','veryfast','-crf','11',
                    '-pix_fmt','yuv420p',*cv.COLOR,'-n',target])


def _check(before, after, gap, new_gap, shift):
    """Reject a poor encode, a flickering change or a worse match on measured samples."""
    active = np.asarray(shift) != 0
    gain = abs(gap) - abs(new_gap)
    if np.min(gain[active]) < .25 or np.min(gain) < -.35:
        return 'No reliable improvement at the cut'
    y0, y1 = before[:, :, 0], after[:, :, 0]
    for a, b in ((y0 <= 16, y1 <= 16), (y0 >= 235, y1 >= 235)):
        if np.max(b.mean(axis=1) - a.mean(axis=1)) > .003:
            return 'Extra shadow or highlight clipping'
    change = after.astype(np.int16) - before
    if np.any(np.max(abs(np.diff(change.mean(axis=1), axis=0)), axis=0) > [1.3, .6, .6]):
        return 'Inconsistent correction in motion'
    if np.any(np.max(abs(change).mean(axis=1), axis=0) > [7, 1.8, 1.8]):
        return 'Large change in decoded picture'
    return ''


def _protected(plan, shot):
    if plan.get('colour_locked') or shot.get('colour_locked'):
        return 'Manual colour lock'
    if shot.get('before_continuity'):
        return 'Already matched'
    if shot.get('composite') or shot.get('companions'):
        return 'Composite or multiple panels'
    if any(shot.get(k) for k in ('fade_in', 'fade_out', 'dip_in', 'dip_out')):
        return 'Intentional transition'
    if plan.get('guide_light') is not None:
        return 'Lighting set by a reference'
    if any(_MOOD.search(str(plan.get(k, ''))) for k in
           ('query', 'brief_scene', 'name', 'description', 'beat', 'prompt')):
        return 'Intentional light or atmosphere'
    if shot['end'] - shot['start'] < 6:
        return 'Too short to compare'
    return ''


def apply(home, cut, shots):
    """Apply after finishing, before timeline construction. Retain every original."""
    if len(cut['shots']) != len(shots):
        raise ValueError('Inconsistent colour comparison shot count')
    records = []
    prior = None
    changed = 0
    for i, (plan, shot) in enumerate(zip(cut['shots'], shots), 1):
        if any(plan[k] != shot[k] for k in ('start', 'end')):
            raise ValueError('Prepared shot boundaries do not match the cut')
        finish = plan.get('finish', {})
        wide = bool(shot.get('center_file'))
        style = (finish.get('color', 'classic'), finish.get('strength', 75), wide)
        record = dict(index=i-1, start=shot['start'], changed=False)
        records.append(record)
        skip = _protected(plan, shot)
        if skip:
            record['reason'] = skip
            prior = None
            continue
        path = Path(shot['file'])
        count = shot['end'] - shot['start']
        try:
            pixels = _decode(path, count, wide)
        except Unsupported as exc:
            record['reason'] = str(exc)
            prior = None
            continue
        profile = _profile(pixels)
        previous = prior
        prior = (style, profile, shot['end'])
        if previous is None or previous[2] != shot['start']:
            record['reason'] = 'Reference shot'
            continue
        if previous[0] != style:
            record['reason'] = 'Different look or framing'
            continue
        left = previous[1]
        gap = _difference(left, profile)
        record['gap_before'] = gap.round(3).tolist()
        shift, reason = _proposal(left, profile)
        if not shift:
            record['reason'] = reason
            continue
        record['shift'] = shift
        target = Path(home) / f'continuity-{i:02}.mp4'
        with TemporaryDirectory(dir=home) as scratch:
            candidate = Path(scratch) / target.name
            _render(path, candidate, shift)
            try:
                result = _decode(candidate, count, wide)
            except Unsupported as exc:
                record['reason'] = str(exc)
                continue
            corrected = _profile(result)
            new_gap = _difference(left, corrected)
            record['gap_candidate'] = new_gap.round(3).tolist()
            failure = _check(pixels, result, gap, new_gap, shift)
            if failure:
                record['reason'] = failure
                continue
            with target.open('xb') as dest, candidate.open('rb') as src:
                shutil.copyfileobj(src, dest)
        shot.update(before_continuity=shot['file'], file=str(target))
        record.update(changed=True, reason='Reduced difference at the cut')
        prior = (style, corrected, shot['end'])
        changed += 1
    return dict(changed=changed, shots=records, units='limited-range Y, Cb, Cr',
                summary=f'Colour continuity adjusted {changed} of {len(shots)} shots.')
