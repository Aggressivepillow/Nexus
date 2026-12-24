import hashlib
import io
import json
import tempfile
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from unittest.mock import Mock, patch

from sc_copilot import whisper_setup
from sc_copilot.setup import voice_files


MODEL=b'\x01'*(3*1024*1024+17)
SHA=hashlib.sha256(MODEL).hexdigest()
CDN='https://cas-bridge.xethub.hf.co/xet-bridge/abc?sig=1'


class FakeOpener:
    """Serves the four repo files; model.bin answers with a redirect to Hugging Face's storage host first."""
    def __init__(self,files=None,redirect=CDN):
        self.files=files or {'config.json':json.dumps({'alignment_heads':[[1,2]]}).encode(),'tokenizer.json':b'{"version":"1.0"}',
                             'vocabulary.txt':b'a\nb\n','model.bin':MODEL}
        self.redirect=redirect;self.urls=[]
    def open(self,req,timeout=None):
        url=req.full_url;self.urls.append(url)
        if url.endswith('/model.bin'):
            headers=Message();headers['Location']=self.redirect
            raise urllib.error.HTTPError(url,302,'Found',headers,io.BytesIO())
        if url==CDN:return io.BytesIO(self.files['model.bin'])
        name=url.rsplit('/',1)[1]
        if name not in self.files:raise urllib.error.HTTPError(url,404,'Not Found',Message(),io.BytesIO())
        return io.BytesIO(self.files[name])


class WhisperSetupTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.data=Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        patcher=patch.dict(whisper_setup.MODELS,{'base.en':{**whisper_setup.MODELS['base.en'],'sha256':SHA}})
        patcher.start();self.addCleanup(patcher.stop)

    def test_download_follows_storage_redirect_and_verifies(self):
        op=FakeOpener();reports=[]
        path=whisper_setup.download(self.data,'base.en',op,reports.append)
        self.assertEqual(path,self.data/'whisper'/'base.en')
        self.assertEqual((path/'model.bin').read_bytes(),MODEL)
        self.assertFalse((self.data/'whisper'/'base.en.partial').exists())
        self.assertTrue(voice_files(str(path)).startswith('Required nonempty local files present'))
        self.assertEqual(whisper_setup.installed(self.data),['base.en'])
        self.assertTrue(all(u.startswith('https://huggingface.co/Systran/faster-whisper-base.en/resolve/3d3d5dee26484f91867d81cb899cfcf72b96be6c/') for u in op.urls if u!=CDN))
        self.assertIn(CDN,op.urls);self.assertTrue(any('model.bin' in r for r in reports))

    def test_hash_mismatch_leaves_nothing(self):
        op=FakeOpener(files={**FakeOpener().files,'model.bin':MODEL+b'x'})
        result=whisper_setup.run(self.data,'base.en',op)
        self.assertIn('SHA-256',result);self.assertIn('Nothing was changed',result)
        self.assertFalse((self.data/'whisper'/'base.en').exists());self.assertFalse((self.data/'whisper'/'base.en.partial').exists())

    def test_failed_download_keeps_previous_model(self):
        whisper_setup.download(self.data,'base.en',FakeOpener())
        result=whisper_setup.run(self.data,'base.en',FakeOpener(redirect='https://evil.example/model.bin'))
        self.assertIn('unexpected host',result)
        self.assertEqual((self.data/'whisper'/'base.en'/'model.bin').read_bytes(),MODEL)

    def test_invalid_json_rejected(self):
        op=FakeOpener(files={**FakeOpener().files,'config.json':b'<html>'})
        self.assertIn('not valid JSON',whisper_setup.run(self.data,'base.en',op))

    def test_size_cap(self):
        with patch.object(whisper_setup,'FILES',(('config.json',4),)):
            self.assertIn('larger than expected',whisper_setup.run(self.data,'base.en',FakeOpener()))

    def test_http_error_reported_without_raising(self):
        op=FakeOpener(files={k:v for k,v in FakeOpener().files.items() if k!='vocabulary.txt'})
        self.assertIn('HTTP 404',whisper_setup.run(self.data,'base.en',op))

    def test_cancel_stops_and_cleans_up(self):
        import threading
        cancel=threading.Event();cancel.set()
        self.assertIn('cancelled',whisper_setup.run(self.data,'base.en',FakeOpener(),cancel=cancel))
        self.assertFalse((self.data/'whisper'/'base.en.partial').exists())

    def test_allowed_url(self):
        ok=('https://huggingface.co/x','https://cdn-lfs.huggingface.co/x','https://cas-bridge.xethub.hf.co/x','https://cdn-lfs-us-1.hf.co/x')
        bad=('http://huggingface.co/x','https://huggingface.co.evil.com/x','https://evilhf.co/x','https://huggingface.co:8443/x',
             'https://u:p@huggingface.co/x','https://huggingface.co/a b','https://example.com/x','https://huggingface.co:bad/x')
        for url in ok:self.assertTrue(whisper_setup.allowed_url(url),url)
        for url in bad:self.assertFalse(whisper_setup.allowed_url(url),url)

    def test_unknown_model(self):
        with self.assertRaises(ValueError):whisper_setup.target(self.data,'../x')
        self.assertIn('Unknown',whisper_setup.run(self.data,'large-v3',FakeOpener()))

    def test_catalog_pins(self):
        for name,spec in whisper_setup.MODELS.items():
            self.assertTrue(name.endswith('.en'));self.assertRegex(spec['sha256'],r'^[0-9a-f]{64}$')
            self.assertTrue(spec['repo'].startswith('Systran/faster-whisper-'))
        self.assertIn(whisper_setup.DEFAULT,whisper_setup.MODELS)

    def test_preprocessor_config_optional(self):
        root=self.data/'m';root.mkdir()
        for n in ('model.bin','config.json','tokenizer.json'):(root/n).write_bytes(b'x')
        self.assertTrue(voice_files(str(root)).startswith('Required nonempty local files present'))
        from sc_copilot.voice import RATE, Transcriber
        lib=Mock();lib.WhisperModel.return_value.transcribe.return_value=([Mock(text=' hi ')],None)
        with patch.dict('sys.modules',{'faster_whisper':lib}):self.assertEqual(Transcriber().transcribe(b'\0'*RATE,root),'hi')
        (root/'tokenizer.json').unlink()
        with self.assertRaises(ValueError):Transcriber().transcribe(b'\0'*RATE,root)


if __name__=='__main__':
    unittest.main()
