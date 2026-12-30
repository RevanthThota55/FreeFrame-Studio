"""Read-only local SigLIP 2 search. Store whole-frame features apart from the camera library."""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import tempfile
from time import perf_counter

import cv2
import numpy as np
from PIL import Image

from director_vision import HOME, read_rows
import footage

MODEL=footage.ROOT/'models'/'siglip2-224'
REV='dedd1e35000301332db9d8d769b3c0f9d5af72ad'
CACHE=HOME/'semantic'
INDEX=CACHE/'index.npz'


def normalize(a):
    x=np.asarray(a,dtype=np.float32)
    if not np.isfinite(x).all():raise ValueError('Non-finite embedding')
    return x/np.maximum(1e-8,np.linalg.norm(x,axis=-1,keepdims=True))


def session(kind):
    import onnxruntime as ort
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=2
    opts.inter_op_num_threads=1
    opts.add_session_config_entry('session.intra_op.allow_spinning','0')
    return ort.InferenceSession(str(MODEL/'onnx'/f'{kind}_model_int8.onnx'),opts,providers=['CPUExecutionProvider'])


@lru_cache(maxsize=1)
def language():
    from tokenizers import Tokenizer
    tok=Tokenizer.from_file(str(MODEL/'tokenizer.json'))
    tok.enable_truncation(max_length=64)
    tok.enable_padding(length=64,pad_id=0,pad_token='<pad>')
    return session('text'),tok


@lru_cache(maxsize=150)
def text_vector(query):
    engine,tok=language()
    words=re.sub(r'[^\w\s]',' ',query.lower())
    ids=tok.encode(' '.join(words.split())).ids
    return normalize(engine.run(['pooler_output'],{'input_ids':np.array([ids],dtype=np.int64)})[0])[0]


def pixels(path):
    with Image.open(path) as im:
        rgb=im.convert('RGB').resize((224,224),Image.Resampling.BILINEAR)
        return (np.array(rgb,dtype=np.float32)/127.5-1).transpose(2,0,1)


def fingerprint(row):
    data=[REV,1,row['id'],row['turn'],[(s['url'],s['t']) for s in row['samples']]]
    return hashlib.sha256(json.dumps(data).encode()).hexdigest()


def write_npz(path,**data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,suffix='.npz') as f:
        np.savez(f,**data)
    Path(f.name).replace(path)


def build(pilot=False):
    footage.lower_priority()
    cv2.setNumThreads(1)
    start=perf_counter()
    rows=[r for r in read_rows() if not pilot or r['num']<=24]
    if not rows:raise ValueError('Empty library')
    num,pts,features,fps=[],[],[],[]
    fresh=0
    net=None
    for j,r in enumerate(rows,1):
        fp=fingerprint(r)
        path=CACHE/'clips'/(fp+'.npz')
        samples=r['samples']
        if not path.exists():
            if net is None:net=session('vision')
            chunks=[]
            for i in range(0,len(samples),6):
                batch=np.stack([pixels(footage.LIB/s['url']) for s in samples[i:i+6]])
                chunks.append(normalize(net.run(['pooler_output'],{'pixel_values':batch})[0]))
            write_npz(path,features=np.vstack(chunks).astype('float16'))
            fresh+=len(samples)
        with np.load(path,allow_pickle=False) as saved:
            a=saved['features']
        if a.shape!=(len(samples),768) or not np.isfinite(a).all():raise ValueError('Incomplete local features')
        features.append(a)
        pts.extend(s['t'] for s in samples)
        num.extend([r['num']]*len(samples))
        fps.append(fp)
        if j%20==0 or j==len(rows) or j==1:
            print(j,len(rows),len(pts),'samples',fresh,'encoded',round(perf_counter()-start,2),'s',flush=True)
    write_npz(CACHE/'pilot.npz' if pilot else INDEX,num=num,pts=pts,features=np.vstack(features),fingerprints=fps)


class Index:
    def __init__(self,path=INDEX):
        with np.load(path,allow_pickle=False) as data:
            self.num=data['num']
            self.pts=data['pts']
            self.features=normalize(data['features'])
            self.fingerprints=set(data['fingerprints'].tolist())
        self.by_num={int(n):np.flatnonzero(self.num==n) for n in np.unique(self.num)}

    def validate(self,rows):
        if {fingerprint(r) for r in rows}!=self.fingerprints:raise ValueError('The camera index changed. Refresh moment search.')
        return self

    def scores(self,text):
        return np.einsum('ij,j->i',self.features,text_vector(text),optimize=False)


@lru_cache(maxsize=1)
def _load(stamp):
    return Index()


def current():
    return _load(INDEX.stat().st_mtime_ns)


if __name__=='__main__':
    import sys
    build('--pilot' in sys.argv)
