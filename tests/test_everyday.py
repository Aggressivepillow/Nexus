import importlib.util
import os
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot import everyday,open_mic,settings,stop_talking,whats_new
from sc_copilot.release import VERSION
from sc_copilot.voice_endpoint import MIN_RMS,Endpointer


class PlainTests(unittest.TestCase):
    def test_words_and_phrases_are_cleaned(self):
        self.assertEqual(everyday.words(['  Quantanium ','quantanium','bad;term',7,'x','Area18']),['Quantanium','Area18'])
        self.assertEqual(everyday.words('Quantanium'),[]);self.assertEqual(len(everyday.words([f'Name {i}' for i in range(50)])),everyday.MAX_WORDS)
        self.assertEqual(everyday.phrases(['Zip it!','zip it','no','x'*60]),['zip it'])

    def test_own_stop_phrase_needs_the_whole_sentence(self):
        self.assertTrue(stop_talking.asked('Zip it!',('zip it',)));self.assertFalse(stop_talking.asked('Zip it up and go to Hurston',('zip it',)))
        self.assertFalse(stop_talking.asked('zip it'));self.assertTrue(stop_talking.asked('stop talking',('zip it',)))
        self.assertTrue(stop_talking.heard('zip it','The route is ready.',('zip it',)));self.assertFalse(stop_talking.heard('zip it','I would zip it up.',('zip it',)))

    def test_sensitivity_keeps_the_middle_as_it_was(self):
        def needs(s,floor=None):
            made=Endpointer(sensitivity=s,floor=floor);return made.threshold() if callable(getattr(made,'threshold',None)) else made.threshold
        self.assertEqual(needs(50),MIN_RMS);self.assertEqual(needs(50,400),400*2.6)
        self.assertLess(needs(100),needs(50));self.assertGreater(needs(0),needs(50));self.assertGreater(needs(100,400),400)      # steady noise never counts as speech
        for bad in (-1,101):self.assertRaises(ValueError,Endpointer,sensitivity=bad)

    def test_the_longest_sentence_always_fits_the_recording(self):
        for seconds in range(5,26):self.assertLess(open_mic.waiting_ms(seconds*1000)+seconds*1000,30000);self.assertGreaterEqual(open_mic.waiting_ms(seconds*1000),4000)
        self.assertEqual(open_mic.waiting_ms(open_mic.MAX_SPEECH_MS),open_mic.NO_SPEECH_MS)
        talker=types.SimpleNamespace(started=True,speech_start_frame=1,frames=200)      # 6 s
        self.assertTrue(open_mic.speech_too_long(talker,5000));self.assertFalse(open_mic.speech_too_long(talker,7000))

    def test_answer_size(self):
        self.assertEqual(everyday.stats({'prompt_eval_count':1200,'eval_count':84,'generated_tokens_per_second':41.2,'total_duration_ms':2400}),'Answer size: read 1,200 tokens, wrote 84 at 41 a second, 2.4 s in all.')
        for junk in (None,{},{'eval_count':'9'},{'eval_count':float('nan')},{'eval_count':True}):self.assertEqual(everyday.stats(junk),'')

    def test_cover_hides_whole_words_only(self):
        self.assertEqual(everyday.cover('Vega, set course. vega! Vegas is fun.',('Vega','','x')),'•••, set course. •••! Vegas is fun.')
        self.assertEqual(everyday.cover(r'Saved in C:\Users\pilot\Nexus',(r'C:\Users\pilot','pilot')),r'Saved in •••\Nexus')

    def test_microphone_words(self):
        self.assertIn('Nothing',everyday.level({'peak_dbfs':None,'clipped_pct':0}));self.assertIn('Too loud',everyday.level({'peak_dbfs':0,'clipped_pct':2}))
        self.assertIn('quiet',everyday.level({'peak_dbfs':-40,'clipped_pct':0}));self.assertIn('hear you well',everyday.level({'peak_dbfs':-12,'clipped_pct':0}))

    def test_every_release_says_what_is_new(self):
        self.assertIn(VERSION,whats_new.NOTES,'Add the player-facing notes for this version to sc_copilot/whats_new.py')
        notes={'0.9.9':('a',),'0.9.10':('b',),'0.9.11':('c',),'0.9.12':('d',),'0.9.13':('e',)}
        self.assertEqual([v for v,_ in whats_new.news('0.9.9','0.9.12',notes)],['0.9.12','0.9.11','0.9.10'])
        self.assertEqual([v for v,_ in whats_new.news('','0.9.12',notes)],['0.9.12']);self.assertEqual(whats_new.news('0.9.12','0.9.12',notes),[]);self.assertEqual(whats_new.news('junk'),[])
        self.assertIn('• b',whats_new.text([('0.9.10',('b',))]))

    def test_settings_are_checked(self):
        good=settings.validate({'mic_sensitivity':80,'longest_speech':20,'own_words':['Quantanium','a;b'],'stop_phrases':['Zip it!'],'mic_name':'Headset'})
        self.assertEqual((good['mic_sensitivity'],good['longest_speech'],good['own_words'],good['stop_phrases'],good['mic_name']),(80,20,['Quantanium'],['zip it'],'Headset'))
        bad=settings.validate({'mic_sensitivity':500,'longest_speech':90,'own_words':'x','mic_name':'n'*999})
        self.assertEqual((bad['mic_sensitivity'],bad['longest_speech'],bad['own_words'],bad['mic_name']),(50,12,[],''))


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'PySide6 unavailable')
class WindowTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.app=QApplication.instance() or QApplication([]);self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        patcher=patch.object(desktop,'DATA',Path(self.tmp.name));patcher.start();self.addCleanup(patcher.stop);self.desktop=desktop

    def window(self,**saved):
        if saved:settings.update(Path(self.tmp.name)/'desktop-settings.json',**saved)
        w=self.desktop.Window();self.addCleanup(w.close);return w

    def test_choices_are_kept_and_survive_save_settings(self):
        w=self.window();e=w.everyday
        e.sensitivity.setValue(75);e.longest.setValue(20);e.own.field.setText('Quantanium');e.own.add();e.stops.field.setText('Zip it');e.stops.add();e.sizes.setChecked(True)
        e.stops.field.setText('no');e.stops.add();self.assertFalse(e.stops.note.isHidden())
        w.save_settings();saved=settings.load(w.settings_path)
        self.assertEqual((saved['mic_sensitivity'],saved['longest_speech'],saved['own_words'],saved['stop_phrases'],saved['answer_stats']),(75,20,['Quantanium'],['zip it'],True))
        self.assertEqual(w.stop_listener.phrases,('zip it',));self.assertEqual(w.stop_listener.sensitivity,75)
        e.own.remove('Quantanium');self.assertEqual(settings.load(w.settings_path)['own_words'],[])

    def test_own_words_do_not_force_a_review(self):
        w=self.window(own_words=['Quantanium']);self.assertEqual(w.everyday.words,['Quantanium']);w.recorder.stop=lambda:b'\0'*32000;w.recorder.stream=object();asked=[]
        with patch.object(self.desktop,'Worker') as worker,patch.object(w.transcriber,'transcribe_review',lambda *a,**k:asked.append(k['vocabulary'])):
            w.finish_recording();worker.call_args[0][0]()
        self.assertEqual(asked,[('Quantanium',)]);self.assertFalse(w.transcription_hints);w.voice_worker=None;w.recorder.stream=None

    def test_private_details_are_covered_on_screen(self):
        w=self.window(hide_private=True);w.callsign.setText('Vega');w.output.appendPlainText('Nexus: Welcome back, Vega.')
        self.assertNotIn('Vega',w.output.toPlainText());self.assertEqual(w.callsign.echoMode(),w.callsign.EchoMode.Password)
        w.output.beginLive();w.output.appendLive('Vega, ');self.assertNotIn('Vega',w.output.toPlainText());w.output.endLive()
        w.everyday.hide.setChecked(False);w.output.appendPlainText('Nexus: Safe flight, Vega.');self.assertIn('Safe flight, Vega.',w.output.toPlainText())
        w.everyday.hide.setChecked(True);self.assertNotIn('Vega',w.output.toPlainText());self.assertIn('Safe flight',w.output.toPlainText())

    def test_chat_copy_and_clear(self):
        w=self.window();w.output.appendPlainText('Nexus: Hello.');w.output.copy_all();self.assertIn('Hello.',self.app.clipboard().text())
        w.output.beginLive();w.output.appendLive('half');w.output.wipe();self.assertEqual(w.output.toPlainText().strip(),'');w.output.appendLive('rest');self.assertIn('rest',w.output.toPlainText())
        w.output.endLive()

    def test_an_update_from_before_the_notes_tells_all_that_was_missed(self):
        w=self.window(volume=40);w.everyday.start();text=w.output.toPlainText()
        told=whats_new.news(whats_new.BEFORE);self.assertGreater(len(told),1)
        for version,_ in told:self.assertIn('New in '+version,text)

    def test_a_first_start_tells_only_this_version(self):
        w=self.window();w.everyday.start();self.assertEqual(w.output.toPlainText().count('New in '),1)

    def test_whats_new_is_told_once(self):
        w=self.window(whats_new_seen='0.9.19');w.everyday.start();self.assertIn('New in '+VERSION,w.output.toPlainText());w.output.clear()
        w.everyday.settings=settings.load(w.settings_path);w.everyday.start();self.assertEqual(w.output.toPlainText(),'')

    def test_devices_are_found_by_name(self):
        w=self.window(mic_name='Headset')
        with patch.object(self.desktop,'devices',lambda:[(1,'Webcam'),(7,'Headset')]):w.everyday.start()
        self.assertEqual(w.mic.currentData(),7)
        w.mic.setCurrentIndex(0)
        with patch.object(self.desktop,'devices',lambda:[(1,'Webcam')]):w.everyday.start()
        self.assertIsNone(w.mic.currentData());self.assertIn('not found',w.voice_status.text())

    def test_refresh_finds_what_was_plugged_in_and_keeps_the_choice(self):
        w=self.window()
        with patch.object(self.desktop,'devices',lambda:[(1,'Webcam'),(4,'Headset')]),patch('sc_copilot.voice.rescan') as rescan:
            w.refresh_mics();rescan.assert_not_called();w.mic.setCurrentIndex(w.mic.findData(4))
        with patch.object(self.desktop,'devices',lambda:[(1,'New one'),(2,'Webcam'),(5,'Headset')]),patch('sc_copilot.voice.rescan',return_value=True) as rescan:
            w.refresh_mics(True);rescan.assert_called_once()
        self.assertEqual(w.mic.currentData(),5);self.assertEqual(w.listening_hold,0)
        with patch.object(self.desktop,'devices',lambda:[(1,'New one')]),patch('sc_copilot.voice.rescan',return_value=False):w.refresh_mics(True)
        self.assertIsNone(w.mic.currentData())

    def test_microphone_test_lets_go(self):
        w=self.window();e=w.everyday
        class Fake:
            def start(self,device):pass
            def stop(self):return b'\x00\x20'*16000
        with patch('sc_copilot.voice.Recorder',Fake),patch('sc_copilot.everyday_qt.QTimer.singleShot'):e.listen()
        self.assertEqual(w.listening_hold,1);self.assertFalse(e.mic_test.isEnabled());e.heard()
        self.assertEqual(w.listening_hold,0);self.assertTrue(e.mic_test.isEnabled());self.assertIn('hear you well',e.mic_note.text())
        class Broken(Fake):
            def start(self,device):raise OSError('x')
        with patch('sc_copilot.voice.Recorder',Broken):e.listen()
        self.assertEqual(w.listening_hold,0);self.assertIn('unavailable',e.mic_note.text())

    def slow(self,w):
        from sc_copilot.speech_stream import SentenceStream
        class Player:
            active=False
            def __init__(self):self.said=[];self.ended=0
            def begin(self,**k):self.active=True
            def add(self,text):self.said.append(text)
            def end(self):self.ended+=1;self.active=False
            def stop(self):self.active=False
        w.kokoro=Player();w.stream_sentences=SentenceStream('medium',model=True);return w.kokoro

    def test_a_slow_answer_gets_one_line_first(self):
        w=self.window();player=self.slow(w);cancel=threading.Event();w.everyday.still_waiting(cancel,w.stream_token)
        self.assertEqual(len(player.said),1);self.assertIn(player.said[0],everyday.SLOW)
        self.assertFalse(w.end_stream_speech('Done.',False));self.assertEqual(player.ended,1)      # nothing of the answer was said yet, so the caller says it
        w.stream_speaking=False;player=self.slow(w);w.everyday.still_waiting(cancel,w.stream_token);w.stream_text('The route is ready. ',w.stream_token)
        self.assertTrue(w.end_stream_speech('The route is ready.',False));self.assertEqual(player.said[-1],'The route is ready.')

    def test_no_line_when_cancelled_or_already_talking(self):
        w=self.window();player=self.slow(w);cancel=threading.Event();cancel.set();w.everyday.still_waiting(cancel,w.stream_token)
        w.everyday.still_waiting(threading.Event(),w.stream_token-1);self.assertEqual(player.said,[])

    def test_the_log_note_stays_beside_its_switch(self):
        from PySide6.QtWidgets import QLabel
        w=self.window();pages=w.settings_sections;page=pages.widget([pages.tabText(i) for i in range(pages.count())].index('Star Citizen'))
        self.assertTrue(page.isAncestorOf(w.reactions.log));self.assertTrue(any('CIG has not approved' in l.text() for l in page.findChildren(QLabel)));self.assertTrue(page.isAncestorOf(w.reactions.note))


if __name__=='__main__':unittest.main()
