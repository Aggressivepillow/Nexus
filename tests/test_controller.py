"""The traffic controller: who is being spoken to, what they may claim, and the way through the window (no game, audio or model)."""
import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as Action
from unittest.mock import patch

from sc_copilot.controller import CHARACTER,Desk,SPARE,VOICE,checked,claims,hail_action,pack,parse
from sc_copilot.game_log import Event


class Samples(list):
    """Stands in for a numpy array, which the Linux CI does not have."""
    def __mul__(self,factor):return Samples(x*factor for x in self)
    def __getitem__(self,key):return Samples(list.__getitem__(self,key)) if isinstance(key,slice) else list.__getitem__(self,key)


class WhoIsMeantTests(unittest.TestCase):
    def kinds(self,kind,*texts,**kw):
        for text in texts:
            call=parse(text,**kw);self.assertEqual(call and call.kind,kind,text)

    def test_landing_requests_need_no_name(self):
        self.kinds('land','Requesting landing.','Request landing permission','requesting permission to land at Area18','Permission to land?','Nexus, request landing',
                   'Control, requesting landing','Tower, this is Vega requesting landing permission.','ATC, can I get a hangar?','Hey tower, coming in to land.',
                   'Ask the tower for landing permission.','control requesting landing','A.T.C., we\'d like to land please.')
        self.kinds('leave','Requesting takeoff.','request departure','Control, ready for departure.','Tower, requesting permission to take off','ask control for departure clearance')
        self.kinds('hail','Call the tower.','Contact ATC','hail landing services','Control, open the hangar doors.')

    def test_questions_for_the_controller(self):
        self.kinds('cleared','Am I cleared to land?','Are we cleared for takeoff?','Is my hangar ready yet?','Do I have a landing pad yet?','Tower, am I good to go?','Control, any word yet?','did they assign me a hangar')
        self.kinds('which','Which hangar is mine?',"What's my hangar number?",'Tower, where do I land?')
        self.kinds('queue','Where am I in the hangar queue?','Control, am I next?')
        self.kinds('hello','Control, do you read?','Hey tower','Tower, radio check.')
        self.kinds('who','Tower, who is this?')

    def test_anything_else_said_to_them(self):
        call=parse('Tower, how do I land at Lorville?');self.assertEqual((call.kind,call.rest),('talk','how do I land at Lorville?'))
        self.assertEqual(parse('What should I watch for at Orison, control?').rest,'What should I watch for at Orison?')
        self.kinds('talk','ATC how do I dock with a station')

    def test_ordinary_talk_and_ship_requests_stay_with_the_computer(self):
        for text in ('Control surfaces are damaged','The tower of Babel','I want to land','I want to land at Lorville tonight','landing gear down','Lower the landing gear','How do I land?',
                     'Nexus, how is my fuel?','traffic control is busy today','hey, control the lights','controls feel heavy','toggle cruise control','cruise control on','Ground control to Major Tom',
                     'I need a hangar','where am I','thanks','say again','open the hangar doors','don\'t request landing','should I request landing?','is my hangar open?','/ship Gladius',
                     'can we go now','fire control, target lost','take control','','x'*500,None):self.assertIsNone(parse(text),text)

    def test_short_replies_count_only_after_the_controller_spoke(self):
        self.kinds('thanks','Thanks.','copy that thanks',recent=True);self.kinds('again','Say again?',recent=True)
        self.assertIsNone(parse('Nexus, thank you',recent=True))

    def test_the_computer_answers_when_it_is_named(self):
        self.assertTrue(parse('Nexus, am I cleared to land?').computer);self.assertFalse(parse('Am I cleared to land?').computer)

    def test_switch(self):
        self.kinds('off','Turn off the traffic controller.','disable traffic control');self.kinds('on','Nexus, turn on the traffic controller','switch ATC on')


class HailTests(unittest.TestCase):
    def pick(self,kind,*names):
        found=hail_action([Action(name=n) for n in names],kind);return found and found.name

    def test_only_a_plain_traffic_control_action_is_used(self):
        both=('v_toggle_landing_system','v_atc_request','v_atc_request_landing','v_atc_request_takeoff','v_atc_loading_area_request')
        self.assertEqual(self.pick('land',*both),'v_atc_request_landing');self.assertEqual(self.pick('leave',*both),'v_atc_request_takeoff')
        self.assertEqual(self.pick('leave','v_atc_request','v_atc_request_landing'),'v_atc_request')
        self.assertIsNone(self.pick('leave','v_atc_request_landing'))
        self.assertIsNone(self.pick('land','v_toggle_landing_system','v_deploy_landing_system','v_atc_loading_area_request','v_lock_target'))


