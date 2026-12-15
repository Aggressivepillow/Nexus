import unittest
from sc_copilot.game_state import compose
from sc_copilot.decision_support import recommendations,report

class DecisionSupportTests(unittest.TestCase):
    def state(self,values,now=101):
        return compose(telemetry=('Receiving frames',values,100),now=now)

    def test_priority_across_subsystems(self):
        s=self.state({'environment_breathable':False,'warning_cooling':'ANNUNCIATOR_STATE_MAJOR_ON','hydrogen_fuel_pct':8,'hull_pct':40,'shield_pct':20,'warning_radar':'ANNUNCIATOR_STATE_MINOR_ON'})
        result=recommendations(s)
        self.assertEqual([r.source for r in result],['survival','engineering','fuel','condition','condition','engineering'])
        self.assertIn('Non-breathable',report(s,compact=True))
        self.assertIn('Cooling',report(s))

    def test_stale_and_missing(self):
        s=self.state({'environment_breathable':False,'hull_pct':10},now=104)
        self.assertEqual(recommendations(s),())
        self.assertEqual(report(s,compact=True),'')
        self.assertIn('missing data does not establish safety',report(s))
        self.assertEqual(recommendations(compose(now=100)),())

    def test_healthy_values_do_not_imply_clearance(self):
        s=self.state({'hull_pct':90,'shield_pct':90,'hydrogen_fuel_pct':80,'environment_breathable':True})
        self.assertEqual(recommendations(s),())
        self.assertIn('No automatic game actions or departure clearance',report(s))

    def test_role_guidance_is_not_urgent(self):
        s=self.state({'actor_locomotion':'ACTOR_LOCOMOTION_STATE_SEATED','actor_crew_role':'ACTOR_CREW_ROLE_GUNNER'})
        self.assertEqual(recommendations(s)[0].source,'role')
        self.assertEqual(report(s,compact=True),'')
        self.assertIn('Gunner checklist',report(s))
