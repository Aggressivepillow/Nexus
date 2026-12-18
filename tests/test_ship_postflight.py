import unittest
from types import SimpleNamespace
from sc_copilot.manual_awareness import ManualAwareness
from sc_copilot.warning_presets import PRESETS
from sc_copilot.ship_voice import parse
from sc_copilot.game_input_policy import background_allowed
from sc_copilot.ship_postflight import command_response, checklist_items
from sc_copilot.ship_preflight import checklists_for as preflight_state


class PostflightTests(unittest.TestCase):
    def setUp(self):
        self.owner=SimpleNamespace(hud_history=object(),manual_awareness=ManualAwareness(PRESETS['Mining']))

    def command(self,text,now=10):
        return command_response(self.owner,parse(text),now)

    def test_confirmation_and_reset(self):
        self.assertIn('0 of 10',self.command('run postflight'))
        self.assertIn('1 of 10',self.command('confirm postflight repairs'))
        self.assertIn('1 of 10',self.command('confirm postflight repairs'))
        self.assertIn('0 of 10',self.command('unconfirm postflight repairs'))
        self.assertIn('not part',self.command('confirm postflight cargo unloading'))
        self.command('confirm postflight ore unloading')
        self.assertIn('0 of 10',self.command('reset postflight checklist'))

    def test_mission_ship_and_phase_isolation(self):
        self.command('confirm mining postflight repairs')
        self.assertFalse(preflight_state(self.owner).confirmed['Mining'])
        self.assertIn('0 of 10',self.command('report combat postflight checklist'))
        self.assertIn('1 of 10',self.command('report mining postflight checklist'))
        self.owner.hud_history=object()
        self.assertIn('0 of 10',self.command('report mining postflight checklist'))

    def test_warning_and_missing_data_independent(self):
        self.owner.manual_awareness.update('quantum_fuel_pct',0,10)
        for item in checklist_items('Mining'):
            self.command('confirm postflight '+item)
        text=self.command('report postflight checklist')
        self.assertIn('10 of 10',text)
        self.assertIn('Active warnings remain',text)
        self.assertIn('Unknown or expired',text)
        self.assertEqual(self.owner.manual_awareness.fresh(10)['quantum_fuel_pct'][0],0)
        self.assertIn('Unknown or expired',self.command('report postflight checklist',131))

    def test_voice_gate(self):
        self.assertIsNone(parse('confirm postflight repairs and launch'))
        self.assertIsNone(parse('confirm postflight all'))
        self.assertTrue(background_allowed('confirm postflight repairs',(),assisted=False))
        self.assertFalse(background_allowed('confirm postflight repairs',('uncertain',),assisted=False))
        self.assertFalse(background_allowed('confirm postflight repairs',(),assisted=True))
