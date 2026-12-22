"""Power plans (power_plans.py), the power tips in anticipation.py and the "yes" that runs one (conversation.py).

Synthetic telemetry and action lists only: which power ids the live game lists is not confirmed in game."""
import random
import unittest

from sc_copilot.anticipation import Anticipator
from sc_copilot.conversation import handle, kind
from sc_copilot.official_telemetry import Action
from sc_copilot.power_plans import PLANS, describe_plans, request, resolve, summary
from sc_copilot.session_memory import SessionMemory

NAV = 'VEHICLE_MASTER_MODE_NAVIGATION'
SCM = 'VEHICLE_MASTER_MODE_SCM'
FULL = tuple(Action(n, 'c', False) for n in (
    'v_power_set_weapons_on', 'v_power_set_weapons_off', 'v_power_toggle_shields', 'v_master_mode_set_scm',
    'v_master_mode_set_stealth', 'v_lights'))


def names(actions):
    return [a.name for a in actions]


class RequestTests(unittest.TestCase):
    def test_named_plans(self):
        for text, plan in (('combat power', 'combat'), ('Nexus, travel power', 'travel'), ('power plan travel', 'travel'),
                           ('switch to stealth power', 'stealth'), ('mining setup', 'mining'), ('salvage power', 'mining'),
                           ('please go to combat power', 'combat'), ('set power plan for combat', 'combat')):
            with self.subTest(text=text): self.assertEqual(request(text), plan)
        self.assertEqual(request('what power plans do you have?'), 'list')
        self.assertIn('combat power', describe_plans())

    def test_other_text_is_not_a_plan(self):
        for text in ('stealth mode', 'turn off the power', 'how does combat power work', 'power', 'combat', ''):
            with self.subTest(text=text): self.assertIsNone(request(text))

    def test_plans_fit_a_chain(self):
        self.assertTrue(all(1 <= len(steps) <= 3 for steps in PLANS.values()))


class ResolveTests(unittest.TestCase):
    def test_combat_from_nav_with_everything_off(self):
        actions, done, missing = resolve('combat', {'master_mode': NAV, 'power_weapons': False, 'power_shield_generators': False}, FULL)
        self.assertEqual(names(actions), ['v_master_mode_set_scm', 'v_power_set_weapons_on', 'v_power_toggle_shields'])
        self.assertEqual((done, missing), ([], []))

    def test_steps_already_in_place_are_skipped(self):
        values = {'master_mode': SCM, 'power_weapons': True, 'power_shield_generators': True}
        actions, done, missing = resolve('combat', values, FULL)
        self.assertEqual(actions, [])
        self.assertEqual(summary('combat', actions, done, missing), 'Already set for combat: SCM mode, weapons on, shields on.')

    def test_toggle_only_used_when_state_is_known(self):
        actions, _, missing = resolve('combat', {'master_mode': SCM, 'power_weapons': True}, FULL)
        self.assertEqual(actions, []); self.assertEqual(missing, ['shields on'])
        self.assertIn('shields on', summary('combat', actions, [], missing))
        # Shields reported on: the toggle would turn them off, so nothing is sent.
        actions, _, _ = resolve('combat', {'master_mode': SCM, 'power_weapons': True, 'power_shield_generators': True}, FULL)
        self.assertEqual(actions, [])

    def test_set_ids_work_without_state(self):
        actions, _, _ = resolve('travel', {}, FULL)
        self.assertEqual(names(actions), ['v_power_set_weapons_off'])

    def test_missing_ids_are_named_not_guessed(self):
        catalog = (Action('v_lights', 'c', False),)
        actions, _, missing = resolve('stealth', {'master_mode': SCM, 'power_weapons': True}, catalog)
        self.assertEqual(actions, []); self.assertEqual(missing, ['STEALTH mode', 'weapons off'])
        self.assertTrue(summary('stealth', actions, [], missing).startswith('Nothing sent for stealth.'))
        self.assertIn('do that one by hand', summary('stealth', actions, [], missing))

    def test_stealth_mode_by_hand_when_not_listed(self):
        # The list from the owner's 0.9.14 self-test has no set-stealth action; cycling could land in another mode.
        catalog = tuple(Action(n, 'c', False) for n in ('v_master_mode_cycle', 'v_master_mode_set_nav', 'v_master_mode_set_scm',
                                                        'v_power_set_weapons_off', 'v_power_set_weapons_on'))
        actions, done, missing = resolve('stealth', {'master_mode': SCM, 'power_weapons': True}, catalog)
        self.assertEqual([a.name for a in actions], ['v_power_set_weapons_off'])
        self.assertEqual(summary('stealth', actions, done, missing), ' I have no command for stealth mode, so switch to it by hand if your ship has it.')
        self.assertIn('by hand', describe_plans())
        _, done, missing = resolve('stealth', {'master_mode': 'VEHICLE_MASTER_MODE_STEALTH', 'power_weapons': False}, catalog)
        self.assertEqual((len(done), missing), (2, []))

    def test_malformed_ids_are_ignored_and_unknown_plan_refused(self):
        actions, _, missing = resolve('travel', {'power_weapons': True}, (Action('v_power_set_weapons_off;', 'c', False),))
        self.assertEqual((actions, missing), ([], ['weapons off']))
        with self.assertRaises(ValueError): resolve('party', {}, FULL)


