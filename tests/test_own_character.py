"""The player's own co-pilot character: rules, storage, prompt, addressing by name and the Settings editor."""
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from sc_copilot import own_character as own
from sc_copilot.core import Knowledge,Ollama,answer
from sc_copilot.intelligence import preferences
from sc_copilot.persona_lines import Voice
from sc_copilot.personality_packs import PACKS,chosen


class Model(Ollama):
    seen=None
    def chat(self,messages):Model.seen=messages;return 'Understood.'


class Base(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.kb=Knowledge(Path(folder.name)/'kb.sqlite');Model.seen=None


class RuleTests(Base):
    def test_clean(self):
        value=own.clean({**own.EXAMPLE,'backstory':'Two\nlines  here'})
        self.assertEqual(value['backstory'],'Two lines here')
        self.assertEqual(own.clean({'name':'Zoë','manner':['x']})['manner'],own.DEFAULT_MANNER)
        for bad in (None,{},{'name':'  '},{'name':'7up'},{'name':'A'*25},{'name':'A;B'},{'name':'Ok','backstory':'x'*801},
                    {'name':'Ok','attitude':'x'*241},{'name':'Ok','attitude':'a\x00b'},{'name':5}):
            with self.assertRaises(ValueError,msg=repr(bad)):own.clean(bad)

    def test_save_load_and_switch(self):
        self.assertIsNone(own.load(self.kb));self.assertIsNone(own.active(self.kb,{}))
        own.save(self.kb,own.EXAMPLE);profile=preferences(self.kb)
        self.assertEqual(chosen(profile),'own');self.assertEqual(own.active(self.kb,profile),own.EXAMPLE)
        with self.assertRaises(ValueError):own.save(self.kb,{'name':''})
        self.assertEqual(own.load(self.kb)['name'],'Aurora')
        preferences(self.kb,'pack','wingman');self.assertIsNone(own.active(self.kb,preferences(self.kb)));self.assertIsNotNone(own.load(self.kb))
        with self.kb.connect() as db:db.execute("UPDATE own_character SET name=''")
        self.assertIsNone(own.load(self.kb))

    def test_clear_memory_deletes_it(self):
        from sc_copilot.memory_state import clear_personal
        own.save(self.kb,own.EXAMPLE);clear_personal(self.kb);self.assertIsNone(own.load(self.kb))

    def test_a_backup_with_a_character_is_accepted(self):
        from sc_copilot.desktop_tools import validate_db
        own.save(self.kb,own.EXAMPLE)
        with self.kb.connect() as db:validate_db(db)

    def test_every_manner_speaks_without_another_characters_name(self):
        for manner in own.MANNERS:
            ready=own.pack({**own.EXAMPLE,'manner':manner});voice=Voice('balanced','Vega',ready,'lots')
            said=[ready.greeting,*ready.greetings,ready.goodnight,voice.joke(),voice.egg('what is your name')]
            said+=[voice.wrap('Fuel 42.5 percent.',kind) for kind in ('note','clarify','undo') for _ in range(5)]
            said+=[voice.action_sent(a) for a in ('v_shield_raise_level_front','v_lights') for _ in range(12)]
            for line in said:
                for pack in PACKS.values():self.assertNotRegex(line,r'\b'+pack.title+r'\b',manner)
            self.assertEqual(voice.wrap('Fuel 42.5 percent.','status'),'Fuel 42.5 percent.')
            self.assertIsNone(voice.egg("what's your story"))
        self.assertIsNotNone(Voice('balanced','',own.pack(own.clean({'name':'Bo'}))).egg("what's your story"))


class CalledTests(unittest.TestCase):
    def test_calls(self):
        for said,wanted in (("Aurora, how's my fuel?","Nexus, how's my fuel?"),('hey aurora what is a Gladius','Nexus, what is a Gladius'),
                            ('Okay, Aurora. Lower the gear.','Nexus, Lower the gear.'),("How's my fuel, Aurora?","How's my fuel?"),
                            ('Aurora.','Nexus'),('Aurora, stop','Nexus, stop'),('thanks Aurora','thanks'),('Good night, Aurora.','Good night.')):
            self.assertEqual(own.called(said,'Aurora'),wanted)
        self.assertEqual(own.called('Aurora, status','Aurora',''),'status');self.assertEqual(own.called('Aurora','Aurora',''),'Aurora')
        self.assertEqual(own.called('Mary Ann, status','Mary-Ann'),'Nexus, status')

    def test_a_ship_with_the_same_name_is_not_a_call(self):
        for text in ('Aurora MR cargo','What is an Aurora?','compare the Gladius, Aurora','Which is faster, the Arrow or the Titan, Aurora',
                     "Aurora's cargo grid",'/ship Aurora','is the Aurora good',''):
            self.assertEqual(own.called(text,'Aurora'),text)
        self.assertEqual(own.called('Aurora, status',''),'Aurora, status')


class AnswerTests(Base):
    def ask(self,question,performance='light',**options):
        return answer(question,self.kb,Model('qwen2.5:3b',performance),**options)

    def setUp(self):
        super().setUp();own.save(self.kb,own.EXAMPLE);preferences(self.kb,'ai_gpu','shared')

    def test_prompt_speaks_as_the_character(self):
        self.ask('why do people like flying at night','balanced');system=Model.seen[0]['content']
        self.assertTrue(system.startswith('You are Aurora, an unofficial'));self.assertIn('Identify yourself as Aurora',system)
        self.assertNotIn('Nexus',system);self.assertIn(own.EXAMPLE['backstory'],system);self.assertIn(own.EXAMPLE['attitude'],system)
        self.assertIn('Never invent prices',system);self.assertIn('Never open with filler',system)

    def test_ready_made_pack_is_unchanged(self):
        preferences(self.kb,'pack','nexus');self.ask('why do people like flying at night')
        self.assertTrue(Model.seen[0]['content'].startswith('You are Nexus,'));self.assertNotIn('Aurora',Model.seen[0]['content'])

    def test_light_performance_keeps_room_for_records(self):
        with self.kb.connect() as db:
            db.execute("INSERT INTO records VALUES ('lore','Night flying','People like flying at night for the stars. '||?,'x','1')",('detail '*60,))
        question='why do people like flying at night'
        self.ask(question,situation='x'*360);self.assertIn('Night flying',Model.seen[1]['content'])
        own.save(self.kb,{'name':'A'*24,'backstory':('word '*160)[:799],'attitude':'y'*240,'manner':'dry'})
        self.ask(question,situation='x'*100);self.assertIn('Night flying',Model.seen[1]['content'])
        for question,brief in ((question,True),('who are you?',False)):   # the longest character still fits with a full situation line
            Model.seen=None;reply=self.ask(question,situation='x'*360)
            self.assertIsNotNone(Model.seen,reply);self.assertEqual('word ...' in Model.seen[0]['content'],brief)

    def test_who_are_you_uses_the_backstory_without_records(self):
        with self.kb.connect() as db:db.execute("INSERT INTO records VALUES ('lore','Story of you','who are you your story','x','1')")
        for question in ('Who are you?','tell me about yourself',"what's your story?"):
            Model.seen=None;reply=self.ask(question)
            self.assertIn('about you, not the records',Model.seen[1]['content'],question);self.assertNotIn('Retrieved sources',reply)

    def test_longest_sheet_still_fits_the_light_profile(self):
        """Until 2026-12-22 the request was refused with "Local prompt exceeds the selected context budget"."""
        from sc_copilot.core import bounded_prompt
        own.save(self.kb,{**own.EXAMPLE,'backstory':'She grew up on a freighter. '*28,'attitude':'Calm and wry. '*13})
        with self.kb.connect() as db:db.executemany('INSERT INTO records VALUES (?,?,?,?,?)',[('ships',f'Fixture {i}','shield '+'abc '*300,'fixture','v1') for i in range(4)])
        class Sender(Ollama):
            def _chat(self,messages,cancel=None,progress=None,on_text=None):bounded_prompt(messages,*self.performance[:2]);return 'It fits.'
        self.assertTrue(answer('Explain shield behavior',self.kb,Sender('any','light'),spoken=True).startswith('It fits.'))

    def test_fixed_introductions_use_the_name(self):
        self.assertIn("I'm Aurora",self.ask('hello'));self.assertIn("I'm Aurora",self.ask('what can you do'));self.assertIsNone(Model.seen)
        self.assertEqual(answer('who are you',self.kb,None),"I'm Aurora, your co-pilot.")


@unittest.skipUnless(find_spec('PySide6'),'PySide6 not installed')
class EditorTests(Base):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def editor(self,character=None):
        from sc_copilot.own_character_qt import CharacterEditor
        self.said=[];self.saves=[];editor=CharacterEditor(self.kb,character,self.said.append);editor.saved.connect(self.saves.append)
        self.addCleanup(editor.deleteLater);return editor

    def test_write_hear_and_save(self):
        editor=self.editor();editor.store();self.assertIn('name',editor.status.text());self.assertEqual(self.saves,[])
        editor.example();editor.hear();self.assertIn('Aurora',self.said[0])
        editor.store();self.assertEqual(self.saves,[own.EXAMPLE]);self.assertEqual(own.load(self.kb),own.EXAMPLE)

    def test_too_long_is_refused_not_cut(self):
        editor=self.editor();editor.name.setText('Bo');editor.backstory.setPlainText('x'*801)
        self.assertIn('shorten',editor.backstory_count.text());editor.store();self.assertIsNone(own.load(self.kb));self.assertIn('limit is 800',editor.status.text())

    def test_unsaved_writing_is_not_lost_by_accident(self):
        editor=self.editor();editor.show();editor.name.setText('Bo');editor.example();self.assertEqual(editor.name.text(),'Bo')
        editor.close();self.assertTrue(editor.isVisible());self.assertIn('Not saved',editor.status.text())
        editor.close();self.assertFalse(editor.isVisible())

    def test_window_uses_and_answers_to_the_character(self):
        from sc_copilot import desktop
        with tempfile.TemporaryDirectory() as folder,patch.object(desktop,'DATA',Path(folder)):
            window=desktop.Window()
            try:
                voice=window.kokoro_voice.currentData();self.assertEqual(window.called('Aurora, status'),'Aurora, status')
                window.show_character(own.save(window.kb,own.EXAMPLE))
                self.assertEqual(window.pack.currentData(),'own');self.assertIn('Aurora',window.pack.currentText())
                self.assertEqual(window.kokoro_voice.currentData(),voice)
                lines=window.voice_lines();self.assertIs(window.voice_lines(),lines);self.assertEqual(lines.pack.title,'Aurora')
                with patch.object(window,'speak') as speak:window.pack_sample()
                self.assertIn('Aurora',speak.call_args[0][0]);self.assertEqual(window.called('Aurora, status'),'Nexus, status')
                with patch.object(window,'ship_question',return_value='Yes, your gear is up.') as state:
                    window.question.setText('Aurora, is my gear up?');window.ask();self.assertEqual(state.call_args[0][0],'is my gear up?')
                window.pack.setCurrentIndex(window.pack.findData('wingman'));self.assertEqual(window.called('Aurora, status'),'Aurora, status')
                window.show_character(None);self.assertEqual(window.pack.currentData(),'nexus')
            finally:window.close();window.deleteLater()


if __name__=='__main__':unittest.main()
