"""A camera-only location mix on Director's 30 fps clock. See SOUND-10.md."""
import hashlib
from pathlib import Path
import re

import numpy as np

import cinema_mix
from director_story import camera_source
from director_vision import HOME
import footage

PROFILE = HOME / 'soundscape.json'
RATE = cinema_mix.RATE
FRAME = RATE // 30
TRACKS = ('Ambience', 'Bridges', 'Accents')


def _number(value, low, high):
    return type(value) in (int, float) and low <= value <= high


def validate(profile):
    """Only the user-reviewed windows of indexed originals are eligible."""
    if (not isinstance(profile, dict) or type(profile.get('version')) is not int
            or profile['version'] != 1 or not profile.get('ambience')):
        raise ValueError('Choose a version 1 soundscape with reviewed camera ambience')
    terms = profile.get('terms', [])
    if not isinstance(terms, list) or any(not isinstance(t, str) or not t.isalpha() for t in terms):
        raise ValueError('Soundscape scene terms must be individual words')
    if not _number(profile.get('offset', 0), 0, 30):
        raise ValueError('Invalid ambience offset')
    for key in ('ambience', 'bridges', 'accents'):
        windows = profile.get(key, [])
        if not isinstance(windows, list):
            raise ValueError('Expected a list of reviewed sound windows')
        for item in windows:
            if (not isinstance(item, dict) or item.get('auditioned') is not True
                    or not isinstance(item.get('name'), str) or not item['name'].strip()
                    or not re.fullmatch('[a-f0-9]{64}', str(item.get('asset')))
                    or 'source' in item or 'path' in item):
                raise ValueError('Use a named, auditioned range with a Visual Library ID')
            a, b = item.get('start'), item.get('end')
            if (not _number(a, 0, 86400) or not _number(b, a+.05, a+60)
                    or not _number(item.get('gain_db', 0), -12, 6)):
                raise ValueError('Invalid camera audio interval or gain')
            if key == 'bridges':
                lead = item.get('lead_frames', 12)
                if type(lead) is not int or not 1 <= lead <= 45 or b-a <= lead/30+.05:
                    raise ValueError('A sound bridge must cross its cut')
            if key == 'accents':
                if (not _number(item.get('hit'), a+.01, b-.01)
                        or not _number(item.get('picture'), 0, 86400)
                        or not _number(item.get('space_db', 0), 0, 36)):
                    raise ValueError('Invalid accent, picture mark or quiet interval')
    return profile


def snapshot(path=None):
    """Persist this data in the frozen request. Never reread a mutable list at export."""
    path = Path(path) if path is not None else PROFILE
    if not path.is_file():
        raise ValueError('Prepare a reviewed local soundscape before enabling location sound')
    return validate(footage.load(path))


def _source(row):
    # Assets can have aliases. A path alone does not prove the original is unchanged.
    import av
    if (not row.get('description') or not row.get('paths') or not camera_source(row)
            or len(row.get('audio') or []) != 1):
        raise ValueError('Choose a camera original with exactly one audio stream')
    for name in row['paths']:
        path = Path(name)
        if path.is_file() and path.suffix.lower() in footage.EXT:
            with path.open('rb') as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != row['id']:
                    continue
            # FFmpeg can auto-select a different track if the index is incomplete.
            with av.open(str(path)) as clip:
                if not clip.streams.video or len(clip.streams.audio) != 1:
                    raise ValueError('Choose a camera original with exactly one audio stream')
            return path
    raise ValueError('Camera sound offline or changed. Review the recording again.')


def _reader(assets):
    paths = {}

    def read(item, level):
        key = item['asset']
        row = assets.get(key)
        if (not row or row.get('id') != key or not row.get('audio')
                or not _number(row.get('duration'), item['end'], float('inf'))):
            raise ValueError('Missing recording or range beyond reviewed camera material')
        if key not in paths:
            paths[key] = _source(row)
        n = round((item['end']-item['start'])*RATE)
        data = cinema_mix.process(paths[key], item['start'], n/RATE, 115, 11800)
        if data.shape != (n, 2) or not np.isfinite(data).all():
            raise ValueError('Incomplete or invalid camera sound')
        rms = np.sqrt(np.mean(data.astype(float)**2))
        if rms < 1e-6:
            raise ValueError('Silent camera sound')
        gain = 10**((level+item.get('gain_db', 0))/20)/rms
        return data.astype(float)*gain

    return read


