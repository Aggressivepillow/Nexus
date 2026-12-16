import tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from sc_copilot.core import Knowledge,answer
from sc_copilot.conversation_intent import introduction

class ConversationIntentTests(unittest.TestCase):
    def test_introduction_without_retrieval_or_history(self):
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'kb.sqlite')
            kb.remember('largest missile','old unrelated answer')
            provider=Mock()
            with patch.object(kb,'search',side_effect=AssertionError('Unexpected retrieval')),patch.object(kb,'recent_context',side_effect=AssertionError('Unexpected history')):
                result=answer('hello, introduce yourself and explain what you can help me with',kb,provider)
                self.assertIn('Krypt_Stalker',result)
                self.assertNotIn('missile',result)
                self.assertNotIn('Retrieved sources',result)
                for text in ('please introduce yourself and tell me your capabilities','What are your capabilities?','Describe your capabilities','Who are you and what can you do?','Introduce yourself and list your features'):
                    result=answer(text,kb,provider)
                    self.assertIn('Krypt_Stalker',result)
                    self.assertNotIn('Retrieved sources',result)
                self.assertIn('Hello',answer('Hello!',kb,None))
            provider.chat.assert_not_called()

    def test_game_questions_are_not_swallowed(self):
        for text in ('Hello, what missile can I use?','Who are you fighting in Pyro?','What can you do with a Prospector?','Introduce yourself and compare the Gladius and Arrow','/ship Gladius'):
            self.assertIsNone(introduction(text))
