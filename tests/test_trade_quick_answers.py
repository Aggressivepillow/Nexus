"""Scan signatures, payout splits, load values and the blueprint list (2026-12-24)."""
import importlib.util,os,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot import blueprints_owned,game_log,scan_ask,split_ask
from sc_copilot.community_cache import save_quotes
from sc_copilot.copilot_voice import wake_command
from sc_copilot.core import Knowledge
from sc_copilot.intelligence import route_question


class ScanTests(unittest.TestCase):
    def test_number_names_ore_and_rock_count(self):
        for words in ('what is a 9510 signature',"what's a 9,510 signature?",'scan signature 9510','I\'m getting 9510 on the scanner','what rock is 9510'):
            self.assertIn('3 Quantainium rocks',scan_ask.reply(words),words)

    def test_shared_figures_and_both_kinds_are_said(self):
        text=scan_ask.reply('what is a 12000 signature')
        self.assertIn('4 hand-mined gems',text);self.assertIn('3 ground vehicle gems',text)

    def test_nearest_is_offered_for_an_unknown_number(self):
        self.assertIn('nearest is 3,170',scan_ask.reply('signature 3171'))

    def test_ore_name_gives_figures(self):
        self.assertIn('3,585',scan_ask.reply("what's the signature of gold?"))
        self.assertIn('3,170',scan_ask.reply('quantanium signature'))
        self.assertIn('4,000',scan_ask.reply('what is the signature of beradom'))

    def test_other_questions_are_left_alone(self):
        for words in ("what's the signature of my Gladius",'what is my signature','how do I lower my signature','what is a 9510'):
            self.assertIsNone(scan_ask.reply(words),words)


class SplitTests(unittest.TestCase):
    def test_wordings(self):
        for words in ('split 600k four ways','split 600000 between 4 people','600,000 aUEC split 4 ways','split 600k between the 4 of us'):
            self.assertIn('150,000 aUEC each',split_ask.reply(words),words)

    def test_costs_come_off_first_and_a_remainder_is_named(self):
        text=split_ask.reply('split 1.2 million between 3 after 50k costs')
        self.assertIn('383,333 aUEC each',text);self.assertIn('1 aUEC over',text)
        self.assertIn('nothing to split',split_ask.reply('split 10k two ways after 20k costs'))

    def test_not_a_split(self):
        for words in ('split the difference','send 2 million to Dana','split 600k one ways','what ship has 4 ways'):
            self.assertIsNone(split_ask.reply(words),words)


class LoadValueTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.kb=Knowledge(Path(folder.name)/'kb.sqlite')
        save_quotes(self.kb,'Recycled Material Composite',[{'commodity_name':'Recycled Material Composite','terminal_name':'Area18 TDD',
            'game_version':'4.10.3','price_sell':9000,'price_buy':0,'star_system_name':'Stanton','date_modified':1}],now=time.time()-60)

    def test_a_load_is_valued_at_the_best_saved_price(self):
        text=route_question(self.kb,'what is 30 SCU of RMC worth',{})
        self.assertIn('about 270,000 aUEC at Area18 TDD',text)

    def test_goods_without_a_price_say_so(self):
        self.assertIn("saved price for gold",route_question(self.kb,'what is 30 scu of gold worth',{}))


class BlueprintTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.file=Path(folder.name)/'blueprints_owned.json'

    def test_log_message_becomes_an_event(self):
        for text in ('Received Blueprint: P4-AR Rifle: ','Received Blueprint P4-AR Rifle: '):
            event=game_log.notice(text)
            self.assertEqual((event.kind,event.name),('blueprint','P4-AR Rifle'),text)

    def test_add_ask_and_forget(self):
        say=lambda t:blueprints_owned.reply(t,self.file)
        self.assertIn('no blueprints noted',say('what blueprints do I have'))
        self.assertIn('Noted',say('I have the P4-AR blueprint'))
        self.assertIn('already',say('add the blueprint for the P4-AR'))
        self.assertIn('Yes, you have P4-AR',say('do I have the p4-ar blueprint?'))
        self.assertIn('1 blueprint noted',say('which blueprints do I have'))
        self.assertIn('Removed',say('forget the P4-AR blueprint'))
        self.assertIn('no P4-AR blueprint noted',say('have I got the P4-AR blueprint'))

    def test_pack_prefix_is_dropped_and_questions_do_not_change_the_list(self):
        blueprints_owned.add('Mil/2/A JS-400',self.file)
        self.assertEqual(blueprints_owned.load(self.file)[0]['name'],'JS-400')
        self.assertIsNone(blueprints_owned.reply('I have the P4-AR blueprint',self.file,change=False))
        self.assertIsNone(blueprints_owned.parse('which missions unlock the P4-AR blueprint'))


class VoiceTests(unittest.TestCase):
    def test_always_listening_takes_the_new_wordings(self):
        self.assertEqual(wake_command('split 600k four ways'),'shortcut')
        self.assertEqual(wake_command("I'm getting 9510 on the scanner"),'shortcut')
        self.assertEqual(wake_command('I have the P4-AR blueprint'),'remember')
        self.assertIsNone(wake_command('I have the P4-AR blueprint',('low confidence',)))


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class DesktopTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.app=QApplication.instance() or QApplication([])
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);self.data=Path(folder.name)
        patched=patch.object(desktop,'DATA',self.data);patched.start();self.addCleanup(patched.stop)
        owned=patch.object(blueprints_owned,'path',lambda data=None:self.data/'blueprints_owned.json');owned.start();self.addCleanup(owned.stop)
        self.w=desktop.Window();self.addCleanup(self.app.processEvents);self.addCleanup(self.w.close)

    def ask(self,text):
        before=len(self.w.output.toPlainText())
        self.w.question.setText(text);self.w.ask()
        deadline=time.time()+20
        while self.w.worker is not None and time.time()<deadline:self.w.worker.wait(50);self.app.processEvents()
        return self.w.output.toPlainText()[before:]

    def test_typed_questions_reach_the_answers(self):
        self.assertIn('3 Quantainium rocks',self.ask('what is a 9510 signature'))
        self.assertIn('150,000 aUEC each',self.ask('split 600k four ways'))
        self.assertIn('Noted',self.ask('I have the P4-AR blueprint'))
        self.assertIn('Yes, you have P4-AR',self.ask('do I have the P4-AR blueprint'))

    def test_log_blueprint_is_kept_except_in_private(self):
        feed=self.w.reactions;event=game_log.notice('Received Blueprint: Bracket Cooler: ')
        feed.data=self.data;self.w.private_conversation.setChecked(True);feed.keep_blueprint(event)
        self.assertEqual(blueprints_owned.load(),[])
        self.w.private_conversation.setChecked(False);feed.keep_blueprint(event)
        self.assertEqual([r['name'] for r in blueprints_owned.load()],['Bracket Cooler'])


if __name__=='__main__':unittest.main()
