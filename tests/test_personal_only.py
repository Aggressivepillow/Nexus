import importlib.util,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.planner_catalog import ENTRIES
from sc_copilot.fleet_tools import export_crew_board,review_crew_board

class PersonalOnlyTests(unittest.TestCase):
    def test_no_peer_modules_or_remote_catalog_entry(self):
        for name in ('crew_peer','crew_sync','crew_secure'):
            self.assertIsNone(importlib.util.find_spec('sc_copilot.'+name))
        self.assertNotIn('/remote-crew',{e.verb for e in ENTRIES})
        for operation in (export_crew_board,review_crew_board):
            with self.assertRaises(PermissionError):operation(None)

    def test_old_peer_data_is_ignored_local_records_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'db.sqlite')
            with kb.connect() as db:
                db.execute('CREATE TABLE signed_peers(fingerprint TEXT,created REAL,body TEXT)')
                db.execute("INSERT INTO signed_peers VALUES ('private-peer',1,'private-peer-body')")
            command(kb,'/crew-set Pilot | Local pilot')
            command(kb,'/crew-objective-add Navigation | Pilot')
            self.assertIn('Local pilot',command(kb,'/crew-board'))
            report=command(kb,'/crew-operation-briefing')
            self.assertIn('Navigation',report)
            self.assertNotIn('private-peer',report)
            self.assertIn('removed',command(kb,'/remote-crew'))
            with kb.connect() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM signed_peers').fetchone()[0],1)
