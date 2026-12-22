"""Money log: wallet changes, the player's words, matching the two, and the file. Synthetic telemetry only."""
import importlib.util
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot import money_log as ml
from sc_copilot.game_log import Event


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'money_log.json';self.now=time.mktime((2026,12,22,20,0,0,0,0,-1));self.k=self.keeper()
        p=patch.object(ml,'known_item',lambda kb,name:name.casefold() in ('agricium','p4-ar','gold'));p.start();self.addCleanup(p.stop)

    def keeper(self):return ml.Keeper(self.path,clock=lambda:self.now)

    def frame(self,balance=None,wait=1,**values):
        self.now+=wait
        self.k.update({'actor_uec_balance':balance,'x':1,**values},self.now)

    def change(self,start,end,**values):
        """The wallet goes from start to end and settles."""
        self.frame(start,**values);self.frame(end,**values);self.frame(end,wait=4,**values)

    def rows(self):return [(e['amount'],e['kind'],e['what'],e['seen']) for e in self.k.log.entries]


class SeenTests(Base):
    def test_changes_become_entries_once_settled(self):
        self.frame(1000);self.assertEqual(self.rows(),[])
        self.frame(1500);self.frame(2000);self.assertEqual(self.rows(),[])
        self.frame(2000,wait=4);self.assertEqual(self.rows(),[(1000,'','',True)])
        self.frame(1500);self.frame(1800);self.frame(1800,wait=4)          # out, then in: two entries
        self.assertEqual([r[0] for r in self.rows()],[1000,-500,300])

    def test_zero_gaps_and_the_first_balance_are_not_money(self):
        self.frame(5000);self.frame(0);self.frame(5000);self.frame(5000,wait=5);self.assertEqual(self.rows(),[])
        self.frame(9000,wait=500);self.frame(9000,wait=5);self.assertEqual(self.rows(),[])     # nobody watched
        self.frame(9500);self.k.update({},self.now+4);self.assertEqual(self.rows(),[(500,'','',True)])   # telemetry stopped right after

    def test_a_completed_tracked_contract_names_its_payment(self):
        c={'contract_title':'Haul Ore','contract_total':2}
        self.frame(1000,contract_done=1,**c);self.frame(1000,contract_done=2,**c);self.frame(41000);self.frame(41000,wait=4)
        self.assertEqual(self.rows(),[(40000,'contract','Haul Ore',True)]);self.assertFalse(self.k.log.entries[0]['likely'])
        self.change(41000,42000);self.assertEqual(self.rows()[1][1],'')     # used once

    def test_a_contract_that_only_disappeared_is_marked_likely(self):
        self.frame(1000,contract_title='Haul Ore',contract_done=0,contract_total=1);self.frame(1000);self.frame(9000);self.frame(9000,wait=4)
        self.assertTrue(self.k.log.entries[0]['likely']);self.assertIn('probably',ml.line(self.k.log.entries[0]))
        self.k.command('I sold 10 SCU of gold for 8000');self.assertEqual(self.rows(),[(8000,'sold','10 SCU of gold',True)])   # the player knows better

    def test_the_live_log_names_contracts_and_fines(self):
        self.frame(1000);self.k.event(Event('contract-complete','Bounty'),self.now);self.frame(6000);self.frame(6000,wait=4)
        self.frame(9000);self.frame(9000,wait=4);self.k.event(Event('contract-complete','Late One'),self.now+2)
        self.k.event(Event('fined',amount=700),self.now);self.frame(8500);self.frame(8500,wait=4);self.frame(7800);self.frame(7800,wait=4)
        self.assertEqual(self.rows(),[(5000,'contract','Bounty',True),(3000,'contract','Late One',True),(-500,'','',True),(-700,'fine','',True)])

    def test_place_comes_from_telemetry(self):
        self.change(1000,2000,location_names=('Stanton','Area18'));self.assertEqual(self.k.log.entries[0]['place'],'Area18')


