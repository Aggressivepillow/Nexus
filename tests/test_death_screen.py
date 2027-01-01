"""The death screen: the shuffle, the words, the made sounds and the window (no audio device, offscreen)."""
import importlib.util
import os
import random
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from sc_copilot.death_quotes import COMIC,QUOTES,SERIOUS,line
from sc_copilot.death_screen import AGAIN,Bag,Director,FUNNY,HIT,Pool,QUOTED,RATE,SHOWN,SOUNDS,WORDS,made,own_words
from sc_copilot.game_log import Event
from sc_copilot.settings import DEFAULTS,validate


class ShuffleTests(unittest.TestCase):
    def test_everything_comes_once_and_never_twice_in_a_row(self):
        for seed in range(30):
            bag=Bag(random.Random(seed));seen=[bag.next('abc') for _ in range(30)]
            self.assertEqual(sorted(seen[:3]),['a','b','c']);self.assertFalse(any(a==b for a,b in zip(seen,seen[1:])),seen)
        self.assertIsNone(Bag().next([]));self.assertEqual(Bag().next('a'),'a')

    def test_a_removed_sound_is_not_picked(self):
        bag=Bag(random.Random(1));bag.next('abcd');self.assertEqual({bag.next('ab') for _ in range(6)},{'a','b'})

    def test_one_death_a_different_sound_each_time(self):
        d=Director(random.Random(2));picked=[d.pick('death','shuffle',True,[])[2] for _ in range(40)]
        self.assertEqual(set(picked),set(SOUNDS));self.assertFalse(any(a==b for a,b in zip(picked,picked[1:])))

    def test_the_two_named_screens_take_turns_with_funny_ones(self):
        d=Director(random.Random(6));got=[d.pick('death','shuffle',True,[]) for _ in range(72)]
        classic=[g for g in got if g[1] in ('WASTED','YOU DIED')];funny=[g[1] for g in got if g[1] in FUNNY]
        self.assertEqual((len(classic),len(funny)),(36,36));self.assertEqual(set(funny[:18]),set(FUNNY))
        self.assertEqual(set(classic),{('street','WASTED','flash'),('ember','YOU DIED','bell')})
        self.assertTrue(15<=len(FUNNY)<=20)

    def test_a_file_named_for_a_screen_plays_with_it(self):
        d=Director(random.Random(7));files=[Path('GTA Wasted.mp3'),Path('you_died.wav')]
        for _ in range(20):
            _,word,sound=d.pick('death','shuffle',True,files)
            if word=='WASTED':self.assertEqual(sound,files[0])
            elif word=='YOU DIED':self.assertEqual(sound,files[1])
            else:self.assertNotIn(sound,files)

    def test_only_the_two_named_screens(self):
        d=Director(random.Random(8));wasted=Path('wasted.mp3');died=Path('you died.mp3');other=Path('other.wav')
        got=[d.pick('death','classic',False,[other,wasted,died],'GOODNIGHT') for _ in range(8)]
        self.assertEqual(set(got),{('street','WASTED',wasted),('ember','YOU DIED',died)})
        self.assertFalse(any(a==b for a,b in zip(got,got[1:])))
        self.assertEqual(d.pick('death','wasted',True,[]),('street','WASTED','flash'));self.assertEqual(d.pick('death','died',True,[]),('ember','YOU DIED','bell'))
        for _ in range(20):self.assertNotIn(d.pick('ship-lost','classic',True,[wasted,died,other])[2],(wasted,died))

    def test_a_chosen_look_keeps_its_sounds_and_words(self):
        d=Director(random.Random(3))
        for _ in range(8):
            look,word,sound=d.pick('ship-lost','ember',True,[]);self.assertEqual((look,SOUNDS[sound][0]),('ember','ember'));self.assertIn(word,WORDS['ember']['ship-lost'])

    def test_own_sounds_and_words(self):
        d=Director(random.Random(4));mine=Path('mine.wav')
        self.assertEqual(d.pick('death','street',False,[mine],' GOODNIGHT ')[1:],('GOODNIGHT',mine))
        self.assertIsInstance(d.pick('death','street',False,[])[2],str)      # nothing of their own: a built-in one still plays
        self.assertEqual(own_words(' a,, b  c ,'),('a','b c'));self.assertEqual(own_words(None),())

    def test_a_pilot_dying_with_the_ship(self):
        d=Director();self.assertIs(d.moment('ship-lost',10),True);self.assertIs(d.moment('death',12),False)
        self.assertIsNone(d.moment('ship-lost',13));self.assertIsNone(d.moment('death',13));self.assertIs(d.moment('death',13+AGAIN),True)


