"""Build a grade-ready Resolve conform, independent of Premiere and the SDR viewing copies."""
import csv
import json
from pathlib import Path
import shutil
import tempfile
import xml.etree.ElementTree as ET

import cv2
import numpy as np

import cinema
import cinema_video as cv
import cinema_timeline
import director_studio as studio
import footage

OUT=studio.ROOT/'output'/'resolve'
PROFILES={'HLG':('bt2020','arib-std-b67','bt2020nc'),'Rec.709':('bt709','bt709','bt709')}


def probe(path):
    return json.loads(cv.run(['ffprobe','-v','error','-show_streams','-of','json',path])[0])['streams']


def camera_tags(info):
    actual=tuple(info.get(k) for k in ('color_primaries','color_transfer','color_space'))
    profile=next((k for k,v in PROFILES.items() if v==actual),None)
    if not profile or info.get('color_range')!='tv':
        raise ValueError(f'Check original transfer, matrix and video range: {actual}')
    return profile


def validate_clip(path,profile,n):
    info=next(s for s in probe(path) if s['codec_type']=='video')
    if (info['codec_name'],info['pix_fmt'],info['width'],info['height'],info['avg_frame_rate'],
        int(info['nb_frames']),camera_tags(info))!=('prores','yuv422p10le',1080,1920,'30/1',n,profile):
        raise ValueError('Incorrect color, codec or dimensions: '+str(path))
    if any(t.get('rotation') for t in info.get('side_data_list',[])):
        raise ValueError('Unexpected display rotation')
    # Force a complete, independent decode, including the last frame.
    output=cv.run(cv.FF+['-v','error','-xerror','-i',path,'-map','0:v:0','-vf',
                          'scale=36:64:flags=area,format=gray','-fps_mode','passthrough',
                          '-threads','1','-f','rawvideo','-'])[0]
    if len(output)!=36*64*n:
        raise ValueError('Source decode count mismatch')


def conform(row,shot,home,folder,i):
    """Replicate source frame choices and the stabilized crop, before either grade."""
    src=Path(shot['source'])
    if not src.is_file() or row['id']!=shot['asset'] or src not in [Path(p) for p in row['paths']]:
        raise ValueError('Original recording unavailable')
    row=dict(row,paths=[str(src)])
    n=shot['end']-shot['start']
    info=next(s for s in probe(src) if s['codec_type']=='video')
    profile=camera_tags(info)
    if profile!=row['transfer']:raise ValueError('Camera profile changed')
    code='HLG' if profile=='HLG' else '709'
    out=folder/f'FF{i:03d}_{code}_{row["num"]}.mov'
    if shot.get('half_step'):
        # Interpolated half-speed shots cannot recover original HDR from a display proxy.
        raise ValueError(f"Shot {i} uses interpolated frames. Choose a 48+ fps original for the camera-color conform.")
    if not out.is_file():
        goal=cinema.schedule(shot)
        start,_,indices,pts,_=cv.proxy(row,shot,home,goal)
        if len(pts)!=n or not np.allclose(pts,shot['pts'],rtol=0,atol=.000001):
            raise ValueError('Camera frames differ from the accepted edit')
        with tempfile.TemporaryDirectory(dir=home) as directory:
            temp=Path(directory)
            output=temp/out.name
            xy=shot['crop_xy']
            (temp/'move.txt').write_text(''.join(
                f'{max(0,(j-.4)/30):.6f} crop@v x {x}, crop@v y {y};\n' for j,(x,y) in enumerate(xy)))
            choose='+'.join(f'eq(n,{j})' for j in indices)
            cw,ch=shot['crop_size']
            vf=(f"select='{choose}',settb=1/30,setpts=N,"+cv.geometry(row)[2]+
                f'sendcmd=f=move.txt,crop@v={cw}:{ch}:{xy[0][0]}:{xy[0][1]},')
            if cw>ch:
                vf+=('split=2[a][b];[a]scale=144:256:force_original_aspect_ratio=increase,crop=144:256,'
                     'format=yuv420p10le,gblur=sigma=11,scale=1080:1920[bg];[b]scale=1080:608[fg];'
                     '[bg][fg]overlay=0:(H-h)/2:format=yuv420p10,')
            else:
                vf+='scale=1080:1920:flags=lanczos,'
            vf+='setsar=1,format=yuv422p10le'
            primaries,transfer,matrix=PROFILES[profile]
            cv.run(cv.source_args(row,start)+['-v','error','-t',f'{n/30:.9f}','-vf',vf,'-map_metadata','-1',
                '-frames:v',n,'-r','30','-fps_mode','cfr','-c:v','prores_ks','-profile:v','3',
                '-threads','2','-color_primaries',primaries,'-color_trc',transfer,'-colorspace',matrix,
                '-color_range','tv','-movflags','+write_colr','-timecode','00:00:00:00','-n',output],cwd=temp)
            validate_clip(output,profile,n)
            output.rename(out)
    else:
        validate_clip(out,profile,n)
    return dict(file=str(out),source=str(src),start=shot['start'],end=shot['end'],cue=shot['cue'],
                input=profile,source_format=info['pix_fmt'],camera=shot['num'],name=shot['name'],
                source_pts=shot['pts'],dip_in=shot.get('dip_in',0),dip_out=shot.get('dip_out',0))


