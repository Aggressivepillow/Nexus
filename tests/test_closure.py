import tempfile,unittest
from pathlib import Path
from unittest.mock import MagicMock,patch
from sc_copilot.core import Knowledge,Ollama
from sc_copilot.setup import readiness
from sc_copilot.completion import mission_board,mission_transitions
from sc_copilot.release import VERSION

class ClosureTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.kb=Knowledge(self.root/'kb.sqlite')
    def test_setup_offline_no_network(self):
        with patch('urllib.request.urlopen',side_effect=AssertionError('no network')):
            rows=dict(readiness(self.kb,'qwen2.5:3b','offline','',False))
        self.assertIn('Import',rows['Knowledge']);self.assertIn('Offline',rows['AI mode']);self.assertIn('Disabled',rows['Game monitoring (optional)'])
    def test_setup_local_files(self):
        self.assertIn('Invalid',dict(readiness(self.kb,'bad model','light','',False))['AI mode'])
        for name in ('model.bin','config.json','tokenizer.json','preprocessor_config.json'):(self.root/name).write_bytes(b'fixture')
        self.assertIn('not tested',dict(readiness(self.kb,'test','light',str(self.root),False))['Whisper (optional)'])
    def test_mission_transitions(self):
        self.assertEqual(mission_transitions('planned'),('active','cancelled'));self.assertEqual(mission_transitions('completed'),())
        mission_board(self.kb,'/mission-add',['Test','100','10','Faction']);mission_board(self.kb,'/mission-state',['1','active']);mission_board(self.kb,'/mission-state',['1','completed'])
        with self.assertRaises(ValueError):mission_board(self.kb,'/mission-state',['1','failed'])
        self.assertIn('completed: 1',mission_board(self.kb,'/progress',[]))
    def test_ollama_content_validation(self):
        response=MagicMock();response.__enter__.return_value=response;opener=MagicMock();opener.open.return_value=response
        with patch('sc_copilot.core.urllib.request.build_opener',return_value=opener):
            for raw in (b'{"message":{}}',b'{"message":{"content":[]}}',b'{"message":{"content":" "}}'):
                response.read.return_value=raw
                with self.assertRaises(ValueError):Ollama().chat([])
    def test_release_version_consistency(self):
        repo=Path(__file__).resolve().parents[1]
        self.assertIn('#define AppVersion "'+VERSION+'"',(repo/'installer/SC-CoPilot.iss').read_text())
        self.assertIn('"Dashboards"',(repo/'launch.py').read_text());self.assertNotIn('tabs.count()==5',(repo/'launch.py').read_text())
        self.assertIn('build-info.json',(repo/'.github/workflows/windows.yml').read_text())
