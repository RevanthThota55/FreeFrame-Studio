"""Offline regressions for the project skill. No Adobe process or media required."""
import contextlib
from copy import deepcopy
import importlib.util
import io
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import Mock, patch

SKILL=Path(__file__).resolve().parents[1]/'.agents/skills/freeframe-premiere'


def local(name):
    spec=importlib.util.spec_from_file_location('freeframe_premiere_'+name,SKILL/'scripts'/(name+'.py'))
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


catalog=local('catalog')
director=local('check_director')
DATA=json.loads(catalog.INDEX.read_text(encoding='utf-8'))


def response(**data):
    return {'content':[{'text':json.dumps(data)}]}


class TestPremiereCatalog(unittest.TestCase):
    def test_snapshot_and_routing(self):
        self.assertEqual(set(DATA),{'date','premiere','mcp','tools','lists'})
        self.assertEqual(set(DATA['lists']),set(catalog.LISTS))
        self.assertEqual(len(DATA['tools']),284)
        self.assertEqual(len({r['group'] for r in DATA['tools'].values()}),16)
        self.assertEqual([len(DATA['lists'][k]) for k in catalog.LISTS],[163,156,53,3])
        self.assertEqual(sum(len(set(rows)) for rows in DATA['lists'].values()),367)
        for tool in DATA['tools'].values():
            self.assertLessEqual(set(tool['required']),set(tool['args']))
        self.assertIn('freeframe-premiere',(catalog.ROOT/'AGENTS.md').read_text(encoding='utf-8'))
        self.assertIn('$freeframe-premiere',(SKILL/'agents/openai.yaml').read_text(encoding='utf-8'))
        self.assertNotIn('[TODO',(SKILL/'SKILL.md').read_text(encoding='utf-8'))

    def test_guides_cover_each_name_once_per_medium(self):
        self.assertEqual(len(catalog.workflows(DATA)),38)
        self.assertEqual(len(catalog.families(DATA)),42)
        for row in catalog.workflows(DATA):
            self.assertTrue(row['purpose'] and row['check'] and row['tools'])
        for f in catalog.families(DATA).values():
            self.assertTrue(f['names'] and f['use'] and f['check'])
        changed=deepcopy(DATA)
        changed['lists']['video_fx'].append('New Effect')
        changed['tools'].pop('get_keyframes')
        with self.assertRaises(ValueError):catalog.families(changed)
        with self.assertRaises(ValueError):catalog.workflows(changed)

    def test_ambiguous_and_legacy(self):
        self.assertIn('ambiguous',next(catalog.lookup(DATA,'transform',exact=True)))
        self.assertEqual(len(list(catalog.lookup(DATA,'cross dissolve'))),2)
        self.assertNotIn('Legacy',next(catalog.lookup(DATA,'cross dissolve',exact=True)))
        self.assertEqual(len(list(catalog.lookup(DATA,'','audio_cut'))),3)
        self.assertEqual(len(list(catalog.lookup(DATA,'Directional Blur',exact=True))),2)

    def test_search_by_goal_or_tool(self):
        self.assertIn('Track Matte Key',next(catalog.uses(DATA,'foreground','video_fx')))
        self.assertIn('beat',next(catalog.uses(DATA,'slip_edit',exact=True)))
        self.assertIn('mono',next(catalog.uses(DATA,'constant power',exact=True)))
        self.assertIn('effectName',next(catalog.lookup(DATA,'apply_effect',exact=True)))
        self.assertEqual(list(catalog.lookup(DATA,'missing_control')),[])

    def test_editorial_intent_finds_tools_and_alternatives(self):
        for term,expected in [('J-cut','add_audio_keyframes'),('speed ramp','speed_change'),
                              ('green screen','Ultra Key'),('beat sync','slip_edit'),
                              ('mask tracking','Track Matte Key'),('colour grading','Lumetri Color')]:
            self.assertIn(expected,' '.join(catalog.uses(DATA,term,exact=True)))

    def test_paged_search_with_exact_prefix_and_schema_fallback(self):
        names=['get']+['get_item_'+str(i) for i in range(73)]
        def search(pattern=None,detail=None,limit=25):
            if not pattern:
                return dict(catalogSize=len(names),categories=[dict(category='media',count=len(names))])
            return dict(matches=[dict(name=n,category='media') for n in names if re.search(pattern,n)][:limit])
        schema=lambda n:dict(inputSchema={'properties':{'path':{}},'required':['path']})
        found=catalog.inventory(search,schema)
        self.assertEqual(sorted(found),sorted(names))
        self.assertEqual(found['get']['required'],['path'])

    def test_partial_catalog_is_rejected(self):
        def broken(**args):
            if args:return {'matches':[]}
            return dict(catalogSize=1,categories=[dict(category='media',count=1)])
        with self.assertRaises(ValueError):catalog.inventory(broken,None)

    def test_nonretryable_state_preserves_next_step(self):
        with self.assertRaisesRegex(RuntimeError,'Open the bridge'):
            catalog.extract(response(success=False,userActionRequired=True,retry=False,nextStep='Open the bridge'))

    def test_scanner_never_dispatches_writes(self):
        client=Mock()
        client._rpc.return_value=response(success=True)
        call=catalog.host_lists(client)
        for op in ['apply_effect','execute_extendscript','delete_sequence','invoke_tool']:
            with self.assertRaises(ValueError):call(op)
        with self.assertRaises(ValueError):call('list_available_effects',clipId='x')
        client._rpc.assert_not_called()
        for op in catalog.LISTS.values():
            call(op)
            client._rpc.assert_called_with('tools/call',dict(name='invoke_tool',arguments=dict(name=op,arguments={})))
        self.assertEqual(client._rpc.call_count,4)

    def test_snapshot_does_not_overwrite(self):
        with patch.object(catalog,'live') as live, contextlib.redirect_stderr(io.StringIO()):
            for f in (catalog.INDEX,catalog.ROOT.parent/'outside.json'):
                with patch.object(sys,'argv',['catalog','--snapshot',str(f)]),self.assertRaises(SystemExit):
                    catalog.main()
            live.assert_not_called()

    def test_audit_recognizes_changes_without_saving(self):
        modified=deepcopy(DATA)
        modified['lists']['video_fx'].pop()
        with patch.object(catalog,'live',return_value=modified),patch.object(sys,'argv',['catalog','--audit']):
            with contextlib.redirect_stdout(io.StringIO()) as out,self.assertRaises(SystemExit) as exc:
                catalog.main()
        self.assertEqual(exc.exception.code,2)
        self.assertIn('removed',out.getvalue())

    def test_hints_skip_unsupported_and_repeated_branches(self):
        source="""export const expandedToolNames = ['read', 'edit', 'other'];
        case "read":
        case "edit":
          use(args.clipId, args.value);
        case "other":
          use(args.path);
        case "read":
          throw Error();
        """
        result=catalog.implementation_hints(source)
        self.assertEqual(result['read'][1],['clipId','value'])
        self.assertEqual(result['edit'][1],['clipId','value'])
        self.assertEqual(catalog.implementation_hints('changed format'),{})


