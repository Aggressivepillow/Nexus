"""Questions about the ship right now, answered from telemetry. Synthetic frames in the game's own message format; no live game."""
import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock,patch
from sc_copilot.ship_state import answer,asks,parse

HAS_GRPC=importlib.util.find_spec('google.protobuf') is not None if importlib.util.find_spec('google') else False
# (question, the player's own command that sounds most like it)
PAIRS=(('Is my landing gear up?','Landing gear up'),('is my landing gear up','raise the landing gear'),('Are my doors locked?','Lock my doors'),
       ('did I lock the doors','lock the doors'),('can you check if my doors are locked','can you lock my doors'),('Are the doors open?','open the doors'),
       ('are my lights on','turn my lights on'),('did I turn off the lights','turn off the lights'),('could you tell me if the lights are off','could you turn the lights off'),
       ('is my power on','power on'),('did I turn the engines off','turn the engines off'),('is cruise control on','turn on cruise control'),
       ('is my speed limiter on','turn on the speed limiter'),('am I decoupled','turn on decoupled mode'),('gear down?','gear down'),('Lights on?','lights on'),
       ('have I retracted the landing gear','retract the landing gear'))
GENERAL=('what is quantum fuel','what are shields','what is VTOL','what is radar','what are decoys','what is cruise control','what is power','what is coupled mode',
         'how do shields work','how fast is the Gladius','how much fuel does a Carrack hold','what shields should I put on my Gladius','is quantum on sale',
         'what is the speed of the Gladius',"what's my crimestat",'tell me about shields','how about flares','make sure my doors are locked','/ship Gladius','',None,'x'*400)
ENDINGS=('','?','.',' right now?')


def catalog():
    from sc_copilot.official_telemetry import Action
    return tuple(Action(n,'flight',False) for n in ('v_toggle_landing_system','v_deploy_landing_system','v_retract_landing_system','v_toggle_all_doors','v_lock_all_doors',
        'v_unlock_all_doors','v_open_all_doors','v_close_all_doors','v_toggle_all_doorlocks','v_lights','v_power_toggle','v_power_toggle_thrusters','v_power_toggle_shields',
        'v_ifcs_toggle_cruise_control','v_ifcs_speed_limiter_toggle','v_ifcs_toggle_vector_decoupling','v_self_destruct','v_eject'))


class ParseTests(unittest.TestCase):
    def test_questions_are_recognised(self):
        for text,topic,word in (('Is my landing gear up?','gear','up'),('are my doors locked','doors','locked'),('Nexus, is my gear down?','gear','down'),
                                ('did I leave my lights on','lights','on'),('is my ship locked','doors','locked'),('did I forget to lock the doors','doors','unlocked'),
                                ('is the ramp down','doors','open'),('is the gear up or down','gear',None),('are my shields okay','shields','holding'),
                                ('how fast am I going','speed',None),('am I low on quantum fuel','quantum_fuel','low'),('what mode am I in','mode',None),
                                ('is anyone targeting me','targeted',None),('how many flares do I have left','decoys',None),('check my fuel','fuel',None),('what is my boost','boost',None),("what's my quantum fuel",'quantum_fuel',None)):
            with self.subTest(text=text):
                found=parse(text);self.assertIsNotNone(found);self.assertEqual((found['topic'],found['word']),(topic,word))

    def test_general_questions_and_commands_are_left_alone(self):
        for text in GENERAL+tuple(command for _,command in PAIRS):
            with self.subTest(text=text):self.assertIsNone(parse(text))

    def test_long_input_is_quick(self):
        start=time.perf_counter()
        for text in ('is my '+'still '*24+'x','are '+'the my '*20+'?','is my ship '+'really '*18):parse(text)
        self.assertLess(time.perf_counter()-start,1)


