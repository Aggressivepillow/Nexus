import unittest
from types import SimpleNamespace
from sc_copilot.mission_analytics import parse_amount, update_finances, summarize
from sc_copilot.mission_lifecycle import MissionLedger, command_response
from sc_copilot.manual_awareness import ManualAwareness
from sc_copilot.ship_voice import parse


class AnalyticsTests(unittest.TestCase):
    def test_validated_totals_atomic(self):
        m=SimpleNamespace(revenue=None,expenses=None,result='Unknown')
        update_finances(m,'12000','0','Successful')
        self.assertEqual((m.revenue,m.expenses,m.result),(12000,0,'Successful'))
        for invalid in ('-1','1.5','NaN','1000000000001','1,000'):
            with self.assertRaises(ValueError):
                update_finances(m,'5',invalid,'Failed')
            self.assertEqual(m.revenue,12000)
        self.assertIsNone(parse_amount(' '))

    def test_unknown_outcomes_and_partial_finances(self):
        rows=[
            dict(outcome='Record closed',result='Successful',revenue=150,expenses=200,departed='a',arrived='b',duration_seconds=120,departure_checks=['x'],preflight_total=2,postflight_checks=[],postflight_total=1),
            dict(outcome='Record closed',revenue=900,expenses=None),
            dict(outcome='Abandoned',revenue=0,expenses=10)]
        text=summarize(rows)
        self.assertIn('1 successful, 0 failed, 1 unknown',text)
        self.assertIn('2 of 3 records',text)
        self.assertIn('net -60 aUEC',text)
        self.assertIn('2.0 minutes (1 records)',text)
        self.assertIn('50.0%',text)
        self.assertIn('Net unknown',summarize([rows[1]]))

    def test_lifecycle_archive_and_privacy(self):
        owner=SimpleNamespace(hud_history=SimpleNamespace(ship='Zeus'),manual_awareness=ManualAwareness(),mission_ledger=MissionLedger())
        def act(text,now):
            return command_response(owner,parse(text),now)
        act('prepare mining mission',0)
        act('report departure',10)
        act('report mission arrival',130)
        update_finances(owner.mission_ledger.active,'1000','100','Successful')
        act('complete mission record',140)
        self.assertIn('900 aUEC',act('report mission analytics',141))
        self.assertIn('2.0 minutes',act('report mission analytics',141))
        self.assertIn('private mode',owner.mission_ledger.act(owner,'analytics',141,private=True))
        self.assertIsNone(parse('report mission analytics and launch'))


    def test_weighted_profitability_and_missing_time(self):
        from sc_copilot.mission_analytics import profitability, comparison
        rows=[
            dict(ship='Zeus',kind='Mining',revenue=1000,expenses=100,departed='a',arrived='b',duration_seconds=3600),
            dict(ship='zeus',kind='Mining',revenue=800,expenses=200,departed='a',arrived='b',duration_seconds=1800),
            dict(ship='Zeus',kind='Mining',revenue=10,expenses=100,departed='a',arrived='b',duration_seconds=0),
            dict(ship='Zeus',kind='Mining',revenue=9999,expenses=None,departed='a',arrived='b',duration_seconds=3600),
            dict(ship='Titan',kind='Combat',revenue=0,expenses=50)]
        result=profitability(rows)
        self.assertEqual(result['paired'],4)
        self.assertEqual(result['timed'],2)
        self.assertEqual(result['net'],1360)
        self.assertEqual(result['net_hour'],1000)
        self.assertEqual(result['gross_hour'],1200)
        text=comparison(rows,'ship')
        self.assertIn('Zeus — 4 records',text)
        self.assertIn('Titan — 1 records; net -50 aUEC',text)
        self.assertIn('hourly rates unknown',text)
        self.assertIn('Mining — 4 records',comparison(rows,'kind'))

    def test_fleet_and_selected_scope(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as d:
            path=Path(d)/'missions.db'
            owner=SimpleNamespace(hud_history=SimpleNamespace(ship='Zeus'),
                                  manual_awareness=ManualAwareness(),mission_ledger=MissionLedger(path))
            def act(text,now):
                return command_response(owner,parse(text),now)
            for ship,kind in (('Zeus','mining'),('Titan','combat')):
                owner.hud_history=SimpleNamespace(ship=ship)
                act('prepare '+kind+' mission',0)
                act('report departure',10)
                act('report mission arrival',3610)
                update_finances(owner.mission_ledger.active,'1000','100','Successful')
                act('complete mission record',3620)
            owner.mission_ledger=MissionLedger(path)
            fleet=act('report ship profitability',3621)
            self.assertIn('Zeus',fleet)
            self.assertIn('Titan',fleet)
            self.assertIn('900 aUEC/h',fleet)
            self.assertIn('Mining',act('report profession profitability',3621))
            self.assertNotIn('Mining',act('report selected ship profitability',3621))
            self.assertIn('private mode',owner.mission_ledger.act(owner,'ship-profitability',3621,private=True))
            self.assertIsNone(parse('report ship profitability and launch'))
