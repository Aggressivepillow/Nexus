import threading,unittest
from unittest.mock import patch
import urllib.error
from sc_copilot import ai_setup
from test_ollama_fake_server import FakeOllama,FakeServer,ADDRESS,port_free


@unittest.skipUnless(port_free(),'n/a on this platform: a real Ollama server already listens on 127.0.0.1:11434')
class AiSetupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=FakeServer(ADDRESS,FakeOllama)
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close()
    def setUp(self):FakeOllama.requests=[];FakeOllama.mode='ok';FakeOllama.models=['qwen2.5:3b']

    def test_ready_model(self):
        result=ai_setup.check('qwen2.5:3b')
        self.assertTrue(result.ready);self.assertEqual(result.version,'0.13.0');self.assertFalse(result.thinking)
        self.assertIn('Ready',result.report());self.assertIn('nomic-embed-text',result.report())

    def test_latest_tag_counts_as_installed(self):
        FakeOllama.models=['mistral:latest']
        self.assertTrue(ai_setup.check('mistral').model_installed)

    def test_missing_model_never_downloads_on_check(self):
        result=ai_setup.check('qwen2.5:7b')
        self.assertTrue(result.running);self.assertFalse(result.ready)
        self.assertIn('ollama pull qwen2.5:7b',result.report())
        self.assertFalse(any(path=='/api/pull' for path,_ in FakeOllama.requests))

    def test_reasoning_model_flagged(self):
        FakeOllama.models=['qwen3:4b']
        result=ai_setup.check('qwen3:4b')
        self.assertTrue(result.thinking);self.assertIn('reasoning model',result.report())

    def test_pull_reports_progress_then_success(self):
        seen=[]
        self.assertEqual(ai_setup.pull('qwen2.5:7b',threading.Event(),seen.append),'qwen2.5:7b downloaded.')
        self.assertTrue(any('50%' in s for s in seen))
        self.assertTrue(ai_setup.check('qwen2.5:7b').model_installed)

    def test_pull_error_and_cancel(self):
        FakeOllama.mode='pull-error'
        with self.assertRaisesRegex(ValueError,'could not download'):ai_setup.pull('qwen2.5:7b',threading.Event())
        stop=threading.Event();stop.set()
        self.assertIn('stopped',ai_setup.pull('qwen2.5:7b',stop))

    def test_test_reply(self):
        ok,message=ai_setup.test_reply('qwen2.5:3b')
        self.assertTrue(ok,message);self.assertIn('ready',message)
        body=[b for p,b in FakeOllama.requests if p=='/api/chat'][0]
        self.assertIs(body['think'],False);self.assertEqual(body['keep_alive'],'0')
        self.assertFalse(ai_setup.test_reply('missing:1b')[0])


class AiSetupOfflineTests(unittest.TestCase):
    def test_not_running(self):
        def refuse(*a,**k):raise urllib.error.URLError(ConnectionRefusedError(10061,'refused'))
        result=ai_setup.check('qwen2.5:3b',open_url=refuse)
        self.assertFalse(result.running);self.assertIn('Install Ollama',result.report())
        self.assertIn('Nothing is listening',result.report())

    def test_cloud_and_invalid_names_rejected(self):
        self.assertIn('Cloud',ai_setup.check('gpt-oss:120b-cloud').report())
        with self.assertRaises(ValueError):ai_setup.pull('bad name',threading.Event())


if __name__=='__main__':unittest.main()
