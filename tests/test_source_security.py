import tempfile
import unittest
from pathlib import Path
from scripts.source_security import findings
from sc_copilot.settings import load,DEFAULTS


class SourceSecurityTests(unittest.TestCase):
    def test_detects_direct_and_import_aliased_calls(self):
        code="import subprocess as sp\nfrom pickle import loads as deserialize\nimport requests\nsp.run('x', shell=True)\ndeserialize(b'x')\neval('x')\nrequests.get('https://example.com', verify=False)\n"
        self.assertEqual([line for line,_ in findings(code)],[4,5,6,7])

    def test_safe_process_and_qt_exec_not_flagged(self):
        code="import subprocess as sp\nsp.run(['program','argument'], shell=False)\napp.exec()\n"
        self.assertEqual(findings(code),[])

    def test_settings_duplicate_and_nonfinite_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'desktop-settings.json'
            for raw in ('{"volume":42,"volume":50,"speak_replies":true}','{"volume":NaN,"speak_replies":true}'):
                p.write_text(raw,encoding='utf-8')
                self.assertEqual(load(p),DEFAULTS)

    def test_direct_peer_and_game_transport_rejected(self):
        source='import socket as net\nimport grpc\nnet.create_connection(("127.0.0.1",2942))\nnet.socket()\ngrpc.insecure_channel("127.0.0.1:2942")\n'
        self.assertEqual([line for line,_ in findings(source)],[3,4,5])

    def test_sign_in_listener_exception_is_narrow(self):
        ok="from http.server import ThreadingHTTPServer\nLOOPBACK='127.0.0.1'\nclass L(ThreadingHTTPServer):pass\nL((LOOPBACK,0),None)\n"
        module='sc_copilot/chatgpt_signin.py'
        self.assertEqual(findings(ok,module),[])
        self.assertEqual([l for l,_ in findings(ok,'sc_copilot/other.py')],[3])
        self.assertEqual([l for l,_ in findings(ok.replace('127.0.0.1','0.0.0.0'),module)],[4])
        self.assertEqual([l for l,_ in findings(ok.replace('L((LOOPBACK',"L((''"),module)],[4])
        self.assertEqual([l for l,_ in findings(ok+"LOOPBACK=''\n",module)],[4])
        self.assertEqual([l for l,_ in findings(ok+'ThreadingHTTPServer((LOOPBACK,0),None)\n',module)],[5])

    def test_official_telemetry_exception_is_narrow(self):
        ok='import grpc\nTARGET=\'127.0.0.1:2942\'\ngrpc.insecure_channel(TARGET)\n'
        module='sc_copilot/official_telemetry.py'
        self.assertEqual(findings(ok,module),[])
        self.assertEqual([l for l,_ in findings(ok,'sc_copilot/other.py')],[3])
        self.assertEqual([l for l,_ in findings(ok)],[3])
        self.assertEqual([l for l,_ in findings(ok.replace('127.0.0.1','0.0.0.0'),module)],[3])
        self.assertEqual([l for l,_ in findings(ok+'TARGET=\'x\'\n',module)],[3])
        self.assertEqual([l for l,_ in findings('import grpc\ngrpc.insecure_channel(\'127.0.0.1:2942\')\n',module)],[2])
        self.assertEqual([l for l,_ in findings(ok+'grpc.server(None)\ngrpc.secure_channel(TARGET,None)\n',module)],[4,5])
