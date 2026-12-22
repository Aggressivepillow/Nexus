"""Memory between play sessions: what is kept, what never is, reading it back and deleting it."""
import importlib.util
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot import long_memory
from sc_copilot.conversation import handle,kind
from sc_copilot.copilot_voice import wake_command
from sc_copilot.core import Knowledge
from sc_copilot.long_memory import LongMemory,parse
from sc_copilot.session_memory import SessionMemory


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'memory.json';self.date='2026-12-21';self.m=self.session()
    def session(self):
        """A fresh start of Nexus on the same data folder."""
        return SessionMemory(lasting=LongMemory(self.path,today=lambda:self.date))
    def say(self,text,**kw):
        result=handle(self.m,text,**kw);return result[1] if result else None
    def texts(self):return [i['text'] for i in LongMemory(self.path).items]


class SavingTests(Base):
    def test_a_fact_survives_a_restart_and_is_read_back(self):
        self.assertEqual(self.say('Nexus, remember that my org is Red Wind.'),"I'll remember: your org is Red Wind.")
        self.m=self.session();self.date='2026-12-22'
        self.assertIn('your org is Red Wind',self.say('what do you remember?'))
        self.assertEqual(self.say("what's my org?"),'Your org is Red Wind.')
        self.assertIn('Red Wind',self.say('do you remember my org'))

    def test_a_newer_statement_replaces_the_older_one(self):
        self.say('remember my org is Red Wind');self.assertIn('Updated',self.say('remember that my org is Blue Star'))
        self.say('remember my organist is Bob')
        self.assertEqual(self.texts(),['my org is Blue Star','my organist is Bob'])

    def test_goal_ship_and_purchase_carry_over(self):
        for line in ('my goal is to buy a Prospector',"I'm flying the Railen",'I just bought an ATLS for 75,600'):self.say(line)
        self.m=self.session();self.date='2026-12-22'
        reply=self.say('where did we leave off?')
        self.assertIn('your goal yesterday was to buy a prospector',reply);self.assertIn('railen yesterday',reply)
        self.assertIn('atls for 75,600 aUEC',self.say('what have I bought'))
        self.say('same goal as last time');self.assertEqual(self.m.goal,'buy a prospector')

    def test_contracts_are_not_kept(self):
        self.say("I've taken two contracts from Checkmate to Rustville");self.assertEqual(self.texts(),[])

    def test_limits(self):
        store=self.m.lasting
        with patch.dict(long_memory.LIMITS,{'fact':2,'bought':2}):
            for n in 'abc':store.add('bought',n)
            self.assertEqual(self.texts(),['b','c'])
            store.add('fact','one');store.add('fact','two')
            self.assertIn('full',self.say('remember that Levski sells ammo'));self.assertEqual(self.texts(),['b','c','one','two'])
        self.assertIn('too long',self.say('remember that my '+'x'*250+' is y'))

    def test_passwords_are_refused(self):
        self.assertIn('Nothing saved',self.say('remember that my password is hunter2'));self.assertFalse(self.path.exists())

    def test_a_rank_goes_to_the_reputation_notes(self):
        self.say("remember that I'm junior with Covalex");self.assertEqual(self.m.ranks,{'covalex':'junior'});self.assertEqual(self.texts(),[])

    def test_reminders_and_questions_are_left_alone(self):
        for text in ('remember when we died in Pyro','remember that time in Pyro','do you remember the lore of Stanton','what is my fuel','tell me about the Gladius'):
            self.assertIsNone(long_memory.kind(self.m,text),text)
        self.assertEqual(handle(self.m,'remember to sell my ore in 20 minutes'),('redo','remind me to sell my ore in 20 minutes'))


class RoomTalkTests(Base):
    """Nexus hears the whole room, so speech has stricter rules than typing."""
    def setUp(self):
        super().setUp();self.kb=Knowledge(Path(self.tmp.name)/'kb.sqlite')
        with self.kb.connect() as db:
            db.executemany('INSERT INTO records VALUES (?,?,?,?,?)',[('ships','Railen','x','s','1'),('vehicles','ATLS','x','s','1'),('lore','Pizza','x','s','1')])
    def hear(self,text):return self.say(text,spoken=True,kb=self.kb)

    def test_talk_that_is_not_clearly_for_nexus_is_asked_back(self):
        for text in ("don't forget to take the bins out",'remember that the pizza is in the oven',"don't forget my coat"):
            self.assertIn('Should I remember',self.hear(text));self.assertEqual(self.texts(),[])
            self.hear('no');self.assertEqual(self.texts(),[])
        self.hear('remember that Levski sells cheap ammo');self.assertIn("I'll remember",self.hear('yes'));self.assertEqual(self.texts(),['Levski sells cheap ammo'])

    def test_own_statements_and_her_name_save_at_once(self):
        for text in ('remember that my org is Red Wind','remember I prefer light fighters','Nexus, remember that Levski sells ammo'):
            self.assertIn("I'll remember",self.hear(text))

    def test_spoken_everyday_talk_is_not_kept(self):
        for text in ('I just bought a pizza for 20','tonight I want to watch a film',"I'm in the kitchen","I'm using the bathroom"):self.hear(text)
        self.assertEqual(self.texts(),[])
        self.hear("I'm flying the Railen");self.hear('I just bought an ATLS');self.hear('my goal tonight is to rank up')
        self.assertEqual(self.texts(),['railen','atls','rank up'])

    def test_uncertain_speech_never_changes_the_memory(self):
        self.say('remember that my org is Red Wind');self.say('my goal is to rank up')
        for text in ('remember that my status is great','forget that','forget about my org','forget everything','forget everything I told you','same goal'):
            self.assertIsNotNone(wake_command(text,memory=self.m),text)
            self.assertIsNone(wake_command(text,('low confidence',),memory=self.m),text)
        self.assertEqual(wake_command('what do you remember',('low confidence',),memory=self.m),'recall')

    def test_forgetting_nothing_known_is_ignored(self):
        for text in ('forget about dinner','forget that','forget everything','forget about it'):self.assertIsNone(kind(self.m,text),text)


