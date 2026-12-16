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

    def test_exact_patch_channel_and_url_boundary(self):
        from sc_copilot.patch_notes import find
        from sc_copilot.gameplay import command
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            rows=[{'id':1,'title':'Alpha 4.10.3 PTU Patch Notes','web_url':'https://robertsspaceindustries.com/en/comm-link/fixture'},
                  {'id':2,'title':'Alpha 4.10.30 LIVE Patch Notes','web_url':'https://evil.example/'},
                  {'id':3,'title':'Alpha 4.10.3 LIVE Patch Notes','web_url':'https://evil.example/'}]
            with kb.connect() as db:
                for row in rows:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('comm_links_index',row['title'],json.dumps(row),'fixture','Unknown'))
            result=find(kb,'4.10.3','PTU')
            self.assertIn('1 locally indexed',result)
            self.assertIn('channel in title: PTU',result)
            self.assertNotIn('4.10.30',result)
            self.assertIn('https://robertsspaceindustries.com/en/comm-link/fixture',result)
            self.assertNotIn('evil.example',find(kb,'4.10.3'))
            self.assertIn('not verified release status',command(kb,'/patch-notes 4.10.3 PTU'))
            self.assertIn('Official reference hub: https://support.robertsspaceindustries.com/hc/en-us/sections/',command(kb,'/guide mining'))
            self.assertIn('version-neutral',command(kb,'/guide mining'))