class NeverAnActionTests(unittest.TestCase):
    def test_question_and_command_pairs(self):
        from sc_copilot.action_intent import instruction,match
        from sc_copilot.conversation import handle
        from sc_copilot.game_actions import DEFAULT_BINDINGS,parse as action_parse
        from sc_copilot.session_memory import SessionMemory
        actions=catalog();bindings={**DEFAULT_BINDINGS,**{normal:'v_lights' for normal in ('gear down','lights on','landing gear up','is my gear up')}}
        for question,command in PAIRS:
            for ending in ENDINGS if len(question.split())>3 else ('?',):
                text=question.rstrip('?')+ending
                with self.subTest(question=text):
                    self.assertTrue(asks(text));self.assertIsNone(instruction(text));self.assertIsNone(match(text,actions));self.assertIsNone(action_parse(text,actions,bindings))
                    result=handle(SessionMemory(),text,catalog=actions)
                    self.assertTrue(result is None or result[0]=='reply',result)
            with self.subTest(command=command):
                self.assertFalse(asks(command));self.assertTrue(instruction(command) is not None or action_parse(command,actions,bindings) is not None)

    def test_the_model_is_not_asked_to_pick_an_action_for_a_question(self):
        from sc_copilot.action_intent import model_pick
        provider=MagicMock()
        for question,_ in PAIRS:
            self.assertIsNone(model_pick(provider,question,catalog()),question)
        self.assertEqual(provider.mock_calls,[])


@unittest.skipUnless(HAS_GRPC,'protobuf not installed')
class RealFrameTests(unittest.TestCase):
    """Built and read back as the game's own message, so a false or zero value is missing from the bytes as it is in play."""
    def read(self,fill=lambda v,m:None):
        from sc_copilot.live_telemetry import project
        from sc_copilot.official_telemetry import response_class
        cls=response_class();msg=cls();v=msg.vehicle.state;v.class_name='AEGS_Sabre_Raven';v.name='Aegis Sabre Raven';v.type=1;fill(v,msg)
        return project(cls.FromString(msg.SerializeToString()))

    def check(self,values,expected):
        for text,reply in expected.items():
            with self.subTest(text=text):self.assertEqual(answer(text,values,True),reply)

    def test_parked_and_shut(self):
        def fill(v,m):
            v.flight.state.is_landed=True;v.flight.state.gear=3;v.doors.open_state=2;v.doors.lock_state=2;v.lights_enabled=True;v.power.life_support=True
            v.flight.instruments.hydrogen_fuel=1
        self.check(self.read(fill),{'is my landing gear up?':'No, your landing gear is down.','is my gear down':'Yes, your landing gear is down.','are my doors locked':'Yes, your doors are locked and closed.',
            'are my doors open':'No, your doors are closed and locked.','are my lights on':'Yes, your exterior lights are on.','have I landed':'Yes, you are landed.',
            'is my power on':'No, your power plant is off.','are my engines on':'No, your engines are off.','how fast am I going':'You are standing still.','how high am I':'You are on the ground.',
            'is my tank full':'Yes, your hydrogen fuel is at 100 percent.','is my cargo ramp down':'No, your doors are closed and locked. Your ship reports all its doors together, not one by one.'})

    def test_flying(self):
        def fill(v,m):
            f=v.flight;f.state.gear=1;f.instruments.speed=212;f.instruments.hydrogen_fuel=.2;f.instruments.quantum_fuel=.4;f.instruments.radar_altitude=850;f.instruments.vertical_speed_indicator=-12
            f.instruments.heading=271;f.settings.ifcs_coupled.active=True;f.settings.ifcs_cruise_mode.enabled=True;f.settings.ifcs_esp.SetInParent();v.shields.SetInParent();v.health=.9
            v.annunciators.misl=5;v.annunciators.prox=1;v.master_mode.mode=1;v.doors.open_state=1;v.doors.lock_state=1
            m.weapons.countermeasures.add(type=1,amount=12);m.weapons.countermeasures.add(type=2);m.weapons.weapons.add(ready_to_fire=True);m.weapons.weapons.add()
        self.check(self.read(fill),{'is my gear up':'Yes, your landing gear is up.','are my doors locked':'No, your doors are unlocked and open.','are my lights on':'No, your exterior lights are off.',
            'am I landed':'No, you are not landed.','how fast am I going':'You are doing 212 meters per second.','how high am I':'You are 850 meters above the ground.','am I climbing':'No, you are descending at 12 meters per second.',
            "what's my heading":'Your heading is 271 degrees.','am I low on fuel':'Yes, your hydrogen fuel is at 20 percent, and your quantum fuel is at 40 percent.','am I low on quantum fuel':'No, your quantum fuel is at 40 percent.',
            'are my shields up':'No, your shields are down.','is my ship damaged':'Yes, your hull is at 90 percent.','is there a missile':'Your missile warning is on, so one is after you.',
            'am I about to hit something':'Your proximity warning is off.','am I decoupled':'No, you are flying coupled.','is cruise control on':'No, cruise control is off.',
            'is my esp on':"No, aim assist (ESP) isn't available on this ship right now.",'how many flares do I have left':'You have 12 decoys left.','do I have any chaff left':'You have no noise charges left.',
            'are my guns ready':'No, 1 of 2 are ready to fire.','what mode am I in':'You are in NAV mode, still switching over.','what ship am I flying':'You are in the Aegis Sabre Raven.'})

    def test_what_the_ship_does_not_send_is_said_not_guessed(self):
        values=self.read()
        for text in ('is my gear up','are my doors locked','are my shields up','is my power on','how fast am I going','have I landed','is my hull damaged','am I in nav mode','is there a missile'):
            with self.subTest(text=text):
                reply=answer(text,values,True);self.assertFalse(reply.startswith(('Yes','No,')),reply);self.assertRegex(reply,"isn't")
        self.assertIn("can't see who",answer('is anyone targeting me',values,True));self.assertIn('ammunition',answer('how much ammo do I have',values,True))
        half=self.read(lambda v,m:setattr(v.doors,'open_state',2))
        self.assertEqual(answer('are my doors locked',half,True),"Your ship isn't reporting the door locks. The doors are closed.")

    def test_gear_in_motion_is_neither(self):
        values=self.read(lambda v,m:setattr(v.flight.state,'gear',4))
        self.assertEqual(answer('is my gear up',values,True),'Your landing gear is on its way up.')

    def test_quantum(self):
        for state,question,start in (('idle','is my quantum drive spooled','No, '),('idle','is my quantum drive ready','Yes, '),('off','is my quantum drive on','No, '),
                                     ('traveling','am I in quantum','Yes, '),('cooldown','am I in quantum','No, ')):
            with self.subTest(state=state,question=question):self.assertTrue(answer(question,dict(self.read(),qt_state=state),True).startswith(start))

    def test_stale_offline_and_on_foot(self):
        self.assertIn('no live telemetry',answer('are my doors locked',{},False,'telemetry not connected'))
        self.assertIn('no live telemetry',answer('is my gear up',self.read(),False,'Receiving frames'))
        self.assertIn("can't see a ship",answer('is my gear up',{'actor_heart_rate':70},True))
        self.assertIsNone(answer('what is VTOL',{},False))


