"""Compare a FreeFrame Director receipt with the project already open in Premiere. Reads only."""
import argparse
import json
import math
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'pipeline'))
import cinema_timeline


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def load_plan(receipt):
    receipt=Path(receipt).resolve(strict=True)
    base=(ROOT/'work/director/studio').resolve()
    if not receipt.is_relative_to(base) or receipt.name!='premiere.json' or receipt.parent.parent.name!='exports':
        raise ValueError('Expected a local Studio export receipt')
    record=read(receipt)
    key=record['key']
    if not re.fullmatch('[0-9a-f]{16}',key) or key!=receipt.parent.name:
        raise ValueError('Unexpected export ID')
    project=Path(record['project']).resolve(strict=True)
    if not project.is_relative_to((ROOT/'output/premiere').resolve()) or project.name!='FreeFrame-'+key+'.prproj':
        raise ValueError('Unexpected project destination')
    def local(name):
        source=(project.parent/name).resolve(strict=True)
        if source.parent!=project.parent:raise ValueError('Unexpected linked file')
        return read(source)
    return record,project,local('timeline.json'),local('source-map.json')


def check(client,record,project,plan,shots,grade_reader):
    sid=record['sequence_id']
    def get(name,**kwargs):
        if name not in {'verify_premiere_connection','list_sequences','list_sequence_tracks','list_markers','list_clip_effects'}:
            raise ValueError('This check only accepts Premiere reads')
        reply=client(name,**kwargs)
        if name=='list_clip_effects':
            body=reply.get('data',reply)
            if body.get('nodeId')!=kwargs.get('clipId') or 'components' not in body:
                raise RuntimeError('Clip effect identity or component data is missing')
        return reply
    def identity():
        p=get('verify_premiere_connection')
        path=(p.get('project') or {}).get('path')
        if not path or Path(path).resolve()!=project:raise RuntimeError('Open project differs from receipt')
        seq=[s for s in get('list_sequences')['sequences'] if s['id']==sid]
        if len(seq)!=1 or seq[0]['name']!=record['sequence'] or plan['name']!=record['sequence']:
            raise RuntimeError('Sequence identity mismatch')
        s=seq[0]
        if ([s['width'],s['height']]!=plan['size'] or int(s['timebase'])*plan['fps']!=254016000000
                or round(s['duration']*plan['fps'])!=plan['frames']):
            raise RuntimeError('Sequence format or length mismatch')
    def items():
        actual=get('list_sequence_tracks',sequenceId=sid)
        if actual['sequenceId']!=sid or cinema_timeline.compare(plan,actual):
            raise RuntimeError('Tracks or shot boundaries differ from plan')
        markers=get('list_markers',sequenceId=sid)
        expected=sorted((m['label'],m['frame']) for m in plan['markers'])
        found=sorted((m['name'],round(m['start']*plan['fps'])) for m in markers['markers'])
        if markers['sequenceId']!=sid or found!=expected:raise RuntimeError('Markers differ from plan')
    identity()
    items()
    if len(shots)!=len([c for c in plan['clips'] if c['track']=='V1']):
        raise RuntimeError('Unexpected source map length')
    grades=grade_reader(get,sid,shots,read_only=True)
    if len(grades)!=sum(bool(r.get('lumetri')) for r in shots) or len(grades)!=record['graded']:
        raise RuntimeError('Expected grade count differs from receipt')
    for grade,shot in zip(grades,(s for s in shots if s.get('lumetri'))):
        for k,wanted in shot['lumetri'].items():
            value=grade['values'].get(k)
            if type(value) not in (int,float) or not math.isclose(value,wanted,abs_tol=0.002):
                raise RuntimeError('Missing or different numeric grade value for '+k)
    items()
    identity()
    return dict(frames=plan['frames'],shots=len(shots),markers=len(plan['markers']),grades=len(grades))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipt',type=Path)
    inputs=load_plan(parser.parse_args().receipt)
    import footage
    footage.lower_priority()
    import director_finish
    from premiere_bridge import Premiere
    with Premiere() as client:
        result=check(client,*inputs,director_finish.native)
    print('Matched Director plan and expected Basic Correction values',result)


if __name__=='__main__':
    main()