def _fade(wave, head, tail):
    wave[:head] *= np.sin(np.linspace(0, np.pi/2, head))[:, None]**2
    wave[-tail:] *= np.cos(np.linspace(0, np.pi/2, tail))[:, None]**2


def _event(track, item, start, end, **extra):
    return dict(track=track, name=item['name'], asset=item['asset'],
                source_start=item['start'], source_end=item['end'],
                start_sample=start, end_sample=end, **extra)


def _ambience(profile, read, n, events):
    """Use each window once. A shortage requires another auditioned range."""
    offset = round(profile.get('offset', 0)*RATE)
    bed = np.zeros((n+offset, 2))
    pos = previous = 0
    for item in profile['ambience']:
        wave = read(item, -20.45)
        overlap = min(RATE, previous//2, len(wave)//2)
        start = pos-overlap
        end = min(len(bed), start+len(wave))
        if overlap:
            angle = np.linspace(0, np.pi/2, overlap)[:, None]
            bed[start:pos] *= np.cos(angle)
            wave[:overlap] *= np.sin(angle)
        bed[start:end] += wave[:end-start]
        if end > offset:
            events.append(_event('Ambience', item, max(0, start-offset), end-offset,
                                 trim_samples=max(0, offset-start), overlap_samples=overlap))
        pos, previous = end, len(wave)
        if pos == len(bed):
            return bed[offset:]
    raise ValueError('Not enough reviewed ambience to cover this film')


def _quiet(envelope, frame, depth):
    """Settle before an impact, leave natural room tone, then let sound return."""
    hit = frame*FRAME
    a, b = max(0, hit-17*FRAME), min(len(envelope), hit+13*FRAME)
    positions = np.array([-17, -8, 0, 13])*FRAME
    phase = np.interp(np.arange(a-hit, b-hit), positions, [0, 1, 1, 0])
    envelope[a:b] = np.maximum(envelope[a:b], depth*np.sin(phase*np.pi/2)**2)


def _picture_frame(shot, actual, mark):
    # A ramp can shift a gesture by several frames. Use the delivered camera map.
    if any(actual.get(k) != shot.get(k) for k in ('asset', 'start', 'end')):
        raise ValueError('Prepared sound cue belongs to a different shot')
    pts = np.asarray(actual.get('pts', []), dtype=float)
    if (pts.shape != (shot['end']-shot['start'],) or not np.isfinite(pts).all()
            or np.any(np.diff(pts) <= 0)):
        raise ValueError('Missing or invalid prepared camera timestamps')
    if pts[0] <= mark <= pts[-1]:
        k = int(np.argmin(abs(pts-mark)))
        if abs(pts[k]-mark) <= 1/30:
            return shot['start']+k, float(pts[k])
    return None


def check_scenes(profile, shots):
    """Check the cut against optional location terms before any camera rendering."""
    terms = {t.lower() for t in profile.get('terms', [])}
    words = ' '.join(s.get('description', '')+' '+s.get('name', '') for s in shots)
    if terms and not terms.intersection(re.findall(r'\w+', words.lower())):
        raise ValueError('This soundscape does not match the scene. Choose another profile.')


def _layers(shots, prepared, profile, read):
    end = 0
    for shot in shots:
        if shot['start'] != end or type(shot['end']) is not int or not end < shot['end'] <= 900:
            raise ValueError('Expected one continuous Director cut of up to 30 seconds')
        end = shot['end']
    if not end or len(shots) != len(prepared):
        raise ValueError('Check the prepared Director cut')
    check_scenes(profile, shots)

    n = end*FRAME
    events, skipped = [], []
    stems = {'Ambience': _ambience(profile, read, n, events)}
    duck, quiet = np.zeros(n), np.zeros(n)
    for item in profile.get('bridges', []):
        shot = next((s for s in shots if s['asset'] == item['asset'] and s['start']), None)
        if not shot:
            skipped.append(dict(name=item['name'], reason='No matching incoming shot'))
            continue
        cut = shot['start']*FRAME
        a = max(0, cut-item.get('lead_frames', 12)*FRAME)
        wave = read(item, -22)
        b = min(n, (shot['end']+12)*FRAME, a+len(wave))
        env = np.ones((b-a, 1))
        _fade(env, cut-a, min(b-cut, (b-a)//2))
        stems.setdefault('Bridges', np.zeros((n, 2)))[a:b] += wave[:b-a]*env
        duck[a:b] = np.maximum(duck[a:b], 4.5*env[:, 0])
        events.append(_event('Bridges', item, a, b, cut_frame=shot['start'],
                             lead_frames=(cut-a)//FRAME, tail_frames=max(0, b/FRAME-shot['end'])))

    for item in profile.get('accents', []):
        for shot, actual in zip(shots, prepared):
            if shot['asset'] != item['asset']:
                continue
            mark = _picture_frame(shot, actual, item['picture'])
            if mark is None:
                continue
            frame, camera = mark
            hit = frame*FRAME
            start = hit-round((item['hit']-item['start'])*RATE)
            wave = read(item, -22)
            a, b = max(shot['start']*FRAME, start), min(shot['end']*FRAME, start+len(wave))
            if min(hit-a, b-hit) < RATE//200:
                continue
            wave = wave[a-start:b-start]
            _fade(wave, min(hit-a, 4*FRAME), min(b-hit, 6*FRAME))
            stems.setdefault('Accents', np.zeros((n, 2)))[a:b] += wave
            depth = item.get('space_db', 0)
            _quiet(quiet, frame, depth)
            events.append(_event('Accents', item, a, b, frame=frame, trim_samples=a-start,
                                 source_hit=item['hit'], picture_mark=item['picture'],
                                 camera_pts=camera, space_db=depth))
            break
        else:
            skipped.append(dict(name=item['name'], reason='Picture mark outside this edit'))

    stems['Ambience'] *= 10**(-duck[:, None]/20)
    for name, wave in stems.items():
        if name != 'Accents':
            wave *= 10**(-quiet[:, None]/20)
        _fade(wave, min(n//3, 1440), min(n//3, 14400))
    return stems, events, skipped


def _measure(path):
    import qa
    levels = qa.ffmpeg_scan(path, hw=False)
    if not all(_number(levels[k], -100, 12) for k in ('tp', 'lufs')):
        raise ValueError('Could not measure the camera mix')
    return levels


def _linked_gain(stems, gain):
    """Attenuate peaks identically on every channel and stem, with no delay."""
    maximum = np.max(abs(sum(stems.values())), axis=1)
    for wave in stems.values():
        maximum = np.maximum(maximum, np.max(abs(wave), axis=1))
    # 1 ms blocks with 10 ms lookahead and a 46 ms hold before smoothing.
    blocks = np.pad(maximum, (0, -len(maximum) % 48)).reshape(-1, 48).max(axis=1)
    near = np.lib.stride_tricks.sliding_window_view(np.pad(blocks, (46, 10)), 57).max(axis=1)
    target = np.minimum(gain, .73/np.maximum(near, 1e-9))
    smooth = np.convolve(np.pad(target, (6, 6), mode='edge'), np.ones(13)/13, mode='valid')
    return np.interp(np.arange(len(maximum)), np.arange(len(blocks))*48, smooth)


def build(home, shots, assets, profile, *, prepared=None):
    """Print full-length unity-gain stems and their exact 24-bit sum."""
    home = Path(home)
    reference = home/'reference.wav'
    report = home/'soundscape.json'
    for dst in [reference, report, *(home/(name+'.wav') for name in TRACKS)]:
        if dst.exists():
            raise FileExistsError(dst)
    stems, events, skipped = _layers(shots, shots if prepared is None else prepared,
                                     validate(profile), _reader(assets))
    mix = sum(stems.values())
    scale = min(1., .8/max(float(np.max(abs(mix))), 1e-8))
    cinema_mix.wav(reference, mix*scale)
    measured = _measure(reference)
    gain = scale*10**((-14.3-measured['lufs'])/20)
    linked = _linked_gain(stems, gain)
    files = []
    mix.fill(0)
    for name, wave in stems.items():
        # Round once so a unity sum of the stored 24-bit stems exactly recovers the master.
        samples = np.rint(wave*linked[:, None]*8388608)/8388608
        mix += samples
        files.append(home/(name+'.wav'))
        cinema_mix.wav(files[-1], samples)
    cinema_mix.wav(reference, mix)
    final = _measure(reference)
    if final['tp'] > -1.65 or abs(final['lufs']+14) > 1.5:
        raise ValueError('Camera mix outside delivery targets. Check peak and loudness.')
    footage.write(report, dict(frames=len(mix)//FRAME, samples=len(mix), rate=RATE,
                               lufs=final['lufs'], true_peak_dbtp=final['tp'],
                               stems=list(stems), events=events, skipped=skipped,
                               peak_reduction_db=round(float(20*np.log10(gain/linked.min())), 3)))
    return files, reference
