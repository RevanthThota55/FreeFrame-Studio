"""Verified basic Lumetri controls and a frame-locked, single-shot replacement."""
from pathlib import Path
from cinema_timeline import validate,compare
import math

BASIC={'Temperature':14,'Tint':15,'Saturation':16,'Exposure':19,'Contrast':20,'Highlights':21,'Shadows':22,'Whites':23,'Blacks':24}
def validate_grade(params):
    if not params or set(params)-BASIC.keys():raise ValueError('Unsupported control')
    for key,v in params.items():
        lo,hi={'Saturation':(0,200),'Exposure':(-5,5)}.get(key,(-100,100))
        if isinstance(v,bool) or not isinstance(v,(float,int)) or not lo<=v<=hi:
            raise ValueError('Invalid '+key)

def read_basic(result):
    """Repeated names also occur in Creative and HSL Secondary. Check the Basic block only."""
    data=result.get('data',result)
    effects=[x for x in data['components'] if x['name']=='Lumetri Color']
    if not effects:return {}
    if len(effects)!=1:raise ValueError('Unexpected stack of Lumetri instances')
    props=effects[0]['properties']
    if any(len(props)<=i or props[i]['name']!=key for key,i in BASIC.items()):
        raise ValueError('Review native Lumetri controls for this host version')
    if not props[3].get('value'):raise ValueError('Basic Correction is disabled')
    return {key:props[i]['value'] for key,i in BASIC.items()}

def differs(actual,want):
    return {k:v for k,v in want.items() if k not in actual or not math.isclose(float(actual[k]),v,abs_tol=.002)}

def grade(tool,cid,want,read_only=False):
    validate_grade(want)
    def read():return read_basic(tool('list_clip_effects',clipId=cid))
    before=read()
    after=before
    if not read_only and not before:
        tool('apply_effect',clipId=cid,effectName='Lumetri Color',parameters=want)
        after=read()
    if not read_only:
        for key,value in differs(after,want).items():
            tool('set_effect_property',clipId=cid,effectName='Lumetri Color',propertyName=key,value=value)
        if differs(after,want):after=read()
    mismatch=differs(after,want)
    if mismatch:raise RuntimeError('Native values differ '+str(mismatch))
    return after

def replacement(before,after):
    """Only accept one full-length video item swap with identical cut boundaries."""
    a,b=validate(before),validate(after)
    if set(a)!=set(b) or {k:v for k,v in before.items() if k!='clips'}!={k:v for k,v in after.items() if k!='clips'}:
        raise ValueError('Project, sequence or marker changes')
    if any(a[k]!=b[k] for k in a if k!='V1') or len(a['V1'])!=len(b['V1']):
        raise ValueError('Other track changes')
    changes=[i for i,(old,new) in enumerate(zip(a['V1'],b['V1'])) if old!=new]
    if len(changes)!=1:raise ValueError('Expected exactly one changed shot')
    index=changes[0]
    old,new=a['V1'][index],b['V1'][index]
    if dict(old,file=new['file'])!=new or Path(old['file']).name==Path(new['file']).name:
        raise ValueError('Replacement needs distinct media and the same frame range')
    return index,new

def check_change(before,after,tracks_before,tracks_after):
    idx,item=replacement(before,after)
    if compare(before,tracks_before) or compare(after,tracks_after):raise ValueError('Unexpected track layout')
    def fixed(t):
        return [(type_,row['index'],clip['id']) for type_ in ('videoTracks','audioTracks') for row in t[type_]
                for i,clip in enumerate(row['clips']) if (type_,row['index'],i)!=('videoTracks',0,idx)]
    if fixed(tracks_before)!=fixed(tracks_after):raise ValueError('Unrelated clips were replaced')
    return item
