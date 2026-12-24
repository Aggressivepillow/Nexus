import json
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from sc_copilot import handy
from sc_copilot.copilot_voice import wake_command


class Parse(unittest.TestCase):
    def test_requests(self):
        for text,want in (('Say that again?',('again','')),('Nexus, repeat that please',('again','')),('what did you just say',('again','')),
                          ('speak a bit slower',('slower','')),('talk faster',('faster','')),('can you speak up',('louder','')),('lower your voice',('quieter','')),
                          ('Add quantum fuel to my list.',('add','quantum fuel')),('put MedPens on the shopping list',('add','MedPens')),
                          ("what's on my to-do list?",('show','')),('read me my checklist',('show','')),('clear my list',('clear','')),
                          ('tick off quantum fuel',('tick','quantum fuel')),('cross number two off my list',('tick','number two')),('remove MedPens from my list',('tick','MedPens'))):
            self.assertEqual(handy.parse(text),want,text)

    def test_left_alone(self):
        for text in ('slow down','be quiet','add it to my list','add the Gladius to my hangar','clear my reminders','say again how much fuel',
                     'what is on the mission list','pardon',''):
            self.assertIsNone(handy.parse(text),text)

    def test_uncertain_speech_never_changes_anything(self):
        heard=['Speech recognition is uncertain.']
        self.assertEqual(wake_command('add fuel to my list'),'handy')
        self.assertEqual(wake_command('say that again',heard),'handy')
        for text in ('add fuel to my list','clear my list','speak louder','tick off fuel'):
            self.assertIsNone(wake_command(text,heard),text)


class List(unittest.TestCase):
    def test_add_tick_clear_and_keep(self):
        with tempfile.TemporaryDirectory() as data:
            self.assertEqual(handy.apply(data,'show'),'Your list is empty.')
            handy.apply(data,'add','quantum fuel');handy.apply(data,'add','medical pens');handy.apply(data,'add','a multitool')
            self.assertIn('already',handy.apply(data,'add','Quantum Fuel'))
            self.assertIn('2, medical pens',handy.apply(data,'show'))
            self.assertIn('Ticked off medical pens. 2 left.',handy.apply(data,'tick','pens'))
            self.assertIn('Ticked off a multitool',handy.apply(data,'tick','number 2'))
            self.assertIn("don't see",handy.apply(data,'tick','number 9'))
            self.assertIn('It had: quantum fuel',handy.apply(data,'clear'))
            self.assertEqual(handy.load(data),[])

    def test_two_matches_ask_which_and_private_mode_changes_nothing(self):
        with tempfile.TemporaryDirectory() as data:
            handy.apply(data,'add','red fuel');handy.apply(data,'add','blue fuel')
            self.assertIn('Which one?',handy.apply(data,'tick','fuel'))
            self.assertIn('Private mode',handy.apply(data,'add','food',private=True))
            self.assertIn('red fuel',handy.apply(data,'show',private=True))
            self.assertEqual(len(handy.load(data)),2)

    def test_damaged_file_reads_empty_and_is_set_aside(self):
        with tempfile.TemporaryDirectory() as data:
            (Path(data)/handy.FILE).write_text('{broken')
            self.assertEqual(handy.load(data),[])
            handy.apply(data,'add','food')
            self.assertEqual(handy.load(data),['food']);self.assertTrue(list(Path(data).glob('*.damaged-*')))


@unittest.skipUnless(find_spec('PySide6'),'PySide6 is not installed')
class Glue(unittest.TestCase):
    def window(self):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.app=QApplication.instance() or QApplication([])
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        patched=patch.object(desktop,'DATA',Path(folder.name));patched.start();self.addCleanup(patched.stop)
        window=desktop.Window();self.addCleanup(window.close);return window

    def test_typed_requests_and_what_say_that_again_means(self):
        window=self.window()
        window.watch_for_stop('Missile incoming.')
        window.watch_for_stop('Radio check, pilot two.',aside=True)
        self.assertEqual(window.handy.last(),'Missile incoming.')
        before=window.rate.value()
        window.question.setText('speak slower');window.ask()
        self.assertEqual(window.rate.value(),before-handy.RATE_STEP)
        self.assertIn('Speaking slower.',window.output.toPlainText())
        window.question.setText('say that again');window.ask()
        self.assertIn('Missile incoming.',window.output.toPlainText())
        window.watch_for_stop('Shields down.')
        self.assertEqual(window.handy.last(),'Shields down.')


if __name__=='__main__':unittest.main()