def prepare(project,key):
    footage.lower_priority()
    cv2.setNumThreads(1)
    studio.folder(key)
    home=studio.folder(project)/'exports'/key
    req=footage.load(home/'request.json')
    if req['project']!=project:raise ValueError('Wrong revision')
    if not (home/'result.json').is_file():studio.worker(project,key)
    report=footage.load(home/'verification.json')
    if report['errors'] or report['frames']!=req['frames']:raise ValueError('Unchecked cut')
    plan=footage.load(home/'timeline.json')
    cinema_timeline.validate(plan)
    shots=footage.load(home/'source-map.json')
    if any(s.get('half_step') for s in shots):
        raise ValueError('For a camera-color export, replace half-speed interpolations with high-frame-rate originals.')
    folder=OUT/key
    media=folder/'Camera'
    media.mkdir(exist_ok=True,parents=True)
    rows=studio.asset_map()
    clips=[]
    for i,s in enumerate(shots,1):
        print(f"Resolve {i}/{len(shots)} · {s['name']}",flush=True)
        clips.append(conform(rows[s['asset']],s,home,media,i))
    footage.write(folder/'camera.json',clips)
    return home,folder,plan,clips


def node(parent,tag,text=None,**attrs):
    output=ET.SubElement(parent,tag,attrs)
    if text is not None:output.text=str(text)
    return output


def rate(parent):
    tag=node(parent,'rate')
    node(tag,'timebase',30)
    node(tag,'ntsc','FALSE')


def tc(frame):
    return f"{frame//108000:02d}:{frame//1800%60:02d}:{frame//30%60:02d}:{frame%30:02d}"


def timecode(parent):
    t=node(parent,'timecode')
    rate(t)
    node(t,'string',tc(0))
    node(t,'frame',0)
    node(t,'displayformat','NDF')


def video_format(parent):
    sc=node(parent,'samplecharacteristics')
    rate(sc)
    for name,value in [('width',1080),('height',1920),('anamorphic','FALSE'),('pixelaspectratio','square'),('fielddominance','none')]:
        node(sc,name,value)


def audio_format(parent):
    sc=node(parent,'samplecharacteristics')
    node(sc,'depth',24)
    node(sc,'samplerate',48000)


