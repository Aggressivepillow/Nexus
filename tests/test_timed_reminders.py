import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from sc_copilot import eastern
from sc_copilot import timed_reminders as tr
from sc_copilot.timed_reminders import ReminderBook, announcement, duration_seconds, handle, parse, spoken

NOW=eastern.epoch(datetime(2026,12,19,20,0,0))


class ParseTests(unittest.TestCase):
    def test_spoken_requests(self):
        cases={
            'remind me in 20 minutes to check my refinery':(1200,'check my refinery'),
            'Remind me to check my refinery in 20 minutes.':(1200,'check my refinery'),
            'remind me in an hour and a half to log off':(5400,'log off'),
            'remind me in half an hour to eat':(1800,'eat'),
            'remind me in 1h30m to sell cargo':(5400,'sell cargo'),
            'remind me in 1 hour and 30 minutes to sell':(5400,'sell'),
            'remind me in twenty five minutes to check mining':(1500,'check mining'),
            'Nexus, remind me in 10 min to check fuel':(600,'check fuel'),
            'hey copilot remind me in 2 hours, 5 minutes about the cargo':(7500,'the cargo'),
            'set a timer for 15 minutes':(900,'Reminder'),
            'remind me in 45 seconds':(45,'Reminder'),
        }
        for text,(seconds,what) in cases.items():
            with self.subTest(text=text):self.assertEqual(parse(text,NOW),('add',seconds,what))

    def test_clock_times_roll_to_next_day(self):
        self.assertEqual(parse('remind me at 9:30 pm to log off',NOW),('add',5400,'log off'))
        self.assertEqual(parse('/remind at 21:30 log off',NOW),('add',5400,'log off'))
        self.assertEqual(parse('remind me at 7 pm to stretch',NOW),('add',23*3600,'stretch'))
        self.assertEqual(parse('remind me to stretch at 8:15 pm',NOW),('add',900,'stretch'))
        self.assertEqual(parse('/remind at 25:00 x',NOW)[0],'error')
        self.assertEqual(parse('remind me at 13:00 pm to x',NOW)[0],'error')

    def test_slash_commands(self):
        self.assertEqual(parse('/remind 20m check refinery',NOW),('add',1200,'check refinery'))
        self.assertEqual(parse('/remind 1h30m x',NOW),('add',5400,'x'))
        self.assertEqual(parse('/reminders',NOW),('list',))
        self.assertEqual(parse('/remind-cancel 3',NOW),('cancel',3))
        self.assertEqual(parse('/remind-clear',NOW),('clear',))
        self.assertEqual(parse('/remind-cancel',NOW)[0],'error')
        self.assertEqual(parse('/remind soon',NOW)[0],'error')

    def test_list_cancel_and_clear_phrases(self):
        for text in ('reminders','what reminders do I have?','list my reminders'):self.assertEqual(parse(text,NOW),('list',))
        self.assertEqual(parse('cancel reminder number 2',NOW),('cancel',2))
        self.assertEqual(parse('cancel all reminders',NOW),('clear',))

    def test_bounds_and_unrelated_text(self):
        self.assertEqual(parse('remind me in 5 seconds to x',NOW)[0],'error')
        self.assertEqual(parse('remind me in 25 hours to x',NOW)[0],'error')
        self.assertEqual(parse('remind me later',NOW)[0],'error')
        for text in ('what is the weather','how is my fuel','/ship Gladius','', 'x'*700, None):
            self.assertIsNone(parse(text,NOW))

    def test_text_is_cleaned_and_bounded(self):
        kind,_,text=parse('remind me in 1 minute to \x07check\nthe   '+'x'*400,NOW)
        self.assertEqual(kind,'add');self.assertNotIn('\x07',text);self.assertNotIn('\n',text);self.assertLessEqual(len(text),tr.MAX_TEXT)

    def test_durations_and_pronouns(self):
        self.assertEqual(duration_seconds('a couple minutes'),120)
        self.assertIsNone(duration_seconds('soon'))
        self.assertEqual(spoken('check my refinery and call me'),'check your refinery and call you')


class BookTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory();self.addCleanup(self.dir.cleanup)
        self.path=Path(self.dir.name)/'reminders.json'

    def test_add_due_cancel_and_persist(self):
        book=ReminderBook(self.path)
        self.assertIn('Reminder 1 set for 20 minutes from now (8:20 PM): check your refinery.',handle(book,'remind me in 20 minutes to check my refinery',NOW))
        handle(book,'/remind 5m sell cargo',NOW)
        self.assertEqual([r.text for r in book.items],['sell cargo','check my refinery'])
        listing=handle(book,'/reminders',NOW)
        self.assertIn('2. sell cargo (in 5 minutes, at 8:05 PM)',listing);self.assertIn('1. check my refinery',listing)
        again=ReminderBook(self.path).load(NOW)
        self.assertEqual([(r.id,r.text) for r in again.items],[(2,'sell cargo'),(1,'check my refinery')])
        self.assertEqual(again.next_id,3)
        self.assertEqual(book.due(NOW+299),[])
        ready=book.due(NOW+300)
        self.assertEqual([r.id for r in ready],[2]);self.assertEqual(announcement(ready[0]),'Reminder: sell cargo.')
        self.assertEqual(handle(book,'cancel reminder 1',NOW),'Reminder 1 cancelled.')
        self.assertIn('No reminder number 1',handle(book,'cancel reminder 1',NOW))
        self.assertEqual(json.loads(self.path.read_text())['reminders'],[])
        self.assertEqual(handle(book,'/remind-clear',NOW),'No reminders to clear.')

    def test_missed_while_closed(self):
        book=ReminderBook(self.path);book.add(60,'old',now=NOW-20*3600);book.add(60,'recent',now=NOW-600);book.add(600,'future',now=NOW)
        again=ReminderBook(self.path).load(NOW)
        self.assertEqual([r.text for r in again.missed],['recent'])
        self.assertEqual([r.text for r in again.items],['future'])
        self.assertTrue(announcement(again.missed[0],late=True).endswith('This was due while Nexus was closed.'))
        self.assertEqual([r.text for r in ReminderBook(self.path).load(NOW).missed],[])

    def test_limits_and_kinds(self):
        book=ReminderBook(None)
        for i in range(tr.MAX_ACTIVE):book.add(60+i,f'r{i}',now=NOW)
        self.assertIn('already have',handle(book,'remind me in 1 hour to x',NOW))
        with self.assertRaises(ValueError):ReminderBook(None).add(60,'x',kind='keypress',now=NOW)
        r=ReminderBook(None).add(60,'Refinery job at CRU-L1 is ready',kind='refinery',now=NOW)
        self.assertEqual(announcement(r),'Refinery: Refinery job at CRU-L1 is ready.')
        self.assertEqual(handle(book,'/remind-clear',NOW),f'Cleared {tr.MAX_ACTIVE} reminders.')

    def test_bad_files_are_ignored(self):
        for raw in (b'not json',b'[]',b'{"reminders":[{"id":"x"},{"id":1,"due":1e30,"text":"far"},{"id":2,"due":%d,"text":"ok","kind":"bogus"}]}'%int(NOW+60),b'x'*(tr.MAX_FILE_BYTES+1)):
            self.path.write_bytes(raw)
            self.assertEqual(ReminderBook(self.path).load(NOW).items,[])

    def test_shared_book_is_one_per_file(self):
        saved=list(tr._DEFAULT);self.addCleanup(lambda:tr._DEFAULT.__setitem__(slice(None),saved))
        self.assertIs(tr.shared(self.path),tr.shared(self.path))
        book=tr.shared(self.path,default=True);self.assertIs(tr.shared(),book)

    def test_gameplay_slash_commands_use_shared_book(self):
        from unittest import mock
        from sc_copilot import gameplay
        with mock.patch.object(tr,'shared',lambda path=None:tr._SHARED.setdefault('t',ReminderBook(None))):
            self.assertIn('Reminder 1 set',gameplay.command(None,'/remind 20m check refinery'))
            self.assertIn('check refinery',gameplay.command(None,'/reminders'))
            self.assertEqual(gameplay.command(None,'/remind-cancel 1'),'Reminder 1 cancelled.')
        tr._SHARED.pop('t',None)


if __name__=='__main__':unittest.main()
