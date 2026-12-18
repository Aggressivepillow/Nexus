import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.lifeform_index import entry
from sc_copilot.lore import fetch_all,update,merge,lookup,excerpt,CATEGORY


class Fixture:
    def __init__(self,pages):
        self.pages=iter(pages);self.queries=[]
    def open(self,request,timeout):
        self.queries.append(parse_qs(urlsplit(request.full_url).query))
        return io.BytesIO(json.dumps(next(self.pages)).encode())


def article(ident,title,text,**extra):
    return {'id':ident,'title':title,'translations':text,'category':'Animals','template':'Fauna',
            'rsi_url':'https://robertsspaceindustries.com/galactapedia/article/'+ident,**extra}


def page(n,last,total,rows):
    return {'data':rows,'meta':{'current_page':n,'last_page':last,'total':total}}


class LoreTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.kb=Knowledge(Path(folder.name)/'kb.sqlite')

    def rows(self):
        with self.kb.connect() as db:
            return [json.loads(b) for b, in db.execute('SELECT body FROM records WHERE category=? ORDER BY rowid',(CATEGORY,))]

    def test_paginated_english_listing(self):
        fixture=Fixture([page(1,2,3,[article('0Q8eKz6zVo','Kopion','Kopions are predators.'),article('0Q8eKz6zVp','Banu','Traders.')]),
                         page(2,2,3,[article('0Q8eKz6zVq','Vanduul','Clans.')])])
        rows=fetch_all(opener=fixture,pause=0)
        self.assertEqual([r['title'] for r in rows],['Kopion','Banu','Vanduul'])
        self.assertTrue(all(q['locale']==['en'] for q in fixture.queries))
        self.assertNotIn('include',fixture.queries[0])
        self.assertEqual(rows[0]['detail']['id'],rows[0]['id'])

    def test_incomplete_duplicate_or_shifting_pages_rejected(self):
        a=article('0Q8eKz6zVo','Kopion','x')
        for pages in ([page(1,2,3,[a]),page(2,2,3,[article('0Q8eKz6zVp','Banu','y')])],
                      [page(1,2,2,[a]),page(2,2,2,[a])],
                      [page(1,2,2,[a]),page(2,3,2,[article('0Q8eKz6zVp','Banu','y')])],
                      [page(1,1,1,[{'id':'../x','title':'Bad'}])],
                      [page(1,1,1,[])]):
            with self.assertRaises(ValueError):fetch_all(opener=Fixture(pages),pause=0)

    def test_additive_update_keeps_local_articles_and_is_idempotent(self):
        local={'id':'local-1','title':'Local note','detail':{'id':'local-1','translations':'mine'}}
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(CATEGORY,'Local note',json.dumps(local),'fixture','Unknown'))
        first=[{'id':'0Q8eKz6zVo','title':'Kopion','detail':article('0Q8eKz6zVo','Kopion','Old text')}]
        self.assertIn('1 added',update(self.kb,fetcher=lambda:first))
        self.assertIn('no changes',update(self.kb,fetcher=lambda:first))
        second=[{'id':'0Q8eKz6zVo','title':'Kopion','detail':article('0Q8eKz6zVo','Kopion','New text')}]
        self.assertIn('1 changed',update(self.kb,fetcher=lambda:second))
        rows=self.rows()
        self.assertEqual(rows[0],local)
        self.assertEqual(rows[1]['detail']['translations'],'New text')
        with self.assertRaises(ValueError):merge(rows,second+second)

    def test_lookup_command_and_creature_excerpt(self):
        rows=[{'id':'0Q8eKz6zVo','title':'Kopion','detail':article('0Q8eKz6zVo','Kopion','Kopions are pack predators found on several moons.')},
              {'id':'0Q8eKz6zVp','title':'Banu','detail':article('0Q8eKz6zVp','Banu',{'en':'The Banu are traders.','de':'Händler.'})}]
        update(self.kb,fetcher=lambda:rows)
        report=command(self.kb,'/lore Kopion')
        self.assertIn('pack predators',report)
        self.assertIn('Cloud Imperium',report)
        self.assertIn('The Banu are traders.',lookup(self.kb,'banu'))
        self.assertIn('Kopion',lookup(self.kb,'predators'))
        self.assertIn('No matching local lore',lookup(self.kb,'Xenothreat'))
        self.assertEqual(excerpt(self.kb,'Kopion',limit=7),'Kopions …')
        creature=entry('creatures','Kopion',['Fauna'],pageid=1,revision=1)
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('creatures','Kopion',json.dumps(creature),'fixture','Unknown'))
        self.assertIn('Lore (Galactapedia): Kopions are pack predators',command(self.kb,'/creature Kopion'))

    def test_rolling_sync_uses_bulk_listing_for_large_gaps(self):
        from sc_copilot.knowledge_sync import detail_update
        index=[{'id':f'0Q8eKz6z{i:02d}','title':f'Article {i}'} for i in range(20)]
        with self.kb.connect() as db:
            for row in index:
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('galactapedia_index',row['title'],json.dumps(row),'fixture','Unknown'))
        bulk=[{'id':r['id'],'title':r['title'],'detail':article(r['id'],r['title'],'Text')} for r in index]
        with patch('sc_copilot.lore.fetch_all',return_value=bulk):
            self.assertIn('20 added',detail_update(self.kb,'galactapedia_details',''))
        self.assertEqual(len(self.rows()),20)


if __name__=='__main__':unittest.main()
