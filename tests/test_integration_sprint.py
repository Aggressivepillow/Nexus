import tempfile,unittest,threading,socket,time
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.desktop_tools import backup,restore,dashboard
from sc_copilot.release import sha256_file
from sc_copilot.crew_secure import generate_key
from sc_copilot.crew_peer import identity,packet,accept,boards,address,receive,send,read_exact
from sc_copilot.awareness import LogMonitor
from sc_copilot.telemetry_provider import Observation,ReplayProvider,describe
from sc_copilot.operations import manual_plan
from sc_copilot.completion import mission_board

class IntegrationSprint(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.kb=Knowledge(self.root/'db.sqlite')
    def test_backup_restore(self):
        self.kb.remember('q','a');p=self.root/'copy.sqlite';backup(self.kb,p);digest=sha256_file(p)
        with self.assertRaises(ValueError):backup(self.kb,p)
        self.kb.remember('q2','a2')
        with self.assertRaises(ValueError):restore(self.kb,p,'0'*64)
        self.assertEqual(len(self.kb.history()),2)
        restore(self.kb,p,digest);self.assertEqual(self.kb.history(),[('q','a')]);self.assertEqual(len(list(self.root.glob('pre-restore-*.sqlite'))),1)
    def test_bad_backup(self):
        p=self.root/'bad.sqlite';p.write_bytes(b'bad')
        with self.assertRaises(Exception):restore(self.kb,p,sha256_file(p))
        self.assertEqual(self.kb.history(),[])
    def test_dashboards(self):
        mission_board(self.kb,'/mission-add',['Demo','100','30','Faction'])
        self.assertEqual(dashboard(self.kb,'Missions')[1][0][1],'Demo')
        for section in ('Engineering','Pledges','Knowledge','Fleet'):self.assertEqual(dashboard(self.kb,section)[1],[])
        with self.kb.connect() as db:db.execute("INSERT INTO hangar(name,location) VALUES ('Gladius','Hangar')")
        self.assertEqual(dashboard(self.kb,'Fleet')[1],[('Ship','Gladius','Hangar')])
    def test_individual_identity(self):
        private,public=identity();other,other_public=identity();key=generate_key();manual_plan(self.kb,'/crew-set',['Pilot','Pilot One']);token=packet(self.kb,private,key,'Sender')
        with self.assertRaises(ValueError):accept(self.kb,token,key,other_public)
        with self.assertRaises(ValueError):accept(self.kb,token,generate_key(),public)
        self.assertIn('Sender',accept(self.kb,token,key,public));self.assertIn('Pilot One',boards(self.kb))
        with self.assertRaises(ValueError):accept(self.kb,token,key,public)
    def test_peer_addresses(self):
        self.assertEqual(address('127.0.0.1'),'127.0.0.1');self.assertEqual(address('192.168.1.2'),'192.168.1.2')
        for host in ('0.0.0.0','8.8.8.8','localhost'):
            with self.assertRaises(ValueError):address(host)
    def test_loopback_transfer(self):
        private,public=identity();key=generate_key();token=packet(self.kb,private,key,'Peer')
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        result=[]
        def run():
            try:result.append(receive(self.kb,'127.0.0.1',key,public,port,2))
            except Exception as e:result.append(e)
        thread=threading.Thread(target=run);thread.start()
        for _ in range(30):
            try:send('127.0.0.1',token,port);break
            except ConnectionRefusedError:time.sleep(.02)
        thread.join(4);self.assertFalse(thread.is_alive());self.assertIn('Peer',str(result[0]));self.assertIn('Peer',boards(self.kb))
    def test_truncated_frame(self):
        a,b=socket.socketpair()
        with a,b:
            b.sendall(b'x');b.shutdown(socket.SHUT_WR)
            with self.assertRaises(ValueError):read_exact(a,4,time.monotonic()+1)
    def test_session_lifecycle(self):
        p=self.root/'Game.log';p.write_text('<2026-12-13T10:00:00Z> [CIG-net] account_login Success\n');mon=LogMonitor(p);self.assertEqual(mon.poll(),[]);self.assertIn('last session marker: login',mon.summary())
        with p.open('a') as f:f.write('<2026-12-13T10:01:00Z> <Remote Disconnect> cause=30000\n')
        mon.poll();self.assertIn('last session marker: disconnect',mon.summary());p.unlink();mon.poll();self.assertIn('last session marker: unknown',mon.summary())
    def test_provider_boundary(self):
        values={'fuel_pct':50};frame=Observation('synthetic',values,0);values['fuel_pct']=99
        p=ReplayProvider([frame]);self.assertIn('fuel_pct: 50',describe(p.poll()));self.assertIn('unavailable',describe(p.poll()))
        with self.assertRaises(ValueError):Observation('test',{'fuel_pct':101},0)
        with self.assertRaises(ValueError):Observation('test',{},0,'live')
