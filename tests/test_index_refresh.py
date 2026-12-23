"""Shapes the Star Citizen Wiki API returned on 2026-12-23 that made two index updates fail."""
import io
import json
import unittest
from urllib.parse import parse_qs,urlsplit
from sc_copilot.index_refresh import fetch_index

VERSION='4.10.3-LIVE.1'


class Provider:
    def __init__(self,records):self.records=records;self.queries=[]
    def open(self,request,timeout):
        self.queries.append(parse_qs(urlsplit(request.full_url).query))
        return io.BytesIO(json.dumps({'data':self.records,'meta':{'current_page':1,'last_page':1,'total':len(self.records)}}).encode())


class IndexRefreshTests(unittest.TestCase):
    def test_nameless_commodity_placeholders_are_left_out(self):
        rows=fetch_index('commodities_index',VERSION,opener=Provider([{'uuid':'a','name':'Gold'},{'uuid':'b','key':'EvidenceBox','name':''}]),pause=0)
        self.assertEqual([r['name'] for r in rows],['Gold'])

    def test_other_faulty_commodities_are_still_refused(self):
        for records in ([{'uuid':'a','name':''}],                             # nothing usable
                        [{'uuid':'a','name':'Gold'},{'uuid':'a','name':''}],  # repeated identity
                        [{'uuid':'a','name':'Gold'},{'uuid':'','name':''}],
                        [{'uuid':'a','name':'Gold'},{'uuid':'b','name':None}],
                        [{'uuid':'a','name':'Gold'},{'uuid':'b'}]):
            with self.subTest(records=records),self.assertRaises(ValueError):
                fetch_index('commodities_index',VERSION,opener=Provider(records),pause=0)

    def test_a_nameless_archive_entry_is_still_refused(self):
        with self.assertRaises(ValueError):fetch_index('comm_links_index',opener=Provider([{'id':1,'title':''}]),pause=0)

    def test_comm_links_ask_for_english_only(self):
        provider=Provider([{'id':1,'title':'News','translations':'text'}])
        self.assertNotIn('translations',fetch_index('comm_links_index',opener=provider,pause=0)[0])
        self.assertEqual(provider.queries[0]['locale'],['en'])
        provider=Provider([{'uuid':'a','name':'Gold'}])
        fetch_index('commodities_index',VERSION,opener=provider,pause=0)
        self.assertNotIn('locale',provider.queries[0])


if __name__=='__main__':unittest.main()
