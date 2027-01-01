"""Radio chatter: nothing in it can be taken for real or for a command, and it gives way to everything else (no audio, model or game)."""
import importlib.util
import json
import os
import random
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot import chatter
from sc_copilot.chatter import CALLS,CALM,EVERY,Exchanges,GOODS,SCRIPTS,SHIPS,echo,switch
from sc_copilot.crew_members import JOBS,Member,marlow

CREW=[marlow(),Member('Mira','engineer','rook',id=1),Member('Dax','gunner','splicer',id=2)]
EVERYONE=[marlow()]+[Member(n,j,v,id=i) for i,(n,j,v) in enumerate((('Mira','engineer','rook'),('Dax','gunner','splicer'),('Isolde','navigator','ghost'),('Bram','quartermaster','nexus_soft'),
          ('Sanna','medic','netrunner'),('Teague','first officer','hikari'),('Lumen','science officer','af_bella')),1)]


def every_line():
    for script in SCRIPTS:
        for who,text in script.lines:
            for i in range(max(len(CALLS),len(SHIPS),len(GOODS))):
                yield text.format(one=CALLS[i%len(CALLS)],two=CALLS[(i+1)%len(CALLS)],ship=SHIPS[i%len(SHIPS)],goods=GOODS[i%len(GOODS)])


class LineTests(unittest.TestCase):
    def test_no_line_can_be_heard_as_a_command_or_question_for_nexus(self):
        from sc_copilot.controller import parse
        from sc_copilot.copilot_voice import wake_command
        from sc_copilot.game_input_policy import background_allowed
        from sc_copilot.session_memory import SessionMemory
        for line in set(every_line()):
            with self.subTest(line=line):
                self.assertIsNone(wake_command(line,memory=SessionMemory()));self.assertFalse(background_allowed(line,(),assisted=False));self.assertIsNone(parse(line))

    def test_no_line_sounds_like_news_a_warning_or_a_clearance(self):
        from sc_copilot.controller import claims
        alarm=re.compile(r"\b(?:warning|danger|careful|missiles?|shields?|hull|fuel|fire|firing|attack\w*|hostiles?|pirates?|incoming|mayday|help|emergency|oxygen|crash\w*|collision|clear(?:ed|ance)|permission|hangar|pad|"
                         r"contract|auec|credits|captain|pilot,|nexus|computer|game|player)\b|\d",re.I)
        for line in set(every_line()):
            with self.subTest(line=line):self.assertFalse(claims(line));self.assertIsNone(alarm.search(line));self.assertLessEqual(len(line),100)

    def test_every_exchange_is_two_pilots_who_say_who_is_calling(self):
        for script in SCRIPTS:
            first,answer,last=script.lines
            self.assertEqual([who for who,_ in script.lines],['one','two','one'])
            self.assertTrue(first[1].startswith('{two}, this is {one}. '));self.assertTrue(answer[1].startswith('{one}, {two}. '))
            self.assertTrue(first[1].endswith(' Over.'));self.assertTrue(answer[1].endswith(' Over.'));self.assertTrue(last[1].endswith(' {one} out.'))
            self.assertIsNone(re.search(r"\b(?:your side|out here|on board|aboard|today|sunrise|sunset|station)\b",' '.join(t for _,t in script.lines),re.I))


class PickTests(unittest.TestCase):
    def test_everything_is_heard_before_anything_comes_back(self):
        picker=Exchanges(random.Random(1));seen=[]
        for _ in SCRIPTS:picker.next(EVERYONE,'nexus_signature');seen.append(picker.heard[-1])
        self.assertEqual(sorted(seen),list(range(len(SCRIPTS))));picker.next(EVERYONE,'nexus_signature');self.assertEqual(len(picker.heard),len(SCRIPTS))

    def test_voices_are_apart_and_never_the_ship_computers(self):
        from sc_copilot.kokoro_voice import VOICES
        for computer in ('nexus_signature','controller_bright','af_heart'):
            picker=Exchanges(random.Random(2))
            for _ in range(80):
                lines=picker.next(CREW,computer);voices={}
                for name,voice,text in lines:voices.setdefault(name,voice);self.assertEqual(voices[name],voice);self.assertIn(voice,VOICES);self.assertNotIn('{',text)
                self.assertNotIn(computer,voices.values());self.assertEqual(len(set(voices.values())),2)
                self.assertFalse(set(voices.values())&{m.voice for m in CREW});self.assertFalse(set(voices)&{m.name for m in CREW})

    def test_the_players_callsign_is_left_alone(self):
        picker=Exchanges(random.Random(4))
        for _ in range(200):self.assertNotIn('Marigold',' '.join(n+' '+t for n,_,t in picker.next(CREW,'nexus_signature',avoid=('marigold',))))

    def test_a_big_crew_never_breaks_it(self):
        from sc_copilot.kokoro_voice import VOICES
        jobs=[job for job in JOBS if job!='other'];computer='nexus_signature'
        crew=[marlow()]+[Member(f'Crew {i}',jobs[i%len(jobs)],voice,id=i+1) for i,voice in enumerate(v for v in VOICES if v!=computer)]
        picker=Exchanges(random.Random(6))
        for _ in range(60):
            lines=picker.next(crew,computer);self.assertEqual(len(lines),3);self.assertNotIn(computer,[voice for _,voice,_ in lines])

    def test_how_often(self):
        picker=Exchanges(random.Random(5))
        for key,(low,high) in EVERY.items():self.assertTrue(low<=picker.wait(key)<=high)


