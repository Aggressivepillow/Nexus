import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sc_copilot import pocket_setup


class Opener:
    def __init__(self,contents):self.contents=contents;self.urls=[]
    def open(self,request,timeout):
        self.urls.append(request.full_url)
        return io.BytesIO(self.contents[request.full_url.rsplit('/',1)[1]])


CONTENTS={'a.onnx':b'a'*10,'b.json':b'{}'}
FILES={name:(len(data),hashlib.sha256(data).hexdigest()) for name,data in CONTENTS.items()}


class PocketSetup(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.dir=Path(temp.name)
        patch=mock.patch.object(pocket_setup,'FILES',FILES);patch.start();self.addCleanup(patch.stop)

    def test_downloads_from_the_pinned_revision_then_does_nothing(self):
        op=Opener(CONTENTS)
        self.assertTrue(pocket_setup.run(self.dir,op).startswith('POCKET_OK '))
        self.assertTrue(pocket_setup.installed(pocket_setup.target(self.dir)))
        self.assertTrue(all(pocket_setup.REVISION in url and url.startswith('https://huggingface.co/') for url in op.urls))
        again=Opener(CONTENTS);pocket_setup.run(self.dir,again);self.assertEqual(again.urls,[])

    def test_a_changed_or_oversized_file_leaves_nothing(self):
        for changed in (b'b'*10,b'a'*11,b'a'*9):
            result=pocket_setup.run(self.dir,Opener({**CONTENTS,'a.onnx':changed}))
            self.assertIn('download failed',result);self.assertNotIn('Whisper',result)
            self.assertEqual(list(self.dir.iterdir()),[])

    def test_terms_ask_for_consent(self):
        self.assertIn('without explicit and lawful consent',pocket_setup.TERMS)

class PinnedFiles(unittest.TestCase):
    def test_real_file_list_and_size(self):
        self.assertEqual(pocket_setup.SIZE_MB,round(sum(s for s,_ in pocket_setup.FILES.values())/1048576))
        self.assertTrue(150<pocket_setup.SIZE_MB<180)
        self.assertTrue(all(len(sha)==64 for _,sha in pocket_setup.FILES.values()))
        self.assertEqual(len(pocket_setup.FILES),8)


if __name__=='__main__':
    unittest.main()
