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
        for text in ('what does my power management look like',"What's my power management look like?",'where are my power pips','how many power pips are on'):
            said=answer(text,FRAME,True)
            self.assertIn("doesn't tell me how many pips",said,text);self.assertIn('Off: weapons',said)

    def test_status_and_what_happened(self):
        for text in ('current status','current ship status',"what's my current status"):
            self.assertIn('hull 76 percent',status_answer(text,FRAME,True),text)
        said=status_answer('what happened to my ship',FRAME,True)
        self.assertIn("doesn't tell me what caused it",said);self.assertIn('Switched off: weapons',said)
        self.assertEqual(wake_command('what happened to my ship'),'status')


if __name__=='__main__':unittest.main()