def xml_timeline(title,frames,clips,stems,*,overlays=()):
    root=ET.Element('xmeml',version='5')
    seq=node(root,'sequence',id='seq-1')
    node(seq,'name',title)
    node(seq,'duration',frames)
    rate(seq)
    timecode(seq)
    media=node(seq,'media')
    v=node(media,'video')
    video_format(node(v,'format'))
    v1=node(v,'track')
    a=node(media,'audio')
    node(a,'numOutputChannels',2)
    audio_format(node(a,'format'))
    def place(track,index,file,start,end,channel=0):
        length=end-start
        item=node(track,'clipitem',id='clip-'+index)
        node(item,'name',file.name)
        node(item,'enabled','TRUE')
        node(item,'duration',length)
        rate(item)
        for k,val in [('start',start),('end',end),('in',0),('out',length)]:
            node(item,k,val)
        f=node(item,'file',id='media-'+index)
        node(f,'name',file.name)
        node(f,'pathurl',file.resolve().as_uri().replace('file:///','file://localhost/'))
        rate(f)
        node(f,'duration',length)
        timecode(f)
        stream=node(f,'media')
        if channel:
            sound=node(stream,'audio')
            audio_format(sound)
            node(sound,'channelcount',2)
            source=node(item,'sourcetrack')
            node(source,'mediatype','audio')
            node(source,'trackindex',channel)
        else:
            video_format(node(stream,'video'))
    for i,c in enumerate(clips,1):
        place(v1,'v'+str(i),Path(c['file']),c['start'],c['end'])
        marker=node(seq,'marker')
        node(marker,'name',c['name'])
        node(marker,'comment',f"Camera #{c['camera']} · {c['input']} · {c['source_pts'][c['cue']-c['start']]:.4f}s")
        node(marker,'in',c['cue'])
        node(marker,'out',-1)
    if overlays:
        v2=node(v,'track')
        for i,c in enumerate(overlays,1):
            place(v2,'overlay'+str(i),Path(c['file']),c['start'],c['end'])
    for i,stem in enumerate(stems,1):
        for channel in (1,2):
            track=node(a,'track',currentExplodedTrackIndex=str(channel-1),totalExplodedTrackCount='2')
            place(track,f'a{i}-{channel}',stem,0,frames,channel)
            node(track,'outputchannelindex',channel)
            # A channel index alone imports as two centre-panned mono clips in Resolve 20.
            item=track.find('clipitem')
            for pair in (1,2):
                link=node(item,'link')
                node(link,'linkclipref',f'clip-a{i}-{pair}')
                node(link,'mediatype','audio')
                node(link,'trackindex',2*i-2+pair)
                node(link,'clipindex',1)
                node(link,'groupindex',i)
            filt=node(item,'filter')
            node(filt,'enabled','TRUE')
            node(filt,'start',0)
            node(filt,'end',frames)
            effect=node(filt,'effect')
            for k,val in [('name','Audio Pan'),('effectid','audiopan'),('effecttype','audiopan'),
                          ('mediatype','audio'),('effectcategory','audiopan')]:node(effect,k,val)
            pan=node(effect,'parameter')
            for k,val in [('name','Pan'),('parameterid','pan'),('value',-1 if channel==1 else 1),
                          ('valuemin',-1),('valuemax',1)]:node(pan,k,val)
    ET.indent(root)
    return '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n'+ET.tostring(root,encoding='unicode')


