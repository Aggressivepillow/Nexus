import json
import tempfile
import unittest
from pathlib import Path

from sc_copilot import game_actions as ga
from sc_copilot.official_telemetry import Action


class Clock:
    def __init__(self):self.now=50.0
    def __call__(self):return self.now


CATALOG=(Action('v_toggle_landing_system','spaceship_general',False),Action('v_invoke_ping','spaceship_general',True),
         Action('v_weapon_fire_group_1','combat',False),Action('v_target_cycle_hostile_fwd','targeting',False),
         Action('v_self_destruct','spaceship_general',False),Action('v_lights_toggle','lights',False))


class BlockTests(unittest.TestCase):
    def test_combat_targeting_and_destructive_blocked(self):
        for name in ('v_weapon_fire_group_1','v_target_cycle_hostile_fwd','v_launch_missile','v_self_destruct','v_eject',
                     'v_countermeasure_decoy_launch','v_gimbal_lock','v_lock_target','v_attack1','v_attack2','v_weapon2_fire','Bad','v_'+'x'*90):
            self.assertTrue(ga.blocked(name),name)
        for name in ('v_toggle_landing_system','v_invoke_ping','v_lights_toggle','v_master_mode_set_scm','v_door_lock_all'):
            self.assertFalse(ga.blocked(name),name)

    def test_report_lists_refused_separately(self):
        report=ga.catalog_report(CATALOG)
        self.assertIn('Nexus allows 3; 3 refused',report)
        refused=[l for l in report.splitlines() if l.startswith('Refused')]
        self.assertEqual(len(refused),1)
        other='\n'.join(l for l in report.splitlines() if not l.startswith('Refused'))
        self.assertNotIn('weapon',other);self.assertNotIn('target',other)
        for a in CATALOG:
            if ga.blocked(a.name):self.assertIn(a.name,refused[0])
        self.assertIn('Game Telemetry Actions',ga.catalog_report(()))


class ParseTests(unittest.TestCase):
    def test_bound_phrase_and_slash_command(self):
        kind,(action,hold)=ga.parse('Toggle landing gear.',CATALOG,ga.DEFAULT_BINDINGS)
        self.assertEqual((kind,action.name,hold),('propose','v_toggle_landing_system',0))
        kind,(action,hold)=ga.parse('/action v_invoke_ping hold 2000 ms',CATALOG,{})
        self.assertEqual((action.name,hold),('v_invoke_ping',2000))

    def test_refusals(self):
        self.assertEqual(ga.parse('/action v_weapon_fire_group_1',CATALOG,{})[0],'refuse')
        self.assertIn('not offering',ga.parse('/action v_unknown_thing',CATALOG,{})[1])
        self.assertIn('holding',ga.parse('/action v_toggle_landing_system hold 500 ms',CATALOG,{})[1])
        self.assertIn('10000',ga.parse('/action v_invoke_ping hold 20000 ms',CATALOG,{})[1])
        self.assertEqual(ga.parse('/action v_invoke_ping; v_lights_toggle',CATALOG,{})[0],'refuse')

    def test_not_an_action_and_control_words(self):
        self.assertIsNone(ga.parse('what ship should I buy',CATALOG,ga.DEFAULT_BINDINGS))
        self.assertEqual(ga.parse('Confirm action',CATALOG,{}),('confirm',None))
        self.assertEqual(ga.parse('cancel action',CATALOG,{}),('cancel',None))
        self.assertEqual(ga.parse('/actions',CATALOG,{}),('list',None))


class GateTests(unittest.TestCase):
    def setUp(self):
        self.clock=Clock();self.gate=ga.Gate(self.clock);self.ping=CATALOG[1]

    def test_single_use_confirmation(self):
        p=self.gate.propose(self.ping)
        self.assertEqual(self.gate.confirm(p.token),p)
        with self.assertRaises(LookupError):self.gate.confirm()

    def test_expiry_and_replacement(self):
        old=self.gate.propose(self.ping);self.gate.propose(CATALOG[0])
        with self.assertRaises(LookupError):self.gate.confirm(old.token)
        self.gate.propose(self.ping);self.clock.now+=ga.PROPOSAL_TTL+.1
        with self.assertRaises(TimeoutError):self.gate.confirm()

    def test_rate_limits(self):
        self.gate.propose(self.ping);self.gate.confirm()
        self.gate.propose(self.ping)
        with self.assertRaises(PermissionError):self.gate.confirm()
        for i in range(9):
            self.clock.now+=1.1;self.gate.propose(self.ping);self.gate.confirm()
        self.clock.now+=1.1;self.gate.propose(self.ping)
        with self.assertRaisesRegex(PermissionError,'10 per minute'):self.gate.confirm()
        self.clock.now+=61;self.gate.propose(self.ping);self.gate.confirm()

    def test_blocked_and_hold_rules(self):
        with self.assertRaises(PermissionError):self.gate.propose(CATALOG[2])
        with self.assertRaises(ValueError):self.gate.propose(CATALOG[0],hold_ms=100)
        with self.assertRaises(ValueError):self.gate.propose(self.ping,hold_ms=10001)
        with self.assertRaises(ValueError):self.gate.propose(self.ping,origin='timer')
        # The local model may only propose; the player still confirms, and it is told the AI picked it.
        proposal=self.gate.propose(self.ping,origin='model');self.assertIn('local AI picked',proposal.describe())
        with self.assertRaises(PermissionError):self.gate.propose(CATALOG[2],origin='model')
        self.gate.cancel()
        self.assertIn('confirm action',self.gate.propose(self.ping,hold_ms=1500).describe())

    def test_cancel(self):
        self.assertFalse(self.gate.cancel());self.gate.propose(self.ping);self.assertTrue(self.gate.cancel())
        with self.assertRaises(LookupError):self.gate.confirm()


class BindingTests(unittest.TestCase):
    def test_clean_drops_blocked_and_reserved(self):
        cleaned=ga.clean_bindings({'Deploy Gear':'v_deploy_landing_system','fire':'v_weapon_fire_group_1','confirm action':'v_invoke_ping','/x':'v_invoke_ping','ok':'Bad Name'})
        self.assertEqual(cleaned,{'deploy gear':'v_deploy_landing_system'})
        self.assertEqual(ga.clean_bindings([]),{})

    def test_round_trip_and_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'b.json'
            self.assertEqual(ga.load_bindings(path),ga.DEFAULT_BINDINGS)
            ga.save_bindings({'deploy gear':'v_deploy_landing_system'},path)
            self.assertEqual(ga.load_bindings(path),{'deploy gear':'v_deploy_landing_system'})
            path.write_text(json.dumps({'format':'other','bindings':{}}),encoding='utf-8')
            self.assertEqual(ga.load_bindings(path),{})
            path.write_text('{"bindings":',encoding='utf-8')
            self.assertEqual(ga.load_bindings(path),ga.DEFAULT_BINDINGS)


if __name__=='__main__':unittest.main()