class DeskTests(unittest.TestCase):
    """Nothing is called requested, queued or ready unless it was seen."""
    def ask(self,desk,text,now,**kw):return desk.answer(parse(text),now,**kw)

    def test_nothing_known(self):
        d=Desk();reply=self.ask(d,'am I cleared to land?',100);self.assertIn('nothing confirmed',reply);self.assertIn('requesting landing',reply)
        self.assertIn("can't hear",self.ask(d,'am I cleared to land?',100,listening=False));self.assertIn("don't have a queue number",self.ask(d,'tower, am I next?',100))
        for text in (reply,d.sending('land'),d.sending('leave')):self.assertFalse(claims(text),text)

    def test_each_step_is_reported_as_seen(self):
        d=Desk();d.update({'landed':False});d.sent('land',100)
        self.assertIn('Nothing confirmed yet. Your landing call went out about 2 minutes ago',self.ask(d,'am I cleared to land?',220))
        d.event(Event('hangar-queue',amount=3),230);self.assertIn('number 3',self.ask(d,'am I cleared to land?',240));self.assertIn('number 3',self.ask(d,'tower, am I next?',240))
        d.event(Event('hangar-ready'),300);self.assertIn('called ready just now',self.ask(d,'am I cleared to land?',310))
        self.assertIn("number doesn't reach me",self.ask(d,'which hangar is mine?',310))
        d.update({'landed':True});self.assertIn('nothing confirmed',self.ask(d,'am I cleared to land?',320));self.assertIn('requesting departure',self.ask(d,'am I cleared to land?',320))

    def test_old_news_is_not_repeated(self):
        d=Desk();d.event(Event('hangar-ready'),0);self.assertIn('nothing confirmed',self.ask(d,'am I cleared to land?',601))
        d.event(Event('hangar-ready'),700);d.sent('land',710);self.assertIn('Nothing confirmed yet',self.ask(d,'am I cleared to land?',720))

    def test_news_adds_no_claim(self):
        d=Desk();self.assertEqual(d.news('hangar-ready','Your hangar is ready.',False),'Your hangar is ready.');self.assertIn('Follow the marker',d.news('hangar-ready','Your hangar is ready.',True))
        self.assertEqual(self.ask(d,'tower, say again',1),'Nothing to repeat yet. Go ahead.')


