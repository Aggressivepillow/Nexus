"""Voice replies: short spoken style in core, streamed sentences into Kokoro, end-of-speech capture and settings.

Logic only: no microphone, speaker, Ollama or game is used, so this does not stand in for live acceptance.
"""
import importlib.util
import json
import os
import tempfile
import threading
import time
import unittest
from sc_copilot.intelligence import preferences
from sc_copilot.personality_packs import PACKS
from pathlib import Path
from unittest.mock import MagicMock, patch

from sc_copilot import core
from sc_copilot.core import Knowledge, Ollama, answer, SPOKEN_PREDICT, SPOKEN_STYLE
from sc_copilot.settings import validate


class StreamingOllama(Ollama):
    def __init__(self):
        super().__init__('qwen2.5:14b','balanced');self.seen=[]
    def _chat(self,messages,cancel=None,progress=None,on_text=None):
        self.seen.append((messages,self.performance,cancel is not None))
        for part in ('The Gladius ','has no cargo [1]. ','Fly safe.'):
            if on_text:on_text(part)
        self.last_metrics={'load_duration_ms':12.0}
        return 'The Gladius has no cargo [1]. Fly safe.'
    def chat(self,messages):return self._chat(messages)


class SpokenAnswerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);p=Path(self.tmp.name)
        self.kb=Knowledge(p/'kb.sqlite');data=p/'data.json'
        data.write_text(json.dumps({'ships':[{'name':'Gladius','cargo_capacity':0,'version':'test'}]}));self.kb.ingest(data)

    def test_spoken_reply_is_short_styled_and_streamed(self):
        provider=StreamingOllama();deltas=[];metrics=[]
        result=answer('Does the Gladius have cargo space?',self.kb,provider,cancel=threading.Event(),spoken=True,on_text=deltas.append,on_metrics=metrics.append)
        messages,performance,streamed=provider.seen[-1]
        self.assertTrue(streamed);self.assertIn(SPOKEN_STYLE,messages[0]['content'])
        self.assertEqual(performance[1],SPOKEN_PREDICT);self.assertEqual(''.join(deltas),'The Gladius has no cargo [1]. Fly safe.')
        self.assertEqual(metrics,[{'load_duration_ms':12.0}]);self.assertTrue(result.startswith('The Gladius has no cargo.\n'),result)   # the reply keeps the fact, not the mark or the sign-off

    def test_typed_reply_unchanged(self):
        provider=StreamingOllama()
        answer('Does the Gladius have cargo space?',self.kb,provider)
        messages,performance,streamed=provider.seen[-1]
        self.assertFalse(streamed);self.assertNotIn(SPOKEN_STYLE,messages[0]['content']);self.assertEqual(performance[1],650)

    def test_settings_validation(self):
        self.assertEqual(validate({})['endpoint_ms'],700);self.assertTrue(validate({})['kokoro_enabled'])
        self.assertEqual(validate({'endpoint_ms':0})['endpoint_ms'],0)
        self.assertEqual(validate({'endpoint_ms':100})['endpoint_ms'],700)
        self.assertEqual(validate({'kokoro_voice':'bm_george'})['kokoro_voice'],'bm_george')
        self.assertEqual(validate({'kokoro_voice':'../evil'})['kokoro_voice'],'nexus_signature')

    def test_old_default_voices_move_to_the_signature_blend_once(self):
        self.assertEqual(validate({})['kokoro_voice'],'nexus_signature')
        self.assertEqual(validate({'kokoro_voice':'af_heart'})['kokoro_voice'],'nexus_signature')  # saved before Emma
        self.assertEqual(validate({'kokoro_voice':'af_heart','kokoro_emma_applied':True})['kokoro_voice'],'af_heart')  # chosen later
        self.assertEqual(validate({'kokoro_voice':'bf_emma','kokoro_emma_applied':True})['kokoro_voice'],'nexus_signature')  # old default
        self.assertEqual(validate({'kokoro_voice':'bf_emma','kokoro_signature_applied':True})['kokoro_voice'],'bf_emma')  # chosen later
        self.assertEqual(validate({'kokoro_voice':'am_puck'})['kokoro_voice'],'am_puck')


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class DesktopStreamingTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.desktop=desktop
        self.app=QApplication.instance() or QApplication([])
        self.tmp=tempfile.TemporaryDirectory()
        self.data=patch.object(desktop,'DATA',Path(self.tmp.name));self.data.start()
        self.w=desktop.Window()
        # Streaming fixtures provide their own answer. Never wait for a real local model to classify it.
        self.w.understand.setChecked(False)
        self.w.copilot_saved=[False]*4
        self.w.copilot_enabling=True
        self.w.tray_wake.setChecked(True);self.w.followup_voice.setChecked(True)
        self.w.copilot_enabling=False
        self.w.background_wake_deadline=self.w.conversation_deadline=time.monotonic()+600
        self.kokoro=MagicMock();self.kokoro.active=True

    def tearDown(self):
        self.w.copilot_saved=None;self.w.kokoro=None
        self.w.close();self.app.processEvents()
        self.data.stop();self.tmp.cleanup()

    def pump(self,until,timeout=5):
        end=time.monotonic()+timeout
        while not until() and time.monotonic()<end:self.app.processEvents();time.sleep(0.01)

    def test_streamed_sentences_reach_kokoro_and_finish_with_heads_up(self):
        from sc_copilot.speech_stream import SentenceStream
        w=self.w;w.kokoro=self.kokoro;w.stream_token=7;w.stream_sentences=SentenceStream()
        w.stream_text('Old text. ',6)                          # stale answer: ignored
        self.kokoro.begin.assert_not_called()
        w.stream_text('Shields are at full power. Fuel',7)
        self.kokoro.begin.assert_called_once();self.kokoro.add.assert_called_with('Shields are at full power.')
        self.assertTrue(w.end_stream_speech('Shields are at full power. Fuel is fine.\n\nHeads-up: hydrogen at 20%.',followup=True))
        spoken=[c.args[0] for c in self.kokoro.add.call_args_list]
        self.assertEqual(spoken,['Shields are at full power.','Fuel','Heads-up: hydrogen at 20%.'])
        self.kokoro.end.assert_called_once();self.assertEqual(w.followup_playback,('kokoro',w.followup_generation))
        self.assertFalse(w.end_stream_speech('x',followup=False))   # nothing streaming any more

    def test_personality_pack_fills_voice_settings_and_lines(self):
        w=self.w
        self.assertEqual(w.pack.currentData(),'nexus');self.assertEqual(w.comms_effect.currentData(),'off')
        self.assertEqual(w.kokoro_voice.currentData(),'nexus_signature')
        w.pack.setCurrentIndex(w.pack.findData('wingman'));w.apply_pack()
        self.assertEqual(w.persona.currentText(),'military');self.assertEqual(w.kokoro_voice.currentData(),'wingman')
        self.assertEqual(w.comms_effect.currentData(),'off')                # a pack never turns the effect on
        w.comms_effect.setCurrentIndex(w.comms_effect.findData('ship'));w.apply_pack();self.assertEqual(w.comms_effect.currentData(),'radio')
        self.assertIn(w.voice_lines().wrap('Done.','note'),('Copy, logged. Done.','Wilco. Done.','Logged. Done.'))
        w.pack.setCurrentIndex(w.pack.findData('custom'));w.apply_pack()
        self.assertEqual(w.kokoro_voice.currentData(),'wingman')            # Custom keeps what is there
        lines=w.voice_lines();self.assertIs(lines,w.voice_lines())          # rotation state kept between replies
        with patch.object(w,'speak') as speak:
            w.pack.setCurrentIndex(w.pack.findData('ghost'));w.pack_sample()
        speak.assert_called_once_with('Ghost is awake. All quiet on every channel.')
        with patch.object(w,'speak') as speak:w.pack_sample()
        speak.assert_called_once_with(PACKS['ghost'].greetings[0])                   # next press, next greeting
        w.comms_effect.setCurrentIndex(w.comms_effect.findData('helmet'))
        folder=Path(self.tmp.name)/'kokoro';folder.mkdir()
        with patch('sc_copilot.kokoro_setup.installed',return_value=True),patch('sc_copilot.kokoro_setup.has_fallback',return_value=True),\
             patch('sc_copilot.kokoro_qt.KokoroPlayback') as playback:
            w.kokoro=None;w.kokoro_playback()
        self.assertEqual(playback.return_value.configure.call_args.args[3:],('wingman','helmet','full',True))

    def test_banter_jokes_home_and_easter_eggs(self):
        w=self.w;w.private_conversation.setChecked(False)
        reply,redo=w.conversation_command('tell me a joke','voice')
        self.assertIsNone(redo);self.assertTrue(reply.startswith(("Here's one.","Right, here's one.")),reply)
        self.assertNotEqual(w.conversation_command('another joke','voice')[0],reply)
        self.assertEqual(w.conversation_command('where is home','voice')[0][:24],"You haven't told me wher")
        self.assertIn('Home is Area18',w.conversation_command('my home is Area18','voice')[0])
        self.assertEqual(w.home_location.text(),'Area18');self.assertEqual(preferences(w.kb)['home'],'Area18')
        self.assertEqual(w.conversation_command('where is my home','voice')[0],'Home is Area18.')
        self.assertIn('Area18',w.conversation_command('take me home','voice')[0])
        self.assertIn('Area18',w.voice_lines().prompt_rule())
        self.assertIn('spreadsheet',w.conversation_command('are you sentient','voice')[0])
        w.pack.setCurrentIndex(w.pack.findData('rook'))
        self.assertIn('sleep schedule',w.conversation_command('are you alive','voice')[0])   # sarcastic pack
        w.banter.setCurrentIndex(w.banter.findData('off'))
        self.assertIsNone(w.conversation_command('are you alive','voice')[0])               # eggs off, joke still on request
        self.assertIsNotNone(w.conversation_command('tell me a joke','voice')[0])
        w.conversation_command('forget my home','voice');self.assertEqual(w.home_location.text(),'')
        w.private_conversation.setChecked(True)
        self.assertIn('Private mode',w.conversation_command('my home is Lorville','voice')[0])

    def test_background_answer_streams_into_kokoro(self):
        w=self.w;kokoro=self.kokoro
        def fake_answer(text,kb,provider,context,**kw):
            self.assertTrue(kw['spoken']);self.assertIsNotNone(kw['cancel'])
            for part in ('Route plotted to ','Rustville. ','About four minutes.'):kw['on_text'](part);time.sleep(0.02)
            kw['on_metrics']({'load_duration_ms':5200.0})
            return 'Route plotted to Rustville. About four minutes.'
        from sc_copilot.voice_latency import Trace
        w.voice_trace=Trace('wake');w.voice_trace.mark('speech_end');w.voice_trace.mark('transcribed')
        with patch.object(self.desktop,'answer',fake_answer),patch.object(w,'kokoro_playback',side_effect=lambda:setattr(w,'kokoro',kokoro) or kokoro),\
             patch.object(w,'copilot_route',return_value=None),patch.object(w,'game_action_command',return_value=None),\
             patch.object(w,'chat_action',return_value=None),patch.object(w,'timed_reminder_command',return_value=None),\
             patch.object(w,'hud_command',return_value=None),patch.object(w,'speak') as speak:
            w.submit_background_voice('how long to rustville?',origin='wake')
            self.pump(lambda:w.worker is None and kokoro.end.called)
        spoken=[c.args[0] for c in kokoro.add.call_args_list]
        self.assertEqual(spoken,['Route plotted to Rustville.','About four minutes.'])
        speak.assert_not_called();kokoro.end.assert_called_once()
        self.assertIn('first_text',w.voice_trace.marks);self.assertIn('Model load 5.2s',' '.join(w.voice_trace.notes))
        self.assertEqual(w.followup_question,'how long to rustville?')

    def test_stop_during_answer_prevents_replay(self):
        self.kokoro.add.side_effect=lambda sentence:self.w.stop_speech()
        w=self.w
        with patch.object(w,'run_job',return_value=True) as job, patch.object(w,'kokoro_playback',return_value=self.kokoro), patch.object(w,'speak') as speak:
            w.submit_background_voice('how long to rustville?',origin='wake')
            w.kokoro=self.kokoro
            w.stream_text('Route plotted. Next ',w.stream_token)
            self.kokoro.add.assert_called_once()
            job.call_args.args[1]('Route plotted. Next stop Rustville.')
            speak.assert_not_called()
            self.assertIn('Next stop Rustville.',w.output.toPlainText())

    def test_without_kokoro_whole_reply_goes_to_speak(self):
        w=self.w
        with patch.object(self.desktop,'answer',lambda *a,**k:(k['on_text']('Hello. '),'Hello. All good.')[1]),\
             patch.object(w,'kokoro_playback',return_value=None),patch.object(w,'copilot_route',return_value=None),\
             patch.object(w,'game_action_command',return_value=None),patch.object(w,'chat_action',return_value=None),\
             patch.object(w,'timed_reminder_command',return_value=None),patch.object(w,'hud_command',return_value=None),\
             patch.object(w,'speak') as speak:
            w.submit_background_voice('how are things?',origin='wake')
            self.pump(lambda:w.worker is None and speak.called)
        self.assertEqual(speak.call_args.args[0],'Hello. All good.')

    def test_speak_uses_kokoro_by_sentence(self):
        w=self.w
        with patch.object(w,'kokoro_playback',side_effect=lambda:setattr(w,'kokoro',self.kokoro) or self.kokoro):
            w.speak('Landing gear down. Clear to land [2].',followup=True)
        self.kokoro.speak.assert_called_once_with(['Landing gear down.','Clear to land.'],'calm')
        self.assertEqual(w.followup_playback,('kokoro',w.followup_generation))

    def test_a_joke_is_light_an_ordinary_reply_calm_and_a_warning_urgent(self):
        self.w.light_line='Hypothetical.'
        with patch.object(self.w,'kokoro_playback',side_effect=lambda:setattr(self.w,'kokoro',self.kokoro) or self.kokoro):
            for text,extra,mood in (('Hypothetical.',{},'light'),('Landing gear down.',{},'calm'),('Break off now.',{'mood':'urgent'},'urgent')):
                self.kokoro.speak.reset_mock();self.w.speak(text,**extra);self.kokoro.speak.assert_called_once_with([text],mood)

    def test_other_voices_read_the_players_pronunciations(self):
        from sc_copilot import pronunciations
        w=self.w;w.kokoro_enabled.setChecked(False);w.neural_enabled.setChecked(False)
        pronunciations.save(self.tmp.name,'Olisar = OH-lih-sar')
        with patch.object(self.desktop,'speech_command',return_value=('powershell',[])),\
             patch.object(self.desktop,'speech_request',return_value=b'x') as request,patch.object(w.speech,'start'):
            w.speak('Course set for Olisar.')
        self.assertEqual(request.call_args.args[0],'Course set for oh lih sar.')
        with patch.object(w,'kokoro_playback',side_effect=lambda:setattr(w,'kokoro',self.kokoro) or self.kokoro):
            w.kokoro_enabled.setChecked(True);w.speak('Course set for Olisar.')
        self.kokoro.speak.assert_called_once_with(['Course set for Olisar.'],'calm')   # Kokoro uses its phoneme list instead

    def test_missing_kokoro_files_fall_back_with_one_note(self):
        w=self.w
        self.assertIsNone(w.kokoro_playback());self.assertIn('Kokoro voice files not downloaded',w.voice_status.text())
        w.voice_status.setText('x');self.assertIsNone(w.kokoro_playback());self.assertEqual(w.voice_status.text(),'x')

    def test_capture_stops_when_endpointer_says_done(self):
        w=self.w
        w.recorder.stream=object();w.recorder.endpointer=MagicMock(done=False,started=False)
        with patch.object(w,'finish_recording') as finish:
            w.check_endpoint();finish.assert_not_called()
            w.recorder.endpointer.done=True;w.check_endpoint();finish.assert_called_once()
        w.recorder.stream=None;w.recorder.endpointer=None
        w.endpoint_ms.setValue(0);self.assertEqual(w.endpoint_value(),0)
        w.endpoint_ms.setValue(120);self.assertEqual(w.endpoint_value(),300)

    def test_kokoro_failure_switches_to_fallback_for_the_session(self):
        w=self.w
        from sc_copilot.kokoro_setup import FILES,target
        folder=target(self.desktop.DATA);folder.mkdir(parents=True)
        for name,spec in FILES.items():
            with open(folder/name,'wb') as f:f.truncate(spec['size'])
        self.assertIsNotNone(w.kokoro_playback())
        w.kokoro_failed();self.assertIsNone(w.kokoro_playback())

    def test_interrupt_cancels_generation_and_kokoro(self):
        w=self.w;w.kokoro=self.kokoro;w.voice_cancel=threading.Event()
        w.interrupt_voice_reply()
        self.assertTrue(w.voice_cancel.is_set());self.kokoro.stop.assert_called()


if __name__=='__main__':unittest.main()
