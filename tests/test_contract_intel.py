import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.contract_intel import find,report

# Field names and shapes as returned by api.star-citizen.wiki /api/missions (checked 2026-12-18).
MISSIONS=[
    {'uuid':'091ffb61-7733-4ebe-8cef-66ec15de2320','title':'A Batch from Scratch','mission_giver':'Wallace Klim','reward_min':20000,'reward_max':0,'reward_currency':'UEC',
     'reputation_gained':[{'faction':'Wallace Klim','scope':'Affinity','tier':'+T_05','amount':1000}],'has_chain':False,'has_prerequisites':False,
     'once_only':True,'illegal':True,'max_crime_stat':5,'fail_if_became_criminal':False,'time_to_complete_minutes':None},
    {'uuid':'aaaaaaaa-0000-0000-0000-000000000001','title':'Cargo Haul','mission_giver':'Covalex','reward_min':10000,'reward_max':25000,'reward_currency':'UEC',
     'reputation_gained':[],'has_chain':True,'fail_if_became_criminal':True,'max_crime_stat':0,'time_to_complete_minutes':45},
    {'uuid':'aaaaaaaa-0000-0000-0000-000000000002','title':'Cargo Haul','mission_giver':'Red Wind','reward_min':12000},
    {'uuid':'aaaaaaaa-0000-0000-0000-000000000003','title':'Cargo Haul','mission_giver':'Red Wind','reward_min':13000},
]

class ContractIntelTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.kb=Knowledge(Path(folder.name)/'kb.sqlite')
        with self.kb.connect() as db:
            for i,row in enumerate(MISSIONS):db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('missions',row['title']+f' {i}',json.dumps(row),'fixture','v1'))

    def test_match_by_id_title_and_giver(self):
        self.assertEqual(find(self.kb,'091FFB61-7733-4ebe-8cef-66ec15de2320')[1],'contract id')
        row,how=find(self.kb,None,'a  batch from scratch');self.assertEqual((row['uuid'][:8],how),('091ffb61','title'))
        row,how=find(self.kb,None,'Cargo Haul','Covalex');self.assertEqual(row['mission_giver'],'Covalex')
        row,how=find(self.kb,None,'Cargo Haul','Red Wind');self.assertIsNone(row);self.assertIn('2 missions share',how)
        self.assertIn('Not in the knowledge base',find(self.kb,'x','Unknown job')[1])

    def test_report_lines_and_warnings(self):
        lines=report(self.kb,{'contract_title':'A Batch from Scratch','contract_id':'091ffb61-7733-4ebe-8cef-66ec15de2320','crime_stat':0})
        self.assertEqual(lines[1:4],['Reward 20,000 UEC.','Reputation +1,000 with Wallace Klim.','This contract is illegal, one time only.'])
        lines=report(self.kb,{'contract_title':'Cargo Haul','contract_giver':'Covalex','crime_stat':1})
        self.assertIn('Reward 10,000 to 25,000 UEC.',lines);self.assertIn('Typical time to complete: 45 min.',lines)
        self.assertIn('Warning: this contract fails if you become a criminal, and your CrimeStat is 1.',lines)
        self.assertIn("Warning: CrimeStat 1 is above this contract's limit of 0.",lines)
        self.assertEqual(report(self.kb,{}),[])

if __name__=='__main__':unittest.main()
