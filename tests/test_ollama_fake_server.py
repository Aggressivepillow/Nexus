"""End-to-end chat against a fake Ollama server on the real loopback port.

Exercises the actual HTTP path (no proxy, no redirects, JSON and NDJSON
streaming) that the desktop uses, without needing Ollama installed.
"""
import json,socket,sys,tempfile,threading,unittest
import urllib.request
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge,Ollama,answer
from sc_copilot.intelligence import preferences

ADDRESS=('127.0.0.1',11434)


class FakeOllama(BaseHTTPRequestHandler):
    """Minimal /api/chat and /api/tags; records every request body."""
    requests=[];mode='ok';models=['qwen2.5:3b']
    def log_message(self,*args):pass
    def send_json(self,code,payload):
        raw=json.dumps(payload).encode()
        self.send_response(code);self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        if self.path=='/api/version':self.send_json(200,{'version':'0.13.0'});return
        if self.path=='/api/tags':self.send_json(200,{'models':[{'name':n,'size':2*1024**3} for n in self.models]})
        else:self.send_json(404,{'error':'not found'})
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        type(self).requests.append((self.path,body))
        if self.mode=='redirect':
            self.send_response(302);self.send_header('Location','http://example.com/');self.send_header('Content-Length','0');self.end_headers();return
        if self.path=='/api/pull':
            self.send_response(200);self.send_header('Content-Type','application/x-ndjson');self.end_headers()
            rows=[{'status':'pulling manifest'},{'status':'pulling abc','total':100,'completed':50},{'status':'pulling abc','total':100,'completed':100}]
            rows.append({'error':'pull model manifest: file does not exist'} if self.mode=='pull-error' else {'status':'success'})
            for row in rows:self.wfile.write(json.dumps(row).encode()+b'\n')
            if self.mode!='pull-error':type(self).models=self.models+[body['model']]
            return
        if body.get('model') not in self.models:
            self.send_json(404,{'error':f"model '{body.get('model')}' not found"});return
        if self.path=='/api/show':
            self.send_json(200,{'capabilities':['completion','thinking'] if 'qwen3' in body['model'] else ['completion']});return
        if self.mode=='thinking-only':
            self.send_json(200,{'model':body['model'],'message':{'role':'assistant','content':'','thinking':'Let me think...'},'done':True});return
        if self.mode=='think-tags':
            self.send_json(200,{'model':body['model'],'message':{'role':'assistant','content':'<think>hmm</think>\nGladius has no cargo grid [1].'},'done':True});return
        reply='Gladius has no cargo grid [1].'
        if body.get('stream'):
            self.send_response(200);self.send_header('Content-Type','application/x-ndjson');self.end_headers()
            for i,part in enumerate((reply[:10],reply[10:])):
                self.wfile.write(json.dumps({'model':body['model'],'message':{'role':'assistant','content':part},'done':False}).encode()+b'\n')
            self.wfile.write(json.dumps({'model':body['model'],'message':{'role':'assistant','content':''},'done':True,
                                         'eval_count':12,'eval_duration':120000000,'prompt_eval_count':300,'prompt_eval_duration':50000000}).encode()+b'\n')
            return
        self.send_json(200,{'model':body['model'],'message':{'role':'assistant','content':reply},'done':True,'eval_count':12,'eval_duration':120000000})


class FakeServer(ThreadingHTTPServer):
    # Reuse a port left in TIME_WAIT by an earlier run on Linux. Not on Windows, where SO_REUSEADDR could
    # bind over a running Ollama.
    allow_reuse_address=sys.platform!='win32'
    daemon_threads=True


def port_free():
    """True when nothing is listening on the Ollama port (so a real Ollama is never shadowed)."""
    with socket.socket() as s:
        s.settimeout(1)
        try:s.connect(ADDRESS)
        except OSError:return True
        return False


