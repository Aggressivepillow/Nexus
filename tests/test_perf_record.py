import json
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

from sc_copilot import perf_record,voice_latency


class Clock:
    def __init__(self):self.now=0.0
    def __call__(self):return self.now


class RecordTests(unittest.TestCase):
    def test_summary_separates_play_and_notes_changed_settings(self):
        clock=Clock();record=perf_record.Record({'model':'a'},{'logical_cores':8},clock=clock)
        card={'name':'Card','busy_percent':20,'video_memory_used_gb':9.0}
        record.add({'processor_percent':10,'game_running':False,'graphics_cards':[card]},{'model':'a'})
        clock.now=60;record.add({'processor_percent':50,'game_running':True,'game_fps':40,'graphics_cards':[dict(card,busy_percent=90)]},{'model':'b'})
        record.answer('Voice timing (open mic): 1.0s')
        report=json.loads(record.render())
        self.assertEqual(report['summary']['all']['processor_percent']['average'],30.0)
        self.assertEqual(report['summary']['while_game_running']['samples'],1)
        self.assertEqual(report['summary']['while_game_running']['graphics: Card']['busy_percent']['highest'],90)
        self.assertEqual(report['settings_changed'],[{'minute':1.0,'changed':{'model':'b'}}])
        self.assertEqual(report['voice_answers'][0]['minute'],1.0)

    def test_missing_figures_are_left_out_and_samples_are_bounded(self):
        record=perf_record.Record({},{})
        for _ in range(perf_record.KEEP+5):record.add({'processor_percent':None,'graphics_cards':[]})
        self.assertEqual(len(record.samples),perf_record.KEEP)
        self.assertNotIn('processor_percent',record.summary()['all'])

    def test_processor_use_is_the_average_since_the_last_reading(self):
        ticks=iter([(0,0,0),(50,100,100)]);clock=Clock();own=iter([1.0,4.0])
        meter=perf_record.Meter(clock=clock,ticks=lambda:next(ticks),own=lambda:next(own))
        clock.now=30.0;read=meter.read()
        self.assertEqual(read['processor_percent'],75.0)
        self.assertEqual(read['nexus_processor_percent_of_one_core'],10.0)

    def test_write_replaces_the_file_whole(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/perf_record.file_name()
            perf_record.write(path,'one');perf_record.write(path,'two')
            self.assertEqual(path.read_text(encoding='utf-8'),'two')
            self.assertEqual(os.listdir(temp),[path.name])


class FakeMeter:
    def read(self):return {'processor_percent':12.0,'graphics_cards':[]}


@unittest.skipUnless(find_spec('PySide6'),'PySide6 not installed')
class SwitchTests(unittest.TestCase):
    def test_switch_records_and_saves_to_the_desktop(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        from unittest.mock import patch
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as temp,patch.object(desktop,'DATA',Path(temp)):
            window=desktop.Window();recorder=window.performance_record
            recorder.desktop=temp;recorder.meter_of=FakeMeter;recorder.hardware=lambda:{'logical_cores':8}
            self.assertTrue(recorder.switch.isChecked())          # on by default
            recorder.switch.setChecked(False);recorder.switch.setChecked(True);recorder.tick();recorder.thread.join(5)
            trace=voice_latency.Trace('open mic');trace.finish()
            recorder.switch.setChecked(False)
            (saved,)=Path(temp).glob('Nexus-performance-*.json')
            report=json.loads(saved.read_text(encoding='utf-8'))
            self.assertEqual(report['samples'][0]['processor_percent'],12.0)
            self.assertEqual(len(report['voice_answers']),1)
            self.assertIn('performance',report['settings'])
            self.assertNotIn(temp,saved.read_text(encoding='utf-8'))
            self.assertIn('saved as Nexus-performance-',window.diagnostics.toPlainText())
            voice_latency.HISTORY.clear();window.close();app.processEvents()


    def test_left_on_it_starts_at_launch_and_writes_only_after_the_game_ran(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop,perf_record_qt
        from unittest.mock import patch
        app=QApplication.instance() or QApplication([])
        for running,files in ((False,0),(None,0),(True,1)):
            with tempfile.TemporaryDirectory() as temp,patch.object(desktop,'DATA',Path(temp)),patch.object(perf_record_qt,'game_running',lambda owner:running):
                window=desktop.Window();recorder=window.performance_record
                recorder.desktop=temp;recorder.meter_of=FakeMeter;recorder.hardware=lambda:{}
                recorder.start_saved();recorder.tick();recorder.thread.join(5)
                window.close();app.processEvents()
                self.assertEqual(len(list(Path(temp).glob('Nexus-performance-*.json'))),files,running)

    def test_switched_off_stays_off(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        from unittest.mock import patch
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as temp,patch.object(desktop,'DATA',Path(temp)):
            window=desktop.Window();window.performance_record.switch.setChecked(False);window.close();app.processEvents()
            window=desktop.Window();recorder=window.performance_record
            self.assertFalse(recorder.switch.isChecked())
            recorder.start_saved();self.assertIsNone(recorder.record)
            window.close();app.processEvents()

if __name__=='__main__':unittest.main()