def engine(level='normal'):
    return Anticipator(level, rng=random.Random(1))


def ship(**extra):
    return {'landed': False, 'master_mode': SCM, 'power_weapons': True, 'power_shield_generators': True, **extra}


class PowerTipTests(unittest.TestCase):
    def power(self, tips):
        return [t for t in tips if t.kind == 'power']

    def test_weapons_off_for_quantum_once_per_jump(self):
        a = engine()
        tips = self.power(a.update(ship(master_mode=NAV, qt_state='aligning'), 0))
        self.assertEqual(len(tips), 1); self.assertEqual(tips[0].plan, 'travel'); self.assertIn('Say yes', tips[0].message)
        self.assertEqual(self.power(a.update(ship(master_mode=NAV, qt_state='traveling', qt_eta_s=200), 1)), [])
        a.update(ship(master_mode=NAV, qt_state='idle'), 2)
        self.assertEqual(len(self.power(a.update(ship(master_mode=NAV, qt_state='aligning'), 3))), 1)

    def test_no_travel_tip_when_weapons_already_off_or_landed_or_unknown(self):
        self.assertEqual(self.power(engine().update(ship(master_mode=NAV, qt_state='aligning', power_weapons=False), 0)), [])
        self.assertEqual(self.power(engine().update(ship(master_mode=NAV, qt_state='aligning', landed=True), 0)), [])
        values = ship(master_mode=NAV, qt_state='aligning'); del values['power_weapons']
        self.assertEqual(self.power(engine().update(values, 0)), [])

    def test_combat_power_after_dropping_into_scm(self):
        a = engine()
        a.update(ship(master_mode=NAV, power_weapons=False), 0)
        tips = self.power(a.update(ship(power_weapons=False), 1))
        self.assertEqual([t.plan for t in tips], ['combat'])
        self.assertEqual(self.power(a.update(ship(power_weapons=False), 2)), [])
        # Not inside an armistice zone.
        b = engine(); b.update(ship(master_mode=NAV, power_weapons=False, armistice_zone=True), 0)
        self.assertEqual(self.power(b.update(ship(power_weapons=False, armistice_zone=True), 1)), [])

    def test_under_fire_with_weapons_off_is_a_safety_tip(self):
        a = engine('quiet')
        tips = a.update(ship(power_weapons=False, warning_hit='ANNUNCIATOR_STATE_MAJOR_ON'), 0)
        self.assertEqual(len(tips), 1)
        self.assertTrue(tips[0].safety); self.assertEqual(tips[0].plan, 'combat'); self.assertIn('weapons is off', tips[0].message)
        self.assertEqual(a.update(ship(power_weapons=False, warning_hit='ANNUNCIATOR_STATE_MAJOR_ON'), 1), [])
        self.assertIs(a.ready(1), tips[0])

    def test_no_combat_tip_when_ready_or_quiet_level_for_travel(self):
        self.assertEqual(engine().update(ship(warning_hit='ANNUNCIATOR_STATE_MAJOR_ON'), 0), [])
        self.assertEqual(self.power(engine('quiet').update(ship(master_mode=NAV, qt_state='aligning'), 0)), [])

    def test_power_tips_can_be_muted(self):
        a = engine()
        tip = a.update(ship(master_mode=NAV, qt_state='aligning'), 0)[0]
        a.spoken(tip, 0)
        kind_, reply = a.mute_last(1)
        self.assertEqual(kind_, 'power'); self.assertIn('power plan suggestions', reply)


class ConversationTests(unittest.TestCase):
    def test_yes_after_a_power_tip_runs_the_plan(self):
        m = SessionMemory(); m.ask('power', 'travel')
        self.assertEqual(kind(m, 'yes'), 'reply')
        self.assertEqual(handle(m, 'yes'), ('power', 'travel'))
        self.assertFalse(m.expects())

    def test_no_or_late_yes_runs_nothing(self):
        m = SessionMemory(); m.ask('power', 'combat')
        self.assertEqual(handle(m, 'no')[0], 'reply')
        clock = [0.0]; late = SessionMemory(clock=lambda: clock[0]); late.ask('power', 'combat'); clock[0] = 31
        self.assertNotEqual(handle(late, 'yes'), ('power', 'combat'))

    def test_named_plan_and_list(self):
        m = SessionMemory()
        self.assertEqual(kind(m, 'combat power'), 'power')
        self.assertEqual(handle(m, 'combat power'), ('power', 'combat'))
        self.assertIn('Power plans', handle(m, 'what power plans do you have')[1])


if __name__ == '__main__':
    unittest.main()
