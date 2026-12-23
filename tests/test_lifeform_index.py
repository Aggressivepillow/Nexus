import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
from sc_copilot.core import Knowledge
from sc_copilot.delta import apply_delta
from sc_copilot.gameplay import command
from sc_copilot.lifeform_index import export,fetch,starter


class Fixture:
    def __init__(self,responses):
        self.responses=iter(responses)
        self.queries=[]
    def open(self,request,timeout):
        self.queries.append(parse_qs(urlsplit(request.full_url).query))
        return io.BytesIO(json.dumps(next(self.responses)).encode())


def members(rows,continuation=None):
    obj={'query':{'categorymembers':[{'pageid':i,'ns':0,'title':name} for i,name in rows]}}
    if continuation is not None:obj['continue']={'continue':'-||','cmcontinue':continuation}
    return obj


class LifeformTests(unittest.TestCase):
    def test_seed_import_and_isolated_lookup(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            self.assertEqual(len(starter('creatures')),25)
            self.assertEqual(len(starter('npcs')),15)
            with kb.connect() as db:
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','Example','{}','fixture','v1'))
            for i in range(2):
                path=Path(folder)/f'delta{i}.json'
                export(kb,path,offline=True)
                self.assertEqual(apply_delta(kb,path,hashlib.sha256(path.read_bytes()).hexdigest()),40)
            self.assertIn('Kopion',command(kb,'/creature Kopion'))
            self.assertIn('Wikelo',command(kb,'/npc Wikelo'))
            self.assertIn('Species: Banu',command(kb,'/npc Wikelo'))
            self.assertIn('Habitats: Leir III, Daymar, Monox, Pyro I',command(kb,'/creature Valakkar'))
            self.assertIn('Eckhart Security Job Op',command(kb,'/npc Miles Eckhart'))
            self.assertIn('current spawn',command(kb,'/npc Wikelo'))
            self.assertIn('No matching',command(kb,'/npc Kopion'))
            with kb.connect() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM records').fetchone()[0],41)
                self.assertEqual(db.execute("SELECT DISTINCT version FROM records WHERE category='creatures'").fetchall(),[('Unknown',)])

    def test_paginated_npcs_merge_mission_giver_membership(self):
        f=Fixture([members([(1,'Example NPC')],'next'),members([(2,'Example Other')]),
                   members([(1,'Example NPC')]),{'query':{'pages':[
                   {'pageid':1,'ns':0,'title':'Example NPC','description':'Example contact','lastrevid':101},
                   {'pageid':2,'ns':0,'title':'Example Other','lastrevid':102}]}}])
        rows=fetch('npcs',opener=f,pause=0,expanded=False)
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]['wiki_categories'],['Characters','Mission Givers'])
        self.assertEqual(rows[0]['description'],'Example contact')
        self.assertNotIn('version',rows[0])
        self.assertEqual(f.queries[1]['cmcontinue'],['next'])
        self.assertEqual(f.queries[-1]['pageids'],['1|2'])

    def test_incomplete_or_repeated_index_rejected(self):
        for responses in ([members([])],
                          [members([(1,'A')],'x'),members([(2,'B')],'x')],
                          [members([(1,'A')]),{'query':{'pages':[]}}]):
            with self.assertRaises(ValueError):fetch('creatures',opener=Fixture(responses),pause=0)


    def test_profile_enrichment_does_not_override_curated_data(self):
        from sc_copilot.lifeform_profiles import enrich
        row={'name':'Kopion','behavior':'Local curated observation'}
        result=enrich('creatures',row)
        self.assertEqual(result['behavior'],row['behavior'])
        self.assertEqual(result['diet'],'Carnivore')
        self.assertNotIn('version',result)
        self.assertNotIn('diet',row)
        self.assertEqual(enrich('npcs',{'name':'Unknown'}),{'name':'Unknown'})


    def test_exact_archive_associations_and_snapshot_versions(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            with kb.connect() as db:
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('locations','Hurston','{}','fixture','v1'))
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('missions','Eckhart Security Job Op','{}','fixture','v2'))
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('npcs','Unrelated',json.dumps({'name':'Unrelated','description':'Hurston'}),'fixture','Unknown'))
            path=Path(folder)/'delta.json'
            export(kb,path,offline=True)
            apply_delta(kb,path,hashlib.sha256(path.read_bytes()).hexdigest())
            result=command(kb,'/lifeform-associations location | hurston')
            self.assertIn('Cave Kopion',result)
            self.assertIn('Miles Eckhart',result)
            self.assertNotIn('Unrelated',result)
            self.assertIn('version tags: v1',result)
            result=command(kb,'/lifeform-associations mission | Eckhart Security Job Op')
            self.assertIn('Miles Eckhart',result)
            self.assertIn('version tags: v2',result)
            self.assertIn('Kopion',command(kb,'/lifeform-associations habitat | Caves'))
            self.assertIn('Constantine Hurston',command(kb,'/lifeform-associations faction | Hurston Dynamics'))
            self.assertIn('No explicit association',command(kb,'/lifeform-associations location | Hurst'))

    def test_expanded_membership_and_revision_reconciliation(self):
        from unittest.mock import patch
        from sc_copilot.lifeform_index import EXTRA_ROOTS,entry,additive_rows
        f=Fixture([members([(1,'Example NPC')]),members([(1,'Example NPC')]),
                   members([(1,'Example NPC'),(2,'Historical NPC')]),{'query':{'pages':[
                   {'pageid':1,'ns':0,'title':'Example NPC','description':'Example contact','lastrevid':101},
                   {'pageid':2,'ns':0,'title':'Historical NPC','description':'Archive character','lastrevid':102}]}}])
        with patch.dict(EXTRA_ROOTS,{'npcs':('Deceased Characters',)}):
            rows=fetch('npcs',opener=f,pause=0)
        self.assertEqual(len(rows),2)
        current=rows[0]
        self.assertIn('Deceased Characters',current['wiki_categories'])
        old=entry('npcs','Example NPC',['Characters'],pageid=1,revision=101)
        old['role']='Local curated role'
        result=additive_rows('npcs',[old],[current])
        self.assertIn('Deceased Characters',result[0]['wiki_categories'])
        self.assertEqual(result[0]['role'],'Local curated role')
        self.assertNotIn('version',result[0])

    def test_renamed_wiki_categories_keep_stored_labels(self):
        """2026-12-22: the Wiki moved 'Mission Givers' to 'Mission givers' and every update failed."""
        f=Fixture([members([(1,'Example NPC')]),members([(1,'Example NPC')]),
                   {'query':{'pages':[{'pageid':1,'ns':0,'title':'Example NPC','lastrevid':101}]}}])
        rows=fetch('npcs',opener=f,pause=0,expanded=False)
        self.assertEqual([q['cmtitle'] for q in f.queries[:2]],[['Category:Characters'],['Category:Mission givers']])
        self.assertEqual(rows[0]['wiki_categories'],['Characters','Mission Givers'])
        from sc_copilot.lifeform_index import WIKI_TITLES
        self.assertEqual(WIKI_TITLES['UEE Faction Characters'],'UEE faction characters')
        self.assertEqual(WIKI_TITLES["Xi'an Characters"],"Xi'an characters")

    def test_old_title_is_tried_and_a_missing_label_category_does_not_block(self):
        page={'query':{'pages':[{'pageid':1,'ns':0,'title':'Example NPC','lastrevid':101}]}}
        f=Fixture([members([(1,'Example NPC')]),members([]),members([(1,'Example NPC')]),page])
        rows=fetch('npcs',opener=f,pause=0,expanded=False)
        self.assertEqual(f.queries[2]['cmtitle'],['Category:Mission Givers'])
        self.assertIn('Mission Givers',rows[0]['wiki_categories'])
        f=Fixture([members([(1,'Example NPC')]),members([]),members([]),page])
        self.assertEqual(fetch('npcs',opener=f,pause=0,expanded=False)[0]['wiki_categories'],['Characters'])

    def test_empty_main_character_category_is_still_refused(self):
        with self.assertRaisesRegex(ValueError,'Empty required category'):
            fetch('npcs',opener=Fixture([members([])]*2),pause=0,expanded=False)
