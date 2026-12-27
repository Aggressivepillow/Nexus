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

    def test_unnamed_countermeasure(self):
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

    def test_what_has_no_switch_is_said(self):
        for text in ('turn off the coolers','life support off','radar on','turn off the gravity'):
            kind,reply=match(text,GAME);self.assertEqual(kind,'say',text);self.assertIn('nothing was sent',reply)
        self.assertEqual(match('shields off',catalog('v_power_toggle_shields'))[0],'none')   # a bare phrase never toggles
        for text in ('are the shields off','how do i turn off my shields','the shields are down again'):
            self.assertIsNone(parse(text),text)


if __name__=='__main__':unittest.main()
