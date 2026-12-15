import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.patch_notes import report

class PatchNoteTests(unittest.TestCase):
    def test_local_metadata_is_not_claimed_complete(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            row={'id':42,'title':'Alpha 4.5 Patch Notes','created_at':'2026-01-01'}
            with kb.connect() as db:
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('comm_links_index',row['title'],json.dumps(row),'fixture','Unknown'))
            result=report(kb)
            self.assertIn('1 local patch/release-note title matches',result)
            self.assertIn('metadata only',result)
            self.assertIn('not a complete official patch history',result)
