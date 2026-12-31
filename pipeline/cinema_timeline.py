"""Prepare and check frame-based edit decisions before committing a new Premiere sequence."""
from pathlib import Path
import json, math
from collections import defaultdict

def validate(plan):
    frames=plan['frames']
    if frames<=0 or plan['fps']!=30 or plan['size']!=[1080,1920]:raise ValueError('Expected a 30 fps portrait plan')
    tracks=defaultdict(list)
    for c in plan['clips']:
        key=c['track']
        if key not in ('V1','V2','A1','A2','A3'):raise ValueError(f'Invalid track {key}')
        if not (isinstance(c['start'],int) and isinstance(c['end'],int) and 0<=c['start']<c['end']<=frames):
            raise ValueError('Invalid edit point')
        tracks[key].append(c)
    if not {'A1','V1'}.issubset(tracks):raise ValueError('Missing picture or music')
    for name,rows in tracks.items():
        last=0
        for c in rows:
            if c['start']<last or (name in ('V1','A1') and c['start']!=last):
                raise ValueError(f'Overlap or gap on {name}')
            last=c['end']
        if name in ('V1','A1') and last!=frames:raise ValueError('Incomplete edit')
    if any(not 0<=m['frame']<frames for m in plan['markers']):raise ValueError('Marker out of bounds')
    if len({m['label'] for m in plan['markers']})!=len(plan['markers']):raise ValueError('Repeated marker name')
    return tracks

def compare(plan,actual):
    expected=validate(plan)
    observed={}
    for key,letter in [('videoTracks','V'),('audioTracks','A')]:
        for t in actual[key]:
            if t['clips']:
                observed[f"{letter}{t['index']+1}"]=[(c['name'],round(c['startTime']*plan['fps']),round(c['endTime']*plan['fps'])) for c in t['clips']]
    target={k:[(Path(c['file']).name,c['start'],c['end']) for c in rows] for k,rows in expected.items()}
    return {k:dict(expected=target.get(k),actual=observed.get(k)) for k in set(target)|set(observed) if target.get(k)!=observed.get(k)}

def assemble(tool,plan,preset,folder,check_only=False):
    """Only fill an empty new sequence. Resume imports and markers, never overwrite an existing clip."""
    validate(plan)
    name,bin_name=plan['name'],plan['bin']
    def tracks(sid):return tool('list_sequence_tracks',sequenceId=sid)
    def items():return tool('list_project_items',includeBins=True)['items']
    def persist(key,value):
        (folder/(key+'.json')).write_text(json.dumps(value,indent=2),encoding='utf8')
    def sequences():return tool('list_sequences')['sequences']
    def active_project():
        result=tool('verify_premiere_connection')
        if result['readOnly'] or Path(result['project']['path'])!=Path(plan['project']):raise RuntimeError('Wrong Premiere project or read-only')
        return result
    active_project()
    paths=[Path(c['file']) for c in plan['clips']]
    if not all(p.is_file() and p.stat().st_size>0 for p in paths):raise FileNotFoundError('Missing media')
    previous=folder/'before-tracks.json'
    seqs=sequences()
    match=[s for s in seqs if s['name']==name]
    if not previous.exists():
        if match or check_only:raise RuntimeError('This sequence has no assembly snapshot')
        persist('before-tracks',{s['id']:tracks(s['id']) for s in seqs})
    before=json.loads(previous.read_text(encoding='utf8'))
    def originals():
        for k,v in before.items():
            if tracks(k)!=v:raise RuntimeError('Existing timeline changed. Review before saving.')
    originals()
    if not match and not check_only:
        if any(bin_name in str(i.get('treePath','')) for i in items()):raise RuntimeError('Use a new bin name')
        tool('create_bin',name=bin_name)
        tool('create_sequence',name=name,presetPath=str(preset))
        match=[s for s in sequences() if s['name']==name]
        if len(match)==1:persist('created',match[0])
    if len(match)!=1:raise ValueError('Missing or ambiguous timeline')
    seq=match[0];sid=seq['id']
    if sid in before or sid!=json.loads((folder/'created.json').read_text())['id']:raise ValueError('Wrong sequence ID')
    if (seq['width'],seq['height'],int(seq['timebase']))!=(1080,1920,8467200000):raise ValueError('Unexpected sequence preset')
    if not check_only:
        if (active_project().get('activeSequence') or {}).get('id')!=sid:tool('set_active_sequence',sequenceId=sid)
        if (active_project().get('activeSequence') or {}).get('id')!=sid:
            raise RuntimeError('Target sequence is not active. No footage imported.')
        seen=items()
        for p in dict.fromkeys(paths):
            if any(Path(i.get('mediaPath') or '')==p and bin_name in i['treePath'] for i in seen):continue
            tool('import_media',filePath=str(p),binName=bin_name)
        ids={Path(i['mediaPath']):i['id'] for i in items() if i.get('mediaPath') and bin_name in i['treePath']}
        print('Imported',len(ids),flush=True)
        existing=tracks(sid)
        if not any(t['clips'] for t in existing['videoTracks']+existing['audioTracks']):
            batch=[dict(projectItemId=ids[Path(c['file'])],trackIndex=int(c['track'][1])-1,time=c['start']/30) for c in plan['clips']]
            persist('placement',tool('add_to_timeline_batch',sequenceId=sid,clips=batch))
    actual=tracks(sid)
    persist('actual',actual)
    errors=compare(plan,actual)
    if errors:raise RuntimeError('Unexpected readback. No repeated placement. '+str(errors)[:1000])
    get=lambda:tool('list_markers',sequenceId=sid)['markers']
    if not check_only:
        current={m['name'] for m in get()}
        for m in plan['markers']:
            if m['label'] not in current:
                tool('add_marker',sequenceId=sid,time=m['frame']/30,name=m['label'],comment=m['comment'])
    markers=get()
    persist('markers',markers)
    if sorted((m['name'],round(30*m['start'])) for m in markers)!=sorted((m['label'],m['frame']) for m in plan['markers']):
        raise RuntimeError('Marker check failed')
    originals()
    if not check_only:
        tool('set_playhead_position',sequenceId=sid,time=0)
        active_project()
        tool('save_project')
    print('Verified timeline',name,len(plan['clips']),'items',len(markers),'markers. Prior tracks unchanged.',flush=True)
    return sid