@unittest.skipUnless(importlib.util.find_spec('PySide6') and HAS_GRPC,'Qt or protobuf not installed')
class DesktopTests(unittest.TestCase):
    LIVE={'ship_class':'AEGS_Sabre_Raven','landing_gear':'VEHICLE_COMPONENT_DEPLOYMENT_STATE_RETRACTED','door_open_state':'DOOR_OPEN_STATE_CLOSED','door_lock_state':'DOOR_LOCK_STATE_UNLOCKED','ship_state':{'vehicle_lights_enabled':False}}
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.app=QApplication.instance() or QApplication([]);self.tmp=tempfile.TemporaryDirectory()
        self.data=patch.object(desktop,'DATA',Path(self.tmp.name));self.data.start();self.w=w=desktop.Window()
        w.action_catalog=catalog();w.live_worker=MagicMock();w.live_stop=MagicMock();w.live_stop.is_set.return_value=False
        self.snap=patch.object(w.live_state,'snapshot',return_value=('Receiving frames',self.LIVE,True));self.snap.start()
        self.sent=[patch.object(w,name).start() for name in ('propose_chat_action','send_or_ask','send_chain','run_job')]
        self.speak=patch.object(w,'speak').start()

    def tearDown(self):
        patch.stopall();self.w.live_worker=self.w.live_stop=None;self.w.worker=None;self.w.close();self.app.processEvents();self.tmp.cleanup()

    def test_typed_question_is_answered_without_model_or_action_even_while_busy(self):
        for busy in (None,MagicMock()):
            self.w.worker=busy;self.w.question.setText('Are my doors locked?');self.w.ask()
            self.assertIn('No, your doors are unlocked and closed.',self.w.output.toPlainText());self.assertEqual(self.w.question.text(),'');self.w.output.clear()
        self.assertFalse(any(s.called for s in self.sent))

    def test_spoken_question_never_reaches_an_action_and_the_command_does(self):
        w=self.w
        with patch.object(w,'background_authorized',return_value=True):
            for origin in ('wake','followup'):
                self.speak.reset_mock();w.submit_background_voice('Is my landing gear up?',origin=origin);self.speak.assert_called_once_with('Yes, your landing gear is up.',followup=False)
            self.assertFalse(any(s.called for s in self.sent))
            self.sent[0].return_value='Sent.';w.submit_background_voice('Lock my doors.',origin='wake')
        self.assertEqual(self.sent[0].call_args[0][0].name,'v_lock_all_doors')

    def test_short_phrases_say_the_state_and_wait_for_yes(self):
        w=self.w;self.sent[0].return_value='Sent.'
        with patch.object(w,'background_authorized',return_value=True):
            for heard in ('Gear down.','Gear down?','Landing gear down'):
                with self.subTest(heard=heard):
                    self.sent[0].reset_mock();self.speak.reset_mock();w.submit_background_voice(heard,origin='wake')
                    self.assertEqual(self.speak.call_args[0][0],'Your landing gear is up. Do you want it down?');self.assertFalse(any(s.called for s in self.sent))
                    w.submit_background_voice('Yes.',origin='followup');self.assertEqual(self.sent[0].call_args[0][0].name,'v_deploy_landing_system')
            self.sent[0].reset_mock()
            w.submit_background_voice('Gear down',origin='wake');w.submit_background_voice('No.',origin='followup')
            w.submit_background_voice('Gear up',origin='wake');self.assertEqual(self.speak.call_args[0][0],'Your landing gear is up.')
            self.assertFalse(w.session_memory.expects());self.assertFalse(any(s.called for s in self.sent))
            # An answered question ends an older offer, so a later "yes" can't run it.
            w.submit_background_voice('Doors locked',origin='wake');w.submit_background_voice('Is my gear up?',origin='wake')
            self.assertFalse(w.session_memory.expects())

    def test_a_saved_phrase_acts_unless_it_sounds_like_a_question_or_is_already_so(self):
        w=self.w;w.action_bindings={'gear down':'v_toggle_landing_system','gear up':'v_toggle_landing_system'}
        self.assertIsNone(w.ship_question('Gear down.','voice'));self.assertIn('Do you want it down?',w.ship_question('Gear down?','voice'))
        self.assertEqual(w.ship_question('Gear up.','voice'),'Your landing gear is up.')

    def test_every_offer_matches_the_right_action(self):
        from sc_copilot.action_intent import match
        from sc_copilot.ship_state import OFFERS
        want={'raise':'v_retract_landing_system','lower':'v_deploy_landing_system','lock':'v_lock_all_doors','unlock':'v_unlock_all_doors','open':'v_open_all_doors','close':'v_close_all_doors','turn':'v_lights'}
        for command,_ in OFFERS.values():
            with self.subTest(command=command):kind,action=match(command,catalog());self.assertEqual((kind,action.name),('propose',want[command.split()[0]]))

    def test_uncertain_speech_may_ask_but_not_act(self):
        from sc_copilot.copilot_voice import wake_command
        self.assertEqual(wake_command('Gear up?',('low confidence',),catalog=catalog()),'status')
        self.assertIsNone(wake_command('Gear up',('low confidence',),catalog=catalog()));self.assertEqual(wake_command('Gear up',(),catalog=catalog()),'offer')
        self.assertIsNone(wake_command('Raise the landing gear',('low confidence',),catalog=catalog()))


if __name__=='__main__':unittest.main()
