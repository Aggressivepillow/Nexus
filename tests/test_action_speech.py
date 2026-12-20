"""Spoken wording for game action ids: natural, verb first, no raw ids, never claims success."""
import unittest

from sc_copilot.action_speech import say, say_all, SPOKEN


class ActionSpeechTests(unittest.TestCase):
    def test_common_actions_read_naturally(self):
        self.assertEqual(say('v_shield_raise_level_front'),'Boosting front shields')
        self.assertEqual(say('v_deploy_landing_system'),'Lowering the landing gear')
        self.assertEqual(say('v_invoke_ping'),'Pinging the scanner')
        self.assertEqual(say('v_ifcs_toggle_vtol'),'Toggling VTOL')

    def test_unknown_ids_get_verb_first_wording(self):
        self.assertEqual(say('v_view_cycle_fwd'),'Cycling view forward')
        self.assertEqual(say('v_increase_power_level_engines'),'Increasing power to engines')
        self.assertEqual(say('v_shield_raise_level_bottom'),'Boosting bottom shields')
        self.assertEqual(say('v_strafe_up'),'Triggering strafe up')
        self.assertEqual(say('v'),'Sending that')

    def test_no_raw_ids_or_success_claims(self):
        for action,line in SPOKEN.items():
            self.assertNotIn('_',line);self.assertTrue(line[0].isupper())
            for word in ('done','success','complete'):self.assertNotIn(word,line.lower(),action)
        self.assertNotIn('_',say('v_some_new_thing_toggle'))

    def test_joined(self):
        self.assertEqual(say_all(['v_shield_raise_level_front','v_deploy_landing_system']),'Boosting front shields and lowering the landing gear')
        self.assertEqual(say_all(['v_lights','v_ifcs_toggle_vtol','v_invoke_ping']),'Toggling the lights, toggling VTOL and pinging the scanner')
        self.assertEqual(say_all(['v_toggle_scm_mode','v_ifcs_toggle_vtol'])[:9],'Switching')
        self.assertEqual(say_all([]),'')


if __name__=='__main__':unittest.main()
