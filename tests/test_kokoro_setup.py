"""Kokoro voice download: pinned hashes, allowed hosts, atomic install (fake network only)."""
import hashlib
import io
import tempfile
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from unittest.mock import patch

from sc_copilot import kokoro_setup

FILES={kokoro_setup.MODEL:b'm'*3000,kokoro_setup.VOICES:b'v'*1200}
SPECS={name:dict(sha256=hashlib.sha256(data).hexdigest(),size=len(data)) for name,data in FILES.items()}
NPZ=b'g'*500
FILES['checkpoint20.npz']=NPZ
CDN='https://release-assets.githubusercontent.com/github-production-release-asset/1/{name}?sig=x'


class FakeOpener:
    def __init__(self,files=FILES,redirect=CDN):
        self.files=files;self.redirect=redirect;self.urls=[]
    def open(self,req,timeout=None):
        url=req.full_url;self.urls.append(url)
        name=url.split('?')[0].rsplit('/',1)[1]
        if url.startswith('https://raw.githubusercontent.com/'):return io.BytesIO(self.files[name])
        if url.startswith('https://github.com/'):
            headers=Message();headers['Location']=self.redirect.format(name=name)
            raise urllib.error.HTTPError(url,302,'Found',headers,io.BytesIO())
        return io.BytesIO(self.files[name])


class KokoroSetupTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.data=Path(self.tmp.name)
        patcher=patch.object(kokoro_setup,'FILES',SPECS);patcher.start();self.addCleanup(patcher.stop)
        patcher=patch.object(kokoro_setup,'FALLBACK_SPEC',dict(sha256=hashlib.sha256(NPZ).hexdigest(),size=len(NPZ)));patcher.start();self.addCleanup(patcher.stop)

    def test_full_download_includes_pronunciation_model(self):
        op=FakeOpener();folder=kokoro_setup.target(self.data)
        kokoro_setup.run(self.data,op=op)
        self.assertTrue(kokoro_setup.has_fallback(folder))
        self.assertIn(kokoro_setup.FALLBACK_URL,op.urls)

    def test_older_install_fetches_only_the_missing_pronunciation_model(self):
        folder=kokoro_setup.target(self.data);folder.mkdir(parents=True)
        for name in SPECS:(folder/name).write_bytes(FILES[name])
        op=FakeOpener()
        self.assertEqual(kokoro_setup.run(self.data,op=op),f'KOKORO_OK {folder}')
        self.assertEqual(op.urls,[kokoro_setup.FALLBACK_URL]);self.assertTrue(kokoro_setup.has_fallback(folder))
        self.assertFalse((folder/(kokoro_setup.FALLBACK+'.partial')).exists())
        bad=FakeOpener(dict(FILES,**{'checkpoint20.npz':b'x'*500}));(folder/kokoro_setup.FALLBACK).unlink()
        self.assertIn('SHA-256',kokoro_setup.run(self.data,op=bad))
        self.assertTrue(kokoro_setup.installed(folder));self.assertFalse(kokoro_setup.has_fallback(folder))
        self.assertFalse((folder/(kokoro_setup.FALLBACK+'.partial')).exists())

    def test_download_follows_github_redirect_and_installs(self):
        op=FakeOpener();seen=[]
        result=kokoro_setup.run(self.data,op=op,report=seen.append)
        folder=kokoro_setup.target(self.data)
        self.assertEqual(result,f'KOKORO_OK {folder}')
        self.assertTrue(kokoro_setup.installed(folder));self.assertFalse(folder.with_name('kokoro.partial').exists())
        self.assertTrue(all(kokoro_setup.allowed_url(u) for u in op.urls));self.assertTrue(seen)

    def test_hash_mismatch_leaves_nothing(self):
        bad=dict(FILES);bad[kokoro_setup.VOICES]=b'x'*1200
        result=kokoro_setup.run(self.data,op=FakeOpener(bad))
        self.assertIn('SHA-256',result);self.assertIn('Nothing was changed',result)
        self.assertFalse(kokoro_setup.target(self.data).exists());self.assertFalse(kokoro_setup.installed(kokoro_setup.target(self.data)))

    def test_oversized_and_unexpected_host_refused(self):
        big=dict(FILES);big[kokoro_setup.MODEL]=b'm'*4000
        self.assertIn('larger than expected',kokoro_setup.run(self.data,op=FakeOpener(big)))
        self.assertIn('unexpected host',kokoro_setup.run(self.data,op=FakeOpener(redirect='https://evil.example/{name}')))

    def test_allowed_url(self):
        ok=kokoro_setup.allowed_url
        self.assertTrue(ok('https://github.com/thewh1teagle/kokoro-onnx/releases/download/x/y'))
        for url in ('http://github.com/a','https://github.com:444/a','https://user@github.com/a','https://github.com.evil.example/a','https://gist.github.com/a'):
            self.assertFalse(ok(url),url)


class PinnedValuesTests(unittest.TestCase):
    def test_pinned_release_values(self):
        self.assertEqual(kokoro_setup.FILES[kokoro_setup.MODEL]['sha256'],'c1610a859f3bdea01107e73e50100685af38fff88f5cd8e5c56df109ec880204')
        self.assertEqual(kokoro_setup.FILES[kokoro_setup.VOICES]['sha256'],'bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d')
        self.assertEqual(kokoro_setup.FALLBACK_SPEC,dict(sha256='b8af35e4596d8dd5836dfd3fe9b2ba4f97b9c311efe8879544cbcfcbd566d8c6',size=3342298))
        self.assertEqual(kokoro_setup.SIZE_MB,199)
        self.assertTrue(kokoro_setup.allowed_url(kokoro_setup.FALLBACK_URL))
        self.assertTrue(kokoro_setup.BASE_URL.startswith('https://github.com/thewh1teagle/kokoro-onnx/releases/download/'))


if __name__=='__main__':unittest.main()