class QuoteTests(unittest.TestCase):
    def test_every_quote_comes_before_one_repeats(self):
        d=Director(random.Random(5));seen=[d.quote() for _ in range(len(QUOTES))]
        self.assertEqual(len(set(seen)),len(QUOTES));self.assertNotEqual(d.quote(),seen[-1])

    def test_a_name_only_where_one_is_known(self):
        self.assertEqual(line(('Hold.','Sun Tzu')),'"Hold."\nSun Tzu');self.assertEqual(line(('Hold.','')),'Hold.')
        self.assertEqual((len(SERIOUS),len(COMIC),len({t for t,_ in QUOTES})),(100,20,120))
        self.assertTrue(all(text and len(text)<=150 for text,_ in QUOTES))


class FileTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)

    def test_every_built_in_sound_is_a_wav(self):
        sizes=set()
        for name in SOUNDS:
            path=made(name,self.root);stamp=path.stat().st_mtime_ns;self.assertEqual(made(name,self.root).stat().st_mtime_ns,stamp)
            with wave.open(str(path),'rb') as wav:
                self.assertEqual((wav.getframerate(),wav.getnchannels()),(RATE,1));data=wav.readframes(wav.getnframes())
            self.assertGreater(max(data),0);sizes.add(data)
        self.assertEqual(len(sizes),len(SOUNDS))

    def test_the_players_files(self):
        pool=Pool(self.root/'pool');source=self.root/'Boom!.WAV';source.write_bytes(b'x');pool.add(source);pool.add(source)
        self.assertEqual([p.name for p in pool.files()],['Boom.wav'])
        for name,data in (('a.exe',b'x'),('e.wav',b'')):
            (self.root/name).write_bytes(data)
            with self.assertRaises(ValueError):pool.add(self.root/name)
        pool.clear();self.assertEqual(pool.files(),[])

    def test_the_chosen_wasted_sound_replaces_the_last_one(self):
        pool=Pool(self.root/'pool');first=self.root/'gta-v-death.mp3';first.write_bytes(b'one');second=self.root/'other.wav';second.write_bytes(b'two')
        keep=self.root/'keep.wav';keep.write_bytes(b'three')
        pool.add(first);pool.add(keep);pool.choose('WASTED',first);self.assertEqual([p.name for p in pool.files()],['keep.wav','wasted.mp3'])
        pool.choose('WASTED',second);self.assertEqual([p.name for p in pool.files()],['keep.wav','wasted.wav'])
        second.unlink();self.assertEqual((self.root/'pool'/'wasted.wav').read_bytes(),b'two')
        with self.assertRaises(ValueError):pool.choose('WASTED',self.root/'gone.mp3')
        self.assertEqual(len(pool.files()),2)
        pool.choose('YOU DIED',keep);self.assertEqual([p.name for p in pool.files()],['wasted.wav','you died.wav'])

    def test_settings(self):
        self.assertTrue(DEFAULTS['death_screen'])
        self.assertEqual(validate({'death_screen_look':'classic'})['death_screen_look'],'classic')
        self.assertEqual(validate({'death_screen_look':'x','death_screen_words':'y'*500})['death_screen_look'],'shuffle')
        self.assertEqual(validate({'death_screen_words':'y'*500})['death_screen_words'],'')


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class DesktopTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.app=QApplication.instance() or QApplication([])
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        p=patch.object(desktop,'DATA',self.root);p.start();self.addCleanup(p.stop)
        self.w=desktop.Window();self.addCleanup(self.w.close);self.s=s=self.w.event_sounds;self.screen=s.screen;self.played=[];self.now=50.0;case=self
        class Player:
            def setSource(self,url):case.source=url.fileName()
            def play(self):case.played.append(case.source)
            def stop(self):pass
        class Audio:
            def setVolume(self,v):pass
        def ready():s.player=Player();s.audio=Audio()
        s.open=ready
        for module in ('event_sounds_qt','death_screen_qt'):
            p=patch(f'sc_copilot.{module}.time.monotonic',lambda:self.now);p.start();self.addCleanup(p.stop)

    def happen(self,*kinds):self.w.reactions.events=lambda now:[Event(k) for k in kinds];self.w.reactions.tick()

    def test_a_lost_ship_shows_the_screen_and_plays(self):
        from PySide6.QtCore import Qt
        self.happen('ship-lost');o=self.screen.overlay;self.assertTrue(o.isVisible());self.assertEqual(len(self.played),1)
        for flag in (Qt.WindowType.WindowTransparentForInput,Qt.WindowType.WindowDoesNotAcceptFocus,Qt.WindowType.WindowStaysOnTopHint):self.assertTrue(o.windowFlags()&flag)
        for look in ('street','ember'):
            o.look=look;o.started=o.clock()-2;self.assertFalse(o.grab().isNull())
        o.started=o.clock()-7;o.step();self.assertFalse(o.isVisible())
        self.now+=AGAIN+1;self.happen('ship-lost');self.assertEqual(len(self.played),2);self.assertNotEqual(*self.played)

    def test_the_death_screen_takes_over_the_ordinary_sound(self):
        source=self.root/'mine.wav';source.write_bytes(b'x');self.s.events.setCurrentIndex(self.s.events.findData('ship-lost'));self.s.use(str(source))
        self.screen.builtin.setChecked(False);self.happen('ship-lost');self.assertEqual(self.played,['ship-lost__mine.wav'])
        self.s.stop();self.screen.enabled.setChecked(False);self.screen.overlay.end();self.now+=AGAIN+1;self.happen('ship-lost')
        self.assertFalse(self.screen.overlay.isVisible());self.assertEqual(self.played,['ship-lost__mine.wav']*2)

    def test_a_quote_on_a_death_only_and_it_can_be_off(self):
        s=self.screen;s.preview.click();o=s.overlay;self.assertTrue(o.quote);self.assertEqual(o.lasts,QUOTED);first=o.quote
        for look in ('street','ember'):
            o.look=look;o.started=o.clock()-2;self.assertFalse(o.grab().isNull())
        o.started=o.clock()-SHOWN-0.5;o.step();self.assertTrue(o.isVisible())
        s.preview.click();self.assertNotEqual(o.quote,first)
        s.preview_ship.click();self.assertEqual((o.quote,o.lasts),('',SHOWN))
        s.look.setCurrentIndex(s.look.findData('street'))
        # Windows runners have animations off, which is reduced motion: set it both ways here rather than take the machine's.
        with patch('sc_copilot.death_screen_qt.still',lambda:True):
            for _ in range(2):s.preview.click();self.assertFalse(o.flash)
        moving=patch('sc_copilot.death_screen_qt.still',lambda:False);moving.start();self.addCleanup(moving.stop)
        for _ in range(2):
            s.preview.click()
            if o.word=='WASTED':break
        self.assertEqual((o.word,o.flash,o.windowOpacity()),('WASTED',True,1.0));o.started=o.clock();self.assertFalse(o.grab().isNull())
        s.quotes.setChecked(False);s.preview.click();self.assertEqual(o.quote,'')

    def test_their_own_wasted_sound_and_the_word_on_its_hit(self):
        from PySide6.QtGui import QColor
        s=self.screen;source=self.root/'recording.mp3';source.write_bytes(b'x')
        moving=patch('sc_copilot.death_screen_qt.still',lambda:False);moving.start();self.addCleanup(moving.stop)
        s.use_for('wasted',str(source));o=s.overlay;self.assertEqual((o.word,o.lands,o.wasted),('WASTED',HIT,True));self.assertEqual(self.played,['wasted.mp3'])
        self.assertIn('your own sound',s.status.text());self.assertGreater(o.lasts,QUOTED)
        middle=lambda:o.grab().toImage().copy(o.width()//4,int(o.height()*0.4),o.width()//2,o.height()//5)
        o.resize(640,360)
        for red in (False,True):
            o.red=red;o.started=o.clock()-1;before=middle();o.started=o.clock()-HIT-1;after=middle();self.assertNotEqual(before,after)
        first=o.red;s.preview.click();s.look.setCurrentIndex(s.look.findData('classic'))
        ring=self.root/'ring.mp3';ring.write_bytes(b'y');s.use_for('died',str(ring));self.assertEqual((o.word,o.lands,self.played[-1]),('YOU DIED',0.0,'you died.mp3'))
        self.assertIn('WASTED and YOU DIED play your own sounds',s.status.text())
        seen={(s.preview.click() or o.word,self.played[-1]) for _ in range(4)};self.assertEqual(seen,{('WASTED','wasted.mp3'),('YOU DIED','you died.mp3')})
        s.look.setCurrentIndex(s.look.findData('street'))
        seen=set()
        s.look.setCurrentIndex(s.look.findData('classic'))
        for _ in range(16):
            s.preview.click()
            if o.wasted:seen.add(o.red)
        self.assertEqual(seen,{False,True})
        self.w.event_sounds.level.setValue(0);s.preview.click();s.preview.click();self.assertEqual(o.lands,0.0)     # nothing to hear: the word comes at once

    def test_the_card(self):
        from sc_copilot.settings import load
        s=self.screen;source=self.root/'boom.wav';source.write_bytes(b'x');s.use([str(source),str(self.root/'no.txt')])
        self.assertEqual(len(s.pool.files()),1);self.assertIn('Pick a sound file',s.status.text());s.clear.click();self.assertEqual(s.pool.files(),[])
        s.look.setCurrentIndex(s.look.findData('ember'));s.preview.click();self.assertEqual(s.overlay.look,'ember');self.assertEqual(len(self.played),1)
        s.words['death'].setText('YOU DIED');s.words['death'].editingFinished.emit();s.enabled.setChecked(False);self.assertFalse(s.overlay.isVisible())
        saved=load(self.w.settings_path);self.assertEqual((saved['death_screen'],saved['death_screen_look'],saved['death_screen_words']),(False,'ember','YOU DIED'))
        self.w.save_settings();self.assertEqual(load(self.w.settings_path)['death_screen_words'],'YOU DIED')


if __name__=='__main__':unittest.main()