@unittest.skipUnless(port_free(),'n/a on this platform: a real Ollama server already listens on 127.0.0.1:11434')
class FakeOllamaServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=FakeServer(ADDRESS,FakeOllama)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close()
    def setUp(self):
        FakeOllama.requests=[];FakeOllama.mode='ok';FakeOllama.models=['qwen2.5:3b']
        self.temp=tempfile.TemporaryDirectory();p=Path(self.temp.name)
        self.kb=Knowledge(p/'kb.sqlite')
        (p/'data.json').write_text(json.dumps({'ships':[{'name':'Gladius','cargo_capacity':0,'version':'test'}]}))
        self.kb.ingest(p/'data.json')
    def tearDown(self):self.temp.cleanup()

    def chat_body(self):
        chats=[body for path,body in FakeOllama.requests if path=='/api/chat']
        self.assertEqual(len(chats),1);return chats[0]

    def test_default_model_answers_with_retrieved_evidence_and_telemetry(self):
        result=answer('Explain Gladius cargo',self.kb,Ollama(),'Ship: Gladius\nShields 80%')
        self.assertIn('Gladius has no cargo grid [1].',result)
        self.assertIn('Retrieved sources:',result)
        body=self.chat_body()
        self.assertEqual(body['model'],'qwen2.5:3b');self.assertFalse(body['stream'])
        self.assertEqual(body['options']['num_ctx'],4096);self.assertEqual(body['options']['num_predict'],350)
        self.assertEqual(body['keep_alive'],'30m')   # AI on its own GPU by default: model stays loaded
        system,user=body['messages']
        self.assertEqual(system['role'],'system');self.assertIn('Nexus',system['content'])
        self.assertIn('Gladius',user['content']);self.assertIn('Shields 80%',user['content'])

    def test_streaming_path_used_by_desktop(self):
        seen=[]
        result=answer('Explain Gladius cargo',self.kb,Ollama(),cancel=threading.Event(),progress=seen.append)
        self.assertIn('Gladius has no cargo grid [1].',result);self.assertTrue(seen)
        self.assertTrue(self.chat_body()['stream'])

    def test_balanced_profile_budget(self):
        answer('Explain Gladius cargo',self.kb,Ollama('qwen2.5:3b','balanced'))
        options=self.chat_body()['options']
        self.assertEqual((options['num_ctx'],options['num_predict']),(8192,650))

    def test_missing_model_gives_pull_instruction_and_offline_results(self):
        result=answer('Explain Gladius cargo',self.kb,Ollama('qwen2.5:7b'))
        self.assertIn('ollama pull qwen2.5:7b',result);self.assertIn('Offline search results',result)
        self.assertIn('Gladius',result)

    def test_redirects_are_not_followed(self):
        FakeOllama.mode='redirect'
        result=answer('Explain Gladius cargo',self.kb,Ollama())
        self.assertIn('Offline search results',result)
        self.assertEqual(len(FakeOllama.requests),1)

    def test_offline_mode_never_calls_server(self):
        preferences(self.kb,'performance','offline')
        self.assertIn('Knowledge-only mode',answer('Explain Gladius cargo',self.kb,Ollama()))
        self.assertEqual(FakeOllama.requests,[])

    def test_installed_inventory_and_readiness(self):
        from sc_copilot.model_policy import selectable_models
        from sc_copilot.acquisition import model_readiness
        FakeOllama.models=['qwen2.5:3b','gpt-oss:120b-cloud']
        self.assertEqual(selectable_models(),['qwen2.5:3b'])
        self.assertIn('installed',model_readiness('qwen2.5:3b'))
        self.assertIn('ollama pull qwen2.5:7b',model_readiness('qwen2.5:7b'))

    def test_sends_think_false_so_reasoning_models_answer(self):
        answer('Explain Gladius cargo',self.kb,Ollama())
        self.assertIs(self.chat_body()['think'],False)

    def test_reasoning_model_that_only_thinks_gets_clear_message(self):
        FakeOllama.mode='thinking-only'
        result=answer('Explain Gladius cargo',self.kb,Ollama())
        self.assertIn('reasoning model',result);self.assertIn('Offline search results',result)

    def test_leaked_think_tags_are_removed(self):
        FakeOllama.mode='think-tags'
        result=answer('Explain Gladius cargo',self.kb,Ollama())
        self.assertNotIn('<think>',result);self.assertIn('Gladius has no cargo grid [1].',result)

    def test_ignores_system_proxy(self):
        with patch.dict('os.environ',{'HTTP_PROXY':'http://10.255.255.1:9','http_proxy':'http://10.255.255.1:9'}):
            self.assertIn('Gladius has no cargo grid [1].',answer('Explain Gladius cargo',self.kb,Ollama()))


class OllamaNotRunningTests(unittest.TestCase):
    def test_connection_refused_message(self):
        import urllib.error
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'kb.sqlite')
            with patch.object(Ollama,'chat',side_effect=urllib.error.URLError(ConnectionRefusedError(10061,'refused'))):
                result=answer('Explain shield mechanics',kb,Ollama())
        self.assertIn('Ollama is not running',result);self.assertIn('Offline search results',result)


if __name__=='__main__':unittest.main()