class ModelAnswerTests(unittest.TestCase):
    def test_made_up_arrangements_are_removed(self):
        for text in ("You're cleared to land.",'You are now clear for departure.','Hangar 7 is yours.','Head for pad two.','Your hangar is ready.','I\'ve assigned you a slot.','Landing permission granted.',
                     'Your landing request has been received.','I have requested landing for you.',"When you're ready, you're cleared to land.",'You\u2019re next in line.','Cleared to land, Vega.','Permission to land granted.'):
            self.assertTrue(claims(text),text);self.assertEqual(checked(text,'Nothing confirmed.'),'Nothing confirmed.',text)

    def test_advice_stays(self):
        for text in ('Wait until your hangar is assigned, then follow the marker.','Call Landing Services and slow down.','Do not come in before you are cleared to land.','Lower your gear early and keep the nose level.',
                     'Lorville has a no-fly zone, so take the marked lane.','Request landing from about five kilometers out.'):
            self.assertFalse(claims(text),text);self.assertEqual(checked(text),text)
        self.assertEqual(checked("Slow down. You're cleared to land. Gear down.",'Nothing confirmed.'),'Nothing confirmed. Slow down. Gear down.')

    def test_the_character_carries_the_rule(self):
        tone=pack(CHARACTER,True).tone;self.assertIn('Marlow',tone);self.assertIn('never say that a landing',tone)

    def test_the_model_is_asked_as_the_controller(self):
        from sc_copilot.core import Knowledge,answer
        class Provider:
            def chat(self,messages):self.messages=messages;return 'Slow and level.'
        with tempfile.TemporaryDirectory() as folder:
            provider=Provider();answer('how do I land at a station?',Knowledge(Path(folder)/'k.sqlite3'),provider,speaker=CHARACTER)
        system=provider.messages[0]['content'];self.assertTrue(system.startswith('You are Marlow,'));self.assertIn('never say that a landing',system);self.assertNotIn('Identify yourself as Nexus',system)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class DesktopTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.app=QApplication.instance() or QApplication([])
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        p=patch.object(desktop,'DATA',Path(self.tmp.name));p.start();self.addCleanup(p.stop)
        self.w=w=desktop.Window();self.addCleanup(w.close);self.spoken=[]
        w.speak=lambda text,**kw:self.spoken.append((text,kw.get('voice')));w.can_speak_notice=lambda urgent=False:True;w.background_authorized=lambda origin:True
        self.sent=[];w.start_action_worker=lambda work,switch=True:self.sent.append(work)

    def catalog(self,*names):
        from sc_copilot.official_telemetry import Action as Listed
        self.w.action_catalog=tuple(Listed(n,'vehicle',False) for n in names);self.w.telemetry_passphrase='x'

    def hear(self,text):
        self.spoken.clear();self.w.submit_background_voice(text,origin='wake');return self.spoken[0] if self.spoken else None

    def test_a_landing_call_goes_out_once_and_is_answered_by_the_controller(self):
        self.catalog('v_toggle_landing_system','v_atc_request');text,voice=self.hear('Requesting landing.')
        self.assertEqual(len(self.sent),1);self.assertEqual(voice,VOICE);self.assertIn('going out now',text);self.assertIsNone(self.w.crew.desk.asked)
        self.w.crew.result('Game action v_atc_request: Sent to the game.');self.assertIn('Nothing confirmed yet',self.hear('Am I cleared to land?')[0])
        self.w.reactions.events=lambda now:[Event('hangar-ready')];self.w.reactions.tick()
        self.assertEqual(self.spoken[-1],('Your hangar is ready.',VOICE));self.assertIn('Control: Your hangar is ready.',self.w.output.toPlainText())
        self.assertIn('called ready just now',self.hear('Tower, am I cleared?')[0]);self.assertIsNone(self.hear('Nexus, am I cleared to land?')[1])

    def test_a_failed_call_is_said_by_the_ship_computer(self):
        self.catalog('v_atc_request');self.hear('Requesting landing.');self.spoken.clear()
        self.w.crew.result('Game action v_lights: Sent to the game.');self.assertEqual(self.spoken,[])
        self.w.crew.result('Game action v_atc_request: The game rate-limited this action. Wait a moment.')
        self.assertIn('did not go through',self.spoken[0][0]);self.assertIsNone(self.spoken[0][1]);self.assertIsNone(self.w.crew.desk.asked)

    def test_no_way_to_call_is_said_plainly(self):
        self.assertIn('Nothing was sent',self.hear('Requesting landing.')[0])
        self.catalog('v_toggle_landing_system');text,voice=self.hear('Control, requesting landing.');self.assertIn('Nothing was sent',text);self.assertIsNone(voice);self.assertEqual(self.sent,[])

    def test_badly_heard_words_never_call_the_station(self):
        crew=self.w.crew;self.assertTrue(crew.wants('requesting landing'));self.assertFalse(crew.wants('requesting landing',('low confidence',)));self.assertFalse(crew.wants('requesting landing',(),'followup'))
        self.assertTrue(crew.wants('am I cleared to land',('low confidence',)));self.assertFalse(crew.wants('turn off the traffic controller',('low confidence',)));self.assertFalse(crew.wants('Tower, how do I land?'))

    def test_the_open_microphone_lets_these_phrases_through(self):
        import json
        w=self.w
        def heard(text,*warnings):
            w.background_pending=None;w.transcription_generation=w.transcript_gate.generation;w.background_capture=True;w.background_origin='wake';w.wake_capture=True;w.open_heard=True
            w.transcript(json.dumps({'text':text,'warnings':list(warnings)}));return w.background_pending
        for text in ('Requesting landing.','Tower, do you read?','Tower, how do I land at Lorville?','Am I cleared to land?'):self.assertEqual(heard(text),(text,'wake'))
        self.assertIsNone(heard('Control surfaces are damaged.'));self.assertIsNone(heard('Requesting landing.','low confidence'))

    def test_switched_off_everything_stays_with_the_computer(self):
        from sc_copilot.settings import load
        self.assertIn('off',self.hear('Turn off the traffic controller.')[0]);self.assertIs(load(self.w.settings_path)['controller'],False)
        self.assertIsNone(self.w.crew.parse('requesting landing'));self.assertEqual(self.w.crew.address('Tower, how do I land?'),('Tower, how do I land?',None))
        self.w.reactions.events=lambda now:[Event('hangar-ready')];self.w.reactions.tick();self.assertEqual(self.spoken[-1],('Your hangar is ready.',None))
        self.assertIn('Marlow',self.hear('Turn on the traffic controller.')[0]);self.assertIsNotNone(self.w.crew.parse('requesting landing'))

    def test_a_question_for_the_controller_is_answered_in_their_voice_without_invented_clearance(self):
        from sc_copilot import desktop
        asked={}
        def fake(question,*a,**kw):asked.update(kw,question=question);return "Come in slow. You're cleared to land."
        with patch.object(desktop,'answer',fake),patch.object(self.w,'run_job',side_effect=lambda work,done:done(work()) or True):
            text,voice=self.hear('Tower, how do I land at Lorville?')
            self.assertEqual(voice,VOICE);self.assertIn('Come in slow.',text);self.assertNotIn("You're cleared",text);self.assertEqual(asked['question'],'how do I land at Lorville?');self.assertEqual(asked['speaker'],CHARACTER)
            self.spoken.clear();self.w.question.setText('Tower, how do I land at Lorville?');self.w.ask()
            self.assertEqual(self.spoken[0][1],VOICE);self.assertNotIn("You're cleared",self.w.output.toPlainText())

    def test_typed_call_and_a_ship_question_said_to_the_tower(self):
        self.w.question.setText('Tower, do you read?');self.w.ask();self.assertEqual(self.spoken[0][1],VOICE);self.assertIn('Control: ',self.w.output.toPlainText())
        self.assertIsNone(self.hear('Tower, is my landing gear up?')[1])

    def test_the_two_never_share_a_voice(self):
        self.w.kokoro_voice.setCurrentIndex(self.w.kokoro_voice.findData(VOICE));self.assertEqual(self.w.crew.voice(),SPARE)