class SaidTests(Base):
    def test_what_is_understood(self):
        for text,kind,what,amount in (
            ('I sold 96 SCU of Agricium for 250k','sold','96 SCU of Agricium',250000),('Nexus, I just sold my gold for 1.2 million aUEC at Area18.','sold','gold',1200000),
            ('I sold 3 P4-AR for 2,000 each','sold','3 P4-AR',6000),('i bought a P4-AR for 5000','bought','P4-AR',5000),
            ('I paid 5k for repairs','paid','repairs',5000),('I got paid 30k for the escort','reward','escort',30000),('I sold my ore','sold','ore',None)):
            found=ml.said(text);self.assertEqual((found['kind'],found['what'],found['amount']),(kind,what,amount),text)
        for text in ('what did I sell','should I sell my gold for 5k','I sold gold for 2k each','I sold it, what now','I like gold','/money','I sold gold for 0'):
            self.assertIsNone(ml.said(text),text)

    def test_words_explain_the_wallet_change(self):
        self.change(1000,254412);reply=self.k.command('I sold 96 SCU of Agricium for 250k')
        self.assertIn('253,412',reply);self.assertEqual(self.rows(),[(253412,'sold','96 SCU of Agricium',True)])

    def test_words_first_then_the_wallet(self):
        self.frame(1000);self.assertIn('on your word',self.k.command('I sold gold for 10k'));self.frame(11050);self.frame(11050,wait=4)
        self.assertEqual(self.rows(),[(10050,'sold','gold',True)])
        self.k.undo();self.assertEqual(self.rows(),[(10050,'','',True)])     # the wallet change itself stays

    def test_words_right_after_the_change(self):
        self.frame(1000);self.frame(5000);self.k.command('I sold my gold');self.assertEqual(self.rows(),[(4000,'sold','gold',True)])

    def test_words_alone_stay_out_of_the_wallet_totals(self):
        self.change(1000,1500);self.k.command('I sold gold for 10k');self.assertIn('already',self.k.command('I sold gold for 10k'))
        text=self.k.command('show my money log');self.assertIn('Wallet: 500 aUEC in',text);self.assertIn('On your word only: 10,000 in',text)
        self.now+=ml.RECENT+1;self.assertIn('amount',self.k.command('I sold my hat'));self.assertEqual(len(self.rows()),2)

    def test_old_changes_are_not_relabelled(self):
        self.change(1000,5000);self.now+=ml.RECENT+1;self.k.command('I sold gold for 4k')
        self.assertEqual(self.rows(),[(4000,'','',True),(4000,'sold','gold',False)])

    def test_label_and_undo(self):
        self.change(9000,4000);self.assertIn('P4-AR',self.k.command('that was for a P4-AR'));self.assertEqual(self.rows(),[(-5000,'paid','P4-AR',True)])
        self.assertIn('Taken out',self.k.command('take that out of my money log'));self.assertEqual(self.rows(),[(-5000,'','',True)])
        self.assertIsNone(ml.Keeper(clock=lambda:self.now).command('that was for fun'))

    def test_finished_contract_and_purchase(self):
        self.change(1000,26000);self.assertEqual(self.k.state('contract','bounty contract',25000)[1],'matched')
        self.change(26000,20900);self.assertIn('5,100',self.k.bought('I bought a P4-AR for 5k'))
        self.assertEqual(self.k.bought('I bought a P4-AR'),'');self.assertEqual(len(self.rows()),2)

    def test_room_talk_is_not_logged(self):
        asked=[];ask=lambda *a:asked.append(a)
        for text in ('I sold my car','I spent 50 on pizza','that was for fun'):
            self.assertIsNone(self.k.hears(text),text);self.assertIsNone(self.k.command(text,spoken=True,ask=ask),text)
        self.assertIn('Should I',self.k.command('I sold my car for 20 thousand',spoken=True,ask=ask));self.assertEqual(asked[0][1][:3],('sold','car',20000))
        self.assertEqual(self.k.bought('I bought a pizza for 2k',spoken=True),'');self.assertEqual(self.rows(),[])
        self.assertIn('Logged',self.k.command('I sold 5 SCU of gold for 20k',spoken=True,ask=ask))

    def test_uncertain_speech_never_writes(self):
        from sc_copilot.copilot_voice import wake_command
        from sc_copilot.session_memory import SessionMemory
        m=SessionMemory();m.money=self.k
        self.assertEqual(wake_command('I sold gold for 250000 aUEC',memory=m),'money');self.assertIsNone(wake_command('I sold gold for 250000 aUEC',('low',),memory=m))
        self.assertEqual(wake_command('what did I sell this week',('low',),memory=m),'shortcut')


