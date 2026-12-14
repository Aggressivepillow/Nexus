import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge
from sc_copilot.delta import fingerprint
from sc_copilot.automatic_refresh import run,scope
from sc_copilot.knowledge_history import rollback_latest

class AutomaticRefreshTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.kb=Knowledge(Path(folder.name)/'kb.sqlite')
        self.old={'name':'Old Ship','uuid':'ship-1','version':'v1','local_note':'keep'}
        self.previous={'name':'Earlier Ship','uuid':'ship-1','version':'v0'}
        with self.kb.connect() as db:
            for row in (self.old,self.previous):
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships',row['name'],json.dumps(row),'fixture',row['version']))

    def rows(self):
        with self.kb.connect() as db:return [json.loads(body) for body, in db.execute("SELECT body FROM records WHERE category='ships' ORDER BY rowid")]

    def exporter(self,rows):
        def export(kb,selection,version,path):
            with kb.connect() as db:base=fingerprint(db,'ships')
            path.write_text(json.dumps({'format':'sc-copilot-category-delta-v1','categories':{'ships':{'base_sha256':base,'records':rows}}}),encoding='utf-8')
            return 'fixture'
        return export

    def test_apply_preserves_previous_patch_and_undo(self):
        rows=[{**self.old,'name':'Updated Ship'},self.previous]
        self.assertIn('committed',run(self.kb,'ships','v1',exporter=self.exporter(rows)))
        self.assertEqual(self.rows(),rows)
        self.assertIn('Rolled back',rollback_latest(self.kb))
        self.assertEqual(self.rows(),[self.old,self.previous])

    def test_reject_deletion_and_wrong_patch(self):
        for rows in ([self.old],[self.previous], [{**self.old,'version':'v2'},self.previous], [{k:v for k,v in self.old.items() if k!='local_note'},self.previous]):
            with self.assertRaises(ValueError):run(self.kb,'ships','v1',exporter=self.exporter(rows))
            self.assertEqual(self.rows(),[self.old,self.previous])
        for selection in ('lifeforms','commodities_index','ships,galactapedia_index'):
            with self.assertRaises(ValueError):scope(selection,'v1')

    def test_integrity_failure_rolls_back_transaction_and_history(self):
        rows=[{**self.old,'name':'Updated Ship'},self.previous]
        with patch('sc_copilot.automatic_refresh.integrity_gate',side_effect=ValueError('fixture failure')):
            with self.assertRaisesRegex(ValueError,'fixture failure'):run(self.kb,'ships','v1',exporter=self.exporter(rows))
        self.assertEqual(self.rows(),[self.old,self.previous])
        with self.kb.connect() as db:
            self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='knowledge_updates'").fetchone())

    def test_provider_drift_prevents_application(self):
        from sc_copilot.scheduled_refresh import AUTO
        with self.assertRaisesRegex(ValueError,'changed'):
            run(self.kb,'ships',AUTO,exporter=self.exporter([self.old,self.previous]),discover=iter(['v1','v2']).__next__)
        self.assertEqual(self.rows(),[self.old,self.previous])


    def test_additive_lifeform_sync_retains_missing_curated_and_patch_records(self):
        from sc_copilot.lifeform_index import entry
        from sc_copilot.scheduled_refresh import AUTO
        seed={**entry('creatures','Kopion',['Fauna']),'local_note':'keep'}
        absent=entry('creatures','Valakkar',['Fauna'],pageid=9,revision=2)
        patch_record={'name':'Patch example','version':'v1','uuid':'example'}
        incoming=entry('creatures','Kopion',['Fauna'],pageid=1,revision=5,description='Updated fixture')
        npc=entry('npcs','Wikelo',['Characters','Mission Givers'],pageid=2,revision=3)
        with self.kb.connect() as db:
            for row in (seed,absent,patch_record):
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('creatures',row['name'],json.dumps(row),'fixture',row.get('version','Unknown')))
        def fetch(category):return [incoming] if category=='creatures' else [npc]
        with patch('sc_copilot.lifeform_index.fetch',side_effect=fetch):
            self.assertIn('committed',run(self.kb,'lifeforms',''))
            self.assertIn('no changes',run(self.kb,'lifeforms',''))
        with self.kb.connect() as db:
            rows=[json.loads(body) for body, in db.execute("SELECT body FROM records WHERE category='creatures' ORDER BY rowid")]
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[0]['pageid'],1)
        self.assertEqual(rows[0]['description'],'Updated fixture')
        self.assertEqual(rows[0]['local_note'],'keep')
        self.assertEqual(rows[1:],[absent,patch_record])
        self.assertEqual(scope('ships,lifeforms',AUTO),(('ships',AUTO),('lifeforms','')))
        self.assertIn('Rolled back',rollback_latest(self.kb))
        with self.kb.connect() as db:
            self.assertEqual([json.loads(body) for body, in db.execute("SELECT body FROM records WHERE category='creatures' ORDER BY rowid")],[seed,absent,patch_record])
            self.assertEqual(db.execute("SELECT count(*) FROM records WHERE category='npcs'").fetchone()[0],0)

    def test_archive_revision_downgrade_and_deletion_blocked(self):
        from sc_copilot.lifeform_index import entry,additive_rows
        old=entry('creatures','Kopion',['Fauna'],pageid=1,revision=5,description='Newer')
        absent=entry('creatures','Valakkar',['Fauna'],pageid=2,revision=4)
        older=entry('creatures','Kopion',['Fauna'],pageid=1,revision=3,description='Older')
        self.assertEqual(additive_rows('creatures',[old,absent],[older]),[old,absent])
        with self.kb.connect() as db:
            for row in (old,absent):
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('creatures',row['name'],json.dumps(row),'fixture','Unknown'))
        def exporter(kb,selection,version,path):
            with kb.connect() as db:base=fingerprint(db,'creatures')
            changed={**old,'wiki_revision':6}
            path.write_text(json.dumps({'format':'sc-copilot-category-delta-v1','categories':{'creatures':{'base_sha256':base,'records':[changed]}}}),encoding='utf-8')
            return 'fixture'
        with self.assertRaises(ValueError):run(self.kb,'lifeforms','',exporter=exporter)
        with self.kb.connect() as db:self.assertEqual(db.execute("SELECT count(*) FROM records WHERE category='creatures'").fetchone()[0],2)