class PhraseTests(unittest.TestCase):
    def test_switching_by_voice(self):
        for text,want in (('Radio chatter off.','off'),('turn off the radio chatter','off'),('Nexus, stop the radio chatter please','off'),('radio chatter on','on'),('start the comms chatter','on'),
                          ('less radio chatter','less'),('more crew chatter','more'),('no more radio chatter','off')):self.assertEqual(switch(text),want,text)
        for text in ('stop talking','radio check','turn off the radio','what is radio chatter','more power','chatter'):self.assertIsNone(switch(text),text)

    def test_an_echo_is_told_apart_from_the_player(self):
        line='Try the next moon. They take anything.'
        self.assertTrue(echo('They take anything.',line));self.assertTrue(echo('the next moon they take anything',line))
        self.assertFalse(echo('how is my fuel',line));self.assertFalse(echo('gear down',line));self.assertFalse(echo('take',line))


class DefaultTests(unittest.TestCase):
    def test_off_unless_asked_for_and_switched_off_once_on_an_older_install(self):
        from sc_copilot.settings import validate
        self.assertFalse(validate({})['chatter'])
        self.assertFalse(validate({'chatter':True})['chatter'])      # saved while it was on by default
        self.assertTrue(validate({'chatter':True,'chatter_off_applied':True})['chatter'])      # turned on again


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class DesktopTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.app=QApplication.instance() or QApplication([])
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        p=patch.object(desktop,'DATA',Path(self.tmp.name));p.start();self.addCleanup(p.stop)
        self.w=w=desktop.Window();self.addCleanup(w.close);self.feed=w.chatter;self.feed.voices=lambda:True;self.feed.enabled.setChecked(True)
        self.spoken=[];self.on_air=False;self.now=1000.0
        def speak(text,sequence=False,**kw):
            w.stop_speech(preserve_queue=sequence);self.spoken.append((text,kw));self.on_air=True
        w.speak=speak;w.talking=lambda:self.on_air
        real=w.stop_speech
        def stop(preserve_queue=False):self.on_air=False;return real(preserve_queue=preserve_queue)
        w.stop_speech=stop
        p=patch('sc_copilot.chatter_qt.time.monotonic',lambda:self.now);p.start();self.addCleanup(p.stop)
        self.values={'landed':True,'armistice_zone':True,'ship_class':'DRAK_Cutter'};w.live_state.snapshot=lambda now=None:('',dict(self.values),bool(self.values))

    def run_for(self,seconds,step=1.0):
        end=self.now+seconds
        while self.now<end and not self.on_air:self.now+=step;self.feed.tick()
        return self.on_air

    def start(self):self.assertTrue(self.run_for(3000));return self.spoken[-1]

    def finish_line(self):self.on_air=False;self.feed.tick()

    def test_an_exchange_plays_line_by_line_and_leaves_the_microphone_open_in_between(self):
        first=self.now;text,kw=self.start();self.assertGreaterEqual(self.now-first,CALM);self.assertGreaterEqual(self.now-first,EVERY['some'][0])
        self.assertEqual(kw['radio'],('ship',55));self.assertTrue(kw['voice']);left=len(self.feed.lines);self.assertGreater(left,0)
        self.finish_line();self.now+=0.5;self.feed.tick();self.assertFalse(self.on_air)      # the pause
        for _ in range(left):
            self.assertTrue(self.run_for(5,0.25));self.finish_line()
        self.assertFalse(self.run_for(CALM+100));self.assertEqual(len(self.spoken),left+1)
        self.assertIsNone(self.w.crew.last);self.assertIsNone(self.w.crew.desk.spoke)      # "thanks" is not for somebody on the radio

    def test_a_fight_ends_it_and_keeps_it_quiet(self):
        self.start();self.values['warning_hit']='X_MAJOR_FAULT';self.feed.tick();self.assertFalse(self.on_air);self.assertEqual(self.feed.lines,[])
        self.assertFalse(self.run_for(2000,2));self.values.pop('warning_hit');self.assertFalse(self.run_for(CALM-5));self.assertTrue(self.run_for(3000))

    def test_a_callout_cuts_in(self):
        from sc_copilot.combat_watch import URGENT
        self.start();self.w.live_state.drain_combat_notices=lambda now=None:((URGENT,'Shields 50 percent.'),);self.w.speak_alerts.setChecked(True)
        self.assertTrue(self.w.combat_tick());self.assertEqual(self.spoken[-1][0],'Shields 50 percent.');self.assertFalse(self.feed.lines or self.feed.speaking)

    def test_the_player_talking_ends_it(self):
        self.start();self.finish_line();self.w.capturing=lambda:True;self.now+=1;self.feed.tick();self.assertEqual(self.feed.lines,[]);self.assertFalse(self.run_for(2000,2))

    def test_stop_talking_and_another_line_end_it(self):
        self.start();self.w.stop_talking();self.assertEqual(self.feed.lines,[]);self.assertFalse(self.run_for(CALM-5))
        self.start();self.w.speak('Your hangar is ready.');self.assertEqual(self.feed.lines,[])

    def test_quiet_without_telemetry_while_landing_and_when_something_waits(self):
        saved=dict(self.values);self.values={};self.assertFalse(self.run_for(3000,3));self.assertIn('telemetry',self.feed.status.text())
        self.values={**saved,'landed':False,'landing_gear':'VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYED'};self.assertFalse(self.run_for(3000,3))
        self.values=saved;self.w.question.setText('a draft');self.assertFalse(self.run_for(3000,3));self.w.question.clear();self.assertTrue(self.run_for(3000))

    def test_the_switch_by_voice_and_what_is_saved(self):
        from sc_copilot.settings import load
        from sc_copilot.conversation import kind
        self.assertEqual(kind(self.w.session_memory,'radio chatter off',()),'tips')
        self.start();self.assertIn('off',self.w.tip_command('Radio chatter off.'));self.assertFalse(self.on_air);self.assertIs(load(self.w.settings_path)['chatter'],False);self.assertFalse(self.run_for(3000,3))
        self.w.tip_command('less radio chatter');self.assertTrue(self.feed.enabled.isChecked());self.assertEqual(load(self.w.settings_path)['chatter_often'],'rare')
        self.feed.level.setValue(30);self.w.save_settings();saved=load(self.w.settings_path);self.assertEqual((saved['chatter'],saved['chatter_often'],saved['chatter_volume']),(True,'rare',30))

    def test_its_last_words_are_not_sent_as_a_command(self):
        w=self.w;w.background_authorized=lambda origin:True
        def heard(text):
            w.background_pending=None;w.transcription_generation=w.transcript_gate.generation;w.background_capture=True;w.background_origin='wake';w.wake_capture=True;w.open_heard=True
            w.transcript(json.dumps({'text':text,'warnings':[]}));return w.background_pending
        self.feed.last=('How is my fuel today?',self.now);self.assertIsNone(heard('How is my fuel today?'));self.assertIsNotNone(heard('What is the time?'))
        self.now+=60;self.assertIsNotNone(heard('How is my fuel today?'))

    def test_the_example_needs_no_game(self):
        self.values={};self.feed.example();self.assertTrue(self.on_air);self.finish_line();self.assertTrue(self.run_for(5,0.25));self.finish_line();self.assertTrue(self.run_for(5,0.25));self.finish_line();self.assertFalse(self.run_for(30))


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class RadioSoundTests(unittest.TestCase):
    def test_the_radio_sound_is_for_the_chatter_only(self):
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen');self.app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder,patch.object(desktop,'DATA',Path(folder)),patch('sc_copilot.kokoro_setup.installed',lambda f:True),patch('sc_copilot.kokoro_setup.has_fallback',lambda f:True):
            w=desktop.Window();self.addCleanup(w.close);seen=[]
            class Player:
                active=False
                def configure(self,*a):seen.append(a)
                def stop(self,emit=True):pass
            from sc_copilot.kokoro_setup import target
            w.kokoro=Player();w.kokoro_key=(str(target(Path(folder))),4,True);w.volume.setValue(80)
            with patch.object(desktop,'preferences',lambda *a,**k:{}):w.kokoro_playback(('ship',50));w.kokoro_playback()
            self.assertEqual([(a[1],a[4]) for a in seen],[(40,'ship'),(80,'off')]);w.kokoro=None


if __name__=='__main__':unittest.main()
