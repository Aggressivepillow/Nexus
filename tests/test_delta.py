import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.delta import manifest, apply_delta
from sc_copilot.hotkey import GlobalVoiceHotkey, HOTKEY_ID, WM_HOTKEY

class DeltaTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); root=Path(d.name); self.kb=Knowledge(root/'db'); self.p=root/'snapshot.json'; self.p.write_text(json.dumps({'ships':[{'name':'Old'}],'locations':[{'name':'Home'}]})); self.kb.ingest(self.p)
        self.baseline=manifest(self.kb)
    def apply(self,changes,digest=None):
        raw=json.dumps({'format':'sc-copilot-category-delta-v1','categories':changes}).encode();self.p.write_bytes(raw);return apply_delta(self.kb,self.p,digest or hashlib.sha256(raw).hexdigest())
    def test_replace_only_listed(self):
        self.kb.remember('question','answer');self.assertEqual(self.apply({'ships':{'base_sha256':self.baseline['ships'],'records':[{'name':'New'}]}}),1)
        self.assertEqual(self.kb.search('New')[0][1],'New');self.assertEqual(manifest(self.kb)['locations'],self.baseline['locations']);self.assertEqual(self.kb.history(),[('question','answer')])
    def test_wrong_baseline_rolls_back(self):
        with self.assertRaises(ValueError):self.apply({'ships':{'base_sha256':self.baseline['ships'],'records':[{'name':'New'}]},'locations':{'base_sha256':'0'*64,'records':[]}})
        self.assertEqual(manifest(self.kb),self.baseline)
    def test_bad_checksum_and_records(self):
        with self.assertRaises(ValueError):self.apply({'ships':{'base_sha256':self.baseline['ships'],'records':[]}},'0'*64)
        with self.assertRaises(ValueError):self.apply({'ships':{'base_sha256':self.baseline['ships'],'records':[None]}})
        self.assertEqual(manifest(self.kb),self.baseline)
    def test_cannot_empty(self):
        with self.assertRaises(ValueError):self.apply({k:{'base_sha256':v,'records':[]} for k,v in self.baseline.items()})
        self.assertEqual(manifest(self.kb),self.baseline)
    def test_new_category(self):
        self.apply({'new':{'base_sha256':hashlib.sha256(b'').hexdigest(),'records':[{'name':'New'}]}});self.assertIn('new',manifest(self.kb))
    def test_hotkey_disabled_and_match(self):
        hotkey=GlobalVoiceHotkey();self.assertFalse(hotkey.matches(WM_HOTKEY,HOTKEY_ID));hotkey.hwnd=1;self.assertTrue(hotkey.matches(WM_HOTKEY,HOTKEY_ID));self.assertFalse(hotkey.matches(0,HOTKEY_ID))
