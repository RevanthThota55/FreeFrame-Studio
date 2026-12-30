"""FreeFrame private local footage catalogue. All media inputs are read-only."""
from pathlib import Path
import argparse, hashlib, json, os, re, sqlite3, sys, time
from collections import defaultdict

ROOT=Path(__file__).resolve().parents[1]
LIB=ROOT/'work'/'visual-library'
EXT={'.mov','.mp4','.m4v','.mts','.m2ts','.avi','.mkv','.webm','.3gp'}

def load(path,default=None):
    return json.loads(path.read_text(encoding='utf8')) if path.exists() else default

def library_settings(root):
    local=load(root/'work'/'visual-library.local.json',{})
    source=os.environ.get('FREEFRAME_LIBRARY_SOURCE') or local.get('source') or root/'input'
    return dict(local,source=Path(source))

LOCAL=library_settings(ROOT)
SOURCE=LOCAL['source']
PILOT=LOCAL.get('pilot',[])
PREFERRED_FOLDER=LOCAL.get('preferred_folder')
EXPORT_PREFIX=LOCAL.get('export_prefix','FreeFrame - ')

def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name(path.name+'.tmp')
    temp.write_text(data if isinstance(data,str) else json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    temp.replace(path)

def lower_priority():
    os.environ['OPENBLAS_NUM_THREADS']='1'
    os.environ['OMP_NUM_THREADS']='1'
    if os.name=='nt':
        import ctypes
        k=ctypes.windll.kernel32
        k.GetCurrentProcess.restype=ctypes.c_void_p
        k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()),0x4000)

def stem(p):
    return re.sub(' - Copy$','',p.stem,flags=re.I).upper()

def files(src):
    return sorted((p for p in src.rglob('*') if p.is_file() and p.suffix.lower() in EXT
                   and not p.name.startswith('._')),key=lambda p:(
        PILOT.index(stem(p)) if stem(p) in PILOT else len(PILOT),stem(p),
        p.parent.name!=PREFERRED_FOLDER,str(p).lower()))

def inventory(src,lib,full=False):
    prior=load(lib/'inventory.json',[])
    cache={r['path']:r for r in prior}
    rows=[]
    start=time.monotonic()
    paths=files(src)
    if not paths: raise ValueError('No footage found. Check that the source drive is online.')
    log=lib/'hash-cache.json'
    hashes=load(log,{})
    for i,p in enumerate(paths):
        s=p.stat()
        row=dict(path=str(p),size=s.st_size,modified=s.st_mtime_ns)
        state=('empty' if s.st_size==0 else 'export' if EXPORT_PREFIX and p.stem.startswith(EXPORT_PREFIX) else 'source')
        row['state']=state
        if state=='source':
            try:
                previous=hashes.get(str(p),cache.get(str(p),{}))
                if not full and all(previous.get(k)==v for k,v in row.items()) and previous.get('id'):
                    row['id']=previous['id']
                else:
                    with p.open('rb') as f:
                        digest=hashlib.file_digest(f,'sha256').hexdigest()
                    if s.st_mtime_ns!=p.stat().st_mtime_ns: raise ValueError('Source changed during scan')
                    row['id']=digest
                    hashes[str(p)]=row
            except (ValueError,OSError) as e:
                row.update(state='error',error=str(e))
        rows.append(row)
        if (i+1)%20==0 or i+1==len(paths):
            write(log,hashes)
            print('Inventory',i+1,len(paths),round(time.monotonic()-start,1),flush=True)
    write(lib/'inventory.json',rows)
    print('Unique source contents',len({r['id'] for r in rows if 'id' in r}))
    return rows

def groups(lib):
    g=defaultdict(list)
    for r in load(lib/'inventory.json'):
        if r.get('id'): g[r['id']].append(r['path'])
    return g

