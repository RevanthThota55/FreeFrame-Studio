"""Scoped, local MCP client for Studio. Only the worker can choose Premiere operations."""
import itertools
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import time
import tomllib

from footage import ROOT

APP = Path(r'C:\Program Files\Adobe\Adobe Premiere Pro 2027')
SEQUENCE = APP/'Settings/SequencePresets/Social/Social Media Portrait 9x16 30 fps.sqpreset'
ENCODER = APP/'MediaIO/systempresets/4E49434B_48323634/00 - Match Source - High bitrate.epr'
WRITES = {'create_bin','create_sequence','set_active_sequence','import_media','add_to_timeline_batch','apply_effect','set_effect_property',
          'add_marker','set_playhead_position','save_project'}
READS = {'list_sequences','verify_premiere_connection','list_sequence_tracks','list_project_items',
         'list_markers','get_tool_schema','list_clip_effects'}


class Premiere:
    def __init__(self):
        with (ROOT/'.codex/config.toml').open('rb') as f:
            cfg = tomllib.load(f)['mcp_servers']['premiere_pro']
        env = {**os.environ, **cfg['env'], 'PREMIERE_MCP_TELEMETRY':'0','PREMIERE_MCP_UPDATE_CHECK':'0'}
        self.proc = subprocess.Popen([cfg['command'],*cfg['args']],cwd=ROOT,env=env,stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf8',
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.inbox = queue.Queue()
        self.ids = itertools.count(1)
        self.target = None
        self.schemas = set()
        threading.Thread(target=self._read,daemon=True).start()

    def _read(self):
        try:
            for line in self.proc.stdout:
                if line.strip():
                    self.inbox.put(json.loads(line))
        finally:
            self.inbox.put(None)

    def _rpc(self, method, params, notify=False):
        data = dict(jsonrpc='2.0',method=method,params=params)
        if not notify:
            data['id'] = next(self.ids)
        self.proc.stdin.write(json.dumps(data)+'\n')
        self.proc.stdin.flush()
        if not notify:
            while True:
                try:
                    msg = self.inbox.get(timeout=150)
                except queue.Empty:
                    raise TimeoutError('Premiere timed out. Inspect the open project before retrying.') from None
                if msg is None:
                    raise RuntimeError('Premiere bridge closed')
                if msg.get('id')==data['id']:
                    if 'error' in msg:
                        raise RuntimeError(msg['error'])
                    return msg['result']

    def __enter__(self):
        try:
            self._rpc('initialize',dict(protocolVersion='2025-11-25',capabilities={},
                       clientInfo=dict(name='FreeFrame-Studio',version='2.0')))
            self._rpc('notifications/initialized',{},notify=True)
            self('verify_premiere_connection')
            return self
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.proc.poll() is None:
            self.proc.stdin.close()
            try:
                self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                self.proc.wait(timeout=4)

    def __exit__(self,*exc):
        self.close()

    def __call__(self,name,/,**args):
        if name in WRITES:
            if self.target is None:
                raise RuntimeError('No new project selected')
            self('verify_premiere_connection')
        elif name not in READS and name not in ('create_project','execute_extendscript'):
            raise ValueError('Unknown Studio operation')
        if name=='verify_premiere_connection':
            args['launchIfNeeded']=False
        native = name in ('list_sequences','verify_premiere_connection','get_tool_schema')
        if not native and name not in self.schemas:
            self('get_tool_schema',name=name)
            self.schemas.add(name)
        params = dict(name=name,arguments=args)
        result = self._rpc('tools/call',params if native else dict(name='invoke_tool',arguments=params))
        raw = result['content'][0]['text']
        try:
            body = json.loads(raw)
        except ValueError:
            raise RuntimeError(name+' failed: '+raw[:400]) from None
        if result.get('isError') or body.get('success') is False or body.get('userActionRequired'):
            raise RuntimeError(body.get('nextStep') or body.get('error') or str(body)[:500])
        if name=='verify_premiere_connection':
            if body.get('status')!='connected' or body.get('bridge')!='responsive':
                raise RuntimeError('Open Premiere and its MCP Bridge panel before sending a reel.')
            if self.target and (body.get('readOnly') or Path((body.get('project') or {}).get('path') or '')!=self.target):
                raise RuntimeError('Premiere switched projects. No further changes were made.')
        return body

    def scoped(self, code):
        """Run fixed worker code with a project identity guard inside Premiere itself."""
        if not self.target:
            raise RuntimeError('Missing Premiere target')
        path = json.dumps(str(self.target))
        guard = 'var p=app.project;if(!p||new File(p.path).fsName!==new File('+path+').fsName)throw Error("Unexpected project");'
        return self('execute_extendscript',script='(function(){'+guard+code+'})()')
