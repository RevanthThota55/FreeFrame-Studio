"""Private paired opening tests. These commands never touch live editing preferences."""
import argparse
from fractions import Fraction
from functools import lru_cache
import json
from pathlib import Path
import secrets
import subprocess
from time import perf_counter

import av
import cv2
import numpy as np
from PIL import Image

import director_semantic as semantic
import footage
import opener_media as media
import opener_prepare as prep
import opener_plus as plus
import opener_select as selector


def load(path, expected=None):
    if expected is not None and prep.digest(path) != expected:
        raise ValueError('Trial input has changed: ' + str(path))
    return json.loads(prep.read(path))


def audition(track, start, output):
    """One checked music excerpt for every version of this scene."""
    if not 0 <= start or not np.isfinite(start):
        raise ValueError('Invalid music offset')
    subprocess.run([*media.FF, '-ss', str(start), '-t', '5', '-i', str(track),
                    '-map', '0:a:0', '-vn', '-af',
                    'afade=t=in:st=0:d=0.02,afade=t=out:st=4.88:d=0.12,'
                    'loudnorm=I=-14:TP=-2:LRA=7,aresample=48000',
                    '-ar', '48000', '-ac', '2', '-c:a', 'pcm_s24le',
                    '-map_metadata', '-1', '-threads', '1', str(output)], check=True)


@lru_cache(maxsize=1)
def vision():
    return semantic.session('vision')


def playback_samples(path):
    """Read ordered samples from the actual post-crop display pictures."""
    pictures = []
    with av.open(str(path)) as source:
        stream = source.streams.video[0]
        stream.thread_count = 1
        count = 0
        for i, frame in enumerate(source.decode(stream)):
            if (frame.time_base * frame.pts != Fraction(i, 30) or
                    (frame.width, frame.height) != media.SIZE or frame.is_corrupt):
                raise ValueError('Invalid candidate playback')
            if i in selector.SAMPLES:
                rgb = frame.reformat(format='rgb24', threads=1).to_ndarray()
                picture = Image.fromarray(rgb).resize((224,224), Image.Resampling.BILINEAR)
                pictures.append((np.asarray(picture, np.float32)/127.5-1).transpose(2,0,1))
            count += 1
    if count != 75 or len(pictures) != len(selector.SAMPLES):
        raise ValueError('Incomplete playback')
    return np.stack(pictures)


def describe(entry, vectors, *, keep_features=False):
    path = Path(entry['file'])
    if prep.digest(path) != entry['sha256']:
        raise ValueError('The prepared shot changed')
    images = playback_samples(path)
    engine = vision()
    encoded = [engine.run(['pooler_output'], {'pixel_values': images[k:k+5]})[0]
               for k in range(0,len(images),5)]
    features = semantic.normalize(np.vstack(encoded))
    subject, reveal = (features @ vectors.T).T
    sample = dict(id=entry['id'], file=entry['file'], num=entry['num'],
                  subject=subject.tolist(), reveal=reveal.tolist())
    if keep_features:
        sample['features'] = features
    return sample


def score(pool, rule=selector.RULE):
    brief = pool['brief']
    vectors = np.stack([semantic.text_vector(brief[k]) for k in ('query','reveal')])
    if rule not in (selector.RULE, plus.RULE):
        raise ValueError('Unknown opening selector')
    extended = rule == plus.RULE
    ordered = [describe(r,vectors,keep_features=extended) for r in pool['ordered']]
    second = describe(pool['second'],vectors,keep_features=extended)
    review = (plus if extended else selector).evaluate(ordered, second, brief)
    if review['baseline'] != ordered[0]['id'] or review['winner'] not in {r['id'] for r in ordered}:
        raise ValueError('Selection outside the frozen candidate list')
    return review


def treatment(home, index, frozen):
    design = frozen['design']
    if design['rule'] == plus.RULE:
        if any(g.get('focus') not in plus.WEIGHTS or g['handoff'] not in ('free', 'contrast')
               for g in design['sections'] + design.get('reserve', [])):
            raise ValueError('Each 05A+ scene needs a focus and a supported cut')
        return dict(rule=plus.RULE, selector=plus.signature(),
                    frozen=index['frozen'], prepared=prep.digest(home/'prepared.json'))
    raise ValueError('This lock applies only to 05A+')


def lock(home):
    index = load(home/'prepared.json')
    frozen = load(home/'frozen.json',index['frozen'])
    stamp = treatment(home,index,frozen)
    prep.write(home/'selector-lock.json',stamp)
    print('Selector frozen',stamp['rule'],stamp['selector'])


def inputs(home):
    index = load(home/'prepared.json')
    frozen = load(home/'frozen.json',index['frozen'])
    design = frozen['design']
    track = Path(design['audio'])
    if prep.digest(track) != frozen['audio_hash']:
        raise ValueError('Music has changed')
    rule = design['rule']
    amendment = home/'rule-amendment.json'
    if rule == plus.RULE:
        if amendment.exists() or load(home/'selector-lock.json') != treatment(home,index,frozen):
            raise ValueError('The locked 05A+ experiment changed')
    elif amendment.exists():
        revision = load(amendment)
        if revision['from'] != rule or revision['sha256'] != prep.digest(selector.__file__):
            raise ValueError('Unverified pre-trial rule change')
        rule = revision['to']
    if rule not in (selector.RULE, plus.RULE) or rule == plus.RULE and design['rule'] != plus.RULE:
        raise ValueError('Use the frozen selector version')
    if len(set(index['chosen'])) != 6 or len(index['chosen']) != 6:
        raise ValueError('Expected six distinct groups')
    groups = [load(home/f'pool-{i:02d}'/'pool.json',index['pools'][str(i)])
              for i in index['chosen']]
    return track, groups, index


