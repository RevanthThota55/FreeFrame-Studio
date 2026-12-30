"""Send frozen Director revisions to new, independently recoverable Premiere projects."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import time
import uuid

import cv2
import numpy as np

import cinema
import cinema_timeline as timeline
import cinema_video as video
import director_review as review
import director_studio as studio
import director_finish
import footage
from premiere_bridge import Premiere, SEQUENCE, ENCODER
import premiere_recovery as recovery


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def destination(req,key):
    studio.folder(key)
    label = re.sub(r'[^\w -]','',req['title']).strip()[:38] or 'Reel'
    cut = req['cut']
    style = studio.STYLES[cut['key']][0]
    title = f"{label} - {style} r{cut['revision']+1}"
    return recovery.OUTPUT/(title+' - '+key),title


def bundle(home, folder, title):
    req = footage.load(home/'request.json')
    result = footage.load(home/'result.json')
    verified = footage.load(home/'verification.json')
    if (result['key']!=home.name or verified.get('errors')!=[] or
            result['revision']!=req['cut']['revision'] or result['style']!=req['cut']['key'] or
            verified['frames']!=req['frames'] or not Path(verified['video']).is_file()):
        raise ValueError('Cannot send an unverified revision')
    plan = footage.load(home/'timeline.json')
    timeline.validate(plan)
    if plan['frames']!=req['frames']:
        raise ValueError('Unexpected timeline duration')
    shots = footage.load(home/'source-map.json')
    camera = req['cut']['shots']
    if len(shots)!=len(camera) or len(shots)!=len(plan['markers']):
        raise ValueError('Unexpected source count')
    if req['cut'].get('grid'):
        studio.beats.validate(req['cut'],req['offset'],req['frames'])
        if verified.get('beat_sync',{}).get('cuts')!=len(shots)-1:
            raise ValueError('Missing verified picture changes')
    for s,c,m in zip(shots,camera,plan['markers']):
        marker=s['start'] if req['cut'].get('grid') else s['cue']
        if any(s[k]!=c[k] for k in ('asset','num','start','end','cue')) or m['frame']!=marker or s.get('music_beat')!=c.get('music_beat'):
            raise ValueError('The source map differs from the frozen cut')
        m['comment']=f"#{s['num']} at {s['source_time']:.3f}s | {Path(s['source']).name}"
    project = folder/('FreeFrame-'+home.name+'.prproj')
    plan.update(name=title,bin='Director '+home.name,project=str(project))
    media = folder/'Media'
    media.mkdir(parents=True,exist_ok=True)
    hashes = {}
    index = 0
    inserts={(s['start'],s['end']):s for s in shots if s.get('composite')}
    for c in plan['clips']:
        src = Path(c['file']).resolve()
        if src.parent!=home.resolve() or src.suffix.lower() not in ('.mp4','.wav') or not src.is_file():
            raise ValueError('Missing or unexpected prepared media')
        if c['track']=='V1':
            s = shots[index]
            if Path(s['file']).resolve()!=src or (s['start'],s['end'])!=(c['start'],c['end']):
                raise ValueError('Shot differs from the camera map')
            index+=1
            dest = media/f"{index:02} - Camera {s['num']}.mp4"
            s['file']=str(dest)
        elif c['track']=='V2':
            overlay=inserts.pop((c['start'],c['end']),None)
            if not overlay or Path(overlay['composite']).resolve()!=src or src.suffix.lower()!='.mp4':
                raise ValueError('Upper layer differs from the checked composite')
            dest=media/src.name
            overlay['composite']=str(dest)
        else:
            dest = media/('Music.wav' if src.name=='mix.wav' else src.name)
        if not dest.exists():
            with dest.open('xb') as new, src.open('rb') as old:
                shutil.copyfileobj(old,new)
        hashes[dest.name]=digest(src)
        if digest(dest)!=hashes[dest.name]:
            raise ValueError('An existing media file changed. Keep this version and create a new revision.')
        c['file']=str(dest)
    if inserts:raise ValueError('Missing composite')
    if index!=len(shots):
        raise ValueError('Missing picture')
    for name,data in [('timeline',plan),('source-map',shots),('media-hashes',hashes)]:
        path=folder/(name+'.json')
        if path.exists() and footage.load(path)!=data:
            raise ValueError('Existing project package has been modified')
        if not path.exists():
            footage.write(path,data)
    if (home/'sound-plan.json').exists():
        footage.write(folder/'sound-plan.json',footage.load(home/'sound-plan.json'))
    if (home/'finishing.json').exists():
        footage.write(folder/'finishing.json',footage.load(home/'finishing.json'))
    if (home/'composites.json').exists():
        footage.write(folder/'composites.json',footage.load(home/'composites.json'))
    for name in ('comparison.json','direction.json','creative-review.json'):
        if (home/name).is_file():
            footage.write(folder/name,footage.load(home/name))
    if req['cut'].get('flight'):
        from director_interchange import package
        package(home,folder,plan,shots)
    return plan


def set_recovery(tool,folder):
    location = folder/'Recovery'
    location.mkdir(exist_ok=True)
    code = ('var f=new Folder('+json.dumps(str(location))+');'
            'return JSON.stringify({changed:!!(f.exists && p.setScratchDiskPath(f.fsName,ScratchDiskType.FirstAutoSaveFolder))});')
    if not tool.scoped(code).get('changed'):
        raise RuntimeError('Premiere did not accept the project recovery location')


def publish(home,folder,record):
    footage.write(folder/'studio-handoff.json',record)
    footage.write(home/'premiere.json',record)


def send(project,key):
    footage.lower_priority()
    cv2.setNumThreads(1)
    studio.folder(key)
    home=studio.folder(project)/'exports'/key
    req=footage.load(home/'request.json')
    if req['project']!=project:
        raise ValueError('Wrong Studio reel')
    if not (home/'result.json').is_file():
        studio.worker(project,key)
    folder,title=destination(req,key)
    if (home/'premiere.json').exists():
        print('Already handed off. Keeping the existing Premiere edit.',flush=True)
        return
    if not SEQUENCE.is_file():
        raise RuntimeError('Install the Social Media Portrait 9x16 30 fps sequence preset')
    plan=bundle(home,folder,title)
    shots=footage.load(folder/'source-map.json')
    path=Path(plan['project'])
    print('Checking Premiere and existing project',flush=True)
    with Premiere() as tool:
        current=tool('verify_premiere_connection')
        if path.exists():
            if Path((current.get('project') or {}).get('path') or '')!=path:
                raise RuntimeError('Open the unfinished project to inspect it before resuming: '+str(path))
            if not (folder/'created.json').is_file():
                raise RuntimeError('Existing project has no Studio sequence receipt. Preserving it untouched.')
            tool.target=path
            sid=timeline.assemble(tool,plan,SEQUENCE,folder,check_only=True)
        else:
            if (folder/'started.json').exists():
                raise RuntimeError('Ambiguous prior attempt. Inspect this bundle before retrying.')
            footage.write(folder/'started.json',dict(project=project,key=key,at=time.time()))
            tool('create_project',name=path.stem,location=str(folder))
            tool.target=path
            tool('verify_premiere_connection')
            if tool('list_sequences')['sequences']:
                raise RuntimeError('Expected a new empty project')
            set_recovery(tool,folder)
            print('Creating editable 30 fps sequence, stems and action markers',flush=True)
            sid=timeline.assemble(tool,plan,SEQUENCE,folder)
            if any(r.get('lumetri') for r in shots):
                recovery.checkpoint(path,len(plan['clips']))
                print('Applying native Lumetri corrections',flush=True)
                director_finish.native(tool,sid,shots)
                tool('save_project')
        grades=director_finish.native(tool,sid,shots,read_only=True)
        if grades:
            footage.write(folder/'lumetri.json',grades)
            print('Confirmed native Lumetri on',len(grades),'clips',flush=True)
        tool('verify_premiere_connection')
        saved=recovery.checkpoint(path,len(plan['clips']))
        if Path(saved['autosave'] or '')!=folder/'Recovery':
            raise ValueError('Auto-save destination did not persist')
        record=dict(project=str(path),sequence=title,sequence_id=sid,items=len(plan['clips']),
                    markers=len(plan['markers']),revision=req['cut']['revision'],key=key,graded=len(grades),
                    created=time.time(),backup=saved['backup'],digest=saved['digest'],
                    timeline=studio.media(folder/'timeline.json'),sources=studio.media(folder/'source-map.json'))
        publish(home,folder,record)
        print('Verified timeline and recovery copy',path,flush=True)


def check_sync(rows):
    if not rows or min(s['correlation'] for s in rows)<.97:
        raise ValueError('Premiere soundtrack differs from the intended mix')
    offsets=[s['lag_ms'] for s in rows]
    if max(map(abs,offsets))>33.334 or max(offsets)-min(offsets)>1:
        raise ValueError('Premiere soundtrack drift or offset beyond one frame')
    return float(np.median(offsets))


def export_native(tool,plan,record,path):
    if not ENCODER.is_file() or path.exists():
        raise RuntimeError('Missing Adobe export preset or output already exists')
    sid=record['sequence_id']
    actual=tool('list_sequence_tracks',sequenceId=sid)
    if timeline.compare(plan,actual):
        raise ValueError('The timeline was edited in Premiere. Original Studio verification would be misleading.')
    code=('var s=p.activeSequence;if(!s||s.sequenceID!=='+json.dumps(sid)+')throw Error("Select the Studio sequence");'
          'var out=new File('+json.dumps(str(path))+');if(out.exists)throw Error("Output exists");'
          'return JSON.stringify({result:String(s.exportAsMediaDirect(out.fsName,'+json.dumps(str(ENCODER))+',0))});')
    print('Exporting the entire sequence through Premiere',flush=True)
    response=tool.scoped(code)
    if not path.is_file() or not path.stat().st_size:
        raise RuntimeError('Adobe export did not finish: '+str(response)[:150])


def verify_native(home,folder,native):
    """Accept only a stable sub-frame AAC delay. Always inspect native sound before packaging."""
    import qa
    info=json.loads(video.run(['ffprobe','-v','error','-show_streams','-of','json',native])[0])['streams']
    v=next(s for s in info if s['codec_type']=='video')
    a=next(s for s in info if s['codec_type']=='audio')
    plan=footage.load(folder/'timeline.json')
    n=plan['frames']
    if any(v.get(k) not in (None,'unknown','bt709') for k in ('color_primaries','color_transfer','color_space')):
        raise ValueError('Adobe export used a different colour profile')
    if ((v['codec_name'],v['width'],v['height'],v['avg_frame_rate'],int(v['nb_frames']))!=('h264',1080,1920,'30/1',n)
        or (a['sample_rate'],a['channels'])!=('48000',2)
        or abs(float(v['duration'])-n/30)>.001 or abs(float(a['duration'])-n/30)>.055
        or abs(float(v['start_time'])-float(a['start_time']))>.001):
        raise ValueError('Native Adobe format, frame count or duration mismatch')
    mix=home/'reference.wav' if (home/'reference.wav').exists() else home/'mix.wav'
    source=cinema.decode_sound(mix,12000,1)[:,0]
    adobesound=cinema.decode_sound(native,12000,1)[:,0]
    samples=review.sync(adobesound[:len(source)],source)
    lag=check_sync(samples)
    footage.write(native.parent/'native-sync.json',dict(windows=samples,lag_ms=lag))
    print('Measured native AAC offset',lag,'ms in',len(samples),'windows',flush=True)
    # Stream copy the Adobe picture with the exact, verified Studio master audio source.
    packaged=native.parent/'Checked Premiere.mp4'
    video.run(video.FF+['-v','error','-i',native,'-i',mix,'-map','0:v:0','-map','1:a:0',
        '-c:v','copy','-bsf:v','h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1',
        *video.COLOR,'-c:a','aac','-b:a','320k','-ar','48000','-ac','2','-threads','2',
        '-movflags','+faststart','-n',packaged])
    shots=footage.load(folder/'source-map.json')
    report=review.review_cut(packaged,shots,mix,home/'mix.wav',native.parent/'verification.json',native_grade=True)
    qa_result=qa.qa(packaged)
    if qa_result.failed:
        raise ValueError('Adobe picture or delivery check failed')
    delivered=delivery_copy(packaged,plan['name'])
    return dict(file=studio.media(delivered),lag=lag,frames=report['frames'],windows=len(samples),beat_sync=report.get('beat_sync'),
                packaged_lag=max(abs(x['lag_ms']) for x in report['sync']),
                report=studio.media(native.parent/'verification.json'),native_report=studio.media(native.parent/'native-sync.json'),
                worst=max(x['worst_picture_difference'] for x in report['checks']),checks=qa_result.rows)


def delivery_copy(packaged,title):
    """Publish only after both frame checks and delivery QA have succeeded."""
    if Path(title).name!=title or not re.fullmatch('[a-f0-9]{12}',packaged.parent.name):
        raise ValueError('Invalid delivery name')
    dest=studio.OUTPUT/f'{title} - Premiere - {packaged.parent.name}.mp4'
    studio.OUTPUT.mkdir(parents=True,exist_ok=True)
    if not dest.exists():
        temp=packaged.parent/'publish.partial'
        shutil.copyfile(packaged,temp)
        if digest(temp)!=digest(packaged):raise IOError('Delivery copy incomplete')
        temp.rename(dest)
    if digest(dest)!=digest(packaged):raise FileExistsError(dest)
    return dest


def verify(project,key):
    footage.lower_priority()
    cv2.setNumThreads(1)
    studio.folder(key)
    home=studio.folder(project)/'exports'/key
    req=footage.load(home/'request.json')
    folder,_=destination(req,key)
    record=footage.load(home/'premiere.json')
    plan=footage.load(folder/'timeline.json')
    project_path=folder/('FreeFrame-'+key+'.prproj')
    if req['project']!=project or record['key']!=key or Path(record['project'])!=project_path:
        raise ValueError('Unexpected Premiere receipt')
    with Premiere() as tool:
        tool.target=project_path
        tool('verify_premiere_connection')
        if digest(project_path)!=record['digest']:
            recovery.checkpoint(project_path)
        director_finish.native(tool,record['sequence_id'],footage.load(folder/'source-map.json'),read_only=True)
        run=home/'adobe'/uuid.uuid4().hex[:12]
        run.mkdir(parents=True)
        native=run/'Adobe native.mp4'
        export_native(tool,plan,record,native)
    record['verification']=verify_native(home,folder,native)
    publish(home,folder,record)
    print('Verified Adobe export',record['verification']['file'],flush=True)
