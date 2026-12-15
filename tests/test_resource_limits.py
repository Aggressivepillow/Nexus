import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch,MagicMock
from sc_copilot.core import Knowledge,Ollama,answer
from sc_copilot.resource_limits import display_excerpt,MAX_MODEL_CHARS

class ResourceLimitTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.kb=Knowledge(Path(temp.name)/'kb.sqlite')

    def test_history_limit_preserves_existing_records(self):
        with patch('sc_copilot.resource_limits.MAX_HISTORY_ROWS',2):
            self.assertTrue(self.kb.remember('first','answer'))
            self.assertTrue(self.kb.remember('second','answer'))
            self.assertFalse(self.kb.remember('third','answer'))
            self.assertEqual(self.kb.history(),[('first','answer'),('second','answer')])
            self.kb.clear_history()
            self.assertTrue(self.kb.remember('new','answer'))

    def test_retention_limit_reported_to_user(self):
        self.kb.remember('first','answer')
        with patch('sc_copilot.resource_limits.MAX_HISTORY_ROWS',1):
            result=answer('Explain a hypothetical situation',self.kb,None)
        self.assertIn('Conversation retention limit reached',result)
        self.assertEqual(self.kb.history(),[('first','answer')])

    def test_model_output_limit(self):
        opener=MagicMock()
        response=opener.open.return_value.__enter__.return_value
        response.read.return_value=json.dumps({'message':{'content':'x'*(MAX_MODEL_CHARS+1)}}).encode()
        with patch('sc_copilot.core.urllib.request.build_opener',return_value=opener):
            with self.assertRaises(ValueError):
                Ollama().chat([{'role':'user','content':'question'}])

    def test_display_excerpt_bounded(self):
        result=display_excerpt('x'*500,100)
        self.assertEqual(len(result),100)
        self.assertIn('Display truncated',result)
        self.assertEqual(display_excerpt('normal'),'normal')
