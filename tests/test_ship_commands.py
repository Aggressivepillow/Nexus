"""Flares, chaff, scan mode, the lights and power questions, and status after damage (owner report 2026-12-23)."""
import unittest
from types import SimpleNamespace

from sc_copilot.action_intent import instruction,match,model_pick
from sc_copilot.copilot_voice import status_answer,wake_command
from sc_copilot.ship_commands import parse
from sc_copilot.ship_state import answer

DECOY='v_weapon_countermeasure_decoy_launch';NOISE='v_weapon_countermeasure_noise_launch'


def catalog(*names):return tuple(SimpleNamespace(name=n,category='c',holdable=False) for n in names)


GAME=catalog(DECOY,DECOY+'_panic',NOISE,'v_weapon_countermeasure_decoy_burst_increase','v_set_scan_mode','v_toggle_scan_mode','v_invoke_ping')
FRAME={'ship_class':'AEGS_Sabre_Raven','shield_pct':80.0,'hull_pct':76.0,'vehicle_lights_enabled':True,'power_powerplants':True,
       'power_engines':True,'power_weapons':False,'warning_shields':'ANNUNCIATOR_STATE_MINOR_ON'}


class ShipCommandsTest(unittest.TestCase):
    def sent(self,text,game=GAME):
        kind,detail=match(text,game)
        self.assertEqual(kind,'propose',text);return detail.name

    def test_max_moves_power_and_does_not_switch_anything_on(self):
        game=catalog('v_power_set_shields_on','v_engineering_assignment_shields_increase','v_engineering_assignment_weapons_increase',
                     'v_engineering_assignment_engine_increase')
        for text,name in (('max shields','shields'),('Nexus, max power to shields','shields'),('maximize the weapons','weapons'),('max engines','engine')):
            self.assertEqual(self.sent(text,game),f'v_engineering_assignment_{name}_increase',text)
        self.assertEqual(self.sent('shields on',game),'v_power_set_shields_on')

    def test_only_max_wordings_are_held(self):
        from sc_copilot.ship_commands import maxed
        for text,system in (('max shields','shields'),('Nexus, max power to weapons','weapons'),('maximize the engines','engines')):
            self.assertEqual(maxed(text),system,text)
        for text in ('more power to shields','shields on','should i max shields','max shields and gear up'):
            self.assertIsNone(maxed(text),text)

    def test_flare_and_chaff(self):
        for text in ('deploy flare','Deploy flares.','launch a decoy','deploy flare deploy flare','Nexus, pop flares'):
            self.assertEqual(self.sent(text),DECOY,text)
        for text in ('deploy chaff','drop noise','Deploy shaft.'):
            self.assertEqual(self.sent(text),NOISE,text)
        self.assertEqual(wake_command('deploy flare',catalog=GAME),'instruction')
        self.assertIsNone(wake_command('deploy flare',('low confidence',),catalog=GAME))

    def test_countermeasure_names_and_counts(self):
        game=catalog(DECOY,NOISE,'v_attack1','v_weapon_countermeasure_launch')
        for verb in ('release','deploy','fire'):
            for words,target in [('decoy',DECOY),('decoys',DECOY),('flare',DECOY),('flares',DECOY),
                                 ('chaff',NOISE),('noise',NOISE),('noises',NOISE)]:
                phrase=verb+' '+words
                self.assertEqual(self.sent(phrase,game),target)
                self.assertEqual(wake_command(phrase,catalog=game),'instruction')
                self.assertEqual(match(phrase,catalog('v_attack1','v_weapon_countermeasure_launch'))[0],'say')
        for phrase in ('deploy 3 flares','deploy 3decoys','release two decoys','fire 4 countermeasures','deploy two noise'):
            kind,reply=match(phrase,game)
            self.assertEqual(kind,'say')
            self.assertIn('Nothing sent',reply)

    def test_selected_and_named_countermeasures(self):
        generic='v_weapon_countermeasure_launch'
        all_types=catalog(generic,NOISE,DECOY,'v_attack1')
        for phrase in ('countermeasure fire','fire countermeasure','deploy countermeasure','deploy countermeasutre'):
            self.assertEqual(self.sent(phrase,all_types),generic)
            self.assertIsNone(wake_command(phrase,['uncertain'],catalog=all_types))
            self.assertEqual(match(phrase,catalog('v_attack1','v_weapon_cycle_fwd'))[0],'say')
        for phrase,target in [('release noise',NOISE),('release chaff',NOISE),('release flare',DECOY),('deploy decoy',DECOY)]:
            self.assertEqual(self.sent(phrase,all_types),target)
            self.assertEqual(match(phrase,catalog(generic))[0],'say')

    def test_unnamed_countermeasure(self):
        for phrase in ('release noise','release chaff','release countermeasure','release flare'):
            kind,reply=match(phrase,catalog('v_lights','v_weapon_countermeasure_decoy_burst_increase'))
            self.assertEqual(kind,'say')
            self.assertIn('Nothing sent',reply)
            self.assertNotIn('Flare or chaff?',reply)
        kind,reply=match('deploy countermeasure',GAME)
        self.assertEqual(kind,'say');self.assertIn('Flare or chaff?',reply);self.assertIn('Nothing sent',reply)
        self.assertEqual(self.sent('deploy countermeasures',catalog('v_weapon_countermeasure_launch',DECOY)),'v_weapon_countermeasure_launch')
        self.assertEqual(match('deploy flare',catalog(NOISE))[0],'say')

    def test_scan_mode(self):
        for text in ('switch to radar','switch to scan','switch to scan mode','scan mode','switch to radar scan mode'):
            self.assertIsNotNone(instruction(text),text);self.assertEqual(self.sent(text),'v_set_scan_mode',text)
        self.assertEqual(self.sent('ping'),'v_invoke_ping')
        self.assertEqual(match('scan mode',catalog('v_toggle_scan_mode'))[0],'say')

    def test_talk_is_not_a_command(self):
        for text in ('how do i deploy flares','i need more flares','flares','should i deploy chaff','what is scan mode'):
            self.assertIsNone(parse(text),text)
        self.assertIsNone(model_pick(None,'deploy flare',GAME))

    def test_lights_said_as_a_statement(self):
        for text in ("i can't tell if my ship's lights are on or not",'I cant tell if my ships lights are on or not.',"i'm not sure if the lights are on"):
            self.assertEqual(answer(text,FRAME,True),'Yes, your exterior lights are on.',text)
            self.assertEqual(wake_command(text),'status',text)

    def test_power_pips_are_not_invented(self):
        for text in ('what does my power management look like',"What's my power management look like?",'where are my power pips','where are my power blocks','how many power pips are on'):
            said=answer(text,FRAME,True)
            self.assertIn("doesn't tell me how many pips",said,text);self.assertIn('Off: weapons',said)

    def test_status_and_what_happened(self):
        for text in ('current status','current ship status',"what's my current status"):
            self.assertIn('hull 76 percent',status_answer(text,FRAME,True),text)
        said=status_answer('what happened to my ship',FRAME,True)
        self.assertIn("doesn't tell me what caused it",said);self.assertIn('Switched off: weapons',said)
        self.assertEqual(wake_command('what happened to my ship'),'status')

    def test_power_and_flight_ready(self):
        game=catalog('v_flightready','v_power_set_on','v_power_set_off','v_power_set_shields_on','v_power_set_shields_off','v_power_toggle_shields',
                     'v_power_set_weapons_off','v_power_set_thrusters_on','v_engineering_assignment_shields_increase',
                     'v_engineering_assignment_weapons_decrease','v_engineering_assignment_engine_increase','v_engineering_assignment_reset')
        for text,name in (("let's fire it up",'v_flightready'),('Lets fire it up.','v_flightready'),('all systems on','v_flightready'),('start her up','v_flightready'),
                          ('flight ready','v_flightready'),('get us flight ready','v_flightready'),('all systems off','v_power_set_off'),('power down the ship','v_power_set_off'),
                          ('shields off','v_power_set_shields_off'),('turn the shields off','v_power_set_shields_off'),('raise shields','v_power_set_shields_on'),
                          ('turn off the weapons','v_power_set_weapons_off'),('engines on','v_power_set_thrusters_on'),
                          ('put more power into shields','v_engineering_assignment_shields_increase'),('more power to engines','v_engineering_assignment_engine_increase'),
                          ('less weapon power','v_engineering_assignment_weapons_decrease'),('reset power','v_engineering_assignment_reset'),('add a pip to shields','v_engineering_assignment_shields_increase'),
                          ('more pips in engines','v_engineering_assignment_engine_increase'),('remove a pip from weapons','v_engineering_assignment_weapons_decrease')):
            with self.subTest(text):self.assertEqual(self.sent(text,game),name,text);self.assertEqual(wake_command(text,catalog=game),'instruction',text)

    def test_flight_door_limits(self):
        from sc_copilot.ship_commands import unconfirmed
        game=catalog('v_toggle_all_doors','v_power_set_on','v_lock_all_doors')
        for phrase in ('flight ready','close exterior doors','close the ramp'):
            self.assertEqual(match(phrase,game)[0],'say')
        for phrase in ('flight systems ready','close exterior doors','close ramp','close rear ramp'):
            self.assertIsNone(wake_command(phrase,['uncertain'],catalog=game))
        for phrase in ('are flight systems ready','do not close exterior doors','is the ship flight ready','close interior doors'):
            self.assertIsNone(parse(phrase))
        self.assertIn('engines',unconfirmed('v_flightready',{'power_engines':False}))
        self.assertIn('open doors',unconfirmed('v_close_all_doors',{'door_open_state':'DOOR_OPEN_STATE_OPENED'}))
        self.assertFalse(unconfirmed('v_flightready',{}))
        self.assertIn('unlocked',unconfirmed('v_lock_all_doors',{'door_lock_state':'DOOR_LOCK_STATE_UNLOCKED'}))
        self.assertIn('locked',unconfirmed('v_unlock_all_doors',{'door_lock_state':'DOOR_LOCK_STATE_LOCKED'}))
        self.assertFalse(unconfirmed('v_lock_all_doors',{'door_open_state':'DOOR_OPEN_STATE_OPENED'}))

    def test_lamp_and_lights_are_separate(self):
        from sc_copilot.ship_commands import unconfirmed
        from sc_copilot.game_actions import needs_confirmation
        game=catalog('v_lights_on','v_lights_off','v_lights','v_light_amplification_on','v_light_amplification_off','v_light_amplification_toggle')
        for phrase,name in [('Turn LAMP on','v_light_amplification_on'),('enable night vision','v_light_amplification_on'),
                            ('L.A.M.P. off','v_light_amplification_off'),('night vision on','v_light_amplification_on'),
                            ('lights on','v_lights_on'),('ship lights off','v_lights_off'),('switch on the headlights','v_lights_on')]:
            self.assertEqual(self.sent(phrase,game),name)
            self.assertFalse(needs_confirmation(name,'risky','voice'))
            self.assertIsNone(wake_command(phrase,['uncertain'],catalog=game))
        for q in ('Are the lights on?','Is night vision on?','Is LAMP on?','Lights on?','do not enable night vision'):
            self.assertIsNone(match(q,game),q)
        self.assertEqual(match('night vision on',catalog('v_lights_on','v_light_amplification_toggle'))[0],'say')
        self.assertIn('still off',unconfirmed('v_light_amplification_on',{'ship_state':{'night_vision':False}}))
        self.assertFalse(unconfirmed('v_lights_off',{'vehicle_lights_enabled':False}))

    def test_what_has_no_switch_is_said(self):
        for text in ('turn off the coolers','life support off','radar on','turn off the gravity'):
            kind,reply=match(text,GAME);self.assertEqual(kind,'say',text);self.assertIn('nothing was sent',reply)
        self.assertEqual(match('shields off',catalog('v_power_toggle_shields'))[0],'none')   # a bare phrase never toggles
        for text in ('are the shields off','how do i turn off my shields','the shields are down again'):
            self.assertIsNone(parse(text),text)


if __name__=='__main__':unittest.main()
