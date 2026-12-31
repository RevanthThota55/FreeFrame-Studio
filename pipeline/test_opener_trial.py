"""Small 05A integration controls. All trial inputs and ballots are disposable."""
from copy import deepcopy
from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import opener_prepare as prep
import opener_review as ui
import opener_trial as trial


def fake_list():
    def shot(n):
        return dict(num=n,id=f'source-{n}',paths=['camera.MOV'],width=3840,height=2160,
                    description='example',turn=0,rotation=-90,transfer='HLG',fps=60,related=[])
    rows = {n:shot(n) for n in range(24)}
    groups = [dict(pool=[k,k+1,k+2],second=k+3,query='lake',reveal='boat',
                   movement='free',handoff='free',purpose='A quiet trip.')
              for k in range(0,24,4)]
    return rows, dict(min_openers=3,sections=groups)


class Planning(unittest.TestCase):
    def test_source_eligibility(self):
        rows, design = fake_list()
        prep.validate(design, rows, set())
        for k, changes in [(1,dict(fps=120)),(1,dict(transfer='Rec.709')),
                           (1,dict(id='source-0')), (1,dict(related=[dict(num=4,score=.93)])),
                           (1,dict(orientation='Portrait',rotation=0))]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                other = deepcopy(rows)
                other[k].update(changes)
                prep.validate(design,other,set())
        with self.assertRaises(ValueError):
            prep.validate(design,rows,{23})

    def test_prior_use_includes_source_maps_and_ignores_unselected_alternatives(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root/'work/director/studio/one'
            directory.mkdir(parents=True)
            prep.write(directory/'project.json',dict(cuts=[dict(shots=[dict(asset='aa',
                       alternatives=[dict(num=9)])])]))
            prep.write(directory/'source-map.json',[dict(num=4)])
            rows = [dict(num=1,id='aa',moments=[]), dict(num=7,id='bb',moments=[dict(basis='edit')])]
            self.assertEqual(prep.prior_numbers(root,rows),{1,4,7})
            db = root/'missing.sqlite'
            self.assertEqual(prep.events(db),[])
            self.assertFalse(db.exists())

    def test_director_path_considers_fixed_second(self):
        def candidate(n,score,role):
            return dict(row=dict(id=str(n)),c=dict(asset=str(n),num=n,related=set(),role=role),
                        score=score,key=n)
        options = [candidate(0,1.2,'shore'),candidate(1,1.1,'lake'),candidate(2,.9,'road')]
        path = prep.order(options,candidate(3,1,'shore'),SimpleNamespace(features=np.eye(4)))
        self.assertEqual([s['key'] for s in path],[1,2,0])
        self.assertNotIn('penalty',options[0])

    def test_timing_gap_not_accepted(self):
        goal = np.arange(75)*.5/30
        prep.check_times(goal,goal)
        for bad in (goal[:-1],goal+.025,np.full(75,np.nan),np.take(goal,[*range(27),26,*range(28,75)])):
            with self.assertRaises(ValueError):
                prep.check_times(bad, goal)

    def test_studio_seek_rounding_can_pick_the_other_neighbour(self):
        # The first target lies just below a midpoint. A seek offset of 0.56 ms
        # puts the delivered Studio frame on the other side of that midpoint.
        pts = np.arange(125)/60
        goal = .657774 + np.arange(75)/60
        delivered = pts[40:115]
        tick = Fraction(1, 600)
        shift = 353/600 - .587774
        reported = np.round(delivered - shift, 6)
        self.assertNotEqual(pts[prep.cinema.closest_frames(pts,goal)[0]], delivered[0])
        np.testing.assert_array_equal(prep.delivered_times(pts,tick,goal,reported),delivered)
        with self.assertRaisesRegex(ValueError, 'does not match'):
            prep.delivered_times(pts,tick,goal,reported+.0001)

    def test_unavailable_tail_is_explicit(self):
        with TemporaryDirectory() as tmp:
            planner = SimpleNamespace(group=lambda s:[])
            result = prep.prepare_group(planner, fake_list()[1]['sections'][0],Path(tmp)/'new')
            self.assertEqual(result['excluded'][0]['num'],3)
            self.assertNotIn('ordered',result)


class Artifacts(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_read_only_snapshot_and_writes(self):
        path = self.root/'checks.json'
        prep.write(path,dict(ready=True))
        self.assertTrue(trial.load(path,prep.digest(path))['ready'])
        with self.assertRaises(ValueError):
            trial.load(path,'changed')
        with self.assertRaises(FileExistsError):
            prep.write(path,{})

    def test_reject_wrong_source_before_running_model(self):
        clip = self.root/'x.mp4'
        clip.write_bytes(b'not the selected shot')
        with self.assertRaisesRegex(ValueError,'prepared shot changed'):
            trial.describe(dict(file=clip,sha256='something else'),None)

    def test_agreements_use_one_file_and_post_lock_replay(self):
        def item(name):
            clip = self.root/name
            clip.write_bytes(name.encode())
            return dict(id=name,file=str(clip),sha256=prep.digest(clip))
        pool = dict(ordered=[item('a'),item('b'),item('c')],pool=1,second=item('tail'),
                    brief=dict(purpose='Test',music=0))
        result = dict(baseline='a',winner='a',reasons=['Same'],candidates=[dict(warnings=[])])
        def mock_assemble(a,b,w,out):
            out.write_bytes(b'placeholder')
        def mock_sound(track,start,out):
            out.write_bytes(b'mock')
        with patch.object(trial,'audition',mock_sound), patch.object(trial.media,'assemble',mock_assemble), \
                patch.object(trial.media,'verify',return_value=dict(passed=True)), \
                patch.object(trial.media,'verify_pair') as paired:
            case, record = trial.publish_case(pool,result,None,self.root,'01')
            paired.assert_not_called()
        self.assertEqual(len(case['files']),1)
        audit = self.root/'audit.json'
        prep.write(audit,dict(groups=[record]))
        manifest = self.root/'trial.json'
        prep.write(manifest,dict(cases=[case],seed=1,audit=prep.digest(audit)))
        results = ui.Review(manifest).state()
        self.assertTrue(results['done'])
        self.assertEqual(results['summary']['agreement'],1)
        (self.root/case['files']['a']).write_bytes(b'changed movie')
        with self.assertRaisesRegex(ValueError,'verified export'):
            ui.Review(manifest)
        audit.write_text(json.dumps({}))
        with self.assertRaisesRegex(ValueError,'checks have changed'):
            ui.Review(manifest)


if __name__ == '__main__':
    unittest.main()
