import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge,Ollama,answer
from sc_copilot.intelligence import preferences
from sc_copilot.sprint import model_evidence


class AdvisorBudgetTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.kb=Knowledge(Path(temp.name)/'kb.sqlite')

    def test_refinement_distinct_calls_and_independent_blocks(self):
        class Fake(Ollama):
            def __init__(self):
                super().__init__(performance='deep');self.calls=[]
            def chat(self,messages):
                self.calls.append(messages)
                return ('{"calls":[{"tool":"ship","args":["Example"]}]}' if len(self.calls)==1
                        else '{"calls":[{"tool":"ship","args":["Example"]},{"tool":"loadout","args":["Example"]},{"tool":"resources","args":["Example"]}]}')
        p=Fake()
        with patch('sc_copilot.gameplay.command',return_value='Fixture result') as advisor:
            blocks=model_evidence(self.kb,p,'Review example ship',refine=True,return_blocks=True)
        self.assertEqual(len(p.calls),2)
        self.assertEqual([c.args[1] for c in advisor.call_args_list],['/ship Example','/loadout Example','/resources Example'])
        self.assertEqual(len(blocks),3)
        self.assertEqual(p.calls[-1][-1]['content'],'Review example ship')
        self.assertIn('Previous advisor outputs',str(p.calls[-1]))

    def test_optional_context_does_not_displace_request(self):
        class Fake(Ollama):
            def __init__(self):
                super().__init__(performance='light');self.calls=[]
            def chat(self,messages):
                self.calls.append(messages)
                return '{"calls":[]}'
        p=Fake()
        self.assertEqual(model_evidence(self.kb,p,'Explain the ship',context='界'*800,return_blocks=True),[])
        self.assertEqual(len(p.calls),1)
        self.assertEqual(p.calls[0][-1]['content'],'Explain the ship')
        self.assertNotIn('Recent question context',str(p.calls[0]))

    def test_refinement_skipped_when_previous_output_does_not_fit(self):
        class Fake(Ollama):
            def __init__(self):
                super().__init__(performance='light');self.calls=[]
            def chat(self,messages):
                self.calls.append(messages);return '{"calls":[{"tool":"ship","args":["Example"]}]}'
        p=Fake()
        with patch('sc_copilot.gameplay.command',return_value='界'*1400):
            self.assertEqual(len(model_evidence(self.kb,p,'Explain ship',refine=True,return_blocks=True)),1)
        self.assertEqual(len(p.calls),1)

    def test_final_prompt_can_keep_short_advisor_after_large_one(self):
        class Fake(Ollama):
            def __init__(self):
                super().__init__(performance='light');self.messages=[]
            def chat(self,messages):
                self.messages=messages;return 'Fixture answer'
        preferences(self.kb,'tools','on');preferences(self.kb,'ai_gpu','shared')   # shared: provider isn't copied, so Fake sees the messages
        p=Fake()
        with patch('sc_copilot.sprint.model_evidence',return_value=['/ship Example\n'+'界'*1400,'/resources Example\nshort result']):
            result=answer('Explain a hypothetical ship scenario',self.kb,p)
        self.assertIn('short result',str(p.messages))
        self.assertNotIn('界'*10,str(p.messages))
        self.assertIn('optional evidence/history section',result)

    def test_gpu_confirmation_requires_valid_selection_and_clears_on_change(self):
        with self.assertRaises(ValueError):preferences(self.kb,'gpu_bound','on')
        a='luid_0x00000000_0x00000001';b='luid_0x00000000_0x00000002'
        preferences(self.kb,'gpu_adapter',a)
        self.assertEqual(preferences(self.kb,'gpu_bound','on')['gpu_bound'],'on')
        self.assertNotIn('gpu_bound',preferences(self.kb,'gpu_adapter',b))
        preferences(self.kb,'gpu_bound','on')
        self.assertNotIn('gpu_bound',preferences(self.kb,'gpu_adapter',''))
        with self.assertRaises(ValueError):preferences(self.kb,'gpu_bound','on')