def check_render(plan, streams):
    """Reject a truncated export, including a short or shifted audio track."""
    video, audio = streams
    if (video.get('codec_name'), video.get('width'), video.get('height'),
        video.get('avg_frame_rate'), int(video.get('nb_frames', 0))) != (
            'h264', *plan['size'], str(plan['fps']) + '/1', plan['frames']):
        raise ValueError('Video does not match the planned format and frame count')
    if (audio.get('codec_name'), audio.get('sample_rate'), audio.get('channels')) != ('aac','48000',2):
        raise ValueError('Expected 48 kHz stereo AAC')
    for stream in streams:
        if abs(float(stream['start_time'])) > .0001 or abs(float(stream['duration'])-plan['frames']/plan['fps']) > .001:
            raise ValueError('Export timing mismatch on ' + stream['codec_name'])

def render(plan,output,*,independent_cuts=False):
    """Render full-length prepared selects, transparent titles and separated stems locally."""
    import tempfile
    from cinema_video import run, FF, COLOR
    tracks=validate(plan)
    output=Path(output).resolve()
    if output.exists():raise FileExistsError(output)
    fps=plan['fps']
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        # Normalize each input before joining. A 4:4:4 colour pass among 4:2:0 clips
        # would otherwise restart a shared decoder's filter graph and reset PTS.
        cmd=FF+['-v','error','-xerror']
        graph=[]
        picture=[]
        for i,c in enumerate(tracks['V1']):
            cmd+=['-threads','1','-i',c['file']]
            graph.append(f"[{i}:v]trim=end_frame={c['end']-c['start']},format=yuv420p,setsar=1,settb=1/30,setpts=N[p{i}]")
            picture.append(f'[p{i}]')
        graph.append(''.join(picture)+f'concat=n={len(picture)}:v=1:a=0,settb=1/30,setpts=N[v0]')
        n=0
        for n,c in enumerate(tracks.get('V2',[]),1):
            cmd+=['-threads','1','-i',c['file']]
            graph+=[f"[{len(picture)+n-1}:v]trim=end_frame={c['end']-c['start']},settb=1/30,setpts=N+{c['start']}[t{n}]",
                    f"[v{n-1}][t{n}]overlay=eof_action=pass:repeatlast=0:enable='between(n,{c['start']},{c['end']-1})'[v{n}]"]
        audio=[]
        for key in ('A1','A2','A3'):
            for c in tracks.get(key,[]):
                j=len(picture)+n+len(audio)
                cmd+=['-threads','1','-i',c['file']]
                delay=round(c['start']*48000/fps)
                samples=round((c['end']-c['start'])*48000/fps)
                graph.append(f'[{j}:a]aresample=48000,atrim=end_sample={samples},asetpts=PTS-STARTPTS,adelay={delay}S:all=1[a{j}]')
                audio.append(f'[a{j}]')
        graph.append(''.join(audio)+f'amix=inputs={len(audio)}:duration=longest:normalize=0[out]')
        temp=Path(folder)/'render.mp4'
        keyframes=[]
        if independent_cuts:
            # The encoder counts from frame zero after concat. Use frame indices
            # directly so rounding seconds cannot put a keyframe across the cut.
            cuts='+'.join(f"eq(n,{c['start']})" for c in tracks['V1'])
            keyframes=['-force_key_frames','expr:'+cuts,'-forced-idr','1',
                       '-x264-params','open-gop=0','-movie_timescale','48000']
        cmd+=['-filter_complex',';'.join(graph),'-map',f'[v{n}]','-map','[out]','-t',f"{plan['frames']/fps:.9f}",
              '-c:v','libx264','-preset','fast','-threads','2','-profile:v','high','-level','4.2','-pix_fmt','yuv420p',
              '-crf','15','-maxrate','23M','-bufsize','32M','-g','30','-r','30','-fps_mode','cfr',*COLOR,
              *keyframes,'-c:a','aac','-ar','48000','-ac','2','-b:a','320k','-movflags','+faststart','-n',temp]
        run(cmd)
        check_render(plan,json.loads(run(['ffprobe','-v','error','-show_streams','-of','json',temp])[0])['streams'])
        if independent_cuts:
            import os
            from revision_exact import check_boundaries
            check_boundaries(plan,temp,[c['start'] for c in tracks['V1']])
            os.link(temp,output)
        else:
            temp.rename(output)
    print(output)
