"""Faster answers: typed replies stream onto the screen (and into Kokoro), the model keeps one context size, and the
self-test reports where the model time goes.

Logic only: no Ollama, speaker or game is used, so this does not stand in for live acceptance.
"""
import importlib.util
import io
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from sc_copilot.core import Knowledge, Ollama, answer, SPOKEN_STYLE, WRITTEN_LEAD


class Recording(Ollama):
    def __init__(self,performance='balanced',reply='The Gladius has no cargo [1].'):
        super().__init__('qwen2.5:14b',performance);self.seen=[];self.reply=reply
    def _chat(self,messages,cancel=None,progress=None,on_text=None):
        self.seen.append((messages,self.performance))
        if on_text:on_text(self.reply)
        return self.reply
    def chat(self,messages):return self._chat(messages)


class PromptAndContextTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);p=Path(tmp.name)
        self.kb=Knowledge(p/'kb.sqlite');data=p/'data.json'
        data.write_text(json.dumps({'ships':[{'name':'Gladius','cargo_capacity':0,'version':'test'}]}));self.kb.ingest(data)

    def test_written_reply_leads_with_the_answer_and_streams(self):
        provider=Recording();deltas=[]
        answer('Does the Gladius have cargo space?',self.kb,provider,cancel=threading.Event(),on_text=deltas.append)
        system=provider.seen[-1][0][0]['content']
        self.assertIn(WRITTEN_LEAD,system);self.assertNotIn(SPOKEN_STYLE,system)
        self.assertEqual(deltas,['The Gladius has no cargo [1].'])
        provider=Recording()
        answer('Does the Gladius have cargo space?',self.kb,provider,cancel=threading.Event(),spoken=True)
        system=provider.seen[-1][0][0]['content']
        self.assertIn(SPOKEN_STYLE,system);self.assertNotIn(WRITTEN_LEAD,system)

    def test_action_picker_keeps_the_answer_context_size(self):
        # A different num_ctx makes Ollama reload the whole model (about 10 s for qwen2.5:14b on the owner's PC).
        from sc_copilot.action_intent import model_pick
        from sc_copilot.official_telemetry import Action
        catalog=(Action('v_lights','spaceship_general',False),)
        for performance,ctx in (('balanced',8192),('light',4096),('quality',12288)):
            provider=Recording(performance,'{"action": "v_lights"}')
            with self.subTest(performance=performance):
                self.assertEqual(model_pick(provider,'turn on the glow',catalog).name,'v_lights')
                self.assertEqual(provider.seen[-1][1][:2],(ctx,40))

    def test_advisor_plan_is_short_but_same_context(self):
        from sc_copilot.sprint import model_evidence,PLAN_PREDICT
        provider=Recording('deep','{"calls":[]}')
        model_evidence(self.kb,provider,'Review the Gladius',return_blocks=True)
        self.assertEqual(provider.seen[-1][1][:2],(16384,PLAN_PREDICT))
        self.assertEqual(provider.performance,(16384,1500,'3m'))   # the caller's provider is not changed

    def test_lifecycle_loads_with_the_chat_context_size(self):
        from sc_copilot.model_diagnostics import lifecycle
        MODELS={'qwen2.5:3b':2*1024**3}
        sent=[]
        class Opener:
            def open(inner,request,timeout):sent.append(json.loads(request.data));return io.BytesIO(b'{"done":true}')
        lifecycle('qwen2.5:3b',True,opener=Opener(),inventory=MODELS,keep_alive='30m',num_ctx=4096)
        lifecycle('qwen2.5:3b',True,opener=Opener(),inventory=MODELS)
        lifecycle('qwen2.5:3b',False,opener=Opener(),inventory=MODELS,num_ctx=4096)
        self.assertEqual(sent[0]['options'],{'use_mmap':False,'num_ctx':4096});self.assertEqual(sent[0]['keep_alive'],'30m')
        self.assertEqual(sent[1]['options'],{'use_mmap':False});self.assertNotIn('options',sent[2])
        for bad in (100,'4096',10**6,True):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                lifecycle('qwen2.5:3b',True,opener=Opener(),inventory=MODELS,num_ctx=bad)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class LiveDraftTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        self.app=QApplication.instance() or QApplication([])

    def test_draft_streams_then_is_replaced_and_other_lines_stay(self):
        from sc_copilot.desktop import BoundedOutput
        out=BoundedOutput();out.appendPlainText('You: how is the Gladius?')
        out.beginLive();out.appendLive('The Gladius ');out.appendLive('is a light fighter')
        self.assertTrue(out.toPlainText().endswith('You: how is the Gladius?\nThe Gladius is a light fighter'))
        out.appendPlainText('Telemetry connected.')            # something else arrives mid-stream
        out.appendLive(' [1].')
        out.endLive();out.appendReply('The Gladius is a light fighter [1].')
        self.assertEqual(out.toPlainText(),'You: how is the Gladius?\nTelemetry connected.\nThe Gladius is a light fighter [1].')
        out.appendLive('ignored after the end');out.endLive()
        self.assertNotIn('ignored',out.toPlainText())

    def test_draft_is_bounded(self):
        from sc_copilot.desktop import BoundedOutput
        out=BoundedOutput();out.beginLive()
        for _ in range(100):out.appendLive('x'*500)
        self.assertLessEqual(len(out.toPlainText()),8001)
        out.endLive();self.assertEqual(out.toPlainText(),'')


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class TypedStreamingWindowTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.desktop=desktop
        self.app=QApplication.instance() or QApplication([])
        self.tmp=tempfile.TemporaryDirectory()
        self.data=patch.object(desktop,'DATA',Path(self.tmp.name));self.data.start()
        self.w=desktop.Window();self.kokoro=MagicMock();self.kokoro.active=True

    def tearDown(self):
        self.w.kokoro=None;self.w.close();self.app.processEvents()
        self.data.stop();self.tmp.cleanup()

    def pump(self,until,timeout=5):
        end=time.monotonic()+timeout
        while not until() and time.monotonic()<end:self.app.processEvents();time.sleep(0.01)

    def ask(self,reply_parts,final,speak_replies):
        w=self.w;drafts=[]
        def fake_answer(q,kb,provider,context,**kw):
            self.assertIsNotNone(kw['cancel']);self.assertNotIn('spoken',kw)
            for part in reply_parts:kw['on_text'](part);time.sleep(0.03)
            return final
        w.speak_replies.setChecked(speak_replies);w.kokoro_enabled.setChecked(True)
        w.question.setText('what does a quantum drive do?')
        with patch.object(self.desktop,'answer',fake_answer),patch.object(w,'model_action',return_value=None),\
             patch.object(w,'kokoro_playback',side_effect=lambda:setattr(w,'kokoro',self.kokoro) or self.kokoro),\
             patch.object(w,'copilot_route',return_value=None),patch.object(w,'game_action_command',return_value=None),\
             patch.object(w,'chat_action',return_value=None),patch.object(w,'timed_reminder_command',return_value=None),\
             patch.object(w,'conversation_command',return_value=(None,None)),patch.object(w,'hud_command',return_value=None),\
             patch.object(w,'speak') as speak:
            w.ask()
            self.pump(lambda:'It moves your ship' in w.output.toPlainText() or w.worker is None)
            drafts.append(w.output.toPlainText())
            self.pump(lambda:w.worker is None)
            self.app.processEvents()
        return drafts[0],w.output.toPlainText(),speak

    def test_typed_reply_shows_while_written_then_final_reply_once(self):
        draft,text,speak=self.ask(('It moves your ship ','between distant points. ','Spool, then jump.'),
                                  'It moves your ship between distant points [1]. Spool, then jump.\n\nRetrieved sources:\n[1] Drive',False)
        self.assertIn('You: what does a quantum drive do?',draft);self.assertIn('It moves your ship',draft)
        self.assertEqual(text.count('It moves your ship'),1);self.assertIn('Retrieved sources:',text)
        speak.assert_not_called();self.kokoro.begin.assert_not_called()

    def test_typed_reply_with_speak_replies_streams_into_kokoro(self):
        _,text,speak=self.ask(('It moves your ship ','between distant points. ','Spool, then jump.'),
                              'It moves your ship between distant points. Spool, then jump.',True)
        spoken=[c.args[0] for c in self.kokoro.add.call_args_list]
        self.assertEqual(spoken,['It moves your ship between distant points.','Spool, then jump.'])
        self.kokoro.end.assert_called_once();speak.assert_not_called()
        self.assertEqual(text.count('It moves your ship'),1)

    def test_stop_during_answer_prevents_replay(self):
        self.kokoro.add.side_effect=lambda sentence:self.w.stop_speech()
        _,text,speak=self.ask(('It moves your ship. Next ','sentence.'),'It moves your ship. Next sentence.',True)
        self.kokoro.add.assert_called_once()
        speak.assert_not_called()
        self.assertIn('It moves your ship. Next sentence.',text)

    def test_answer_without_streamed_text_is_spoken_whole(self):
        _,text,speak=self.ask((),'Quantum drive: built-in advisor answer.',True)
        self.kokoro.begin.assert_not_called();speak.assert_called_once()
        self.assertIn('built-in advisor answer',text)


if __name__=='__main__':
    unittest.main()
