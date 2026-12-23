"""The player's own phrases: rules, storage, teaching by voice, and the way through the window (no game, audio or model)."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot import own_phrases as own
from sc_copilot.official_telemetry import Action
from test_crew_members import WindowBase


class RuleTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);self.folder=Path(folder.name);self.book=own.Phrases(self.folder)

    def refused(self,phrase,text='turn off the lights',does=own.DO,**kw):
        with self.assertRaises(ValueError,msg=f'{phrase}: {text}') as caught:self.book.add(phrase,does,text,**kw)
        self.assertEqual(self.book.items,[]);return str(caught.exception)

    def test_saved_found_changed_and_removed(self):
        self.book.add('Going dark!',own.DO,' turn off  the lights ')
        for said in ('going dark','Going dark.','Nexus, going dark','Okay Nexus, please going dark?'):self.assertEqual(self.book.find(said)['text'],'turn off the lights',said)
        for said in ('going','are we going dark','going dark now','/going dark',None):self.assertIsNone(self.book.find(said),said)
        self.book.add('going dark',own.SAY,'Lights out.');again=own.Phrases(self.folder);self.assertEqual(again.items,[{'phrase':'going dark','does':'say','text':'Lights out.'}])
        self.assertTrue(again.remove('Going Dark'));self.assertFalse(again.remove('going dark'));self.assertEqual(own.Phrases(self.folder).items,[])

    def test_a_phrase_never_stands_for_several_or_final_actions(self):
        for text in ('turn off the lights and lower the landing gear','open the doors, then raise the gear','self destruct','eject','jettison the cargo','emergency exit','confirm action','cancel','yes','undo that','stop talking','/hangar-add x'):self.refused('going dark',text)
        self.assertIn('undone',self.refused('going dark','blow it all up',catalog=(Action('v_self_destruct','vehicle',False),),bindings={'blow it all up':'v_self_destruct'}))

    def test_a_phrase_must_do_something(self):self.assertIn("don't understand",self.refused('going dark','he never listens'))

    def test_words_that_would_go_off_by_accident_are_refused(self):
        for phrase in ('','dark','thank you',"let's go",'do it','status report','next song','where can i refuel','landing gear down','tell me a joke','stop talking','x'*70):self.refused(phrase)
        self.refused('mira here',taken=lambda phrase:True)

    def test_what_can_stand_behind_a_phrase(self):
        for n,text in enumerate(('turn off the lights','where can I refuel?','how is my fuel','next song','tell me a joke','give me combat tips','remind me in 5 minutes to eat')):self.book.add('test phrase '+'abcdefg'[n],own.DO,text)
        self.assertEqual(len(self.book.items),7)

    def test_a_limit_and_long_text(self):
        self.refused('going dark','x'*201,own.SAY);self.refused('going dark',' ',own.SAY);self.refused('going dark','hi','both')
        with patch.object(own,'MAX_PHRASES',1):
            self.book.add('going dark',own.SAY,'One.');self.book.add('going dark',own.SAY,'Two.')
            with self.assertRaises(ValueError):self.book.add('going bright',own.SAY,'Three.')

    def test_damaged_entries_are_left_out_and_a_damaged_file_is_kept(self):
        path=self.folder/own.FILE;good={'phrase':'going dark','does':'say','text':'Lights out.'}
        path.write_text(json.dumps({'format':own.FORMAT,'phrases':[good,good,None,{'phrase':'x','does':'run','text':'y'},{'phrase':5,'does':'say','text':'y'}]}));self.assertEqual(own.Phrases(self.folder).items,[good])
        path.write_text('{oops');book=own.Phrases(self.folder);self.assertEqual(book.items,[]);book.add('going dark',own.SAY,'Hi.');self.assertEqual(len(list(self.folder.glob('own_phrases.json.damaged-*'))),1)

    def test_teaching_in_words(self):
        for text,want in (('When I say going dark, turn off the lights.',('going dark','do','turn off the lights')),
                          ('Nexus, when I say \u201cshow time\u201d say Break a leg!',('show time','say','Break a leg!')),
                          ('whenever I say show time then you answer with: Break a leg!',('show time','say','Break a leg!')),
                          ('When I say fuel check, that means how is my fuel?',('fuel check','do','how is my fuel?'))):self.assertEqual(own.teaching(text),want)
        for text in ('when I say sorry he never listens','what happens when I say eject?','I say, turn it off',None):self.assertIsNone(own.teaching(text))
        self.assertEqual(own.managing('What are my phrases?'),('list',None));self.assertEqual(own.managing('Forget the phrase going dark.'),('forget','going dark'));self.assertIsNone(own.managing('forget it'))


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'needs PySide6')
class WindowTests(WindowBase):
    def heard(self,text,*warnings):
        w=self.w;w.background_capture=True;w.background_origin='wake';w.background_pending=None;w.open_heard=True;w.transcription_generation=w.transcript_gate.generation
        w.transcript(json.dumps({'text':text,'warnings':list(warnings)}));return w.background_pending

    def test_taught_by_voice_and_then_used_for_one_action(self):
        self.catalog('v_lights');said=self.heard('When I say going dark, turn off the lights.');self.assertIsNotNone(said)
        self.assertIn('Saved',self.hear(said[0])[0]);self.assertEqual(self.sent,[])
        self.assertEqual(self.heard('Going dark.')[0],'turn off the lights');self.hear('turn off the lights');self.assertEqual(len(self.sent),1)
        self.assertEqual(self.heard('Mira, going dark.')[0],'Mira, turn off the lights')

    def test_talk_in_the_room_and_uncertain_words_do_nothing(self):
        self.catalog('v_lights');self.w.phrases.learn('going dark','do','turn off the lights')
        self.assertIsNone(self.heard('It is going dark outside'));self.assertIsNone(self.heard('Going dark','low confidence'))
        self.assertIsNone(self.w.phrases.command('When I say something, he never listens',True));self.assertIsNone(self.heard('When I say going bright, turn on the lights','low confidence'))

    def test_a_line_is_said_back_in_the_voice_that_was_called(self):
        self.assertTrue(self.w.phrases.learn('show time','say','Break a leg!')[0]);self.assertEqual(self.heard('Show time!')[0],'Show time!')
        self.assertEqual(self.hear('Show time!'),('Break a leg!',None));self.assertEqual(self.hear('Mira, show time!'),('Break a leg!','af_heart'))

    def test_a_crew_name_is_no_phrase(self):self.assertFalse(self.w.phrases.learn('engineer to me','say','x')[0] and self.w.crew.called('engineer to me')[1] is not None)

    def test_typed_and_managed_in_settings(self):
        w=self.w;card=w.phrases;card.phrase.setText('fuel check');card.text.setText('how is my fuel');card.add();self.assertIn('Saved',card.status.text());self.assertEqual(card.flow.count(),1);self.assertEqual(card.phrase.text(),'')
        w.question.setText('Fuel check');w.ask();self.assertIn('Your phrase "fuel check" means: how is my fuel',w.output.toPlainText());self.assertIn('no live telemetry',w.output.toPlainText())
        w.question.setText('what are my phrases');w.ask();self.assertIn('You taught me 1 phrase.',w.output.toPlainText())
        card.phrase.setText('status report');card.text.setText('how is my fuel');card.add();self.assertIn('already means',card.status.text());self.assertEqual(card.phrase.text(),'status report')
        w.question.setText('forget the phrase fuel check');w.ask();self.assertEqual(card.book.items,[]);self.assertEqual(card.flow.count(),0)

    def test_a_joke_can_be_asked_for_aloud(self):self.assertIsNotNone(self.heard('Tell me a joke.'));self.assertIsNone(self.heard('That was a joke'))


if __name__=='__main__':unittest.main()
