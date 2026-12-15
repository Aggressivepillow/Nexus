import hashlib, io, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge
from sc_copilot.delta import apply_delta, manifest
from sc_copilot.provider_details import fetch_detail, export_details, detail_coverage, coverage_text, probe_providers
from sc_copilot.crew_peer import boards

class Opener:
    def __init__(self, rows): self.rows=iter(rows); self.urls=[]
    def open(self, request, timeout):
        self.urls.append(request.full_url)
        return io.BytesIO(json.dumps(next(self.rows)).encode())

class ProviderDetailsTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.root=Path(t.name)
        self.kb=Knowledge(self.root/'test.sqlite')
        path=self.root/'base.json'; path.write_text(json.dumps({'galactapedia':[{'id':'1','title':'Original','body':'rich original'}], 'galactapedia_index':[{'id':'1','title':'A'},{'id':'2','title':'B'}], 'commodities_index':[{'uuid':'x','name':'Gold','requested_version':'v1'},{'uuid':'y','name':'Silver','requested_version':'v2'}]})); self.kb.ingest(path)
    def apply(self,path): apply_delta(self.kb,path,hashlib.sha256(path.read_bytes()).hexdigest())
    def test_archive_merge_and_coverage(self):
        before=manifest(self.kb); p=self.root/'one.json'
        export_details(self.kb,'galactapedia_details',['1'],'',p,opener=Opener([{'data':{'id':'1','title':'A','text':'body'}}]),pause=0)
        self.assertEqual(manifest(self.kb),before); self.apply(p)
        self.assertEqual(detail_coverage(self.kb,'galactapedia_details')['next_ids'],['2'])
        p=self.root/'two.json'; export_details(self.kb,'galactapedia_details',['2'],'',p,opener=Opener([{'data':{'id':'2','title':'B'}}]),pause=0);self.apply(p)
        self.assertIn('2/2',coverage_text(self.kb,'galactapedia_details')); self.assertEqual(manifest(self.kb)['galactapedia'],before['galactapedia'])
    def test_version_scope(self):
        p=self.root/'v.json'; o=Opener([{'data':{'uuid':'x','name':'Gold'}}]);export_details(self.kb,'commodities_details',['x'],'v1',p,opener=o,pause=0);self.apply(p)
        self.assertIn('version=v1',o.urls[0]); self.assertEqual(detail_coverage(self.kb,'commodities_details','v1')['covered'],1);self.assertEqual(detail_coverage(self.kb,'commodities_details','v2')['covered'],0)
        row=json.loads(p.read_text())['categories']['commodities_details']['records'][0];self.assertNotIn('version',row)
    def test_fail_closed(self):
        for ident,record in [('x',{'uuid':'y','name':'Gold'}),('x',{'uuid':'x','name':'Gold','version':'wrong'})]:
            with self.assertRaises(ValueError):fetch_detail('commodities_details',ident,'v1',opener=Opener([{'data':record}]))
        o=Opener([]);p=self.root/'bad.json'
        with self.assertRaises(ValueError):export_details(self.kb,'galactapedia_details',['1','https://bad.invalid'],'',p,opener=o,pause=0)
        self.assertEqual(o.urls,[]);self.assertFalse(p.exists())
    def test_probe_status(self):
        good={'commodity_name':'Gold','terminal_name':'T','game_version':'v','price_buy':1}
        self.assertIn('1 matching versioned quotes',probe_providers('Gold',wiki=lambda:'v',market=lambda _: [good]))
        self.assertIn('no matching usable',probe_providers('Gold',wiki=lambda:'v',market=lambda _: [dict(good,game_version='')]))
        def fail(): raise OSError('offline')
        self.assertIn('Wiki: unavailable',probe_providers('Gold',wiki=fail,market=lambda _: []))
    def test_stale_peer_readiness(self):
        with self.kb.connect() as db:
            db.execute('CREATE TABLE signed_peers (fingerprint TEXT PRIMARY KEY, sender TEXT, created REAL, body TEXT)')
            db.execute('INSERT INTO signed_peers VALUES (?,?,?,?)',('fingerprint','Peer',10000,json.dumps([['pilot','P','ready',1],['gunner','G','ready',9999]])))
        with patch('sc_copilot.crew_peer.time.time',return_value=10001):
            text=boards(self.kb);self.assertIn('pilot: P — unknown',text);self.assertIn('gunner: G — ready',text)


    def test_detail_coverage_distinguishes_requested_only(self):
        p=self.root/'unverified.json'
        export_details(self.kb,'commodities_details',['x'],'v1',p,opener=Opener([{'data':{'uuid':'x','name':'Gold'}}]),pause=0)
        self.apply(p)
        c=detail_coverage(self.kb,'commodities_details','v1')
        self.assertEqual((c['covered'],c['confirmed'],c['requested_only']),(1,0,1))
        p=self.root/'verified.json'
        export_details(self.kb,'commodities_details',['x'],'v1',p,opener=Opener([{'data':{'uuid':'x','name':'Gold','version':'v1'}}]),pause=0)
        self.apply(p)
        c=detail_coverage(self.kb,'commodities_details','v1')
        self.assertEqual((c['covered'],c['confirmed'],c['requested_only']),(1,1,0))
        from sc_copilot.gameplay import command
        self.assertIn('Returned exact-version tags: 1',command(self.kb,'/detail-coverage commodities_details | v1'))

    def test_detail_strict_json_and_conflicting_versions(self):
        class Raw:
            def __init__(self,raw):self.raw=raw
            def open(self,request,timeout):return io.BytesIO(self.raw)
        for raw in (b'{"data":{"uuid":"x","uuid":"x","name":"Gold"}}',
                    b'{"data":{"uuid":"x","name":"Gold","price":1e999}}',
                    b'{"data":{"uuid":"x","name":"Gold","version":"v1","game_version":"v2"}}'):
            with self.assertRaises(ValueError):fetch_detail('commodities_details','x','v1',opener=Raw(raw))

    def test_readonly_conversational_detail_and_player_aliases(self):
        from sc_copilot.intelligence import route_question
        from sc_copilot.player_tools import player_records
        player_records(self.kb,'reputation','Faction','Member')
        self.assertIn('0/2',route_question(self.kb,'Show lore coverage',{}))
        self.assertIn('Faction: Member',route_question(self.kb,'Show my reputation',{}))
        self.assertIn('/hangar-availability',route_question(self.kb,'Show my available ships',{}))

    def test_missing_detail_rotation_wraps_and_preserves_default(self):
        self.assertEqual(detail_coverage(self.kb,'galactapedia_details')['next_ids'],['1','2'])
        self.assertEqual(detail_coverage(self.kb,'galactapedia_details',offset=1)['next_ids'],['2','1'])
        self.assertEqual(detail_coverage(self.kb,'galactapedia_details',offset=3)['next_ids'],['2','1'])
        with self.assertRaises(ValueError):detail_coverage(self.kb,'galactapedia_details',offset=-1)