def active_rule(home, index):
    if load(home/'frozen.json',index['frozen'])['design']['rule'] == plus.RULE:
        return plus.RULE, plus.signature()
    return selector.RULE, prep.digest(selector.__file__)


def decide(home, decisions):
    track, pools, index = inputs(home)
    rule, signature = active_rule(home,index)
    decisions.mkdir(parents=True,exist_ok=False)
    saved = {}
    for pool in pools:
        t = perf_counter()
        result = score(pool,rule)
        path = decisions/f"decision-{pool['pool']:02d}.json"
        result['seconds'] = round(perf_counter()-t,3)
        prep.write(path,result)
        saved[path.name] = prep.digest(path)
        print('Evaluated pool',pool['pool'],result['seconds'],'s',flush=True)
    if active_rule(home,index) != (rule,signature):
        raise ValueError('Selector changed during scoring')
    prep.write(decisions/'decisions.json',dict(pool_index=prep.digest(home/'prepared.json'),
               seed=secrets.randbits(63), hashes=saved, selector=signature,
               rule=rule, semantic_model=semantic.REV, failed=index['failed']))


def publish_case(pool, result, track, folder, number):
    brief = pool['brief']
    t = perf_counter()
    audio = folder/f'sound-{number}.wav'
    audition(track,brief['music'],audio)
    movies = {}
    checks = []
    images = {c['id']:c for c in pool['ordered']}
    second = pool['second']
    for key in dict.fromkeys([result['baseline'], result['winner']]):
        item = images[key]
        for shot in (item,second):
            if prep.digest(shot['file']) != shot['sha256']:
                raise ValueError('A selected shot changed after scoring')
        output = folder/(secrets.token_hex(12)+'.mp4')
        media.assemble(item['file'],second['file'],audio,output)
        check = media.verify(output,item['file'],second['file'],audio)
        checks.append(dict(file=output.name,sha256=prep.digest(output),verification=check))
        movies[key] = output.name
    pair = None
    if len(movies) == 2:
        pair = media.verify_pair(*(folder/p for p in movies.values()))
        if not pair['changed_first_shot_frames']:
            raise ValueError('Distinct choices produced identical pictures')
    audit = dict(pool=pool['pool'], seconds=round(perf_counter()-t,3), wav=audio.name,
                 wav_sha256=prep.digest(audio), outputs=checks, pair=pair)
    reasons = list(result['reasons'])
    if len(movies) == 1:
        reasons.extend(result['candidates'][0]['warnings'])
        if len(reasons) == 1:
            reasons.append('The comparison did not establish a clear creative advantage.')
    return dict(id=number, purpose=brief['purpose'], baseline=result['baseline'],
                winner=result['winner'], reasons=reasons, files=movies), audit


def publish(home, decisions, folder):
    track, groups, index = inputs(home)
    saved = load(decisions/'decisions.json')
    if (saved['pool_index'] != prep.digest(home/'prepared.json') or
            (saved['rule'],saved['selector']) != active_rule(home,index)):
        raise ValueError('Camera list or selector changed')
    folder.mkdir(parents=True, exist_ok=False)
    cases, audits = [], []
    for group in groups:
        number = f"{group['pool']:02d}"
        filename = f'decision-{number}.json'
        result = load(decisions/filename,saved['hashes'][filename])
        case, audit = publish_case(group, result, track, folder, number)
        cases.append(case)
        audits.append(audit)
        print('Checked group',number,'(files)',len(case['files']),flush=True)
    prep.write(folder/'audit.json',dict(groups=audits, failed=index['failed'],
               decisions=prep.digest(decisions/'decisions.json')))
    manifest = folder/'trial.json'
    prep.write(manifest, dict(seed=saved['seed'], cases=cases,
               audit=prep.digest(folder/'audit.json'), rule=saved['rule']))
    print('Verified trial',manifest,flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    for verb, names in [('prepare',['design','home']), ('lock',['home']), ('decide',['home','decisions']),
                        ('publish',['home','decisions','folder']), ('review',['manifest'])]:
        command = actions.add_parser(verb)
        for name in names:
            command.add_argument(name,type=Path)
        if verb == 'review':
            command.add_argument('--port', type=int, default=7895)
    args = parser.parse_args(argv)
    footage.lower_priority()
    cv2.setNumThreads(1)
    if args.action == 'review':
        from opener_review import make_server
        with make_server(args.manifest, args.port) as server:
            print(f'FreeFrame review at http://{server.host}/',flush=True)
            server.serve_forever()
    elif args.action == 'prepare':
        prep.prepare(args.design.resolve(),args.home.resolve())
    elif args.action == 'lock':
        lock(args.home.resolve())
    elif args.action == 'decide':
        decide(args.home.resolve(),args.decisions.resolve())
    else:
        publish(args.home.resolve(),args.decisions.resolve(),args.folder.resolve())


if __name__ == '__main__':
    main()

