"""Run with project Python: -m unittest discover -s pipeline -p test_footage.py."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import footage as lib

class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root=Path(self.dir.name)
        self.src=self.root/'footage'
        self.src.mkdir()
        self.cache=self.root/'private'
        self.media=self.src/'shot.MOV'
        self.media.write_bytes(b'video sample')
        (self.src/'context.txt').write_text('shot.MOV ---> Green field\n',encoding='utf8')

    def prepare(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return lib.inventory(self.src,self.cache)
    def test_portable_defaults_and_private_overrides(self):
        with patch.dict(lib.os.environ, FREEFRAME_LIBRARY_SOURCE=''):
            self.assertEqual(lib.library_settings(self.root),dict(source=self.root/'input'))
            lib.write(self.root/'work'/'visual-library.local.json',
                      dict(source=str(self.src),pilot=['CLIP'],preferred_folder='camera'))
            self.assertEqual(lib.library_settings(self.root),
                             dict(source=self.src,pilot=['CLIP'],preferred_folder='camera'))
            lib.os.environ['FREEFRAME_LIBRARY_SOURCE']=str(self.root/'override')
            self.assertEqual(lib.library_settings(self.root)['source'],self.root/'override')
    @patch.object(lib,'EXPORT_PREFIX','FreeFrame - ')
    def test_grouping_failures_and_changes(self):
        (self.src/'copy.MOV').write_bytes(self.media.read_bytes())
        (self.src/'empty.mp4').touch()
        (self.src/'._shot.MOV').touch()
        (self.src/'FreeFrame - Reel.mp4').write_bytes(b'export')
        paths=self.prepare()
        self.assertEqual(sorted(p['state'] for p in paths),['empty','export','source','source'])
        self.assertEqual(len(lib.groups(self.cache)),1)
        self.media.write_bytes(b'changed sample')
        self.prepare()
        self.assertEqual(len(lib.groups(self.cache)),2)
    def test_rename_note_and_search(self):
        from PIL import Image
        key=self.prepare()[0]['id']
        folder=self.cache/'frames'/key
        lib.write(folder/'scan.json',dict(samples=[dict(t=.1,file='1.jpg',detail=10,highlights=0)],
                  duration=.6,fps=30,rotation=0,width=1920,height=1080,audio=[],transfer='unknown'))
        Image.new('RGB',(12,8),'green').save(folder/'1.jpg')
        self.assertEqual(lib.compile_rows(self.src,self.cache)[0]['owner'],['Green field'])
        lib.write(self.cache/'notes'/(key+'.json'),dict(description='Harathi lamp in the mountains',turn=90,note='</script>'))
        self.media.rename(self.src/'new name.mov')
        self.prepare()
        with contextlib.redirect_stdout(io.StringIO()):
            result=lib.build(self.src,self.cache)[0]
        self.assertEqual(result['orientation'],'Portrait')
        self.assertEqual(result['moments'][0]['end'],.6)
        self.assertEqual(result['num'],1)
        self.assertNotIn('"</script>"',(self.cache/'index.html').read_text(encoding='utf8'))
        self.assertEqual(lib.search(self.cache/'library.sqlite','aarti mountains')[0]['id'],key)
        self.assertEqual(lib.search(self.cache/'library.sqlite','???'),[])
        self.assertIn('new name.mov',result['paths'][0])
        self.assertEqual(result['note'],'</script>')
    def test_missing_drive_never_clears_index(self):
        self.prepare()
        before=(self.cache/'inventory.json').read_bytes()
        with self.assertRaises(ValueError):lib.inventory(self.root/'missing',self.cache)
        self.assertEqual(before,(self.cache/'inventory.json').read_bytes())
    def test_window_validation(self):
        with self.assertRaises(ValueError):
            lib.make_record(self.cache,'clip',[],dict(samples=[dict(t=0,file='a')],duration=1,
                width=720,height=1280,rotation=0,fps=30),dict(at=.3,extra=[dict(start=0,end=2)]),[],[],12)

if __name__=='__main__':
    unittest.main()
