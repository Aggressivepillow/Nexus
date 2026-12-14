import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.settings_recovery import export,recover
from sc_copilot.settings import save,load
from sc_copilot.voice_review import auto_allowed
from sc_copilot.scenario_templates import example


class PortableRecoveryTests(unittest.TestCase):
    def test_portable_roundtrip_excludes_paths_and_audio(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'settings.json';backup=root/'portable.json';dest=root/'recovered.json'
            save(source,{'model':'qwen2.5:3b','volume':42,'piper_executable':'private.exe','whisper_path':'private','speak_replies':True})
            before=source.read_bytes()
            digest=hashlib.sha256(before).hexdigest()
            report=export(source,backup)
            checksum=hashlib.sha256(backup.read_bytes()).hexdigest()
            self.assertIn(checksum,report)
            self.assertNotIn('private',backup.read_text())
            recover(backup,checksum,dest,protected=source)
            self.assertEqual(load(dest)['volume'],42)
            self.assertFalse(load(dest)['speak_replies'])
            self.assertEqual(load(dest)['piper_executable'],'')
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),digest)

    def test_recovery_rejects_wrong_digest_and_active_path(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'settings.json';backup=root/'portable.json';dest=root/'recovered.json'
            save(source,{});export(source,backup)
            digest=hashlib.sha256(backup.read_bytes()).hexdigest()
            with self.assertRaises(ValueError):recover(backup,'0'*64,dest)
            with self.assertRaises(ValueError):recover(backup,digest,source,protected=source)
            self.assertFalse(dest.exists())

    def test_recovery_rejects_injected_fields_even_with_matching_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/'portable.json';dest=root/'recovered.json'
            source.write_text(json.dumps({'format':'sc-copilot-portable-settings-v1','settings':{'model':'qwen2.5:3b','rate':0,'volume':80,'overlay_opacity':100,'piper_executable':'evil.exe'}}))
            digest=hashlib.sha256(source.read_bytes()).hexdigest()
            with self.assertRaises(ValueError):recover(source,digest,dest)
            self.assertFalse(dest.exists())

    def test_voice_auto_submission_policy(self):
        kwargs={'armed':True,'visible':True,'busy':False}
        self.assertTrue(auto_allowed('Show my expeditions','',**kwargs))
        for text,existing in [('Show my expeditions','draft'),(' /profile-clear',''),('Explore ON',''),('explore off',''),('hello\nworld',''),('x'*2001,'')]:
            self.assertFalse(auto_allowed(text,existing,**kwargs))
        for flag,value in [('armed',False),('visible',False),('busy',True)]:
            self.assertFalse(auto_allowed('Show my expeditions','',**{**kwargs,flag:value}))

    def test_new_synthetic_templates_exercise_real_validators(self):
        from sc_copilot.ccu_chain import plan
        from sc_copilot.practice_compare import review as practice
        from sc_copilot.cargo_risk import review as cargo
        from sc_copilot.condition_planner import repair_plan
        from sc_copilot.expedition_risk import review as risk
        self.assertIn('No confirmed',plan(json.loads(example('/ccu-chain'))))
        self.assertIn('paired practice',practice(json.loads(example('/practice-compare'))))
        self.assertIn('no purchase',cargo(json.loads(example('/cargo-risk'))))
        r=json.loads(example('/repair-material-plan'))
        self.assertIsInstance(repair_plan(r['scenario'],stock=r['stock'],demands=r['demands']),dict)
        self.assertIn('1/2 cases feasible',risk(json.loads(example('/expedition-contingencies'))))