def probe(p,folder):
    import av,cv2,numpy as np
    from PIL import Image
    cv2.setNumThreads(1)
    folder.mkdir(parents=True,exist_ok=True)
    with av.open(p) as c:
        v=c.streams.video[0]
        v.codec_context.thread_count=1
        base=float(v.time_base)
        offset=v.start_time or 0
        length=float(v.duration*base if v.duration else c.duration/1e6)
        rate=float(v.average_rate or v.guessed_rate or 30)
        meta=dict(duration=round(length,6),fps=round(rate,4),time_base=str(v.time_base),start_pts=offset,
                  width=v.width,height=v.height,codec=v.codec_context.name,
                  audio=[dict(codec=a.codec_context.name,channels=a.channels,hz=a.rate) for a in c.streams.audio])
        count=min(20,max(7,round(length/3)))
        samples=[]
        def add(frame):
            if frame.pts is None:return
            at=round((frame.pts-offset)*base,6)
            if at<-.00001 or at>=length or any(abs(r['t']-at)<.0001 for r in samples):return
            rot=int(frame.rotation)
            meta.update(rotation=rot,transfer={1:'Rec.709',18:'HLG',16:'PQ',2:'unspecified'}.get(frame.color_trc,str(frame.color_trc)),
                        primaries={1:'Rec.709',9:'Rec.2020',2:'unspecified'}.get(frame.color_primaries,str(frame.color_primaries)))
            ratio=360/max(frame.width,frame.height)
            a=frame.reformat(width=round(frame.width*ratio),height=round(frame.height*ratio),
                             format='rgb24',interpolation='BILINEAR').to_ndarray()
            a=np.ascontiguousarray(np.rot90(a,rot//90))
            gray=cv2.cvtColor(a,cv2.COLOR_RGB2GRAY)
            file=f'{frame.pts}.jpg'
            Image.fromarray(a).save(folder/file,quality=84)
            samples.append(dict(t=at,pts=frame.pts,file=file,luma=round(float(gray.mean()),1),
                         detail=round(float(cv2.Laplacian(gray,cv2.CV_32F).var()),2),
                         highlights=round(float((gray>247).mean()),4)))
        # Decode independent frames spaced over the recording. Short takes need intermediate frames too.
        for packet in c.demux(v):
            if packet.pts is None or not packet.is_keyframe:continue
            t=(packet.pts-offset)*base
            if samples and t<samples[-1]['t']+length/(count*1.35) and t<length*.95:continue
            for f in packet.decode():add(f)
        for f in v.codec_context.decode(None):add(f)
        targets=[0.05,.32,.62,.90] if len(samples)<4 else [.05,.94]
        for fraction in targets:
            goal=length*fraction
            if any(abs(s['t']-goal)<max(.05,length*.125) for s in samples):continue
            c.seek(int(goal/base)+offset,stream=v,backward=True)
            for frame in c.decode(v):
                if frame.pts is not None and (frame.pts-offset)*base>=goal-.5/rate:
                    add(frame)
                    break
        if not samples: raise ValueError('No timestamped frames decoded')
        meta['samples']=sorted(samples,key=lambda x:x['t'])
        return meta

def scan(lib,first=1,last=None,retry=False):
    start=time.monotonic()
    for i,(key,paths) in enumerate(groups(lib).items(),1):
        if i<first or last and i>last:continue
        folder=lib/'frames'/key
        path=folder/'scan.json'
        if path.exists() and not (retry and 'error' in load(path)):continue
        try:
            meta=probe(paths[0],folder)
        except Exception as e:
            meta=dict(error=str(e))
            print('Review needed',i,str(e)[:200],flush=True)
        write(path,meta)
        if i%10==0 or i==last:print('Scanned',i,round(time.monotonic()-start,1),flush=True)

def sheet(lib,first=1,last=24,cols=3,n=4,w=120,h=108):
    from PIL import Image, ImageDraw,ImageOps
    canvas=Image.new('RGB',(cols*(n*w+4),((last-first+cols)//cols)*(h+19)),(20,22,25))
    draw=ImageDraw.Draw(canvas)
    for i,(key,paths) in enumerate(groups(lib).items(),1):
        if i<first or i>last:continue
        x=(i-first)%cols*(n*w+4)
        y=(i-first)//cols*(h+19)
        m=load(lib/'frames'/key/'scan.json',{})
        data=m.get('samples',[])
        draw.text((x+2,y),f"{i}   {Path(paths[0]).stem[:27]}   {m.get('duration',0):.1f}s  {m.get('rotation','')}",fill='white')
        for j in range(n):
            if not data:continue
            a=data[round((len(data)-1)*(.10+.80*j/(n-1)))]
            with Image.open(lib/'frames'/key/a['file']) as f:
                thumb=ImageOps.contain(f,(w-1,h))
            xx=x+j*w+(w-thumb.width)//2
            canvas.paste(thumb,(xx,y+17+(h-thumb.height)//2))
            draw.text((x+j*w+1,y+h+3),f"{a['t']:.1f}",fill='#ffdc89',stroke_width=1,stroke_fill='black')
    canvas.save(lib/f'review{first}.jpg',quality=92)

# Roles are suggestions, independent of the owner's notes and the visual observation.
ROLES={
    'ride':'Action · follow the rider', 'road':'Travel · connect locations', 'water':'Texture · cut on the flow',
    'land':'Establishing view · hold for scale','ritual':'Ceremony · preserve complete gestures',
    'portrait':'Portrait · hold on expression','shore':'Coast · transition to water','sunset':'Golden hour · closing shot',
    'music':'Performance · match gesture to audio','night':'Night · check shadow detail','city':'Street · introduce the place',
    'people':'People · reaction or activity','food':'Food · detail insert','room':'Interior · reveal the space',
    'detail':'Detail · cutaway','wild':'Wildlife · follow the subject','walk':'Walking · cut on a step',
    'travel':'Journey · connect locations','air':'Aerial · reveal the setting','temple':'Architecture · establish the landmark',
    'sport':'Action · preserve the move','sky':'Atmosphere · pause between scenes','other':'Review before use'}
ALIASES=['harathi aarti arati aarati arti harati aarthi ceremony ritual puja','varanasi kashi banaras',
    'colourful colorful multicoloured multicolored vibrant','ocean sea shore seaside coast coastline beach surf waves seashore','lamp lamps flame flames burning fire',
    'passenger pillion','motorcycle motorbike bike biker rider riders riding ride','guitar guitars guitarist',
    'night nighttime dark evening','flag flags bunting','snow snowy snowcapped','cloud clouds cloudy overcast',
    'mountain mountains peak peaks summit','falls waterfall cascade','road highway roads street asphalt',
    'restaurant cafe bar dining','forest forested trees greenery green','portrait selfie profile face',
    'walking walk stroll','priest priests','rock rocks rocky','waves wave','sun sunset dusk golden',
    'temple temples shrine','boat boats boating','mirror mirrors','church cathedral','waterfall waterfalls',
    'water ocean sea river lake','hair hairstyle','rain rainy raining','dog dogs puppy','shoes feet foot',
    'car cars driving','fog mist misty foggy','fog mist clouds','bike scooter','red crimson','white ivory']
def words(s):
    return re.findall(r'[^\W_]+',s.casefold())
def expand(s):
    have=set(words(s))
    return ' '.join(sorted(set(w for row in ALIASES if have.intersection(row.split()) for w in row.split())-have))

def reviews(lib):
    ids=load(lib/'review-ids.json',[])
    notes={}
    for f in (lib/'reviews').glob('*.txt'):
        start=int(f.stem)-1
        for i,line in enumerate(f.read_text(encoding='utf8').splitlines(),start):
            role,at,text=line.strip().split(maxsplit=2)
            kind=role.rstrip('*LRU')
            if kind not in ROLES: raise ValueError((f,i+1,kind))
            key=ids[i]
            if key in notes: raise ValueError(f'Duplicate review {i+1}')
            notes[key]=dict(role=kind,turn=90 if 'L' in role else -90 if 'R' in role else 180 if 'U' in role else 0,
                           pick='*' in role,at=float(at) if at!='-' else None,description=text)
    return notes

def history(lib):
    history=defaultdict(list)
    mapping={os.path.normcase(p):k for k,paths in groups(lib).items() for p in paths}
    for m in load(ROOT/'output'/'premiere'/'FreeFrame Test'/'timeline.json',[]):
        if not m.get('source'):continue
        key=mapping.get(os.path.normcase(m['source']))
        if not key:continue
        speed=LOCAL.get('speeds',{}).get(m['label'],1)
        start=m['source_start']
        end=start+(m['end']-m['start'])*speed/30
        history[key].append(dict(edit=LOCAL.get('edit_name','Premiere test'),label=m['label'],
                                 start=start,end=round(end,5),speed=speed,output_frames=[m['start'],m['end']]))
    return history

def context(src):
    file=src/'context.txt'
    notes=defaultdict(list)
    if file.exists():
        for line in file.read_text(encoding='utf-8-sig').splitlines():
            parts=re.split(r'\s*-+>\s*',line,maxsplit=1)
            if len(parts)==2:notes[parts[0].lower()].append(parts[1])
    return notes

def make_record(lib,k,paths,meta,info,used,owner,num):
    rec=dict(id=k,num=num,paths=paths,owner=owner,usage=used,**meta)
    rec.update(dict(description='',role='other',turn=0,at=None,pick=False))
    rec.update(info)
    rec.update(load(lib/'notes'/(k+'.json'),{}))
    rec['status']='sample review' if rec['description'] else 'unreviewed'
    if not meta.get('samples'):
        rec.update(status='decode error' if 'error' in meta else 'pending',moments=[])
        return rec
    length=meta['duration']
    samples=meta['samples']
    if used:
        rec['at']=(used[0]['start']+used[0]['end'])/2
    # Prioritize editorial choices. Sharpness is only a fallback thumbnail heuristic.
    at=rec['at']
    if at is None:
        best=max(samples,key=lambda s:(max(s['detail'],1)**.25)*(1-s['highlights'])/(1+abs(s['t']/length-.5)))
        at=best['t']
    if not 0<=at<length: raise ValueError(f'Outside source {num}: {at} of {length}')
    rec['at']=round(at,5)
    nearest=min(samples,key=lambda s:abs(s['t']-at))
    rec['preview']=nearest['file']
    upright=(meta['rotation']+rec['turn'])%180!=0
    w,h=(meta['height'],meta['width']) if upright else (meta['width'],meta['height'])
    rec['orientation']='Portrait' if h>w else 'Landscape' if w>h else 'Square'
    rec['fit']='Full height' if abs(w/h-9/16)<.015 else f'Check vertical crop · {min(100,round(100*h*9/(w*16)))}% width kept'
    rec['role_hint']=ROLES[rec['role']]
    rec['slow_hint']='Check source cadence before slowing' if meta['fps']>=48 else 'Prefer normal speed'
    rec['moments']=[dict(start=u['start'],end=u['end'],label=u['label'],basis='edit') for u in used]
    if not used:
        span=min(length,2.4)
        start=max(0,min(at-span/2,length-span))
        rec['moments']=[dict(start=round(start,5),end=round(min(length,start+span),5),
                           label=rec['description'],basis='suggested' if rec['description'] else 'automatic')]
    rec['moments']+=rec.get('extra',[])
    for m in rec['moments']:
        if not 0<=m['start']<m['end']<=length+.0001:raise ValueError((num,m,length))
    return rec

def compile_rows(src,lib,limit=None):
    notes=reviews(lib)
    used=history(lib)
    owners=context(src)
    ids=load(lib/'review-ids.json',[])
    keys=groups(lib)
    new=sorted(set(keys)-set(ids))
    if new:
        ids+=new
        write(lib/'review-ids.json',ids)
    records=[]
    for num,key in enumerate(ids,1):
        if limit and num>limit:break
        if key not in keys:continue
        paths=keys[key]
        owner=sorted({n for p in paths for n in owners.get(Path(p).name.lower(),[])})
        meta=load(lib/'frames'/key/'scan.json',{})
        records.append(make_record(lib,key,paths,meta,notes.get(key,{}),used[key],owner,num))
    return records

def gallery(lib,records,fileset):
    cards=[]
    for r in records:
        if not r['moments']:continue
        fields='num description paths owner usage role role_hint turn pick duration fps transfer audio width height orientation fit moments poster lighting motion_hint face_hint slow_hint related note'.split()
        item={k:r.get(k) for k in fields}
        item['samples']=[[s['t'],s['url']] for s in r['samples']]
        item['sources']=[Path(p).as_uri() for p in r['paths']]
        item['aliases']=expand(' '.join([r['description'],*r['owner'],r['role'],r.get('note','')]))
        cards.append(item)
    issues=[dict(path=f['path'],reason=f.get('error') or f['state']) for f in fileset if f['state'] in ('empty','error')]
    issues+=[dict(path=p,reason=f"Cannot decode · {r['description'] or r['error']}") for r in records if 'error' in r for p in r['paths']]
    write(lib/'issues.json',issues)
    payload=json.dumps(dict(cards=cards,issues=issues,paths=len(fileset),exports=sum(f['state']=='export' for f in fileset)),
                       ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    template=Path(__file__).with_name('footage.html').read_text(encoding='utf8')
    write(lib/'index.html',template.replace('/*ARCHIVE*/null',payload))

def main(argv=None):
    lower_priority()
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--library',type=Path,default=LIB)
    parser.add_argument('--source',type=Path,default=SOURCE)
    cmds=parser.add_subparsers(dest='cmd',required=True)
    sc=cmds.add_parser('scan',help='Index new and changed sources, preserving reviewed records')
    sc.add_argument('--rehash',action='store_true')
    sc.add_argument('--retry',action='store_true',help='Retry previously unreadable media')
    cmds.add_parser('build',help='Rebuild gallery, JSONL and SQLite from cached notes and frames')
    q=cmds.add_parser('search')
    q.add_argument('query',nargs='+')
    q.add_argument('--limit',type=int,default=5)
    q.add_argument('--json',action='store_true')
    show=cmds.add_parser('show')
    show.add_argument('number',type=int)
    edit=cmds.add_parser('note',help='Keep a private note or add an exact range, in original seconds')
    edit.add_argument('number',type=int)
    edit.add_argument('text')
    edit.add_argument('--range',type=float,nargs=2,metavar=('IN','OUT'))
    edit.add_argument('--description',action='store_true',help='Set the reviewed visual description')
    cmds.add_parser('status')
    a=parser.parse_args(argv)
    lib,src=a.library.resolve(),a.source.resolve()
    if a.cmd=='scan':
        inventory(src,lib,a.rehash)
        scan(lib,retry=a.retry)
    if a.cmd in ('scan','build'):
        build(src,lib)
        return
    db=lib/'library.sqlite'
    if not db.is_file():parser.error('Run library scan first.')
    if a.cmd=='search':
        rows=search(db,' '.join(a.query),a.limit)
        if a.json:print(json.dumps(rows,ensure_ascii=False))
        else:
            if not rows:print('No results')
            for r in rows:
                print(f"#{r['num']}  {r['description']}  {r['status']}")
                print(r['paths'][0])
                for m in r['moments']:
                    print(f"  {m['start']:.3f} to {m['end']:.3f} s / {m['basis']}"+(' '+m['label'] if m['basis'] in ('manual','candidate') else ''))
                if r['turn']:print('  After display rotation, rotate',abs(r['turn']),'degrees','CCW' if r['turn']>0 else 'CW')
        return
    con=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)
    if a.cmd=='status':
        print('Assets',con.execute('select count(*) from assets').fetchone()[0])
        print('Indexed source paths',con.execute('select count(*) from files').fetchone()[0])
        print('Issues',len(load(lib/'issues.json',[])))
        print(lib/'index.html')
        return
    row=con.execute('select data from assets where number=?',(a.number,)).fetchone()
    con.close()
    if not row:parser.error('Unknown library number')
    r=json.loads(row[0])
    if a.cmd=='show':
        print(json.dumps(r,ensure_ascii=False,indent=2))
        return
    path=lib/'notes'/(r['id']+'.json')
    notes=load(path,{})
    if a.range:
        start,end=a.range
        if not 0<=start<end<=r.get('duration',0):parser.error('Invalid source time range')
        item=dict(start=start,end=end,basis='manual',label=a.text)
        extra=notes.setdefault('extra',[])
        if item not in extra:extra.append(item)
    elif a.description:notes['description']=a.text
    else:notes['note']='\n'.join(filter(None,[notes.get('note'),a.text]))
    write(path,notes)
    build(src,lib)

def index(records,dbfile):
    temp=dbfile.with_suffix('.building')
    db=sqlite3.connect(temp)
    try:
        db.executescript("""
        DROP TABLE IF EXISTS search;
        DROP TABLE IF EXISTS assets;
        DROP TABLE IF EXISTS moments;
        DROP TABLE IF EXISTS files;
        CREATE TABLE assets (id TEXT PRIMARY KEY, number INTEGER UNIQUE, summary TEXT, data TEXT);
        CREATE TABLE files (path TEXT PRIMARY KEY, id TEXT REFERENCES assets);
        CREATE TABLE moments (id TEXT REFERENCES assets, start REAL, end REAL, label TEXT, basis TEXT);
        CREATE VIRTUAL TABLE search USING fts5(summary,notes,context,aliases,paths,tokenize='porter unicode61');
        """)
        for r in records:
            k=r['id']
            num=r['num']
            db.execute('INSERT INTO assets VALUES (?,?,?,?)',(k,num,r['description'],json.dumps(r,ensure_ascii=False)))
            db.executemany('INSERT INTO files VALUES (?,?)',[(p,k) for p in r['paths']])
            db.executemany('INSERT INTO moments VALUES (?,?,?,?,?)',[(k,m['start'],m['end'],m['label'],m['basis']) for m in r['moments']])
            titles=' '.join(x['label'] for x in r['moments'] if x['basis'] in ('edit','manual','candidate'))
            summary=r['description']+' '+titles
            notes=' '.join(r['owner'])+' '+r.get('note','')
            tags=' '.join([r['role'],r.get('orientation',''),r.get('transfer',''),r['status']])
            names=' '.join(Path(p).name for p in r['paths'])
            db.execute('INSERT INTO search(rowid,summary,notes,context,aliases,paths) VALUES (?,?,?,?,?,?)',
                       (num,summary,notes,tags,expand(summary+' '+notes+' '+tags),names))
        db.commit()
        assert db.execute('PRAGMA quick_check').fetchone()==('ok',)
    finally:
        db.close()
    temp.replace(dbfile)

def search(dbfile,query,limit=5):
    terms=[w for w in words(query) if w not in 'the a and of on by to his her for with in under at my from'.split()]
    if not terms:return []
    db=sqlite3.connect(dbfile.as_uri()+'?mode=ro',uri=True)
    try:
        # More matched words win over one rare term. Keep FTS rank to break ties.
        scores=defaultdict(float)
        for term in dict.fromkeys(terms):
            for n,rank in db.execute('SELECT rowid,bm25(search,6,5,2,1,8) FROM search WHERE search MATCH ?',('"'+term+'"',)):
                scores[n]+=1+min(.99,-rank/12)/len(terms)
        nums=sorted(scores,key=lambda n:(-scores[n],n))[:limit]
        results=[json.loads(db.execute('SELECT data FROM assets WHERE number=?',(num,)).fetchone()[0]) for num in nums]
        for item in results:
            if len(item['moments'])>1:
                def score(m):
                    hit=len(set(words(m['label']))&set(terms))
                    return hit if m['basis'] in ('manual','candidate') and hit>=2 else 0
                item['moments'].sort(key=score,reverse=True)
        return results
    finally:db.close()

def enrich(lib,records):
    """Rotation-aware thumbnail references and conservative visual neighbours, never automatic merges."""
    import numpy as np
    from PIL import Image
    vectors=[]
    valid=[]
    for r in records:
        if not r['moments']:continue
        seq=r['samples']
        panel=[]
        for s in seq:
            path=lib/'frames'/r['id']/s['file']
            with Image.open(path) as frame:
                if r['turn']:
                    frame=frame.rotate(r['turn'],expand=True)
                    upright=path.with_name(f"upright{r['turn']}_{s['file']}")
                    if not upright.exists():frame.save(upright,quality=90)
                    path=upright
                s['url']=path.relative_to(lib).as_posix()
                if s['file']==r['preview']:r['poster']=s['url']
                a=np.asarray(frame.resize((16,12)),dtype=np.float32)/255
                panel.append(a)
        frames=np.array(panel)
        median=float(np.median(frames))
        r['lighting']='Low light' if median<.21 else 'Bright' if median>.64 else 'Midtones'
        change=float(np.median(np.abs(np.diff(frames,axis=0)))) if len(frames)>1 else 0
        r['motion_hint']='Review shake and crop' if r['role'] in ['ride','walk','road','sport'] or change>.13 else 'Check in motion'
        r['face_hint']='Inspect face and headroom' if r['role'] in ('portrait','people','ride','music','ritual') else 'No face assessment'
        x=np.array([frames[round(i*(len(seq)-1)/4)] for i in range(5)]).reshape(5,-1)
        x-=x.mean(axis=1,keepdims=True)
        x/=np.maximum(np.linalg.norm(x,axis=1,keepdims=True),.001)
        vectors.append(x)
        valid.append(r)
    if not valid:return
    vectors=np.array(vectors)
    names=[{re.sub(r'(_graded|_stabilized)$','',stem(Path(p)),flags=re.I) for p in r['paths']} for r in valid]
    for i,r in enumerate(valid):
        # Compare five ordered snapshots, not just a shared opening.
        sims=np.einsum('jk,ijk->i',vectors[i],vectors)/5
        matches=[]
        for j in np.argsort(-sims):
            if j==i:continue
            reason='filename' if names[i]&names[j] else 'image similarity' if sims[j]>.78 else ''
            if reason:matches.append(dict(num=valid[j]['num'],reason=reason,score=round(float(sims[j]),3)))
        r['related']=matches[:5]

def build(src,lib):
    records=compile_rows(src,lib)
    enrich(lib,records)
    fileset=load(lib/'inventory.json')
    assert sum(len(r['paths']) for r in records)==sum(f['state']=='source' for f in fileset)
    index(records,lib/'library.sqlite')
    write(lib/'library.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in records))
    gallery(lib,records,fileset)
    print(f"{len(fileset)} paths | {len(records)} unique sources | {sum(r['status']=='sample review' for r in records)} visually sampled | {sum(bool(r.get('error')) for r in records)} decode errors")
    print(lib/'index.html')
    return records

if __name__=='__main__':
    main()
