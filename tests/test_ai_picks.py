"""Which AI picks run without asking, and which sentences reach the model."""
import unittest

from sc_copilot.action_intent import described
from sc_copilot.game_actions import needs_confirmation


class Tests(unittest.TestCase):
    def test_picks_run_except_the_critical_ones(self):
        self.assertTrue(needs_confirmation('v_lights','risky','model'))
        self.assertFalse(needs_confirmation('v_lights','risky','model',True))
        for name in ('v_self_destruct','v_eject','v_emergency_exit','v_jettison_cargo','v_attack1','v_weapon_launch_missile','v_weapon_bombing_fire'):
            self.assertTrue(needs_confirmation(name,'risky','model',True),name)
        self.assertTrue(needs_confirmation('v_lights','all','model',True))

    def test_only_statements_said_to_nexus_are_described(self):
        self.assertEqual(described("Nexus, it's pitch black out here"),"it's pitch black out here")
        for said in ("it's pitch black out here",'Nexus, what is my fuel','Nexus, is it dark','Nexus, can you see this?','Nexus, tell me a joke'):
            self.assertIsNone(described(said),said)


if __name__=='__main__':unittest.main()
