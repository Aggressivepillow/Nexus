import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.patch_identity import compare

class PatchIdentityTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.kb=Knowledge(Path(temp.name)/'db.sqlite')
    def add(self,version,name,uid=None,**extra):
        row={'name':name,'version':version,**extra}
        if uid is not None:row['uuid']=uid
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships',name,json.dumps(row),'fixture',version))
    def report(self):
        return compare(self.kb,'ships','v1','v2')
    def test_shared_missing_new_and_renamed(self):
        self.add('v1','Old name','one');self.add('v2','New name','one')
        self.add('v1','Same name','two');self.add('v2','Same name','three')
        self.add('v3','Other patch','other')
        result=self.report()
        self.assertIn('1 shared exact UUID identities; 1 changed names',result)
        self.assertIn('1 reference-only identities',result)
        self.assertIn('1 target-only identities',result)
        self.assertIn('1 same-name groups',result)
        self.assertIn('Old name → New name',result)
        self.assertNotIn('Other patch',result)
        self.assertIn('not retired or unavailable upstream',result)
    def test_ambiguous_and_case_variant_excluded(self):
        self.add('v1','Duplicate A','dup');self.add('v1','Duplicate B','dup')
        self.add('v2','Duplicate C','dup')
        self.add('v1','Case','A');self.add('v2','Case','a')
        self.assertIn('1 repeated UUID groups; 1 case-variant UUID conflicts',self.report())
        self.assertIn('0 reference-only identities',self.report())
        self.assertIn('0 shared exact UUID identities',self.report())
    def test_unknown_identity_and_conflicting_metadata(self):
        self.add('v1','Missing')
        self.add('v2','Conflict','id',game_version='v1')
        result=self.report()
        self.assertIn('1 missing/invalid UUID',result)
        self.assertIn('1 inconsistent metadata',result)
    def test_empty_and_scan_limit(self):
        self.assertIn('lack local rows',self.report())
        self.add('v1','A','one')
        self.add('v2','A','one')
        with patch('sc_copilot.patch_identity.MAX_ROWS',1):
            with self.assertRaisesRegex(ValueError,'scan limit'):self.report()
    def test_command_and_invalid_scope(self):
        self.assertIn('Local entity comparison',command(self.kb,'/patch-identity-compare ships | v1 | v2'))
        with self.assertRaises(ValueError):compare(self.kb,'ships','v1','v1')
        with self.assertRaises(ValueError):compare(self.kb,'ships','unknown','v2')
        with self.assertRaises(ValueError):compare(self.kb,'lore','v1','v2')
