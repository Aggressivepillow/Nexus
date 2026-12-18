import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from sc_copilot.core import Knowledge, Ollama, answer
from sc_copilot.intelligence import preferences
from sc_copilot.prompt_boundary import untrusted

class ResponsePathTests(unittest.TestCase):
    def test_social_replies_need_no_database(self):
        for question in ('Thanks!', 'Thank you Nexus.', 'Thank you Krypt_Stalker.', 'Hello!', 'Who are you?'):
            self.assertTrue(answer(question,None,None))

    def test_single_evidence_pass_and_player_context(self):
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'fixture.sqlite')
            for key,value in [('ship','Fixture'),('goal','Explore'),('gpu_adapter','luid_0x00000000_0x00000002'),('cpu_threads','8')]:
                preferences(kb,key,value)
            rows=[('ships','Fixture','sample content','fixture source','v1')]
            with patch.object(kb,'search',return_value=rows),patch.object(Ollama,'chat',return_value='ok [1]') as chat,patch('sc_copilot.prompt_boundary.untrusted',wraps=untrusted) as encode:
                result=answer('Thanks, explain shield mechanics',kb,Ollama())
            prompt=chat.call_args.args[0][-1]['content']
            self.assertIn('Explore',prompt)
            self.assertIn('sample content',prompt)
            self.assertNotIn('luid_',prompt)
            self.assertNotIn('cpu_threads',prompt)
            self.assertIn('fixture source',result)
            self.assertEqual(sum(isinstance(c.args[0],dict) and 'excerpt' in c.args[0] for c in encode.call_args_list),1)

    def test_offline_skips_serialization_and_generic_keeps_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'fixture.sqlite')
            with patch.object(kb,'search',return_value=[('ships','Fixture','some evidence','fixture source','v1')]):
                with patch('sc_copilot.prompt_boundary.untrusted',side_effect=AssertionError):
                    self.assertIn('some evidence',answer('Explain shield mechanics',kb,None))
                model=Mock()
                model.chat.return_value='ok [1]'
                self.assertIn('fixture source',answer('Explain shield mechanics',kb,model))
                self.assertIn('some evidence',model.chat.call_args.args[0][-1]['content'])
