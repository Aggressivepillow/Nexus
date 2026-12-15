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
