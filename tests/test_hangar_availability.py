import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.hangar_availability import record,current,board
from sc_copilot.fleet_recommend import compare


class HangarAvailabilityTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.kb=Knowledge(Path(temp.name)/'kb.sqlite')
        with self.kb.connect() as db:
            db.execute('CREATE TABLE hangar (id INTEGER PRIMARY KEY,name TEXT NOT NULL,location TEXT NOT NULL)')
            for name,cargo in [('Small',10),('Large',50)]:
                db.execute('INSERT INTO hangar(name,location) VALUES (?,?)',(name,'A'))
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships',name,json.dumps({'name':name,'version':'v1','cargo_capacity':cargo}),'fixture','v1'))

    def test_unknown_and_expiry(self):
        self.assertIn('unknown',board(self.kb))
        record(self.kb,'1','available','5',now=100)
        with self.kb.connect() as db:
            self.assertEqual(current(db,now=101)[1][0],'available')
            self.assertEqual(current(db,now=400),{})
            self.assertEqual(current(db,now=99),{})

    def test_filter_preserves_unfiltered_comparison(self):
        record(self.kb,'1','available','60')
        record(self.kb,'2','unavailable','60')
        rows,unknown=compare(self.kb,'v1','cargo','any',available_only=True)
        self.assertEqual([r[1] for r in rows],['Small'])
        self.assertEqual(unknown[0][1],'Large')
        self.assertEqual([r[1] for r in compare(self.kb,'v1','cargo','any')[0]],['Large','Small'])
        self.assertEqual(compare(self.kb,'v2','cargo','any',available_only=True)[0],[])

    def test_removed_identity_never_inherits_availability(self):
        record(self.kb,'2','available','60')
        command(self.kb,'/hangar-remove 2')
        with self.kb.connect() as db:
            db.execute("INSERT INTO hangar(name,location) VALUES ('Large','A')")
            self.assertEqual(current(db),{})

    def test_changed_location_invalidates_declaration(self):
        record(self.kb,'1','available','60')
        with self.kb.connect() as db:
            db.execute("UPDATE hangar SET location='B' WHERE id=1")
            self.assertEqual(current(db),{})

    def test_invalid_inputs(self):
        for args in [('3','available','10'),('1','ready','10'),('1','available','1441'),('0','available','10')]:
            with self.assertRaises(ValueError):record(self.kb,*args)
        self.assertIn('player declaration',command(self.kb,'/hangar-availability-set 1 | available | 60'))
        self.assertIn('available until',command(self.kb,'/hangar-availability'))
