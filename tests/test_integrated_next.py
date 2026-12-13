import hashlib,json,socket,tempfile,threading,time,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.intelligence import preferences,clear_preferences
from sc_copilot.delta import fingerprint,preview_delta,apply_delta,generate_delta
from sc_copilot.crew_peer import identity,receipt,verify_receipt,packet,send,receive
from sc_copilot.crew_secure import generate_key
from sc_copilot.release import export_diagnostics
from sc_copilot.settings import validate
from sc_copilot.telemetry_provider import replay_json

class IntegrationNextTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.kb=Knowledge(self.root/'db.sqlite')
        with self.kb.connect() as db:
            for name,uid,version in [('Gladius','a','v1'),('Gladius','b','v1'),('Gladius','c','v2'),('Gladius Valiant','d','v1')]:
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships',name,json.dumps({'name':name,'uuid':uid,'version':version}),'fixture',version))
    def test_exact_entity(self):
        result=command(self.kb,'/entity-lookup ships | v1 | Gladius')
        self.assertIn('Ambiguous',result);self.assertIn('UUID: a',result);self.assertNotIn('UUID: c',result)
        result=command(self.kb,'/entity-lookup ships | v1 | uuid:b');self.assertIn('1 matching',result);self.assertNotIn('Ambiguous',result)
        self.assertIn('No exact',command(self.kb,'/entity-lookup ships | v1 | uuid:c'))
        self.assertIn('explicit recorded version',command(self.kb,'/entity-lookup ships | unknown | Gladius').lower())
    def test_context_preserves_global_preferences(self):
        preferences(self.kb,'ship','Gladius');preferences(self.kb,'role','pilot');preferences(self.kb,'performance','offline')
        command(self.kb,'/context-save Combat');self.assertIn('already exists',command(self.kb,'/context-save combat'))
        preferences(self.kb,'ship','C1');preferences(self.kb,'goal','Trade');preferences(self.kb,'tools','on');self.kb.remember('q','a')
        self.assertIn('Loaded',command(self.kb,'/context-load combat'));p=preferences(self.kb)
        self.assertEqual(p,{'ship':'Gladius','role':'pilot','performance':'offline','tools':'on'});self.assertEqual(self.kb.history(),[('q','a')])
        clear_preferences(self.kb);self.assertIn('None',command(self.kb,'/context-list'))
    def test_delta_preview_and_recheck(self):
        with self.kb.connect() as db:base=fingerprint(db,'ships')
        path=self.root/'delta.json';raw=json.dumps({'format':'sc-copilot-category-delta-v1','categories':{'ships':{'base_sha256':base,'records':[{'name':'C1'}]}}}).encode();path.write_bytes(raw);h=hashlib.sha256(raw).hexdigest()
        self.assertIn('4 existing → 1',preview_delta(self.kb,path,h));self.assertIn('baseline matches',preview_delta(self.kb,path,h))
        self.assertEqual(apply_delta(self.kb,path,h),1);self.assertIn('MISMATCH',preview_delta(self.kb,path,h))
        with self.assertRaisesRegex(ValueError,'Baseline mismatch'):apply_delta(self.kb,path,h)
    def test_delta_strict_and_exclusive_output(self):
        path=self.root/'duplicate.json';raw=b'{"format":"invalid","format":"sc-copilot-category-delta-v1","categories":{}}';path.write_bytes(raw)
        with self.assertRaisesRegex(ValueError,'Duplicate'):preview_delta(self.kb,path,hashlib.sha256(raw).hexdigest())
        other=Knowledge(self.root/'other.sqlite')
        with other.connect() as db:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','C1','{}','fixture','v1'))
        with self.assertRaises(FileExistsError):generate_delta(self.kb,other,path)
        self.assertEqual(path.read_bytes(),raw)
    def test_receipt_binding(self):
        private,public=identity();_,wrong=identity();sig=receipt(b'one',private);verify_receipt(b'one',sig,public)
        for payload,key in [(b'two',public),(b'one',wrong)]:
            with self.assertRaisesRegex(ValueError,'signature invalid'):verify_receipt(payload,sig,key)
    def test_receipt_loopback(self):
        sp,sk=identity();rp,rk=identity();group=generate_key();token=packet(self.kb,sp,group,'Pilot');other=Knowledge(self.root/'receiver.sqlite');results=[];errors=[]
        with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        def worker():
            try:results.append(receive(other,'127.0.0.1',group,sk,port=port,timeout=3,receiver_private=rp))
            except Exception as exc:errors.append(exc)
        th=threading.Thread(target=worker);th.start()
        try:
            for attempt in range(30):
                try:out=send('127.0.0.1',token,port=port,receiver_public=rk);break
                except ConnectionRefusedError:time.sleep(.03)
            else:self.fail('Receiver did not start')
        finally:th.join(5)
        self.assertFalse(errors);self.assertIn('Signed receipt verified',out);self.assertIn('Signed receipt transmitted',results[0]);self.assertFalse(th.is_alive())
    def test_diagnostic_export_exclusive(self):
        path=self.root/'diag.json';self.kb.remember('private-question','private-answer');export_diagnostics(self.kb,path);before=path.read_bytes();self.assertNotIn(b'private-question',before)
        with self.assertRaises(FileExistsError):export_diagnostics(self.kb,path)
        self.assertEqual(before,path.read_bytes())
    def test_replay_endpoint_missing(self):
        path=self.root/'replay.json';path.write_text(json.dumps({'format':'sc-copilot-replay-v1','source':'fixture','frames':[{'observed':1,'values':{'shield_pct':90}},{'observed':11,'values':{'shield_pct':60,'fuel_pct':80}}]}))
        out=replay_json(path);self.assertIn('10 seconds',out);self.assertIn('change: -30',out);self.assertEqual(out.count('Recorded endpoint change'),1)
        self.assertEqual(validate({'overlay_opacity':20})['overlay_opacity'],100);self.assertEqual(validate({'overlay_opacity':70})['overlay_opacity'],70)

    def test_process_memory_report(self):
        from sc_copilot.desktop_tools import process_memory_bytes
        import sys
        value=process_memory_bytes()
        if sys.platform in ('win32','linux'):self.assertIsNotNone(value);self.assertGreater(value,0)
        else:self.assertTrue(value is None or value>0)
