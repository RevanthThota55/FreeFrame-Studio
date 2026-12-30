"""Portable, non-destructive Fusion/Resolve timeline and After Effects plate handoff."""
from pathlib import Path
import hashlib
import json
import shutil
import xml.etree.ElementTree as ET
import cv2
import director_resolve as resolve
import footage


def checksum(p):
    with p.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def after_effects(jobs):
    # ExtendScript ES3. Only create in a new empty project, never save or replace a user project.
    return r"""(function () {
    var jobs = """+json.dumps(jobs,ensure_ascii=True)+r""";
    var base = File($.fileName).parent.fsName;
    function media(path,sequence,length) {
        var pathFile = new File(base + "/" + path);
        if (!pathFile.exists) throw new Error("Missing file " + pathFile.fsName);
        var options = new ImportOptions(pathFile);
        options.importAs = ImportAsType.FOOTAGE;
        if (sequence) {
            options.sequence = true;
            options.forceAlphabetical = false;
        }
        var source = app.project.importFile(options);
        source.mainSource.conformFrameRate = 30;
        if (sequence) {
            if (!source.mainSource.hasAlpha) throw new Error("Missing alpha");
            source.mainSource.alphaMode = AlphaMode.STRAIGHT;
        }
        if (source.width !== 1080 || source.height !== 1920 || Math.round(source.duration * 30) !== length)
            throw new Error("Check dimensions and duration of " + path);
        return source;
    }
    if (!app.project || app.project.numItems !== 0 || app.project.file) {
        alert("Open an empty unsaved After Effects project first.");
        return;
    }
    app.beginUndoGroup("FreeFrame flight plates");
    try {
        for (var i = 0; i < jobs.length; i++) {
            var shot = jobs[i];
            var back = media(shot.camera,false,shot.count);
            var front = media(shot.alpha,true,shot.count);
            var comp = app.project.items.addComp(shot.name,1080,1920,1,shot.count/30,30);
            comp.layers.add(back).name = "Camera";
            comp.layers.add(front).name = "Flight | straight alpha";
            comp.displayStartTime = shot.start/30;
        }
    } finally { app.endUndoGroup(); }
}());
"""


def package(home,folder,plan,shots):
    flight=home/'Flight'
    dest=folder/'Flight'
    dest.mkdir(exist_ok=True)
    hashes={}
    def copy(src,name):
        path=dest/name
        if (not path.resolve().is_relative_to(dest.resolve()) or not src.resolve().is_relative_to(home.resolve())
            or not src.is_file()):raise ValueError('Invalid plate location')
        path.parent.mkdir(exist_ok=True,parents=True)
        if not path.exists():
            with src.open('rb') as old,path.open('xb') as new:shutil.copyfileobj(old,new)
        hashes[name]=checksum(src)
        if checksum(path)!=hashes[name]:raise ValueError('Existing plate has changed')
    def write(path,text):
        if path.exists() and path.read_text(encoding='utf8')!=text:raise ValueError('Keep the existing handoff')
        if not path.exists():footage.write(path,text)
    for filename in ('Flight.blend','profile.json','layers.json','camera.json'):
        copy(flight/filename,filename)
    jobs=[]
    for record in footage.load(flight/'layers.json'):
        n=record['shot']
        shot=shots[n-1]
        if (record['start']!=shot['start'] or record['end']!=shot['end'] or
            record['count']!=shot['end']-shot['start'] or Path(shot['composite']).name!=record['composite']):
            raise ValueError('Incorrect flight duration or composite')
        camera='../Media/'+Path(shot['file']).name
        if record['base']!=record['camera']:
            camera='Background-%02d.mp4'%n
            copy(home/record['camera'],camera)
        if checksum(dest/camera)!=checksum(home/record['camera']):raise ValueError('Wrong clean background')
        for f in range(record['count']):
            name='Layer-%02d/Flight-%04d.png'%(n,f+1)
            if f==0 and name!=record['alpha']:raise ValueError('Invalid alpha sequence start')
            copy(flight/name,name)
            rgba=cv2.imread(str(dest/name),cv2.IMREAD_UNCHANGED)
            if rgba is None or rgba.shape!=(1920,1080,4):raise ValueError('Invalid layer')
        jobs.append(dict(name='Flight %02d'%n,camera=camera,alpha=record['alpha'],count=record['count'],start=record['start']))
    write(dest/'Build flight comps.jsx',after_effects(jobs))
    write(dest/'manifest.json',json.dumps(dict(hashes=hashes,comps=jobs),indent=2))
    clips=[dict(file=s['file'],name=s['name'],start=s['start'],end=s['end'],cue=s['start'],
                camera=s['num'],input='Rec.709',source_pts=s['pts']) for s in shots]
    upper=[c for c in plan['clips'] if c['track']=='V2']
    stems=[Path(c['file']) for c in plan['clips'] if c['track'].startswith('A')]
    xml=resolve.xml_timeline(plan['name']+' | SDR layers',plan['frames'],clips,stems,overlays=upper)
    resolve.audit(xml,plan['frames'],clips,stems,overlays=upper)
    write(folder/'Resolve Stereo.xml',xml)
    # Keep a picture-only alternative so a bridge can place actual stereo WAVs at frame zero.
    picture=ET.fromstring(xml)
    media=picture.find('sequence/media')
    media.remove(media.find('audio'))
    write(folder/'Resolve Picture.xml',ET.tostring(picture,encoding='utf-8',xml_declaration=True).decode('utf-8'))
    print('Checked interchange',len(clips),'V1',len(upper),'V2',len(jobs),'alpha sequences',flush=True)