class SpeakerTests(unittest.TestCase):
    def test_another_voice_for_one_line_keeps_the_ready_warnings(self):
        import threading
        from sc_copilot.kokoro_voice import Speaker
        used=[]
        class Engine:
            def synth(self,text,speed,voice,mood='calm',strength=1.0):used.append((text,voice));return Samples([0.0]*10)
        class Out:
            def __init__(self,device):pass
            def write(self,block):pass
            def close(self):pass
        done=threading.Event();s=Speaker(Engine,Out,lambda kind,gen:done.set() if kind=='finished' else None);s.configure(voice='nexus_signature')
        s.say('Hold clear.',voice=VOICE);self.assertTrue(done.wait(5));self.assertIn(('Hold clear.',VOICE),used);key=s.ready_key
        done.clear();s.say('Fuel is fine.');self.assertTrue(done.wait(5));self.assertIn(('Fuel is fine.','nexus_signature'),used);self.assertIs(s.ready_key,key)
        with self.assertRaises(ValueError):s.say('x',voice='nobody')


class PauseTests(unittest.TestCase):
    """Owner report 2026-12-22: "it's like a run on sentence". Commas get time inside the model, sentences get silence between them."""
    def test_a_comma_and_its_space_share_the_pause(self):
        from sc_copilot.kokoro_voice import holds,tokens_for
        ids=tokens_for('hiɹ, ju.')[0];held=holds(ids,0.3)
        self.assertEqual(len(held),len(ids)+2);self.assertEqual(sum(held),12);self.assertEqual([i for i,h in enumerate(held) if h],[4,5]);self.assertEqual(sum(holds(ids,0)),0)

    def test_the_model_gets_the_extra_input_only_when_it_is_the_known_one(self):
        from sc_copilot import kokoro_mood as k
        model=k._field(7,k._node('Clip',('x',),k.LENGTHS)+k._node('Cast',(k.LENGTHS,),'y'));out=k.pausable(model)
        self.assertIn(k.HOLD.encode(),out);self.assertEqual(out.count(k._field(2,k.LENGTHS)),1);self.assertIn(k._field(1,k.LENGTHS),out)
        self.assertIsNone(k.pausable(b'not a model'));self.assertIsNone(k.pausable(model*2))

    @patch('sc_copilot.kokoro_voice.TAIL',0)      # the closing silence has its own test (test_voice_mood)
    def test_silence_between_sentences_but_not_before_the_first_or_in_an_alarm(self):
        import threading
        from sc_copilot.kokoro_voice import RATE,Speaker
        from sc_copilot.voice_mood import MOODS,PAUSES
        self.assertEqual(set(PAUSES),set(MOODS));played=[]
        class Engine:
            def synth(self,*a,**kw):return Samples([1.0]*100)
        class Out:
            def __init__(self,device):pass
            def write(self,block):played.append(len(block))
            def close(self):pass
        done=threading.Event();s=Speaker(Engine,Out,lambda kind,gen:done.set() if kind=='finished' else None);s.configure(voice='nexus_signature')
        for mood,extra in (('calm',int(RATE*PAUSES['calm'][1])),('urgent',0)):
            s.stop();played.clear();done.clear()
            with s.lock:s.pending+=1          # hold "finished" until both are queued
            s.say('One.',mood);s.say('Two.',mood)
            with s.lock:s.pending-=1
            end=time.monotonic()+5
            while s.active() and time.monotonic()<end:time.sleep(.01)
            self.assertEqual(sum(played),200+extra,mood)


if __name__=='__main__':unittest.main()
