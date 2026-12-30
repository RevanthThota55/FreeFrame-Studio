"""Offline integrity, lookup, evidence and overwrite checks. No media changes."""
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import unquote, urlsplit

import styles


class StyleChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = styles.library()
        cls.items = {c['id']: c for c in cls.db['cards']}

    def test_unique_complete(self):
        self.assertEqual(len(self.items), len(self.db['cards']))
        self.assertGreaterEqual(len(self.items), 50)
        for c in self.items.values():
            self.assertRegex(c['id'], '^[a-z0-9-]+$')
            self.assertIn(c['signal'], self.db['signals'])
            self.assertIn(c['family'], self.db['families'])
            self.assertTrue(all(c[k] for k in ('title', 'tags', 'fit', 'edit', 'check', 'sources')))
            self.assertEqual(len(set(c['sources'])), len(c['sources']))
            self.assertTrue(set(c['sources']) <= self.db['sources'].keys())

    def test_source_scope(self):
        refs = self.db['sources']
        self.assertEqual(set(refs), {k for c in self.items.values() for k in c['sources']})
        self.assertEqual(len(refs), len({v['url'] for v in refs.values()}))
        for source in refs.values():
            link = urlsplit(source['url'])
            self.assertTrue(source['name'] and source['note'] and link.hostname)
            self.assertEqual(link.scheme, 'https')
        for c in styles.find(self.db, signal='observed'):
            self.assertTrue(any(re.search(r'\b(Nov|Dec)\b', refs[k]['note']) for k in c['sources']), c)
            self.assertTrue(any('Reels' in refs[k]['name'] for k in c['sources']), c)

    def test_request_routes(self):
        cases = {'disappear me body highlight': 'respawn', 'outline glow': 'rim',
                 'walking afterimages': 'echo', 'beat sync': 'accent',
                 'floating clips in 3d air': 'flight', 'freeze frame clones': 'clones',
                 '3d air': 'flight', 'page flip recap': 'pages', 'invisible replay': 'loop',
                 'velocity edit': 'velocity', 'aura': 'aura', 'Gen Z flashy': 'respawn'}
        for query, expected in cases.items():
            with self.subTest(query=query):
                self.assertEqual(styles.find(self.db, query)[0]['id'], expected)

    def test_filters(self):
        self.assertFalse(styles.find(self.db, 'qzwvzz123'))
        self.assertFalse(styles.find(self.db, family='body', signal='observed'))
        self.assertTrue(all('local' in v for v in styles.find(self.db, local=True)))
        self.assertIn(self.items['respawn'], styles.find(self.db, local=True))
        for cid, card in self.items.items():
            self.assertEqual(styles.find(self.db, exact=cid), [card])
            self.assertEqual(styles.find(self.db, cid)[0], card)

    def test_story_integrity(self):
        self.assertGreaterEqual(len(self.db['plans']), 5)
        for p in self.db['plans']:
            self.assertTrue(set(p['ids']) <= self.items.keys())
            starts = [t for t, text in p['beats'] if text.strip()]
            self.assertEqual(len(starts), len(p['beats']))
            self.assertEqual(starts, sorted(set(starts)))
            self.assertEqual(starts[0], 0)
            self.assertGreater(p['seconds'], starts[-1])

    def test_skill_navigation(self):
        doc = (styles.SKILL / 'SKILL.md').read_text(encoding='utf-8')
        self.assertIn('name: freeframe-editing-styles', doc)
        for ref in re.findall(r'\]\((references/[^)]+)\)', doc):
            self.assertTrue((styles.SKILL / ref).is_file(), ref)
        for name in ('SKILL.md', 'references/playbook.md'):
            body = (styles.SKILL / name).read_text(encoding='utf-8')
            self.assertNotIn('@STUDIO@', body)
            self.assertNotIn('@SKILL@', body)

    def test_offline_guide(self):
        with tempfile.TemporaryDirectory(dir=styles.ROOT / 'work') as folder:
            with patch.object(styles, 'STUDY_DIR', Path(folder)):
                for name in styles.IMAGES:
                    (Path(folder) / name).touch()
                self.check_illustrated_guide()

    def test_guide_without_private_pictures(self):
        with tempfile.TemporaryDirectory(dir=styles.ROOT / 'work') as folder:
            with patch.object(styles, 'STUDY_DIR', Path(folder)):
                page = styles.guide_html(self.db, Path(folder) / 'test.html')
                self.assertNotIn('@@', page)
                self.assertNotIn('Cliff effect studies', page)
                self.assertIn('respawn', page)

    def check_illustrated_guide(self):
        target = styles.ROOT / 'work' / 'reports' / 'test.html'
        page = styles.guide_html(self.db, target)
        key = '<script type="application/json" id="data">'
        data = json.loads(page.split(key, 1)[1].split('</script>', 1)[0])
        self.assertEqual(data, self.db)
        self.assertNotIn('@@', page)
        self.assertNotRegex(page, r'(?:src|href)="https?://')
        images = re.findall('<img src="([^"]+)', page)
        self.assertEqual(len(images), 3)
        for uri in images:
            image = (target.parent / unquote(uri)).resolve()
            self.assertTrue(image.is_file() and image.is_relative_to(styles.ROOT))
        self.assertIn("a.rel='noopener noreferrer'", page)

    def test_refuse_overwrite(self):
        with self.assertRaises(ValueError):
            styles.export_guide(self.db, styles.ROOT.parent / 'outside.html')
        with self.assertRaises(ValueError):
            styles.export_guide(self.db, styles.ROOT / 'work' / 'test.mp4')
        with tempfile.TemporaryDirectory(dir=styles.ROOT / 'work') as d:
            path = Path(d) / 'EMPTY.html'
            path.touch()
            with self.assertRaises(FileExistsError):
                styles.export_guide(self.db, path)
            self.assertEqual(path.stat().st_size, 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
