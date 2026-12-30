"""Review only the named local films. No catalogue or directory is served."""
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import webbrowser

import cv2

import director_taste as taste
from director_vision import read_rows
import footage


def jpeg(im):
    return 'data:image/jpeg;base64,'+base64.b64encode(cv2.imencode('.jpg',im,
            [cv2.IMWRITE_JPEG_QUALITY,84])[1]).decode('ascii')


def prepare(manifest):
    """Embed the time strip and approved alternate thumbnails for offline playback."""
    data = footage.load(manifest)
    library = {r['id']:r for r in read_rows()}
    for cut in data['cuts']:
        video = (manifest.parent/cut['file']).resolve()
        cap = cv2.VideoCapture(str(video),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
        try:
            if not cap.isOpened() or cap.get(cv2.CAP_PROP_FPS)!=30:
                raise ValueError('Expected a 30 fps film')
            cuts = cut['shots']
            if cuts[0]['start']!=0 or any(x['end']!=y['start'] for x,y in zip(cuts,cuts[1:])):
                raise ValueError('Discontinuous strip')
            k = 0
            ok,opening = cap.read()
            if not ok:
                raise ValueError('Could not load the opening frame')
            cut['poster'] = jpeg(cv2.resize(opening,(540,960),interpolation=cv2.INTER_AREA))
            k = 1
            for shot in cuts:
                if shot['asset'] not in library or not shot['start']<=shot['cue']<shot['end']:
                    raise ValueError('Bad shot metadata')
                while k<=shot['cue']:
                    if not cap.grab():
                        raise ValueError('Short video')
                    k+=1
                ok,frame = cap.retrieve()
                if not ok:
                    raise ValueError('Frame unavailable')
                shot['image'] = jpeg(cv2.resize(frame,(108,192),interpolation=cv2.INTER_AREA))
                for alt in shot.get('alternatives',[]):
                    row = library[alt['asset']]
                    sample = min(row['samples'],key=lambda s:abs(s['t']-alt['sample_at']))
                    alt['image'] = jpeg(cv2.imread(str(footage.LIB/sample['url'])))
        finally:
            cap.release()
    return data


def page(data, token=''):
    # Escaping '<' also keeps user-supplied titles out of the script markup.
    body = json.dumps(dict(data, token=token),ensure_ascii=True).replace('<',r'\u003c')
    return Path(__file__).with_name('director_compare.html').read_text(encoding='utf8').replace('/*DATA*/',body)


def build(manifest):
    data = prepare(manifest)
    footage.write(manifest.with_suffix('.preview.json'),data)
    footage.write(manifest.with_suffix('.html'),page(data))


def make_server(manifest, db=taste.DB):
    config = footage.load(manifest)
    data = footage.load(manifest.with_suffix('.preview.json'))
    token = secrets.token_urlsafe(24)
    media = {}
    choices = set()
    known = set()
    styles = set()
    for i,cut in enumerate(data['cuts']):
        if cut['file']!=config['cuts'][i]['file']:
            raise ValueError('Rebuild the review')
        file = (manifest.parent/cut['file']).resolve()
        if file.suffix.lower()!='.mp4' or not file.is_file():
            raise ValueError('Missing movie')
        cut['file'] = f'/film/{i}'
        media[cut['file']] = file
        if cut.get('style') in taste.STYLES:
            styles.add(cut['style'])
        for shot in cut['shots']:
            known.add(shot['asset'])
            choices.update((shot['asset'],a['asset']) for a in shot.get('alternatives',[]))
    html = page(data,token).encode('utf8')
    scope = data.get('scope','travel')

    def state():
        entries = taste.history(scope=scope,path=db)
        model = taste.Taste(entries,[])
        return dict(style=model.style,votes={k:v for k,v in model.votes.items() if k in known},
                    last=entries[-1]['id'] if entries else None)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def valid(self):
            return self.headers.get('Host') == self.server.host

        def send_data(self, body, kind='application/json'):
            if not isinstance(body,bytes):
                body = json.dumps(body).encode()
            self.send_response(200)
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Type',kind)
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self.valid():
                return self.send_error(403)
            if self.path=='/':
                return self.send_data(html,'text/html; charset=utf-8')
            if self.path=='/state':
                return self.send_data(state())
            if self.path not in media:
                return self.send_error(404)
            file = media[self.path]
            size = file.stat().st_size
            header = self.headers.get('Range')
            start,end = 0,size-1
            if header:
                m = re.fullmatch(r'bytes=(\d{1,16})-(\d{0,16})',header)
                if not m:
                    return self.send_error(416)
                start,end = int(m[1]),min(int(m[2] or end),end)
                if start>end:
                    return self.send_error(416)
            self.send_response(206 if header else 200)
            self.send_header('Content-Type','video/mp4')
            self.send_header('Accept-Ranges','bytes')
            self.send_header('Cross-Origin-Resource-Policy','same-origin')
            if header:
                self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
            left = end-start+1
            self.send_header('Content-Length',str(left))
            self.end_headers()
            try:
                with file.open('rb') as f:
                    f.seek(start)
                    while left:
                        chunk = f.read(min(left,131072))
                        if not chunk:break
                        self.wfile.write(chunk)
                        left-=len(chunk)
            except (ConnectionError, OSError):
                return

        def do_POST(self):
            if (not self.valid() or self.path!='/choice' or self.headers.get('Origin')!='http://'+self.server.host
                    or self.headers.get('X-FreeFrame')!=token):
                return self.send_error(403)
            try:
                length = int(self.headers.get('Content-Length',0))
                if not 1<=length<=4096:
                    raise ValueError()
                item = json.loads(self.rfile.read(length))
                action,subject = item['action'],item['subject']
                other = item.get('other')
                if action=='undo' and type(subject) is int and subject==state()['last']:
                    taste.undo(subject,scope=scope,path=db)
                elif ((action in ('keep','avoid') and subject in known)
                      or (action=='style' and subject in styles)
                      or (action=='replace' and (subject,other) in choices)):
                    taste.record(action,subject,other,reason=data['title'],path=db,scope=scope)
                else:
                    raise ValueError()
            except (ValueError,TypeError,KeyError,AttributeError):
                return self.send_error(400)
            self.send_data(state())

    server = ThreadingHTTPServer(('127.0.0.1',0),Handler)
    server.host = '127.0.0.1:'+str(server.server_port)
    return server


def launch(manifest):
    with make_server(manifest) as server:
        url='http://'+server.host+'/'
        print('Local review',url,'\nClose this window after reviewing. Press Ctrl+C to stop.',flush=True)
        webbrowser.open(url)
        server.serve_forever()