def audit(xml,frames,clips,stems,*,overlays=()):
    seq=ET.fromstring(xml).find('sequence')
    if int(seq.findtext('duration'))!=frames or seq.findtext('rate/timebase')!='30':
        raise ValueError('Timeline length or rate mismatch')
    tracks=seq.findall('media/video/track')
    if len(tracks)!=1+bool(overlays):raise ValueError('Unexpected video tracks')
    items=tracks[0].findall('clipitem')
    if overlays:
        above=tracks[1].findall('clipitem')
        if len(above)!=len(overlays):raise ValueError('Missing V2 media')
        cursor=0
        spans={(c['start'],c['end']) for c in clips}
        for item,c in zip(above,overlays):
            a,b=c['start'],c['end']
            if (a<cursor or (a,b) not in spans or
                [int(item.findtext(k)) for k in ('start','end','in','out')]!=[a,b,0,b-a] or
                item.findtext('file/pathurl')!=Path(c['file']).resolve().as_uri().replace('file:///','file://localhost/')):
                raise ValueError('Wrong upper track range or media')
            cursor=b
    audio_tracks=seq.findall('media/audio/track')
    if (len(items)!=len(clips) or len(audio_tracks)!=2*len(stems)
        or any(len(t.findall('clipitem'))!=1 for t in audio_tracks)):
        raise ValueError('Interchange media omitted')
    if [int(m.text) for m in seq.findall('marker/in')]!=[c['cue'] for c in clips]:
        raise ValueError('Timeline marker mismatch')
    cursor=0
    for c,item in zip(clips,items):
        if (cursor!=c['start'] or [int(item.findtext(k)) for k in ('start','end','in','out')]!=
            [c['start'],c['end'],0,c['end']-c['start']] or
            item.findtext('file/pathurl')!=Path(c['file']).resolve().as_uri().replace('file:///','file://localhost/')):
            raise ValueError('Camera file or edit boundary mismatch')
        cursor=c['end']
    if cursor!=frames:raise ValueError('Incomplete timeline')
    for i,track in enumerate(audio_tracks):
        s=track.find('clipitem')
        group,channel=i//2+1,i%2+1
        fields=('linkclipref','mediatype','trackindex','clipindex','groupindex')
        expected=[(f'clip-a{group}-{j}','audio',str(2*(group-1)+j),'1',str(group)) for j in (1,2)]
        links=[tuple(link.findtext(k) for k in fields) for link in s.findall('link')]
        if (track.findtext('outputchannelindex')!=str(channel)
            or track.get('currentExplodedTrackIndex')!=str(channel-1)
            or track.get('totalExplodedTrackCount')!='2'
            or s.get('id')!=f'clip-a{group}-{channel}' or links!=expected
            or s.findtext('filter/enabled')!='TRUE'
            or s.findtext('filter/effect/effectid')!='audiopan'
            or s.findtext('filter/effect/parameter/parameterid')!='pan'
            or s.findtext('filter/effect/parameter/value')!=str(1 if i%2 else -1)):
            raise ValueError('Stereo routing mismatch')
        if (int(s.findtext('end'))!=frames or int(s.findtext('start'))!=0 or
            s.findtext('sourcetrack/trackindex')!=str(i%2+1) or
            s.findtext('file/pathurl')!=stems[i//2].resolve().as_uri().replace('file:///','file://localhost/')):
            raise ValueError('Audio mapping mismatch')


def deliver(project,key):
    home,folder,plan,clips=prepare(project,key)
    req=footage.load(home/'request.json')
    title=req['title']+' - '+req['cut']['title']+' - Resolve r'+str(req['cut']['revision']+1)
    audio=folder/'Sound'
    audio.mkdir(exist_ok=True)
    stems=[]
    for track in plan['clips']:
        if not track['track'].startswith('A'):continue
        file=Path(track['file']).resolve()
        if file.parent!=home.resolve() or file.suffix.lower()!='.wav':
            raise ValueError('Unexpected audio source')
        out=audio/file.name
        if not out.exists():
            with file.open('rb') as original, out.open('xb') as dest:
                shutil.copyfileobj(original,dest)
        info=probe(out)[0]
        if (file.read_bytes()!=out.read_bytes() or info['channels']!=2 or info['sample_rate']!='48000' or
            info['codec_name']!='pcm_s24le' or int(info['duration_ts'])!=plan['frames']*1600):
            raise ValueError('Audio length, format or content mismatch')
        stems.append(out)
    xml=xml_timeline(title,plan['frames'],clips,stems)
    audit(xml,plan['frames'],clips,stems)
    target=folder/'Resolve.xml'
    if target.exists() and target.read_text(encoding='utf8')!=xml:
        raise ValueError('Existing timeline changed. Create a fresh revision.')
    footage.write(target,xml)
    audit(target.read_text(encoding='utf8'),plan['frames'],clips,stems)
    notes=folder/'Grade.csv'
    with notes.open('w',newline='',encoding='utf-8-sig') as fd:
        writer=csv.writer(fd)
        writer.writerow(['Select','Camera','Input','Start','End exclusive','Action','Original seconds','Dip in frames','Dip out frames'])
        for c in clips:
            writer.writerow([Path(c['file']).name,c['camera'],c['input'],tc(c['start']),tc(c['end']),tc(c['cue']),
                             c['source_pts'][c['cue']-c['start']],c['dip_in'],c['dip_out']])
    receipt=dict(folder=str(folder),xml=str(target),notes=studio.media(notes),frames=plan['frames'],
                 count=len(clips),stems=len(stems),hlg=sum(c['input']=='HLG' for c in clips),
                 decode_checked=True,app_import_checked=False)
    footage.write(folder/'audit.json',receipt)
    footage.write(home/'resolve.json',receipt)
    print('Checked color, frames, edit points, audio and XML',target,flush=True)
