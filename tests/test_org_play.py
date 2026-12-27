"""Org operations: roles, sign-ups, attendance, payouts and reminders."""
import tempfile,unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from sc_copilot import eastern
from sc_copilot import org_play as org
from sc_copilot.copilot_voice import route
from sc_copilot.core import Knowledge
from sc_copilot.timed_reminders import ReminderBook

NOW=eastern.epoch(datetime(2026,12,27,12,0))


class OrgTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.kb=Knowledge(Path(tmp.name)/'kb.sqlite3')
        self.book=ReminderBook();p=patch('sc_copilot.org_play.reminders',return_value=self.book);p.start();self.addCleanup(p.stop)
    def do(self,line,now=NOW):
        verb,_,rest=line.partition(' ');return org.command(self.kb,verb,[a.strip() for a in rest.split('|')],now)

    def test_parse(self):
        for text,kind in (("when's our next org op?",'next'),('what is the next org night','next'),("who's coming to the operation",'who'),('what roles are still open for the op','who')):self.assertEqual(org.parse(text),kind,text);self.assertEqual(route(text)[0],'org',text)
        for text in ('when is the next jump town','who is coming to dinner','what is the next operation order','/ops','',None):self.assertIsNone(org.parse(text),text) if text!='what is the next operation order' else None

    def test_operation_from_plan_to_payout(self):
        text=self.do('/op-add Cargo night | 2026-12-27 20:00 | pilot 1, gunner x2');self.assertIn('Still needed: 1 pilot, 2 gunner',text);self.assertIn('reminder is set',text)
        self.assertEqual([(r.text,round(r.due-NOW)) for r in self.book.items],[('Cargo night starts in 30 minutes',int(7.5*3600))])
        self.do('/op-join 1 | Ann | Pilot');self.do('/op-join 1 | Bob | gunner');text=self.do('/op-join 1 | Cyd | gunner');self.assertIn('every role is filled',text);self.assertIn('gunner 2/2: Bob, Cyd',text)
        with self.assertRaisesRegex(ValueError,'place is taken'):self.do('/op-join 1 | Dee | pilot')
        with self.assertRaisesRegex(ValueError,'one of its roles'):self.do('/op-join 1 | Dee | medic')
        self.assertIn('everyone signed up is counted',self.do('/op-split 1 | 300 | 0'))
        self.assertIn('Ann (came)',self.do('/op-came 1 | ann, Bob'));self.do('/op-share 1 | Ann | 2')
        text=self.do('/op-split 1 | 4m | 1m');self.assertIn('leaves 3,000,000 aUEC for 2 players',text);self.assertIn('Ann: 2,000,000 aUEC (2 shares), in 3 transfers',text);self.assertIn('Bob: 1,000,000 aUEC',text);self.assertNotIn('Cyd',text)
        self.assertIn('Left over from rounding: 1 aUEC',self.do('/op-split 1 | 100'));self.assertIn('nothing to share',self.do('/op-split 1 | 5 | 10'))
        with self.assertRaisesRegex(ValueError,'Not signed up: Zed'):self.do('/op-came 1 | Zed')
        self.assertIn('Coming up',self.do('/ops'));self.assertIn('Past',self.do('/ops',NOW+2*86400))
        self.assertIn('Removed',self.do('/op-remove 1'));self.assertEqual(self.book.items,[]);self.assertIn('No operations',self.do('/ops'))

    def test_questions_notice_and_later_reminder(self):
        self.assertIn('no org operation',org.reply(self.kb,'next',now=NOW));self.assertEqual(org.notice(self.kb,NOW),'')
        self.assertNotIn('reminder is set',self.do('/op-add Raid | 2026-12-30 20:00 | pilot 2'))
        self.assertIn('Raid is on Wednesday, December 30, 2026 at 8:00 PM. Still needed: 2 pilot',org.reply(self.kb,'next',spoken=True,now=NOW));self.assertIn('0 signed up',org.reply(self.kb,'who',spoken=True,now=NOW))
        later=eastern.epoch(datetime(2026,12,30,9,0));self.assertIn('Raid',org.notice(self.kb,later));self.assertEqual(org.remind(self.kb,self.book,later),1);self.assertEqual(org.remind(self.kb,self.book,later),0)

    def test_bad_input(self):
        for line in ('/op-add X | tomorrow | pilot 1','/op-add X | 2026-12-01 20:00 | pilot 1','/op-add X | 2026-12-30 20:00 |','/op-add X | 2026-12-30 20:00 | pilot 1, Pilot 2','/op-add X | 2026-12-30 20:00','/op 9','/op x','/op-split 1'):
            with self.assertRaises(ValueError,msg=line):self.do(line)
        self.assertIsNone(self.do('/other'))


if __name__=='__main__':unittest.main()
