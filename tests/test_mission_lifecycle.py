import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from sc_copilot.manual_awareness import ManualAwareness
from sc_copilot.mission_lifecycle import MissionLedger, command_response
from sc_copilot.ship_voice import parse
from sc_copilot.game_input_policy import background_allowed
from sc_copilot import ship_preflight as pre, ship_postflight as post


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.owner=SimpleNamespace(hud_history=SimpleNamespace(ship='Zeus One'),
                                   manual_awareness=ManualAwareness(),mission_ledger=MissionLedger())

    def act(self,text):
        return command_response(self.owner,parse(text),10)

    def test_transitions_and_independent_snapshots(self):
        self.assertIn('No active',self.act('report departure'))
        self.assertIn('Preparation',self.act('prepare mining mission'))
        self.assertIn('Finish or abandon',self.act('prepare combat mission'))
        pre.checklists_for(self.owner).change('Mining','equipment',True)
        self.owner.manual_awareness.update('quantum_fuel_pct',0,10)
        self.assertIn('1/9 checks',self.act('report departure'))
        self.assertIn('before completing',self.act('complete mission record'))
        pre.checklists_for(self.owner).reset('Mining')
        self.assertIn('Postflight',self.act('report mission arrival'))
        post.checklists_for(self.owner).change('Mining','repairs',True)
        self.assertIn('1/10',self.act('complete mission record'))
        self.assertIn('departure checks 1/9',self.act('report mission history'))
        self.assertFalse(pre.checklists_for(self.owner).confirmed['Mining'])
        self.assertFalse(post.checklists_for(self.owner).confirmed['Mining'])
        self.assertIsNone(self.owner.mission_ledger.active)
        self.assertEqual(self.owner.manual_awareness.fresh(10)['quantum_fuel_pct'][0],0)

    def test_persistence_and_ship_isolation(self):
        with TemporaryDirectory() as d:
            path=Path(d)/'missions.sqlite3'
            self.owner.mission_ledger=MissionLedger(path)
            self.act('prepare mining mission')
            self.assertIn('Saved locally',self.act('abandon mission record'))
            ledger=MissionLedger(path)
            self.assertIn('Abandoned',ledger.history('Zeus One'))
            self.assertIn('No mission records',ledger.history('Other ship'))

    def test_private_no_history(self):
        with TemporaryDirectory() as d:
            path=Path(d)/'missions.sqlite3'
            self.owner.mission_ledger=ledger=MissionLedger(path)
            self.act('prepare mining mission')
            ledger.privacy_on()
            self.assertIn('Not saved',self.act('abandon mission record'))
            self.assertFalse(path.exists())
            self.assertIn('private mode',ledger.history('Zeus One',True))

    def test_exact_voice_and_gates(self):
        self.assertIsNone(parse('report departure and launch'))
        self.assertTrue(background_allowed('report departure',(),assisted=False))
        self.assertFalse(background_allowed('report departure',('uncertain',),assisted=False))
        self.assertFalse(background_allowed('report departure',(),assisted=True))


    def test_uninitialized_owner_ledger(self):
        from unittest.mock import Mock
        from sc_copilot.mission_lifecycle import ledger_for
        owner=Mock()
        self.assertIsNone(ledger_for(owner).active)
        self.assertIs(ledger_for(owner),owner.mission_ledger)

    def test_switch_guard(self):
        from sc_copilot.ship_voice import switch_ship
        self.act('prepare mining mission')
        self.assertFalse(switch_ship(self.owner,None,None,'Zeus One'))
        with self.assertRaisesRegex(ValueError,'active mission'):
            switch_ship(self.owner,None,None,'Titan')
        self.assertEqual(self.owner.hud_history.ship,'Zeus One')