class AskTests(Base):
    def test_questions(self):
        for text,want in (('what did I spend money on this week?',('spent','week','')),('Where did my money go?',('spent',None,'')),('how much did I make from gold',('earned',None,'gold')),
                          ('how much have I spent on repairs this month',('spent','month','repairs')),('what did I sell yesterday',('sold','yesterday','')),('what was my last sale',('last-in',None,'')),
                          ('how much did I earn this week',('earned','week','')),('/money month',('log','month','')),('show me my money log',('log',None,'')),('/money nonsense',('help',None,''))):
            self.assertEqual(ml.asked(text),want,text)
        for text in ('how much have I made tonight','how much did I make','what have I bought','how much money do I have','how much does a P4-AR cost'):self.assertIsNone(ml.asked(text),text)

    def test_answers(self):
        self.assertIn('nothing',self.k.command('what did I spend this week'))
        self.change(100000,88000);self.k.command('that was for a P4-AR');self.change(88000,80000);self.now+=700;self.change(80000,130000);self.k.command('I sold 96 SCU of Agricium for 50k')
        spoken=self.k.command('what did I spend money on this week',spoken=True)
        self.assertEqual(spoken,"In the last 7 days you spent 20,000 aUEC: 12,000 on P4-AR, 8,000 I can't place.")
        self.assertIn('50,000 aUEC from agricium',self.k.command('how much did I make from agricium',spoken=True))
        self.assertIn('sold 96 SCU of Agricium for 50,000',self.k.command('what was my last sale'))
        self.now+=2*86400;self.assertIn('nothing',self.k.command('what did I sell yesterday'));self.assertIn('Agricium',self.k.command('what did I sell this week'))


