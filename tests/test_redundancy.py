import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.redundancy import model,outage,recovery
from test_joint_loadout import item,port,delta

class RedundancyTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name);self.kb=Knowledge(self.root/'db.sqlite')
        p1=port('PowerPlant','p');p1['name']='Plant A';p2=dict(p1,name='Plant B')
        self.data={'ships':[dict(name='Test',version='v',power=dict(generation_segments=20,used_segments_shields=10),cooling=dict(generation_segments=8,used_segments_shields=8),ports=[p1,p2,port('Cooler','c'),port('Shield','s')])],
                   'items_PowerPlant':[item('PowerPlant','Plant','p',[delta('Generation','Power',10)])],
                   'items_Cooler':[item('Cooler','Cooler','c',[delta('Conversion','Power',2,'Coolant',8)])],
                   'items_Shield':[item('Shield','Shield','s',[delta('Conversion','Power',3,'Shield',10),delta('Consumption','Coolant',2)],10)]}
        self.data['items_Shield'][0]['shield']['regen_delay']={'damage':5,'downed':10};self.ingest()
    def ingest(self):
        p=self.root/'data.json';p.write_text(json.dumps(self.data));self.kb.ingest(p)
    def test_single_and_combined_outages(self):
        m=model(self.kb,'Test');self.assertEqual(outage(m,['Plant A'])['power'],0)
        r=outage(m,['Plant A','Plant B']);self.assertEqual(r['power'],-10);self.assertIn('unknown',r['state'])
        r=outage(m,['Cooler']);self.assertEqual((r['power'],r['coolant']),(12,-8))
        r=outage(m,['Shield']);self.assertEqual(r['shield_capacity_lost'],100)
        self.assertIn('N-1',command(self.kb,'/redundancy Test'))
    def test_outage_deficit_changes_and_summary(self):
        m=model(self.kb,'Test')
        self.assertEqual(outage(m,['Plant A'])['new_deficits'],[])
        self.assertEqual(outage(m,['Plant A','Plant B'])['new_deficits'],['power'])
        self.assertEqual(outage(m,['Cooler'])['new_deficits'],['coolant'])
        self.assertIn('N-1 summary: 1/4 modeled outages introduce a new resource deficit',command(self.kb,'/redundancy Test'))
        self.data['ships'][0]['power']['used_segments_shields']=21;self.ingest()
        m=model(self.kb,'Test')
        self.assertEqual(outage(m,['Plant A'])['new_deficits'],[])
        self.assertEqual(outage(m,['Plant A'])['worsened_deficits'],['power'])
        self.assertEqual(outage(m,['Cooler'])['worsened_deficits'],[])
        self.assertIn('Existing deficit worsened: power',command(self.kb,'/outage Test | Plant A'))

    def test_outage_rejects_conflicting_snapshot_versions(self):
        self.data['items_Cooler'][0]['game_version']='other';self.ingest()
        m=model(self.kb,'Test')
        self.assertIn('Cooler',m['excluded'])
        with self.assertRaises(ValueError):outage(m,['Cooler'])
        self.data['ships'][0]['game_version']='other';self.ingest()
        with self.assertRaisesRegex(ValueError,'version'):model(self.kb,'Test')

    def test_invalid_or_duplicate_port(self):
        m=model(self.kb,'Test')
        for names in (['x'],['Plant A','plant a'],[]):
            with self.assertRaises(ValueError):outage(m,names)
    def test_recharge_and_derating(self):
        m=model(self.kb,'Test')
        self.assertIn('0 → 0/100 HP; delay 10s',recovery(m,0,9,100,100))
        self.assertIn('0 → 25/50 HP; delay 10s; effective rate 5; full 20.00s',recovery(m,0,15,50,50))
        self.assertIn('50 → 100/100 HP; delay 5s',recovery(m,50,10,100,100))
        self.assertIn('unreachable',recovery(m,0,30,100,0))
        self.assertIn('full 0.00s',recovery(m,100,0,100,0))
    def test_outage_recovery_surviving_shields_and_deficit(self):
        r=command(self.kb,'/outage-recovery Test | 0 | 15 | 100 | 100 | Cooler')
        self.assertIn('Post-outage resource deficit',r)
        self.assertIn('50/100 HP',r)
        r=command(self.kb,'/outage-recovery Test | 0 | 15 | 100 | 100 | Shield')
        self.assertIn('No documented surviving shield',r)
        self.assertNotIn('Documented shield aggregate',r)
        self.assertIn('Advisor input',command(self.kb,'/outage-recovery Test | 101 | 15 | 100 | 100 | Shield'))
        self.assertIn('Advisor input',command(self.kb,'/outage-recovery Test | 0 | 15 | 100 | 100 | Unknown'))

    def test_saved_outage_recovery_revalidates_candidate(self):
        self.assertIn('Saved plan',command(self.kb,'/joint-save Example | Test | regen | 0 | 0 | 0 | 0 | 0'))
        r=command(self.kb,'/saved-outage-recovery Example | 0 | 15 | 100 | 100 | Plant A')
        self.assertIn('saved candidate',r)
        self.assertIn('50/100 HP',r)
        self.data['ships'][0]['power']['used_segments_shields']=11;self.ingest()
        self.assertIn('changed',command(self.kb,'/saved-outage-recovery Example | 0 | 15 | 100 | 100 | Plant A'))

    def test_saved_candidate_and_stale_rejection(self):
        self.assertIn('Saved plan',command(self.kb,'/joint-save Example | Test | regen | 0 | 0 | 0 | 0 | 0'))
        self.assertIn('saved candidate',command(self.kb,'/saved-redundancy Example'))
        self.data['ships'][0]['power']['used_segments_shields']=11;self.ingest()
        self.assertIn('changed',command(self.kb,'/saved-redundancy Example'))
    def test_missing_delays_and_bad_baseline(self):
        del self.data['items_Shield'][0]['shield']['regen_delay'];self.ingest()
        self.assertTrue(outage(model(self.kb,'Test'),['Shield'])['unknown_shield_loss'])
        with self.assertRaises(ValueError):recovery(model(self.kb,'Test'),0,10,100,100)
        self.data['ships'][0]['power']['generation_segments']=19;self.ingest()
        with self.assertRaisesRegex(ValueError,'reconcile'):model(self.kb,'Test')
    def test_allowlisted_advisor(self):
        from sc_copilot.sprint import parse_plan
        self.assertEqual(parse_plan('{"calls":[{"tool":"redundancy","args":["Test"]}]}'),['/redundancy Test'])
