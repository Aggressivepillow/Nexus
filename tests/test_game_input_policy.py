import unittest
from sc_copilot.game_input_policy import preview,background_allowed,policy

class GameInputPolicyTests(unittest.TestCase):
    def test_only_exact_commands(self):
        keys={'toggle landing gear':'N'}
        self.assertIn('no input sent',preview('Toggle landing gear.',keys))
        self.assertIsNone(preview('toggle landing gear then fire',keys))
        self.assertIn('No valid single key',preview('toggle landing gear',{'toggle landing gear':'N;N'}))
        self.assertFalse(background_allowed('/profile-clear',(),assisted=False))
        self.assertFalse(background_allowed('toggle landing gear',('uncertain',),assisted=False))
        self.assertFalse(background_allowed('toggle landing gear',(),assisted=True))
        self.assertTrue(background_allowed('toggle landing gear',(),assisted=False))
        self.assertTrue(background_allowed('Where is Area18?',(),assisted=False))
        self.assertIn('dry-run',policy())

    def test_key_profiles_and_reserved_keys(self):
        from sc_copilot.game_input_policy import canonical_key,validate_mappings,PHRASES
        self.assertEqual(len(PHRASES),30)
        self.assertEqual(canonical_key('shift+ctrl+n'),'CTRL+SHIFT+N')
        for key in ('Ctrl+Alt+F9','N;N','N+N','CTRL+CTRL+N','MOUSE1','CTRL+ALT'):
            self.assertEqual(canonical_key(key),'')
        self.assertEqual(validate_mappings({'toggle landing gear':'shift+n','unknown':'A'}),{'toggle landing gear':'SHIFT+N'})
        with self.assertRaises(ValueError):validate_mappings({'toggle landing gear':'N;N'},strict=True)
    def test_saved_mapping_is_inert_and_survives_restart(self):
        import tempfile
        from pathlib import Path
        from sc_copilot.settings import save,load
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'settings.json'
            save(path,{'voice_command_keys':{'toggle landing gear':'SHIFT+N'}})
            keys=load(path)['voice_command_keys']
            self.assertEqual(keys,{'toggle landing gear':'SHIFT+N'})
            self.assertIn('no input sent',preview('toggle landing gear',keys))
