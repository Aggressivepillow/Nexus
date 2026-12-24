import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

from sc_copilot.core import Knowledge,Ollama,bare_answer,instructions,warm_instructions
from sc_copilot.voice_latency import Trace,model_note


class Recording(Ollama):
    seen=[]
    def chat(self,messages):
        type(self).seen.append((messages,self.performance));return 'ok'


class Prompt(unittest.TestCase):
    def test_history_goes_back_without_its_screen_footers(self):
        self.assertEqual(bare_answer('Two SCU.\n\nKnowledge freshness: old.\n\nRetrieved sources:\n[1] x'),'Two SCU.')
        self.assertEqual(bare_answer('Plain [1].'),'Plain [1].')

    def test_warm_reads_the_same_opening_as_a_spoken_answer(self):
        with tempfile.TemporaryDirectory() as temp:
            kb=Knowledge(Path(temp)/'k.sqlite');Recording.seen=[]
            warm_instructions(Recording('qwen2.5:14b','balanced'),{'ai_gpu':'dedicated'},kb)
            (messages,performance),=Recording.seen
            self.assertEqual(performance[:2],(8192,1))
            self.assertTrue(messages[0]['content'].startswith(instructions({},None,spoken=True)[0][:200]))

    def test_no_warming_on_a_shared_card(self):
        Recording.seen=[]
        warm_instructions(Recording('qwen2.5:14b','balanced'),{'ai_gpu':'shared'},None)
        self.assertEqual(Recording.seen,[])


class Timing(unittest.TestCase):
    def test_slow_answers_say_where_the_time_went(self):
        now=[0.0];trace=Trace('open mic',clock=lambda:now[0])
        for at,step in ((1,'transcribed'),(2,'understood'),(5,'first_text')):now[0]=at;trace.mark(step)
        self.assertIn('wording worked out +1.0s; first words written +3.0s',trace.summary())
        note=model_note({'prompt_eval_duration_ms':2200,'generated_tokens_per_second':37})
        self.assertIn('Model read the question and records 2.2s. Model speed 37 tokens/s.',note)


@unittest.skipUnless(find_spec('PySide6'),'PySide6 not installed')
class Pace(unittest.TestCase):
    def test_nothing_live_and_another_window_draw_less_often(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot.live_displays_qt import AWAY_MS,IDLE_MS,LiveDisplaysWindow
        from sc_copilot.live_telemetry import LiveState
        app=QApplication.instance() or QApplication([])
        state=LiveState();clock=[100.0]
        window=LiveDisplaysWindow(state,clock=lambda:clock[0]);panel=window.panel
        active=[True];window.isActiveWindow=lambda:active[0];panel.window=lambda:window
        panel.tick();self.assertEqual(panel.timer.interval(),IDLE_MS)
        state.update({'vehicle_type':'spaceship','speed_raw':100.0},100.0)
        panel.tick();self.assertLess(panel.timer.interval(),AWAY_MS)
        active[0]=False;panel.tick();self.assertEqual(panel.timer.interval(),AWAY_MS)
        window.close()


if __name__=='__main__':unittest.main()
