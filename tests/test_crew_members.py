"""The crew the player makes: rules, storage, who is called, and the way through the window (no game, audio or model)."""
import importlib.util
import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from sc_copilot import crew_members as crew,own_character as own
from sc_copilot.controller import CHARACTER,VOICE
from sc_copilot.core import Knowledge,answer


def member(name='Mira',job='engineer',voice='af_heart',**kw):
    return crew.clean({'name':name,'job':job,'voice':voice,**kw})


class Base(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);self.kb=Knowledge(Path(folder.name)/'kb.sqlite')


class RuleTests(Base):
    def test_clean(self):
        for bad in ({'name':''},{'job':'king'},{'job':None},{'voice':'nobody'},{'voice':['x']},{'job':'other','title':''},{'job':'other','title':'x'*25},{'backstory':'x'*801}):
            with self.assertRaises(ValueError,msg=repr(bad)):crew.clean({'name':'Mira','job':'engineer','voice':'af_heart',**bad})
        self.assertEqual(member(job='other',title=' Bounty  hunter ').role,'bounty hunter');self.assertEqual(member(title='ignored').title,'')

    def test_as_many_as_wanted_are_kept_in_order(self):
        for n in range(30):crew.save(self.kb,member('Mira '+chr(65+n%26)+chr(65+n//26)))
        self.assertEqual(len(crew.load(self.kb)),30);self.assertEqual(crew.load(self.kb)[0].name,'Mira AA')

    def test_change_and_delete(self):
        a=crew.save(self.kb,member());b=crew.save(self.kb,member('Dax','gunner'))
        crew.save(self.kb,replace(a,name='Myra',enabled=False));self.assertEqual([(m.name,m.enabled) for m in crew.load(self.kb)],[('Myra',False),('Dax',True)])
        crew.delete(self.kb,b.id);self.assertEqual(len(crew.load(self.kb)),1)

    def test_nobody_shares_a_name_with_someone_or_something_else(self):
        crew.save(self.kb,member());crew.save(self.kb,member('Vex','other',title='Bounty hunter'))
        for name in ('mira','Nexus','Tower','Engineer','Medic','Marlow','Stop','Bounty Hunter','Aurora'):
            with self.assertRaises(ValueError,msg=name):crew.save(self.kb,member(name),'Aurora')
        for title in ('Gunner','Mira','Control'):
            with self.assertRaises(ValueError,msg=title):crew.save(self.kb,member('Oz','other',title=title))
        self.assertEqual(len(crew.load(self.kb)),2)

    def test_a_damaged_row_is_left_out(self):
        crew.save(self.kb,member());crew.save(self.kb,member('Dax','gunner'))
        with self.kb.connect() as db:db.execute("UPDATE crew_members SET voice='gone' WHERE name='Mira'")
        self.assertEqual([m.name for m in crew.load(self.kb)],['Dax'])

    def test_clear_memory_and_backups(self):
        from sc_copilot.desktop_tools import validate_db
        from sc_copilot.memory_state import clear_personal
        crew.save(self.kb,member())
        with self.kb.connect() as db:validate_db(db)
        clear_personal(self.kb);self.assertEqual(crew.load(self.kb),[])

    def test_the_controller_has_one_row(self):
        crew.save(self.kb,replace(crew.marlow(),name='Odessa'));crew.save(self.kb,replace(crew.marlow(),name='Pell'))
        self.assertEqual([m.name for m in crew.load(self.kb)],['Pell'])

    def test_every_example_can_be_saved(self):
        for key,(_,_,_,sheet) in crew.JOBS.items():
            if sheet:crew.save(self.kb,crew.clean({**sheet,'job':key,'voice':'af_heart'}))


class CallTests(unittest.TestCase):
    people=[replace(member(),loose=True),member('Gladius','gunner'),member('Old Tom','other',title='Bounty hunter'),member('Nix','engineer'),replace(member('Lin','medic'),enabled=False)]
    def who(self,text):
        rest,found=crew.address(text,self.people);return (found.name if found else None),rest

    def test_called_by_name_or_job(self):
        for text,name,rest in (('Mira, how is my hull?','Mira','how is my hull?'),('Hey Mira how is my hull','Mira','how is my hull'),('How is my hull, Mira?','Mira','How is my hull?'),
                               ('Mira how is my hull','Mira','how is my hull'),('Mira lower the landing gear','Mira','lower the landing gear'),('Mira.','Mira',''),('Thanks Mira.','Mira','Thanks'),
                               ('Engineer, status report.','Mira','status report.'),('Gunner, what is a good first gun?','Gladius','what is a good first gun?'),('Nix, hello','Nix','hello'),
                               ('Bounty hunter, any advice?','Old Tom','any advice?'),('old tom, who are you?','Old Tom','who are you?')):
            self.assertEqual(self.who(text),(name,rest),text)

    def test_everything_else_stays_with_the_computer(self):
        for text in ('Mira is late again','Mira said hi','I met Mira and Tom','Nexus, how is my hull?','How is my hull?','Gladius how fast is it','How fast is the Gladius?','the engineer is hurt','Mirage, turn left',
                     'Lin, I need help','Medic, help','/ship Mira','Weapons, shields and engines are down','x'*40000,None):
            self.assertIsNone(self.who(text)[0],text if text is None else text[:40])

    def test_roster(self):
        self.assertTrue(crew.roster_asked("Who's on my crew?"));self.assertFalse(crew.roster_asked('How many crew does a Carrack need?'))
        said=crew.roster(self.people);self.assertIn('Mira, engineer',said);self.assertNotIn('Lin',said);self.assertIn('Settings, Crew.',crew.roster(()))

    def test_small_talk(self):
        mira=member(backstory='You fixed things.')
        for text,kind in (('','hello'),('are you there?','hello'),('who are you?','who'),('thank you','thanks'),('say again?','again'),('tell me about yourself',None),('how is my hull',None)):
            self.assertEqual(crew.small_talk(mira,text),kind,text)

    def test_never_the_ship_computers_voice(self):
        self.assertNotIn(crew.spare_voice(member(voice='bf_emma'),self.people,'bf_emma'),('bf_emma','af_heart'));self.assertEqual(crew.spare_voice(member(),self.people,'bf_emma'),'af_heart')


class ModelTests(Base):
    def test_the_model_answers_as_the_member(self):
        class Provider:
            def chat(self,messages):self.system=messages[0]['content'];return 'Fine.'
        for sheet in ({'name':'Mira','job':'engineer','backstory':'You kept a Caterpillar flying.'},{'name':'Vex','job':'other','title':'Bounty hunter'}):
            who=member(**sheet);provider=Provider();answer('how do I choose a cooler?',self.kb,provider,speaker=who.sheet())
            self.assertTrue(provider.system.startswith(f'You are {who.name},'));self.assertIn(f'You are the {who.role}',provider.system);self.assertIn('Never say that you did',provider.system)
            self.assertNotIn('Identify yourself as Nexus',provider.system)

    def test_introductions_name_their_job(self):
        said=answer('what can you do?',self.kb,None,speaker=member().sheet());self.assertIn("I'm Mira, your engineer.",said);self.assertNotIn('Nexus',said)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class WindowBase(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.app=QApplication.instance() or QApplication([])
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        p=patch.object(desktop,'DATA',Path(self.tmp.name));p.start();self.addCleanup(p.stop)
        self.desktop=desktop;self.w=w=desktop.Window();self.addCleanup(w.close);self.spoken=[]
        w.speak=lambda text,**kw:self.spoken.append((text,kw.get('voice')));w.background_authorized=lambda origin:True
        self.sent=[];w.start_action_worker=lambda work,switch=True:self.sent.append(work)
        crew.save(w.kb,member(manner='gruff',backstory='You fixed things.'));crew.save(w.kb,member('Dax','gunner','af_nicole'));w.crew.reload()

    def catalog(self,*names):
        from sc_copilot.official_telemetry import Action
        self.w.action_catalog=tuple(Action(n,'vehicle',False) for n in names);self.w.telemetry_passphrase='x'

    def hear(self,text,origin='wake'):
        self.spoken.clear();self.w.submit_background_voice(text,origin=origin);return self.spoken[0] if self.spoken else None

    def answered(self,text,reply='Fine.'):
        asked={}
        def fake(question,*a,**kw):asked.update(kw,question=question);return reply
        with patch.object(self.desktop,'answer',fake),patch.object(self.w,'run_job',side_effect=lambda work,done:done(work()) or True):said=self.hear(text)
        return said,asked


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'needs PySide6')
class WindowTests(WindowBase):
    def test_each_answers_in_their_own_voice(self):
        said,asked=self.answered('Mira, how do I choose a cooler?');self.assertEqual(said,('Fine.','af_heart'));self.assertEqual(asked['question'],'how do I choose a cooler?');self.assertEqual(asked['speaker']['name'],'Mira')
        self.assertEqual(self.answered('Gunner, how do I choose a missile?')[0][1],'af_nicole');self.assertIn('Dax: Fine.',self.w.output.toPlainText())
        said,asked=self.answered('How do I choose a cooler?');self.assertIsNone(said[1]);self.assertNotIn('speaker',asked)
        self.assertEqual(self.answered('Tower, how do I land at Lorville?')[1]['speaker'],CHARACTER)

    def test_small_talk_and_roster_need_no_model(self):
        self.assertEqual(self.hear('Mira?')[1],'af_heart');self.assertEqual(self.hear('Dax, who are you?'),('Dax, your gunner.','af_nicole'));self.assertIn('Dax, your gunner',self.hear('Say again?')[0])
        said,voice=self.hear("Who's on my crew?");self.assertIsNone(voice);self.assertIn('Marlow, traffic controller; Mira, engineer; Dax, gunner',said)

    def test_a_follow_up_stays_with_whoever_spoke(self):
        self.hear('Mira, are you there?');self.assertEqual(self.answered('And what about the shields?')[0][1],'af_heart');self.assertEqual(self.hear('Thanks.')[1],'af_heart')
        self.assertIsNone(self.answered('How do I choose a cooler?')[0][1]);self.w.crew.last=(self.w.crew.members[0],-1000);self.assertIsNone(self.answered('And what about the shields?')[0][1])

    def test_an_action_takes_the_same_way_whoever_is_asked(self):
        self.catalog('v_lights','v_self_destruct');said,voice=self.hear('Mira, turn on the lights.');self.assertEqual(voice,'af_heart');self.assertEqual(len(self.sent),1)

    def test_what_cannot_be_undone_still_waits_for_confirmation(self):
        self.catalog('v_self_destruct','v_eject')
        for text in ('Mira, self destruct.','Mira, eject.','Dax, confirm action'):
            self.sent.clear();self.w.action_gate.pending=None;said=self.hear(text);self.assertEqual(self.sent,[],text)
            if 'confirm' not in text:self.assertIsNotNone(self.w.action_gate.pending,text);self.assertIn('confirm action',said[0]);self.assertEqual(said[1],'af_heart')

    def test_an_action_the_model_picks_is_only_proposed_with_the_switch_off(self):
        self.catalog('v_lights');self.w.run_ai_picks.setChecked(False)
        with patch.object(self.w,'model_action',return_value=self.w.action_catalog[0]):said,_=self.answered('Mira, can you brighten this place up?')
        self.assertEqual(self.sent,[]);self.assertIsNotNone(self.w.action_gate.pending);self.assertEqual(said[1],'af_heart')

    def test_an_action_the_model_picks_runs_by_default(self):
        self.catalog('v_lights')
        with patch.object(self.w,'model_action',return_value=self.w.action_catalog[0]):self.answered('Mira, can you brighten this place up?')
        self.assertEqual(len(self.sent),1)

    def test_landing_calls_stay_with_the_tower(self):
        self.catalog('v_atc_request');self.assertEqual(self.hear('Mira, request landing.')[1],VOICE);self.assertEqual(len(self.sent),1)

    def test_a_made_up_clearance_is_not_said(self):
        said,_=self.answered('Mira, how do I land there?',"Slow down. You're cleared to land.");self.assertNotIn('cleared',said[0]);self.assertIn('Slow down.',said[0])

    def test_instant_lines_are_in_their_manner_and_nexus_keeps_its_own(self):
        w=self.w;mine=w.voice_lines()
        with w.crew.floor(w.crew.members[0]):self.assertEqual(w.voice_lines().pack.title,'Mira')
        self.assertIs(w.voice_lines(),mine)

    def test_open_microphone(self):
        w=self.w
        def heard(text,*warnings):
            w.background_pending=None;w.transcription_generation=w.transcript_gate.generation;w.background_capture=True;w.background_origin='wake';w.wake_capture=True;w.open_heard=True
            w.transcript(json.dumps({'text':text,'warnings':list(warnings)}));return w.background_pending
        for text in ('Mira, how is my hull?','Mira?','Engineer, are you there?','Dax, tell me about missiles.',"Who's on my crew?"):self.assertEqual(heard(text),(text,'wake'))
        for text in ('Mira is late again.','I like the engineer.'):self.assertIsNone(heard(text),text)
        self.catalog('v_lights');self.assertIsNone(heard('Mira, turn on the lights.','low confidence'))

    def test_typed(self):
        self.w.speak_replies.setChecked(True);self.w.question.setText('Dax, who are you?');self.w.ask();self.assertEqual(self.spoken[0][1],'af_nicole');self.assertIn('Dax: Dax, your gunner.',self.w.output.toPlainText())

    def test_streamed_speech_uses_their_voice_and_drops_a_clearance(self):
        from unittest.mock import Mock
        from sc_copilot.speech_stream import SentenceStream
        w=self.w;w.kokoro=Mock();w.stream_sentences=SentenceStream('high',model=True);w.stream_who=w.crew.members[0]
        w.stream_text("Come in slow and steady. You're cleared to land. Keep the nose level. ",w.stream_token);w.end_stream_speech('',False)
        w.kokoro.begin.assert_called_once_with(voice='af_heart');said=' '.join(c.args[0] for c in w.kokoro.add.call_args_list);self.assertIn('slow and steady',said);self.assertNotIn('cleared',said)
        w.kokoro=None

    def test_the_controller_can_get_another_name(self):
        w=self.w;crew.save(w.kb,replace(crew.marlow(),name='Odessa'));w.crew.reload()
        self.assertEqual(self.hear('Odessa, do you read?')[1],VOICE);self.assertIn('Odessa, traffic control.',self.hear('Tower, who is this?')[0]);self.assertEqual(self.answered('Odessa, how do I land at Lorville?')[1]['speaker']['name'],'Odessa')

    def test_the_ship_computer_cannot_take_a_crew_name(self):
        from sc_copilot.own_character_qt import CharacterEditor
        d=CharacterEditor(self.w.kb,{'name':'mira','manner':'warm'});self.addCleanup(d.deleteLater);self.assertIsNone(d.checked());self.assertIn('already on your crew',d.status.text())
        d.name.setText('Aurora');self.assertEqual(d.checked()['name'],'Aurora')

    def test_editor(self):
        from PySide6.QtWidgets import QMessageBox
        w=self.w;e=w.crew_editor;e.reload()
        self.assertEqual(e.list.count(),3);self.assertFalse(e.remove_button.isEnabled())
        e.add();self.assertFalse(e.store());self.assertIn('name',e.said);e.example();self.assertTrue(e.store());self.assertEqual(len(w.crew.members),3)
        new=w.crew.members[-1];self.assertNotIn(new.voice,('af_heart','af_nicole',VOICE,w.kokoro_voice.currentData()))
        e.name.setText('Mira');self.assertFalse(e.store());self.assertIn('already on your crew',e.said)
        e.list.setCurrentRow(1);self.assertEqual(e.row,3);e.name.setText('Juno');e.list.setCurrentRow(1);self.assertEqual(e.row,1);self.assertEqual(w.crew.members[-1].name,'Juno')
        e.on.setChecked(False);self.assertTrue(e.leave());self.assertFalse(w.crew.members[0].enabled);self.assertIsNone(w.crew.address('Mira, hello')[1])
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):e.remove()
        self.assertEqual([m.name for m in w.crew.members],['Dax','Juno'])
        e.on.setChecked(False);self.assertTrue(e.store());self.assertFalse(w.crew.enabled.isChecked());self.assertIsNone(w.crew.parse('requesting landing'))

    def test_the_page_keeps_what_was_written(self):
        w=self.w;e=w.crew_editor;pages=w.settings_sections;crew_page=pages.titles.index('Crew');w.show();w.tabs.setCurrentWidget(w.settings_tab);pages.setCurrentIndex(crew_page)
        self.assertEqual(e.list.count(),3);e.list.setCurrentRow(1);e.attitude.setPlainText('Cheerful.');self.assertTrue(e.undo_button.isEnabled())
        pages.setCurrentIndex(0);self.assertEqual(w.crew.members[0].attitude,'Cheerful.')                      # leaving the page saves
        pages.setCurrentIndex(crew_page);self.assertEqual(e.name.text(),'Mira');e.name.setText('Dax');pages.setCurrentIndex(0)
        self.assertEqual(w.crew.members[0].name,'Mira');self.assertIn('Mira is not saved yet',w.settings_status.text())
        pages.setCurrentIndex(crew_page);self.assertEqual(e.name.text(),'Dax');w.save_settings();self.assertIn('Mira is not',w.settings_status.text())
        e.undo();self.assertEqual(e.name.text(),'Mira');self.assertFalse(e.changed())
        e.backstory.setPlainText('Born on a Caterpillar.');w.save_settings();self.assertEqual(w.crew.members[0].backstory,'Born on a Caterpillar.')

    def test_the_page_follows_changes_made_elsewhere(self):
        w=self.w;e=w.crew_editor;e.reload();self.assertTrue(e.on.isChecked());w.crew.enabled.setChecked(False);self.assertFalse(e.on.isChecked());self.assertFalse(e.changed())
        e.attitude.setPlainText('Tired.');w.crew.enabled.setChecked(True);self.assertEqual(e.attitude.toPlainText(),'Tired.')      # unsaved writing stays


if __name__=='__main__':unittest.main()
