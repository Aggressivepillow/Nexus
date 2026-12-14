import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.player_tools import player_records
from sc_copilot.record_history import history,clear,debrief
from sc_copilot.activity_history import record


class RecordHistoryTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.kb=Knowledge(Path(t.name)/'kb.sqlite')
        with self.kb.connect() as db:
            for cat,n in [('ships','Example Ship'),('locations','Example Port')]:
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(cat,n,json.dumps({'name':n,'version':'v1'}),'fixture','v1'))

    def test_reputation_and_numeric_standing_changes(self):
        command(self.kb,'/reputation-set Faction | Recruit')
        command(self.kb,'/reputation-set Faction | Member')
        command(self.kb,'/standing-set Faction | 10')
        command(self.kb,'/standing-set Faction | 25')
        self.assertIn('"before":"Recruit","after":"Member"',history(self.kb,'reputation','faction'))
        self.assertIn('"before":"10.0","after":"25.0"',history(self.kb,'standing','Faction'))
        self.assertNotIn('Recruit',history(self.kb,'standing','Faction'))

    def test_org_and_pledge_history_clear_keeps_current_state(self):
        command(self.kb,'/org-set Org | Pilot')
        command(self.kb,'/org-set Org | Engineer')
        command(self.kb,'/pledge-set Ship | USD | 100 | owned')
        command(self.kb,'/pledge-set Ship | USD | 100 | buyback')
        self.assertIn('"status":"buyback"',history(self.kb,'pledge','Ship'))
        self.assertIn('Removed 2',clear(self.kb,'org','Org'))
        self.assertEqual(player_records(self.kb,'org'),[('Org','Engineer')])
        self.assertIn('No changes recorded',history(self.kb,'org','Org'))

    def test_threat_provenance_and_condition_history(self):
        command(self.kb,'/threat-report-source Example Port | medium | 30 | personal observation | test report')
        self.assertIn('"declared_source":"personal observation"',history(self.kb,'threat','Example Port'))
        command(self.kb,'/threat-clear Example Port')
        self.assertIn('clear',history(self.kb,'threat','Example Port'))
        command(self.kb,'/condition-set Example Ship | Cooler | 40 | 50')
        command(self.kb,'/condition-set Example Ship | Cooler | 80 | 50')
        self.assertIn('"before":[40.0,50.0],"percent":80.0',history(self.kb,'condition','Example Ship'))
        self.assertIn('80%',command(self.kb,'/maintenance Example Ship'))

    def test_history_failure_does_not_change_current_record(self):
        player_records(self.kb,'standing','Faction','10')
        with patch('sc_copilot.record_history.LIMIT',1),self.assertRaises(ValueError):
            player_records(self.kb,'standing','Faction','20')
        self.assertEqual(player_records(self.kb,'standing'),[('Faction','10')])

    def test_debrief_keeps_patch_and_ship_scope_and_failed_costs(self):
        for version,ship,revenue,cost,outcome in [('v1','Example Ship','100','10','completed'),('v1','Example Ship','0','30','failed'),
                                                 ('v2','Example Ship','900','0','completed'),('v1','Other Ship','800','0','completed')]:
            record(self.kb,version,'salvage',ship,'Example Port','10',revenue,cost,outcome)
        result=debrief(self.kb,'v1','Example Ship')
        self.assertIn('2 attempts; 1 completed, 1 failed',result)
        self.assertIn('net 60 aUEC',result)
        self.assertIn('180 aUEC/hour',result)
        self.assertNotIn('900',result)
