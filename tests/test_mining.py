import tempfile
import unittest
from pathlib import Path

from sc_copilot import mining


class Book:
    """Stand-in for timed_reminders.ReminderBook: records add/cancel calls."""
    def __init__(self,full=False):self.added=[];self.cancelled=[];self.full=full
    def add(self,seconds,text,kind='reminder',now=None):
        if self.full:raise ValueError('full')
        self.added.append((seconds,text,kind))
        return type('Reminder',(),{'id':len(self.added)})()
    def cancel(self,ident,due=None):self.cancelled.append(ident);return True


class MiningTests(unittest.TestCase):
    def setUp(self):
        self.root=tempfile.TemporaryDirectory();self.addCleanup(self.root.cleanup)
        self.file=Path(self.root.name)/'mining.json'

    def run_cmd(self,verb,*args,now=1000.0,book=None):
        return mining.command(None,verb,list(args),file=self.file,now=now,book=book)

    def test_duration_formats_and_bounds(self):
        self.assertEqual(mining.duration('2h 15m'),8100)
        self.assertEqual(mining.duration('1d 3h'),97200)
        self.assertEqual(mining.duration('1:30:00'),5400)
        self.assertEqual(mining.duration('1:30'),5400)
        self.assertEqual(mining.duration('90'),5400)
        self.assertEqual(mining.duration('45 min 30 sec'),2730)
        for bad in ('','soon','2h banana','15d','0','1:75','-5'):
            with self.assertRaises(ValueError,msg=bad):mining.duration(bad)

    def test_refinery_add_schedules_spoken_reminder_and_lists(self):
        book=Book()
        out=self.run_cmd('/refinery-add','ARC-L1','2h 15m','quantainium',book=book)
        self.assertIn('ready in 2h 15m',out);self.assertIn('Nexus will say',out)
        self.assertEqual(book.added,[(8100,'Job at ARC-L1 is ready to collect: quantainium.','refinery')])
        board=self.run_cmd('/refinery',now=1000.0+60)
        self.assertIn('ARC-L1: 2h 14m left (quantainium)',board)
        self.assertIn('READY to collect',self.run_cmd('/refinery',now=1000.0+9000))
        job=mining.load(self.file)['jobs'][0]
        self.assertEqual(job['reminder'],1)

    def test_done_cancels_reminders_and_all_ready(self):
        book=Book()
        self.run_cmd('/refinery-add','CRU-L1','10m',book=book);self.run_cmd('/refinery-add','HUR-L2','3h',book=book)
        with self.assertRaises(ValueError):self.run_cmd('/refinery-done','all-ready',now=1100.0,book=book)
        out=self.run_cmd('/refinery-done','all-ready',now=1000.0+700,book=book)
        self.assertIn('Removed 1 refinery job: ',out);self.assertIn('CRU-L1',out)
        self.assertEqual(book.cancelled,[1])
        ident=mining.load(self.file)['jobs'][0]['id']
        self.run_cmd('/refinery-done',ident,book=book)
        self.assertEqual(book.cancelled,[1,2])
        self.assertIn('No refinery jobs',self.run_cmd('/refinery'))
        with self.assertRaises(ValueError):self.run_cmd('/refinery-done','zzzzzz',book=book)

    def test_full_reminder_book_still_saves_job(self):
        out=self.run_cmd('/refinery-add','ARC-L1','5m',book=Book(full=True))
        self.assertIn('No spoken reminder',out)
        self.assertEqual(len(mining.load(self.file)['jobs']),1)

    def test_reminder_range_matches_timed_reminders(self):
        book=Book()
        self.assertIn('up to 24 hours',self.run_cmd('/refinery-add','ARC-L1','2d',book=book))
        self.run_cmd('/refinery-add','ARC-L1','3s',book=book)
        self.assertEqual([a[0] for a in book.added],[10])
        self.assertEqual(len(mining.load(self.file)['jobs']),2)

    def test_job_limit_and_input_validation(self):
        data=mining.empty()
        for i in range(mining.MAX_JOBS):mining.add_job(data,f'Station {i}','1h',now=0)
        self.assertEqual(len({j['id'] for j in data['jobs']}),mining.MAX_JOBS)
        with self.assertRaises(ValueError):mining.add_job(data,'One more','1h',now=0)
        with self.assertRaises(ValueError):mining.add_job(mining.empty(),'Bad\x00name','1h')
        with self.assertRaises(ValueError):mining.add_job(mining.empty(),'ARC','1h','x'*201)

    def test_rock_value_uses_saved_ores_and_skips_inert(self):
        self.run_cmd('/ore-set','Quantainium','20000','100')
        self.run_cmd('/ore-set','Agricium','3000','100')
        out=self.run_cmd('/rock','10000','quantainium 10, agricium (raw) 20%, inert 65, Laranite 5','50')
        # 1000 kg quant -> 10 raw SCU -> 5 refined -> 100,000; 2000 kg agri -> 20 raw -> 10 refined -> 30,000
        self.assertIn('about 130,000 aUEC from 15.00 refined SCU',out)
        self.assertLess(out.index('Quantainium:'),out.index('Agricium:'))
        self.assertIn('No saved value for: Laranite 500 kg',out)
        self.assertNotIn('Inert',out.split('\n',1)[1].split('No saved')[0])
        self.assertIn('Not a refinery quote',out)

    def test_rock_given_in_scu_uses_downloaded_prices(self):
        prices={'quantainium':(150000,1000.0)}
        out=mining.rock(mining.empty(),'10 scu','quantainium 20, inert 80',50,prices,now=1000.0)
        self.assertIn('about 150,000 aUEC from 1.00 refined SCU',out);self.assertIn('Downloaded sell prices, from today',out)

    def test_rock_in_kg_does_not_guess_the_weight_of_an_scu(self):
        out=mining.rock(mining.empty(),'1000','quantainium 20',100,{'quantainium':(150000,0.0)},now=2*86400.0)
        self.assertIn('weight per SCU unknown',out);self.assertIn('150,000 aUEC per SCU',out);self.assertIn('about 0 aUEC',out)

    def test_composition_parsing_and_errors(self):
        self.assertEqual(mining.composition('18.5 quantainium; agricium: 12%'),[('quantainium',18.5),('agricium',12.0)])
        for bad in ('quantainium','quantainium 60, agricium 50','quant 10, Quant 5','',','.join(f'o{i} 1' for i in range(13))):
            with self.assertRaises(ValueError,msg=bad):mining.composition(bad)
        with self.assertRaises(ValueError):mining.rock(mining.empty(),'0','quant 10')

    def test_ore_table_set_remove(self):
        self.assertIn('No ore values saved',self.run_cmd('/ore-values'))
        self.run_cmd('/ore-set','Bexalite','8000','95.5')
        self.assertIn('Bexalite: 8,000 aUEC per refined SCU; 95.5 kg per raw SCU',self.run_cmd('/ore-values'))
        with self.assertRaises(ValueError):self.run_cmd('/ore-set','Inert','1','1')
        with self.assertRaises(ValueError):self.run_cmd('/ore-set','Gold','10','0')
        self.assertIn('Removed Bexalite',self.run_cmd('/ore-remove','bexalite'))
        with self.assertRaises(ValueError):self.run_cmd('/ore-remove','bexalite')

    def test_damaged_or_foreign_file_is_ignored(self):
        for raw in (b'not json',b'{"format":"other","jobs":[]}',b'x'*(mining.MAX_BYTES+1),
                    b'{"format":"nexus-mining-v1","jobs":[{"id":"ZZ","location":"a","ready":1,"created":1},{"id":"abcdef","location":"A","ready":"nan","created":1}],"ores":{"q":{"name":"Q","price":-1,"kg":1}}}'):
            self.file.write_bytes(raw)
            data=mining.load(self.file)
            self.assertEqual((data['jobs'],data['ores']),([],{}))

    def test_unowned_verbs_and_gameplay_routing(self):
        self.assertIsNone(mining.command(None,'/ship',[]))
        from sc_copilot.gameplay import command
        with tempfile.TemporaryDirectory() as data:
            import os
            from unittest import mock
            with mock.patch.dict(os.environ,{'SC_COPILOT_DATA':data}),mock.patch('sc_copilot.mining.path',lambda data_dir=None:Path(data)/'mining.json'),mock.patch('sc_copilot.mining.reminder_book',lambda:None):
                self.assertIn('No refinery jobs',command(None,'/refinery'))
                self.assertIn('Advisor input:',command(None,'/rock 100'))
                self.assertIn('/refinery-add',command(None,'/help'))

    def test_voice_phrases_route_to_refinery(self):
        from sc_copilot.intelligence import route_question
        from unittest import mock
        with mock.patch('sc_copilot.gameplay.command',lambda kb,cmd:cmd):
            for phrase in ('is my refinery done?','how long until my refinery job','show my refinery jobs','refinery status'):
                result=route_question(None,phrase,{})
                self.assertIn('/refinery',str(result),phrase)


if __name__=='__main__':
    unittest.main()