class ForgettingTests(Base):
    def test_forget_that_and_by_topic(self):
        self.say('remember my org is Red Wind');self.say('remember I sell ore at Levski');self.say('remember I sell gems at Orison')
        self.assertIn('Orison',self.say('forget that'));self.assertEqual(len(self.texts()),2)
        self.m=self.session()
        self.assertIn('Red Wind',self.say('forget about my org'));self.assertEqual(self.texts(),['I sell ore at Levski'])

    def test_several_matches_delete_nothing(self):
        self.say('remember I sell ore at Levski');self.say('remember I sell gems at Orison')
        self.assertIn('2 things',self.say('forget about what I sell'));self.assertEqual(len(self.texts()),2)

    def test_everything_needs_a_yes(self):
        self.say('remember my org is Red Wind');self.m=self.session()
        self.assertIn('Say yes',self.say('forget everything you know about me'));self.say('no');self.assertEqual(len(self.texts()),1)
        self.assertIn('from earlier',self.say('forget everything I told you'));self.say('yes')
        self.assertEqual(self.texts(),[]);self.assertFalse(self.path.exists())

    def test_forget_this_session_keeps_earlier_ones(self):
        self.say('remember my org is Red Wind');self.m=self.session();self.say('remember I prefer mining');self.say('my goal is to rank up')
        self.say('forget this session');self.assertEqual(self.texts(),['my org is Red Wind']);self.assertIsNone(self.m.goal)

    def test_forgotten_goal_is_gone_from_the_session_too(self):
        self.say('my goal is to rank up');self.say('forget that');self.assertIsNone(self.m.goal);self.assertEqual(self.texts(),[])


