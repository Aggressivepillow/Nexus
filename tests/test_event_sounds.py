"""The player's own sounds: what sets one off, how files are kept and how the player gives way (no audio device)."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.event_sounds import EVENTS,Library,Watcher
from sc_copilot.game_log import Event


class WatcherTests(unittest.TestCase):
    def setUp(self):self.w=Watcher();self.now=100.0;self.values={'landed':True}
    def step(self,events=(),life=None,**changes):
        self.now+=1;self.values.update(changes);return self.w.update(events,dict(self.values),life,self.now)

    def test_the_log(self):
        self.assertEqual(self.step([Event('kill','X'),Event('contract-complete','Haul'),Event('jurisdiction','UEE')]),['kill','contract-complete'])
        self.assertEqual(self.step([Event('ship-lost','X'),Event('injury','torso',2,'severe')]),['ship-lost','injury'])

    def test_the_telemetry(self):
        self.assertEqual(self.step(),[]);self.assertEqual(self.step(landed=False),['takeoff']);self.assertEqual(self.step(warning_missile='X_MAJOR_Y'),['missile']);self.assertEqual(self.step(),[])
        self.assertEqual(self.step(qt_state='traveling',qt_destination='Area18',qt_eta_s=3),['jump']);self.assertEqual(self.step(qt_state='idle'),['arrived']);self.assertEqual(self.step(landed=True),['landed'])
        self.assertEqual(self.step(life='dead'),['death']);self.assertEqual(self.step(life='dead'),[]);self.assertEqual(self.step(),['respawn'])

    def test_a_new_connection_is_only_a_starting_point(self):
        self.step();self.w.update([],{},None,self.now+1);self.now+=60;self.assertEqual(self.step(landed=False,warning_missile='X_MAJOR_Y'),[])

    def test_money(self):
        self.step(actor_uec_balance=1000);self.step(actor_uec_balance=9000);found=[]
        for _ in range(6):found+=self.step()
        self.assertEqual(found,['paid'])


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.lib=Library(self.root/'sounds')
    def source(self,name,data=b'x'*10):
        path=self.root/name;path.write_bytes(data);return path

    def test_a_copy_is_kept_and_replaced(self):
        self.assertIsNone(self.lib.file('kill'));first=self.source('Boom!! loud.WAV');self.lib.choose('kill',first);first.unlink()
        self.assertEqual(self.lib.name('kill'),'Boom loud.wav');self.lib.choose('kill',self.source('ding.mp3'));self.assertEqual(self.lib.name('kill'),'ding.mp3')
        self.assertEqual(len(list((self.root/'sounds').iterdir())),1);self.lib.remove('kill');self.assertIsNone(self.lib.file('kill'))

    def test_what_is_refused(self):
        for key,name,data in (('kill','a.exe',b'x'),('kill','empty.wav',b''),('nothing','a.wav',b'x')):
            with self.subTest(name=name),self.assertRaises(ValueError):self.lib.choose(key,self.source(name,data))
        with self.assertRaises(ValueError):self.lib.choose('kill',self.root/'gone.wav')
        with patch('sc_copilot.event_sounds.MAX_BYTES',5),self.assertRaises(ValueError):self.lib.choose('kill',self.source('big.wav'))
        self.assertIsNone(self.lib.file('kill'))


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class DesktopTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.app=QApplication.instance() or QApplication([])
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name)
        p=patch.object(desktop,'DATA',root);p.start();self.addCleanup(p.stop)
        self.w=desktop.Window();self.addCleanup(self.w.close);self.s=s=self.w.event_sounds;self.played=[];self.now=50.0;case=self
        class Player:
            def setSource(self,url):case.source=url.fileName()
            def play(self):case.played.append(case.source)
            def stop(self):pass
        class Audio:
            def setVolume(self,v):case.loud=v
        def ready():s.player=Player();s.audio=Audio()
        s.open=ready
        p=patch('sc_copilot.event_sounds_qt.time.monotonic',lambda:self.now);p.start();self.addCleanup(p.stop)
        for key in ('kill','paid','missile'):
            path=root/(key+'.wav');path.write_bytes(b'x');s.events.setCurrentIndex(s.events.findData(key));s.use(str(path))

    def happen(self,*kinds,values=None):self.w.reactions.events=lambda now:[Event(k) for k in kinds];self.w.reactions.tick()

    def test_an_event_plays_its_sound_with_the_microphone_closed(self):
        self.w.reactions.enabled.setChecked(False);self.happen('kill');self.assertEqual(self.played,['kill__kill.wav']);self.assertTrue(self.s.active)
        with patch.object(self.w,'arm_open_listen') as open_mic,patch.object(self.w,'arm_wake') as wake:
            self.w.copilot_saved={};self.w.conversation_tick();open_mic.assert_not_called();wake.assert_not_called();self.w.copilot_saved=None
        self.now+=11;self.s.tick();self.assertFalse(self.s.active)

    def test_only_something_more_important_cuts_in(self):
        self.s.want('kill',self.now);self.s.want('paid',self.now);self.assertEqual(len(self.played),1);self.s.want('missile',self.now);self.assertEqual(self.played[-1],'missile__missile.wav')

    def test_it_waits_for_the_player_and_then_lets_it_go(self):
        with patch.object(self.w,'capturing',lambda:True):
            self.s.want('kill',self.now);self.assertEqual(self.played,[]);self.now+=1;self.s.tick()
        self.s.tick();self.assertEqual(len(self.played),1);self.s.stop()
        with patch.object(self.w,'capturing',lambda:True):
            self.s.want('kill',self.now);self.now+=4;self.s.tick()
        self.s.tick();self.assertEqual(len(self.played),1)

    def test_quieter_under_speech(self):
        self.s.want('kill',self.now);full=self.loud
        with patch.object(self.w,'talking',lambda:True):self.s.tick()
        self.assertLess(self.loud,full/2)

    def test_the_card(self):
        from sc_copilot.settings import load
        s=self.s;self.assertEqual(s.events.count(),len(EVENTS));s.events.setCurrentIndex(s.events.findData('kill'));self.assertIn('kill.wav',s.events.currentText());self.assertTrue(s.uses('kill'))
        s.use(str(Path(self.tmp.name)/'nothing.txt'));self.assertIn('Pick a sound file',s.status.text());s.drop.click();self.assertFalse(s.hear.isEnabled());self.assertFalse(s.uses('kill'))
        s.enabled.setChecked(False);s.level.setValue(20);self.w.save_settings();saved=load(self.w.settings_path);self.assertEqual((saved['event_sounds'],saved['event_sounds_volume']),(False,20))
        self.happen('kill');self.assertEqual(self.played,[])


if __name__=='__main__':unittest.main()