class TestDirectorReadback(unittest.TestCase):
    def setUp(self):
        self.project=(SKILL/'test.prproj').resolve()
        self.record=dict(sequence_id='sid',sequence='Test',graded=1)
        self.shots=[dict(lumetri={'Exposure':1.0})]
        self.plan=dict(name='Test',fps=30,frames=30,size=[1080,1920],markers=[dict(label='B1',frame=0)],
                       clips=[dict(track=t,start=0,end=30,file=t) for t in ('V1','A1')])
        def track(n):
            return [dict(index=0,clips=[dict(id='id',name=n,startTime=0,endTime=1)])]
        self.replies={
            'verify_premiere_connection':dict(project=dict(path=str(self.project))),
            'list_sequences':dict(sequences=[dict(id='sid',name='Test',width=1080,height=1920,
                                                  timebase='8467200000',duration=1)]),
            'list_markers':dict(sequenceId='sid',markers=[dict(name='B1',start=0)]),
            'list_sequence_tracks':dict(sequenceId='sid',videoTracks=track('V1'),audioTracks=track('A1')),
            'list_clip_effects':dict(data=dict(nodeId='id',components=[]))}
        self.calls=[]
        self.values={'Exposure':1.0}

    def client(self,name,**kwargs):
        self.calls.append(name)
        return self.replies[name]

    def reader(self,tool,sid,shots,read_only=False):
        self.assertTrue(read_only)
        tool('list_clip_effects',clipId='id')
        return [dict(values=self.values)]

    def run_check(self):
        return director.check(self.client,self.record,self.project,self.plan,self.shots,self.reader)

    def test_match_and_final_identity_check(self):
        self.assertEqual(self.run_check(),dict(frames=30,shots=1,markers=1,grades=1))
        self.assertEqual(self.calls.count('verify_premiere_connection'),2)
        self.assertEqual(self.calls.count('list_sequence_tracks'),2)

    def test_wrong_project_stops_before_inspection(self):
        self.replies['verify_premiere_connection']['project']['path']='wrong.prproj'
        with self.assertRaises(RuntimeError):self.run_check()
        self.assertEqual(self.calls,['verify_premiere_connection'])

    def test_wrong_clip_or_missing_grade(self):
        self.replies['list_clip_effects']['data']['nodeId']='other'
        with self.assertRaises(RuntimeError):self.run_check()
        self.replies['list_clip_effects']['data']['nodeId']='id'
        for value in (None,True,1.01,'1',float('nan')):
            self.values['Exposure']=value
            with self.assertRaises(RuntimeError):self.run_check()

    def test_one_frame_drift_fails(self):
        clip=self.replies['list_sequence_tracks']['videoTracks'][0]['clips'][0]
        clip['endTime']=29/30
        with self.assertRaises(RuntimeError):self.run_check()
        clip['endTime']=1
        self.replies['list_markers']['markers'][0]['start']=1/30
        with self.assertRaises(RuntimeError):self.run_check()

    def test_unexpected_write_is_blocked(self):
        self.reader=lambda tool,*args,**kwargs:tool('apply_effect',clipId='id')
        with self.assertRaises(ValueError):self.run_check()
        self.assertNotIn('apply_effect',self.calls)


if __name__=='__main__':
    unittest.main()
