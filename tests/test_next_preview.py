import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from sc_copilot.core import Knowledge
from sc_copilot.advanced import build_command
from sc_copilot.editor import names, build_details, candidates, change
from sc_copilot.acquisition import download_snapshot, model_readiness


class PreviewTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.kb=Knowledge(Path(temp.name)/'db')
        self.path=Path(temp.name)/'snapshot.json'
        port={'name':'port','editable':True,'ports':[], 'sizes':{'min':1,'max':1},'compatible_types':[{'type':'WeaponGun'}],'port_tags':[]}
        self.ship={'name':'Ship','version':'v','ports':[port]}
        self.good={'name':'Good','type':'WeaponGun','size':1,'version':'v','required_tags':[]}
        self.snapshot={'ships':[self.ship],'items_WeaponGun':[self.good,dict(self.good,name='Wrong',size=2),dict(self.good,name='Old',version='old')]}
        self.ingest(); build_command(self.kb,'/build-create',['Draft','Ship'])
    def ingest(self):
        self.path.write_text(json.dumps(self.snapshot)); self.kb.ingest(self.path)
    def test_editor(self):
        self.assertEqual(names(self.kb),(['Ship'],['Draft']))
        self.assertEqual(candidates(self.kb,'Draft','port','WeaponGun'),['Good'])
        self.assertIn('Saved',change(self.kb,'Draft','port','WeaponGun','Good'))
        self.assertEqual(build_details(self.kb,'Draft')[1][0][2],('WeaponGun','Good'))
        with self.assertRaises(ValueError):change(self.kb,'Draft','port','WeaponGun','Wrong')
    def test_stale_editor(self):
        self.ship['version']='v2';self.ingest()
        with self.assertRaisesRegex(ValueError,'Snapshot changed'):build_details(self.kb,'Draft')
    def test_ambiguous_item(self):
        self.snapshot['items_WeaponGun'].append(dict(self.good));self.ingest()
        self.assertEqual(candidates(self.kb,'Draft','port','WeaponGun'),[])
    def opener(self,data):
        op=Mock();op.open.return_value=io.BytesIO(data);return op
    def test_download(self):
        payload=json.dumps({'locations':[{'name':'Place'}]}).encode(); h=hashlib.sha256(payload).hexdigest()
        self.assertEqual(download_snapshot(self.kb,'https://example.com/snapshot.json',h,opener=self.opener(payload)),1)
        self.assertEqual(names(self.kb),([],['Draft']))
    def test_bad_download(self):
        payload=b'{}'; h=hashlib.sha256(payload).hexdigest()
        for url,digest,limit in [('http://example.com/snapshot.json',h,100),('https://user@example.com/snapshot.json',h,100),('https://example.com/snapshot.json','a'*64,100),('https://example.com/snapshot.json',h,1),('https://example.com/snapshot.json',h,100)]:
            with self.assertRaises(ValueError):download_snapshot(self.kb,url,digest,opener=self.opener(payload),limit=limit)
            self.assertEqual(names(self.kb),(['Ship'],['Draft']))
    def test_model(self):
        self.assertIn('is installed',model_readiness('qwen2.5:3b',opener=self.opener(b'{"models":[{"name":"qwen2.5:3b"}]}')))
        self.assertIn('not listed',model_readiness('qwen2.5:3b',opener=self.opener(b'{"models":[]}')))
        self.assertIn('unavailable',model_readiness('qwen2.5:3b',opener=self.opener(b'{}')))
        with self.assertRaises(ValueError):model_readiness('x;bad')