class FileTests(Base):
    def test_kept_between_sessions(self):
        self.change(1000,2000);again=self.keeper();self.assertEqual(again.log.entries,self.k.log.entries)
        self.k.log.switch(False);self.change(2000,3000);self.assertEqual(len(self.rows()),1);self.assertFalse(self.keeper().log.on)

    def test_private_mode_saves_and_reads_nothing(self):
        self.k.log.private=True;self.change(1000,2000);self.assertIn('Private',self.k.command('I sold gold for 5k'));self.assertIn('Private',self.k.command('/money'))
        self.assertFalse(self.path.exists());self.k.log.private=False;self.change(2000,2500);self.assertEqual(self.rows(),[(500,'','',True)])

    def test_bad_entries_are_dropped_and_a_damaged_file_is_set_aside(self):
        self.change(1000,2000);data=json.loads(self.path.read_text());good=data['entries'][0]
        data['entries']+=[{**good,'id':'x'},{**good,'id':'0'*8,'amount':True},{**good,'id':'1'*8,'kind':[]},good,'no'];self.path.write_text(json.dumps(data))
        self.assertEqual(len(self.keeper().log.entries),1)
        self.path.write_text('{broken');self.k=self.keeper();self.change(1,2);self.assertEqual(len(self.rows()),1);self.assertEqual(len(list(self.path.parent.glob('*.damaged-*'))),1)
        self.k.log.clear();self.assertEqual(list(self.path.parent.iterdir()),[])

    def test_a_locked_file_loses_nothing(self):
        self.change(1000,2000)
        with patch('sc_copilot.safe_store.read',side_effect=PermissionError),patch('sc_copilot.safe_store.write',side_effect=PermissionError):
            self.k=self.keeper();self.assertFalse(self.k.log.loaded);self.assertIn("couldn't save",self.k.command('I sold gold for 5k'))
        self.assertEqual(len(self.keeper().log.entries),1);self.frame(2000,wait=ml.RETRY+1)
        self.assertEqual([e['amount'] for e in self.keeper().log.entries],[1000,5000])

    def test_a_full_log_keeps_the_totals(self):
        with patch.object(ml,'MAX_ENTRIES',2):
            self.change(1000,2000);self.change(2000,1500);self.change(1500,1600);self.change(1600,1700)
            self.assertEqual(self.keeper().log.older,{'in':1000,'out':500,'count':2});self.assertIn('Older entries',self.k.command('/money all'))

    def test_closing_writes_the_last_change(self):
        self.frame(1000);self.frame(4000);self.k.close();self.assertEqual(self.keeper().log.entries[0]['amount'],3000)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class WindowTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        self.app=QApplication.instance() or QApplication([]);self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        p=patch.object(desktop,'DATA',Path(self.tmp.name));p.start();self.addCleanup(p.stop)
        self.w=desktop.Window();self.addCleanup(self.w.close)

    def type(self,text):
        self.w.question.setText(text);before=len(self.w.output.toPlainText());self.w.ask();return self.w.output.toPlainText()[before:]

    def rows(self):return [(e['amount'],e['kind'],e['what']) for e in self.w.money.log.entries]

    def test_typed_words_reach_the_log(self):
        self.assertIn('Logged on your word',self.type('I sold 96 SCU of Agricium for 250k'));self.assertIn('P4-AR'.casefold(),self.type('I bought a P4-AR for 5k').casefold())
        self.type('I just finished the bounty contract for 25k');self.type('I sold a railgun to a player for 12k');self.type('I bought a helmet from a player for 3k')
        self.assertEqual(self.rows(),[(250000,'sold','96 SCU of Agricium'),(-5000,'bought','P4-AR'),(25000,'contract','bounty contract'),(12000,'sold','railgun'),(-3000,'bought','helmet')])
        self.assertIn('250,000',self.type('what did I sell this week?'));self.assertIn('Use /money',self.type('/money what'))

    def test_wallet_changes_arrive_through_the_feed(self):
        self.w.reactions.events=lambda now:[];now=time.monotonic()
        for n,balance in enumerate((1000,5000,5000)):
            with patch('sc_copilot.reactions_qt.time.monotonic',return_value=now+n*4):
                self.w.live_state.update({'actor_uec_balance':balance});self.w.reactions.tick()
        self.assertEqual(self.rows(),[(4000,'','')])

    def test_millions_are_understood(self):
        self.type('I bought a Prospector for 1.2 million');self.assertEqual(self.w.session_memory.purchases[-1]['price'],1200000);self.assertEqual(self.rows(),[(-1200000,'bought','Prospector')])

    def test_a_yes_logs_what_was_asked(self):
        reply,_=self.w.conversation_command('I sold my car for 20 thousand','voice');self.assertIn('Should I put this',reply);self.assertEqual(self.rows(),[])
        self.w.conversation_command('yes','voice');self.assertEqual(self.rows(),[(20000,'sold','car')])

    def test_private_mode(self):
        self.w.private_conversation.setChecked(True);self.type('I sold gold for 5k');self.type('I bought a hat for 5k');self.assertEqual(self.rows(),[])

    def test_dialog(self):
        from PySide6.QtWidgets import QMessageBox
        from sc_copilot.money_log_qt import MoneyDialog
        log=self.w.money.log;log.add(-5000,seen=True,place='Area18');log.add(9000,'sold','gold',seen=False);d=MoneyDialog(self.w.money,self.w);self.addCleanup(d.close)
        self.assertEqual(d.table.rowCount(),2);n=next(i for i in range(2) if d.table.item(i,1).text()=='-5,000')
        d.table.item(n,3).setText('repairs');self.assertEqual(self.rows()[0],(-5000,'paid','repairs'));self.assertIn('Changed',d.status.text())
        d.table.selectRow(0);d.delete();self.assertEqual(len(log.entries),1);d.enabled.setChecked(False);self.assertFalse(log.on)
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):d.clear()
        self.assertEqual(log.entries,[])


if __name__=='__main__':unittest.main()
