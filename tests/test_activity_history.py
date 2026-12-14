import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.activity_history import statistics,report,record,rows


class ActivityHistoryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.kb=Knowledge(Path(temp.name)/'kb.sqlite')

    def add(self,patch='v1',activity='salvage',minutes='30',revenue='40000',costs='10000',outcome='completed'):
        return record(self.kb,patch,activity,'Vulture','Stanton',minutes,revenue,costs,outcome)

    def test_weighted_rate_includes_failures(self):
        self.add()
        self.add(minutes='60',revenue='0',costs='15000',outcome='failed')
        self.add(minutes='30',revenue='50000',costs='5000')
        result=statistics(self.kb,'v1')[0]
        self.assertEqual((result['attempts'],result['completed'],result['minutes'],result['net']), (3,2,120,60000))
        self.assertEqual(result['net_per_hour'],30000)
        self.assertIn('Highest measured positive net rate',report(self.kb,'v1'))

    def test_patch_isolation_and_limited_sample(self):
        self.add(patch='v1')
        self.add(patch='v2',revenue='900000')
        self.assertEqual(len(rows(self.kb,'v1')),1)
        self.assertEqual(statistics(self.kb,'v1')[0]['net'],30000)
        self.assertIn('Insufficient positive repeated observations',report(self.kb,'v1'))
        self.assertEqual(statistics(self.kb,'v3'),[])

    def test_validation_no_write(self):
        for kwargs in ({'patch':'unknown'},{'minutes':'0'},{'costs':'NaN'},{'revenue':'-1'},{'activity':'invalid'},{'outcome':'active'}):
            with self.assertRaises(ValueError):self.add(**kwargs)
        self.assertEqual(rows(self.kb,'v1'),[])

    def test_commands_and_removal(self):
        self.assertIn('Activity #1',command(self.kb,'/activity-record v1 | hauling | C1 | Stanton | 20 | 1000 | 200 | abandoned'))
        self.assertIn('net 800',command(self.kb,'/activity-history v1'))
        self.assertIn('Local activity record removed',command(self.kb,'/activity-remove 1'))
        self.assertEqual(rows(self.kb,'v1'),[])
        self.assertIn('Activity not found',command(self.kb,'/activity-remove 1'))
