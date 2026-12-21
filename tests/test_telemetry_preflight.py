import unittest
from sc_copilot.telemetry_preflight import kind,report,answer
from sc_copilot.copilot_voice import status_answer,topic,wake_command

POWER={'power_'+k:True for k in ('powerplants','engines','coolers','life_support','shield_generators','shield_emitters','weapons')}
READY={'ship_class':'Cutlass Black','door_open_state':'DOOR_OPEN_STATE_CLOSED','door_lock_state':'DOOR_LOCK_STATE_LOCKED',**POWER,
       'hydrogen_fuel_pct':92.0,'quantum_fuel_pct':80.0,'hull_pct':100.0,'shield_pct':100.0,'landed':True,
       'landing_gear':'VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYED','vehicle_lights_enabled':True,'warning_quantum_drive':'ANNUNCIATOR_STATE_NOMINAL'}


class KindTests(unittest.TestCase):
    def test_phrases(self):
        for text in ('Run a pre-flight check','preflight','Nexus, do the preflight checks please','pre flight check',
                     'can you run preflight','are we ready to take off','is the ship ready for launch','ready for takeoff?'):
            self.assertEqual(kind(text),'preflight',text)
        self.assertEqual(kind('are my doors locked?'),'doors')
        self.assertEqual(kind('is the ramp open'),'doors')
        self.assertEqual(kind('is my landing gear down'),'gear')
        self.assertEqual(kind('are the lights on'),'lights')

    def test_not_ours(self):
        # Game actions, mission preflights, checklist commands and general questions stay with their own handlers.
        for text in ('turn on my lights','open ship doors','landing gear down','run combat preflight','report preflight checklist',
                     'confirm preflight equipment','which ship has the best doors','/preflight','x'*200,'','what is a preflight'):
            self.assertIsNone(kind(text),text)


class ReportTests(unittest.TestCase):
    def test_all_clear(self):
        said=report(READY)
        self.assertTrue(said.startswith('Pre-flight check, Cutlass Black. Doors closed and locked'),said)
        self.assertIn('power on',said);self.assertIn('hydrogen 92 percent',said);self.assertIn('gear down',said)
        self.assertTrue(said.endswith('No warning lights. You are good to go.'),said)

    def test_issues_lead(self):
        values=dict(READY,door_open_state='DOOR_OPEN_STATE_OPENED',door_lock_state='DOOR_LOCK_STATE_UNLOCKED',quantum_fuel_pct=18.0,
                    hull_pct=62.0,power_engines=False,warning_shields='ANNUNCIATOR_STATE_MAJOR_ON')
        said=report(values)
        self.assertIn('5 things to check: doors open and unlocked, engines off, quantum fuel only 18 percent, hull 62 percent and warning lights: shields.',said)
        self.assertNotIn('good to go',said)

    def test_optional_systems_off_and_gear(self):
        said=report(dict(READY,power_weapons=False,landing_gear='VEHICLE_COMPONENT_DEPLOYMENT_STATE_RETRACTED'))
        self.assertIn('One thing to check: gear up.',said)          # landed with gear up
        self.assertIn('power on except weapons',said)
        self.assertIn('gear up',report(dict(READY,landed=False,landing_gear='VEHICLE_COMPONENT_DEPLOYMENT_STATE_RETRACTED')))
        self.assertNotIn('to check',report(dict(READY,landed=False,landing_gear='VEHICLE_COMPONENT_DEPLOYMENT_STATE_RETRACTED')))

    def test_missing_and_partial(self):
        said=report({'ship_class':'Aurora','hydrogen_fuel_pct':50.0})
        self.assertIn('Doors not reported',said)
        self.assertNotIn('lights',said)          # nothing reported about lights or warning lamps
        self.assertIn('Doors closed, lock not reported',report(dict(READY,door_lock_state=None)))
        self.assertIn("can't see a ship",report({'actor_uec_balance':5}))
        self.assertIn("can't see a ship",report({}))

    def test_rejects_bad_values(self):
        said=report(dict(READY,hydrogen_fuel_pct=float('nan'),hull_pct=500,ship_class='x'*200,door_open_state='DOOR_OPEN_STATE_WEIRD'))
        self.assertNotIn('hydrogen',said);self.assertNotIn('hull',said);self.assertNotIn('xxx',said)


class AnswerTests(unittest.TestCase):
    def test_questions(self):
        values=dict(READY,door_open_state='DOOR_OPEN_STATE_OPENED',door_lock_state='DOOR_LOCK_STATE_UNLOCKED')
        self.assertEqual(answer('are my doors locked',values,True),'Doors open and unlocked.')
        self.assertEqual(answer('is my gear down',values,True),'Landing gear is down.')
        self.assertEqual(answer('are the lights on',dict(values,vehicle_lights_enabled=False),True),'Ship lights are off.')
        self.assertEqual(answer('are my doors locked',{'ship_class':'Gladius'},True),'The game is not reporting door state for this ship.')
        self.assertIn('no live telemetry',answer('run a preflight check',{},False,'disconnected'))
        self.assertIsNone(answer('what is the weather',values,True))

    def test_copilot_routing(self):
        self.assertEqual(topic('run a pre-flight check'),'preflight')
        self.assertTrue(status_answer('preflight check',READY,True).startswith('Pre-flight check'))
        # Without a live frame, "run preflight" falls through to the player-reported review in ship_voice.
        self.assertIsNone(status_answer('run preflight',{},False))
        self.assertIn('no live telemetry',status_answer('do a pre-flight check',{},False))
        # Read-only, so it is accepted after the wake word even with uncertain recognition.
        self.assertEqual(wake_command('run a preflight check',('low confidence',)),'status')
        self.assertEqual(wake_command('are my doors locked'),'status')


if __name__=='__main__':unittest.main()
