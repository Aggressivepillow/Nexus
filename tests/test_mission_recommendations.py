import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from sc_copilot.mission_recommendations import Preferences, PreferenceStore, recommend, store_for
from sc_copilot.mission_lifecycle import MissionLedger, command_response
from sc_copilot.manual_awareness import ManualAwareness
from sc_copilot.ship_voice import parse
from sc_copilot.game_input_policy import background_allowed


def rows(kind,net,count=3,result='Successful'):
    return [dict(kind=kind,outcome='Record closed',result=result,revenue=1000+net,
                 expenses=1000,departed='a',arrived='b',duration_seconds=3600) for _ in range(count)]


class RecommendationTests(unittest.TestCase):
    def test_capability_preference_and_sample(self):
        history=rows('Mining',100)+rows('Hauling',500)+rows('Combat',900)+rows('Exploration',999,1)
        profile=Preferences(('Mining','Hauling','Exploration'),('Mining',))
        text=recommend(history,profile)
        self.assertIn('Historical candidate: Mining',text)
        self.assertNotIn('Combat',text)
        self.assertIn('Historical candidate: Hauling',recommend(history,Preferences(('Mining','Hauling','Exploration'))))
        self.assertIn('Insufficient comparable history',recommend(history,Preferences(('Exploration',))))
        self.assertIn('No supported professions',recommend(history,Preferences()))

    def test_goal_loss_and_abandonment(self):
        history=rows('Mining',-100)+rows('Hauling',500,result='Failed')
        self.assertIn('Historical candidate: Hauling',recommend(history,Preferences(('Mining','Hauling'),('Mining',))))
        self.assertIn('Historical candidate: Mining',recommend(history,Preferences(('Mining','Hauling'),(), 'Success rate')))
        self.assertIn('No supported profession with positive',recommend(history,Preferences(('Mining',))))
        history=rows('Mining',100)+[dict(kind='Mining',outcome='Abandoned')]
        self.assertIn('75.0%',recommend(history,Preferences(('Mining',))))

    def test_profiles_persist_and_isolate(self):
        with TemporaryDirectory() as d:
            path=Path(d)/'preferences.db'
            store=PreferenceStore(path)
            profile=Preferences(('Mining',),('Mining',))
            store.save('Zeus',profile)
            self.assertEqual(PreferenceStore(path).load('zeus'),profile)
            self.assertEqual(PreferenceStore(path).load('Titan'),Preferences())
            with self.assertRaises(ValueError):
                Preferences(('Mining',),('Hauling',))

    def test_command_privacy_and_warnings(self):
        ledger=MissionLedger()
        owner=SimpleNamespace(hud_history=SimpleNamespace(ship='Zeus'),manual_awareness=ManualAwareness(),mission_ledger=ledger)
        store_for(ledger).save('Zeus',Preferences(('Mining',)))
        for r in rows('Mining',100):
            ledger.session_records.append(dict(r,ship='Zeus',closed='2026-01-01'))
        owner.manual_awareness.update('quantum_fuel_pct',0,10)
        text=command_response(owner,parse('recommend mission'),10)
        self.assertIn('Historical candidate: Mining',text)
        self.assertIn('Review current warnings first',text)
        self.assertIn('Unknown or expired readings',text)
        self.assertIn('private mode',ledger.act(owner,'recommendation',10,private=True))
        self.assertTrue(background_allowed('recommend mission',(),assisted=False))
        self.assertFalse(background_allowed('recommend mission',('uncertain',),assisted=False))
        self.assertIsNone(parse('recommend mission and launch'))
