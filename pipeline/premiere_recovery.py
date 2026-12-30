"""Validate Premiere's saved file and keep independent, immutable recovery copies."""
import gzip
from hashlib import sha256
from pathlib import Path
import threading
import time
import xml.etree.ElementTree as ET

import footage

OUTPUT = footage.ROOT/'output/premiere'
RECOVERY = footage.ROOT/'work/recovery/Director'
LOCK = threading.Lock()


def inspect(data):
    doc = ET.fromstring(gzip.decompress(data))
    if doc.tag!='PremiereData':
        raise ValueError('Expected a Premiere project')
    return dict(sequences=len(doc.findall('.//Sequence[@ObjectUID]')),
                items=sum(len(doc.findall('.//'+t+'ClipTrackItem[@ObjectID]')) for t in ('Audio','Video')),
                autosave=doc.findtext('.//AutoSaveLocation0'),digest=sha256(data).hexdigest())


def checkpoint(path, initial=None):
    path = Path(path).resolve()
    if path.parent.parent!=OUTPUT.resolve() or path.suffix!='.prproj':
        raise ValueError('Expected a managed project')
    with LOCK:
        stamp = path.stat().st_mtime_ns
        data = path.read_bytes()
        info = inspect(data)
        if stamp!=path.stat().st_mtime_ns:
            raise ValueError('Project save still in progress')
        if initial is not None and (info['sequences']!=1 or info['items']!=initial):
            raise ValueError('Saved project differs from timeline readback')
        home = RECOVERY/path.parent.name
        home.mkdir(exist_ok=True,parents=True)
        backup = home/(info['digest']+'.prproj')
        if not backup.exists():
            tmp = home/(info['digest']+'.partial')
            tmp.write_bytes(data)
            if tmp.read_bytes()!=data:
                raise IOError('Recovery copy could not be verified')
            tmp.replace(backup)
        if backup.read_bytes()!=data:
            raise IOError('Recovery copy differs from saved file')
        result = dict(info,backup=str(backup),saved_ns=stamp,project=str(path))
        footage.write(home/'latest.json',result)
        return result


def watch():
    """Only monitor project bundles created by the Studio handoff worker."""
    seen = {}
    while True:
        time.sleep(30)
        for receipt in OUTPUT.glob('*/studio-handoff.json'):
            try:
                p = receipt.parent/('FreeFrame-'+receipt.parent.name[-16:]+'.prproj')
                if p.is_symlink() or not p.is_file():
                    continue
                stamp = p.stat().st_mtime_ns
                if stamp==seen.get(p) or time.time_ns()-stamp<2_000_000_000:
                    continue
                checkpoint(p)
                seen[p]=stamp
            except Exception as exc:
                print('Premiere recovery pending:',receipt.parent.name,str(exc)[:180],flush=True)
