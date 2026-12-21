"""The resource guard shortens answers without making Ollama reload a model that is already loaded."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot import core
from sc_copilot.core import Knowledge, Ollama, answer, keep_seconds
from sc_copilot.intelligence import preferences

GIB = 1024**3


class Server:
    """Stands in for Ollama's HTTP opener; records the options of every chat request."""
    def __init__(self): self.sent = []
    def open(self, request, timeout):
        self.sent.append(json.loads(request.data))
        return io.BytesIO(json.dumps({'message': {'content': 'fixture answer'}, 'done': True}).encode())


class GuardReloadTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(); self.addCleanup(self.folder.cleanup)
        self.kb = Knowledge(Path(self.folder.name) / 'kb.sqlite'); self.server = Server()
        preferences(self.kb, 'adaptive', 'on'); preferences(self.kb, 'ai_gpu', 'shared')
        core._WARM.clear(); self.addCleanup(core._WARM.clear)
        for p in (patch('sc_copilot.core.urllib.request.build_opener', return_value=self.server),
                  patch('sc_copilot.resources.system_cpu', return_value=0)): p.start(); self.addCleanup(p.stop)

    def ask(self, memory, performance='quality'):
        with patch('sc_copilot.core.available_memory_bytes', return_value=memory):
            text = answer('Explain shields', self.kb, Ollama('qwen2.5:7b', performance))
        options = self.server.sent[-1]['options'] if self.server.sent else {}
        return text, options.get('num_ctx'), options.get('num_predict'), self.server.sent[-1]['keep_alive'] if self.server.sent else None

    def test_loaded_model_keeps_its_context_and_only_the_answer_gets_shorter(self):
        self.assertEqual(self.ask(32*GIB)[1:], (12288, 1000, '3m'))
        for memory, predict in ((5*GIB, 650), (3*GIB, 350)):
            text, *sent = self.ask(memory)
            self.assertEqual(sent, [12288, predict, '3m']); self.assertIn('does not reload', text)
        self.assertEqual(self.ask(32*GIB)[1:], (12288, 1000, '3m'))

    def test_model_that_is_not_loaded_starts_with_the_smaller_profile(self):
        text, *sent = self.ask(5*GIB)
        self.assertEqual(sent, [8192, 650, '1m']); self.assertNotIn('does not reload', text)
        self.assertEqual(self.ask(3*GIB, 'balanced')[1:], (8192, 350, '1m'))    # now loaded at 8192: kept
        model, (ctx, gpu, _) = next(iter(core._WARM.items())); core._WARM[model] = (ctx, gpu, 0)   # unloaded since
        self.assertEqual(self.ask(3*GIB, 'balanced')[1:], (4096, 350, '0'))
        self.assertEqual(self.ask(3*GIB, 'balanced')[1:], (4096, 350, '0'))     # keep_alive 0 never counts as loaded

    def test_hard_memory_floor_still_goes_offline(self):
        self.ask(32*GIB); count = len(self.server.sent)
        self.assertIn('quality → offline', self.ask(GIB)[0]); self.assertEqual(len(self.server.sent), count)

    def test_your_own_context_ceiling_counts_as_the_loaded_size(self):
        preferences(self.kb, 'context_cap', '8192')
        self.assertEqual(self.ask(32*GIB)[1], 8192)
        self.assertEqual(self.ask(3*GIB)[1:], (8192, 350, '3m'))

    def test_keep_seconds(self):
        self.assertEqual([keep_seconds(v) for v in ('0', '1m', '30m', '2h', '45s', '-1', None)], [0, 60, 1800, 7200, 45, 0, 0])


if __name__ == '__main__':
    unittest.main()
