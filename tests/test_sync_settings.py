import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.sync_settings import capture,load,save,validate
from sc_copilot.scheduled_refresh import AUTO


class SyncSettingsTests(unittest.TestCase):
    def test_roundtrip_preserves_config_not_authorization(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'presets.json'
            preset=capture(('ships,locations',AUTO,None,1234),1440,('Gold,Laranite',30,5678))
            save(path,preset)
            self.assertEqual(load(path),preset)
            self.assertEqual(preset['wiki']['automatic'],True)
            self.assertEqual(preset['market']['names'],['Gold','Laranite'])
            self.assertNotIn('1234',path.read_text())
            self.assertNotIn('5678',path.read_text())

    def test_catalog_rediscovery_and_one_shot_exclusion(self):
        with tempfile.TemporaryDirectory() as folder:
            target=str(Path(folder)/'proposal.json')
            preset=capture(('lifeforms','',target,100),0,(('Gold','Laranite'),15,200))
            self.assertIsNone(preset['wiki'])
            self.assertEqual(preset['market'],{'catalog':True,'names':[],'minutes':15})
            reviewed=capture(('lifeforms','',target,100),60,None)
            self.assertEqual(Path(reviewed['wiki']['path']),Path(target).resolve())
            self.assertFalse(reviewed['wiki']['automatic'])

    def test_invalid_presets_rejected_without_replacing_prior(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'preset.json'
            valid=capture(('ships','v1',None,100),60,None)
            save(path,valid)
            for wiki in ({**valid['wiki'],'minutes':True},{**valid['wiki'],'targets':'galactapedia_index'},{**valid['wiki'],'path':'bad.json'},{**valid['wiki'],'version':'unknown'}):
                with self.assertRaises(ValueError):save(path,{**valid,'wiki':wiki})
                self.assertEqual(load(path),valid)
            for market in ({'catalog':True,'names':['Gold'],'minutes':30},{'catalog':False,'names':['Gold','gold'],'minutes':30},{'catalog':False,'names':['Gold'],'minutes':1}):
                with self.assertRaises(ValueError):validate({**valid,'market':market})
            path.write_text('{"format":1,"format":1,"wiki":null,"market":null}')
            with self.assertRaises(ValueError):load(path)
