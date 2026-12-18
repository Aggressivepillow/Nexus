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
        self.assertIn('Galactapedia article found',command(self.kb,'/npc Banu'))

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



class OrderedPassTests(unittest.TestCase):
    """The provider's offset pagination can repeat one tied row and skip another."""
    def opener(self,orders):
        class Opener:
            def __init__(inner):inner.sorts=[]
            def open(inner,request,timeout):
                q=parse_qs(urlsplit(request.full_url).query);sort=q['sort'][0];n=int(q['page[number]'][0])
                inner.sorts.append(sort)
                rows=orders[sort][n-1]
                return io.BytesIO(json.dumps({'data':rows,'meta':{'current_page':n,'last_page':len(orders[sort]),'total':3}}).encode())
        return Opener()
    def row(self,uid):return {'uuid':uid,'name':'Same name','version':'v1'}
    def test_union_of_ordered_passes_reaches_total(self):
        from sc_copilot.wiki_refresh import fetch_category
        a,b,c=self.row('a'),self.row('b'),self.row('c')
        opener=self.opener({'name':[[a,b],[b]],'-name':[[c,b],[a]]})
        self.assertEqual({r['uuid'] for r in fetch_category('locations','v1',opener=opener,pause=0)},{'a','b','c'})
        self.assertEqual(opener.sorts,['name','name','-name','-name'])
    def test_conflicting_repeat_or_unconverged_union_rejected(self):
        from sc_copilot.wiki_refresh import fetch_category
        a,b=self.row('a'),self.row('b')
        with self.assertRaisesRegex(ValueError,'Incomplete collection'):
            fetch_category('locations','v1',opener=self.opener({s:[[a,b],[b]] for s in ('name','-name')}),pause=0,max_passes=2)
        changed={**b,'name':'Changed'}
        with self.assertRaises(ValueError):
            fetch_category('locations','v1',opener=self.opener({'name':[[a,b],[changed]]}),pause=0,max_passes=1)


if __name__=='__main__':unittest.main()


class RecordLabelTests(unittest.TestCase):
    def test_line_breaks_in_provider_titles_become_spaces_in_index_label_only(self):
        from sc_copilot.import_boundary import record_fields
        name,body,_,_=record_fields({'title':'Courier\nLocal\r\n Delivery','uuid':'x'})
        self.assertEqual(name,'Courier Local Delivery')
        self.assertIn('Courier\\nLocal',body)
        with self.assertRaises(ValueError):record_fields({'name':'bad\x01'})