class PrivacyAndFileTests(Base):
    def test_private_mode_saves_uses_and_reads_nothing_but_can_delete(self):
        self.say('remember my org is Red Wind');self.m.lasting.private=True
        self.assertIn('Private mode',self.say('remember I prefer mining',private=True));self.say('my goal is to rank up',private=True)
        self.assertNotIn('Red Wind',self.say('what do you remember',private=True))
        self.assertIsNone(self.say("what's my org",private=True));self.assertEqual(self.m.lasting.prompt('what is my org'),'')
        self.assertEqual(self.texts(),['my org is Red Wind']);self.say('forget about my org',private=True);self.assertEqual(self.texts(),[])

    def test_switched_off_stays_off_after_deleting_all(self):
        store=self.m.lasting;store.add('fact','x is y');store.switch(False)
        self.assertIn('switched off',self.say('remember my org is Red Wind'));self.assertEqual(store.prompt('x is y'),'')
        store.clear();self.assertFalse(LongMemory(self.path).on)

    def test_file_in_use_is_never_replaced(self):
        self.say('remember my org is Red Wind');before=self.path.read_bytes()
        with patch('sc_copilot.safe_store.damaged',side_effect=PermissionError):
            self.assertIn("couldn't save",self.say('remember I prefer mining'));self.assertIn("couldn't save",self.say('my goal is to rank up'))
            self.assertIn("couldn't delete",self.say('forget about my org'))
        self.assertEqual(self.path.read_bytes(),before)

    def test_locked_at_start_then_free_keeps_the_old_entries(self):
        self.say('remember my org is Red Wind')
        with patch('sc_copilot.safe_store.damaged',side_effect=PermissionError):self.m=self.session()
        self.say('remember I prefer mining');self.assertEqual(len(self.texts()),2)

    def test_damaged_file_is_set_aside_and_deleted_with_the_rest(self):
        self.path.write_text('{"format":"nexus-mem');self.m=self.session();self.say('remember my org is Red Wind')
        self.assertEqual(len(list(self.path.parent.glob('*.damaged-*'))),1);self.m.lasting.clear()
        self.assertEqual(list(self.path.parent.glob('memory.json*')),[])

    def test_bad_entries_are_skipped(self):
        good={'id':'0a0a0a0a','kind':'fact','text':'fine','said':'2026-12-01'}
        self.path.write_text(json.dumps({'format':long_memory.FORMAT,'items':[good,good,{**good,'id':'x'},{**good,'id':'0b0b0b0b','kind':'z'},{**good,'id':'0c0c0c0c','said':'now'},7,{**good,'id':'0d0d0d0d','text':'a\u202e\nb'}]}))
        self.assertEqual(self.texts(),['fine','a b'])

    def test_prompt_is_relevant_labelled_and_short(self):
        for n in range(20):self.say(f'remember that contact {n} sells contracts at Levski for a good price every day')
        self.say('remember I prefer light fighters');self.say('remember my sister is Anna')
        text=self.m.lasting.prompt('which contract is good at Levski')
        self.assertIn('unverified',text);self.assertIn('Levski',text);self.assertLessEqual(len(text),long_memory.PROMPT_CHARS)
        other=self.m.lasting.prompt('best shield');self.assertIn('light fighters',other);self.assertNotIn('Anna',other)

    def test_dates(self):
        for iso,text in (('2026-12-21','today'),('2026-12-20','yesterday'),('2026-12-16','5 days ago'),('2026-11-03','on 3 November 2026'),('x','earlier')):self.assertEqual(long_memory.day(iso,'2026-12-21'),text)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class WindowTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.desktop=desktop;self.app=QApplication.instance() or QApplication([])
        self.tmp=tempfile.TemporaryDirectory();self.data=patch.object(desktop,'DATA',Path(self.tmp.name));self.data.start();self.w=desktop.Window()
    def tearDown(self):
        self.w.close();self.app.processEvents();self.data.stop();self.tmp.cleanup()
    def type(self,text):self.w.question.setText(text);self.w.ask()

    def test_typed_fact_reaches_the_next_window_and_its_model(self):
        self.type('remember that my org is Red Wind');self.w.close();self.w=self.desktop.Window()
        self.assertIn('Red Wind',self.w.session_notes('who leads my org'));self.assertNotIn('Red Wind',self.w.session_notes('best shield'))
        self.w.private_conversation.setChecked(True);self.assertEqual(self.w.session_notes('who leads my org'),'')
        self.assertEqual(len(self.w.session_memory.lasting.items),1)

    def test_spoken_request_goes_through_the_filter(self):
        w=self.w;w.copilot_saved=[False]*4;w.copilot_enabling=True;w.tray_wake.setChecked(True);w.copilot_enabling=False
        w.background_wake_deadline=w.conversation_deadline=time.monotonic()+600
        with patch.object(w,'speak') as speak:
            w.submit_background_voice('remember that my org is Red Wind',origin='wake');self.assertIn('Red Wind',speak.call_args[0][0])
            w.submit_background_voice("don't forget to lock the door",origin='wake');self.assertIn('Should I remember',speak.call_args[0][0])
        self.assertEqual([i['text'] for i in w.session_memory.lasting.items],['my org is Red Wind']);w.copilot_saved=None

    def test_ship_without_a_record_is_kept_after_a_yes(self):
        self.type("I've got the Railen, it's part of my fleet");self.type('yes')
        self.assertIn('remember that you own it',self.w.output.toPlainText())
        self.assertEqual([(i['kind'],i['text']) for i in self.w.session_memory.lasting.items],[('owned','railen')])

    def test_clear_memory_deletes_it(self):
        from PySide6.QtWidgets import QMessageBox
        self.type('remember that my org is Red Wind')
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):self.w.clear()
        self.assertEqual(self.w.session_memory.lasting.items,[]);self.assertFalse((Path(self.tmp.name)/'memory.json').exists())

    def test_dialog_adds_changes_and_deletes(self):
        from PySide6.QtWidgets import QMessageBox
        from sc_copilot.long_memory_qt import MemoryDialog
        store=self.w.session_memory.lasting;d=MemoryDialog(store,self.w)
        d.new.setText('my org is Red Wind');d.add();d.new.setText('I prefer mining');d.add();self.assertEqual(d.table.rowCount(),2)
        d.new.setText('my password is x');d.add();self.assertIn('Not saved',d.status.text())
        d.table.item(0,0).setText('I prefer salvage');self.assertEqual(store.items[-1]['text'],'I prefer salvage')
        d.table.item(0,0).setText('  ');self.assertIn('Not saved',d.status.text());self.assertEqual(d.table.item(0,0).text(),'I prefer salvage')
        d.table.selectRow(0);d.delete();self.assertEqual([i['text'] for i in store.items],['my org is Red Wind'])
        d.enabled.setChecked(False);self.assertFalse(store.on);self.assertFalse(d.add_button.isEnabled())
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):d.clear()
        self.assertEqual(store.items,[]);d.close()


if __name__=='__main__':unittest.main()
