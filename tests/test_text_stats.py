import json
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from sc_copilot import starstrings as ss, text_fill, text_stats as ts
from test_starstrings import Opener, live_dir, make_zip, routes

NEW,OLD='5.0.0-LIVE.2','4.10.3-LIVE.1'
GUN={'class_name':'TEST_Gun_S1','version':OLD,'vehicle_weapon':{'damage_per_shot':50,'rpm':120,'range':2000,'capacity':None,'modes':[{'damage_per_second':100}]}}
SHIELD={'class_name':'SHLD_TEST_S01_Wall_SCItem','version':NEW,'class':'Military','size':1,'grade':'A','shield':{'max_health':2244,'regen_rate':494.4,'regen_delay':{'damage':2.9}}}
RIFLE={'class_name':'test_rifle_01','version':NEW,'personal_weapon':{'rpm':600,'magazine_size':30,'damage':{'alpha_total':12,'dps_total':120}}}
SHIP={'class_name':'TEST_Ship','version':NEW,'health':4702,'shield_hp':0,'cargo_capacity':46,'crew':{'min':1,'max':2},'speed':{'scm':200,'max':1100}}
RECIPE={'name':'Test Gun','version':NEW,'output':{'class':'test_gun_s1','type_label':'Weapon Gun'},
        'ingredients':[{'name':'Agricium','quantity_scu':.36,'quantity':None},{'name':'Hadanite','quantity_scu':None,'quantity':7}]}
LINES=['item_DescTEST_Gun_S1=Manufacturer: Test\\nSize: 1\\n\\nA gun.','item_NameTEST_Gun_S1=Test Gun','item_Desc_SHLD_TEST_S01_Wall,P=Just a wall.','item_Name_SHLD_TEST_S01_Wall=Wall',
       'item_Desctest_rifle_01=Item Type: Rifle\\n\\nRate Of Fire: 600 rpm / 900 rpm\\n\\nA rifle.','vehicle_DescTEST_Ship=A ship.','items_commodities_agricium=<EM4>Agricium</EM4>',
       'items_commodities_agricium_desc=A metal.','items_commodities_agricium_ore_desc=An ore.','items_commodities_gold=Gold','items_commodities_gold_desc=Shiny.','item_DescUnknown=Size: 1\\n\\nUnknown.','no equals sign']


class KB:
    def __init__(self,**records):
        self.db=sqlite3.connect(':memory:');self.db.execute('CREATE TABLE records(category,body)')
        for category,rows in records.items():
            self.db.executemany('INSERT INTO records VALUES(?,?)',[(category,r if isinstance(r,str) else json.dumps(r)) for r in rows])
    @contextmanager
    def connect(self):yield self.db


def full(**more):return KB(**{'items_WeaponGun':[GUN],'items_Shield':[SHIELD],'items_WeaponPersonal':[RIFLE],'ships':[SHIP],'blueprints_index':[RECIPE],**more})


def added(kb,lines=LINES,ending='\n'):
    data,note=ts.add(b'\xef\xbb\xbf'+ending.join(lines).encode(),kb)
    return dict(l.partition('=')[::2] for l in data.decode('utf-8-sig').split(ending)),note,data


class AddTests(unittest.TestCase):
    def setUp(self):self.kbs=[]
    def kb(self,**more):kb=full(**more);self.addCleanup(kb.db.close);return kb

    def test_facts_go_behind_the_header_or_in_front_and_name_their_version(self):
        out,note,_=added(self.kb())
        self.assertEqual(out['item_DescTEST_Gun_S1'],'Manufacturer: Test\\nSize: 1\\n\\nStats (4.10.3):\\nDamage per second: 100\\nDamage per shot: 50\\nRate of fire: 120 rpm\\nRange: 2,000 m'
                         '\\n\\nCrafting (5.0.0):\\nCrafted from: 0.36 SCU Agricium, 7 Hadanite\\n\\nA gun.')
        self.assertEqual(out['item_Desc_SHLD_TEST_S01_Wall,P'],'Stats (5.0.0):\\nShield: 2,244 HP\\nRecharge: 494 HP/s\\nWait after a hit: 2.9 s\\n\\nJust a wall.')
        self.assertEqual(out['vehicle_DescTEST_Ship'],'Stats (5.0.0):\\nHull: 4,702 HP\\nSpeed: 200 m/s in combat, 1,100 m/s top\\nCargo: 46 SCU\\nCrew: 1 to 2\\n\\nA ship.')
        self.assertIn('4.10.3 to 5.0.0',note)

    def test_labels_only_parts_that_have_none(self):
        out,_,_=added(self.kb());self.assertEqual((out['item_Name_SHLD_TEST_S01_Wall'],out['item_NameTEST_Gun_S1']),('Mil/1/A Wall','Test Gun'))
        out,_,_=added(self.kb(),['item_Name_SHLD_TEST_S01_Wall=Mil/1/B Wall']);self.assertEqual(out['item_Name_SHLD_TEST_S01_Wall'],'Mil/1/B Wall')

    def test_materials_say_what_they_are_used_for(self):
        out,_,_=added(self.kb());want='Crafting (5.0.0):\\nUsed in 1 blueprint: ship gun\\n\\n'
        self.assertEqual((out['items_commodities_agricium_desc'],out['items_commodities_agricium_ore_desc']),(want+'A metal.',want+'An ore.'))
        self.assertEqual((out['items_commodities_agricium'],out['items_commodities_gold_desc']),('<EM4>Agricium</EM4>','Shiny.'))

    def test_a_rate_that_disagrees_with_the_game_text_leaves_the_dps_out(self):
        text='item_Desctest_rifle_01=Item Type: Rifle\\n\\nRate Of Fire: {}\\n\\nA rifle.'
        for rate,shown in (('600 rpm',True),('300 rpm / 600 rpm',True),('850 rpm',False)):
            out,_,_=added(self.kb(),[text.format(rate)]);self.assertEqual('per second' in out['item_Desctest_rifle_01'],shown,rate)
            self.assertIn('Damage per shot: 12',out['item_Desctest_rifle_01'])

    def test_newest_version_wins_and_its_gaps_are_not_filled_from_the_old_one(self):
        kb=self.kb(items_WeaponGun=[{'class_name':'test_gun_s1','version':NEW,'vehicle_weapon':{'damage_per_shot':60}},GUN]);out,_,_=added(kb)
        self.assertIn('Stats (5.0.0):\\nDamage per shot: 60\\n\\n',out['item_DescTEST_Gun_S1']);self.assertNotIn('Range',out['item_DescTEST_Gun_S1'])

    def test_two_recipes_for_one_item_show_neither(self):
        other={**RECIPE,'ingredients':[{'name':'Gold','quantity_scu':1}]};out,_,_=added(self.kb(blueprints_index=[RECIPE,other]))
        self.assertNotIn('Crafted from',out['item_DescTEST_Gun_S1'])

    def test_shape_and_unknown_lines_stay(self):
        for ending in ('\n','\r\n'):
            _,_,data=added(self.kb(),ending=ending);lines=data.decode('utf-8-sig').split(ending)
            self.assertTrue(data.startswith(b'\xef\xbb\xbf'));self.assertEqual([l.split('=')[0] for l in lines],[l.split('=')[0] for l in LINES]);self.assertEqual(lines[-2:],LINES[-2:])

    def test_bad_records_can_not_add_lines_or_text(self):
        bad=['not json','[]',{'class_name':'x\ny'},{**GUN,'vehicle_weapon':{'damage_per_shot':'1\nhack=1','rpm':True,'range':float('inf'),'modes':'x'}}]
        rows=[{**RECIPE,'ingredients':[{'name':'A\nb=c','quantity':1}]},{**RECIPE,'output':None}]
        out,_,data=added(self.kb(items_WeaponGun=bad,blueprints_index=rows));self.assertEqual(out['item_DescTEST_Gun_S1'],'Manufacturer: Test\\nSize: 1\\n\\nA gun.')
        self.assertNotIn(b'hack',data);self.assertNotIn(b'b=c',data)

    def test_no_records_leave_the_pack_as_it_is(self):
        kb=KB();self.addCleanup(kb.db.close);_,note,data=added(kb)
        self.assertEqual(data,b'\xef\xbb\xbf'+'\n'.join(LINES).encode());self.assertIn('Download knowledge',note)


class InstallTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);base=Path(tmp.name);self.data=base/'data';self.data.mkdir()
        self.live=live_dir(base/'game');ss.save_state(self.data,{'game_dir':str(self.live)});self.kb=full();self.addCleanup(self.kb.db.close)
        self.ini=('\ufeff'+''.join(f'key_{i:05d}=Value number {i} with some padding text\n' for i in range(8000))+'\n'.join(LINES[:6])).encode();self.op=Opener({**routes(make_zip(self.ini)),**{url:OSError('offline') for url in text_fill.SOURCES}})

    def install(self,extras):return ss.install_latest(self.data,self.op,force=True,extras=extras)

    def test_the_installed_file_has_the_facts_and_counts_as_untouched(self):
        report=self.install(ts.chosen(self.data,self.kb,self.op));self.assertIn('Nexus added stats to 4 descriptions',report)
        self.assertIn('Damage per second: 100',ss.target_ini(self.live).read_text('utf-8-sig'));self.assertIn('StarStrings installed:',ss.local_status(self.data)[0])

    def test_switched_off_installs_the_pack_unchanged(self):
        self.assertIsNotNone(ts.chosen(self.data,self.kb,self.op));ss.set_option(self.data,'add_stats',False);self.assertIsNone(ts.chosen(self.data,self.kb))
        self.install(None);self.assertEqual(ss.target_ini(self.live).read_bytes(),self.ini)

    def test_a_failure_while_adding_still_installs_the_pack(self):
        def broken(data):raise sqlite3.OperationalError('locked')
        for extras in (broken,lambda data:(data[:300000],'cut')):
            self.assertIn('extra facts were left out',self.install(extras));self.assertEqual(ss.target_ini(self.live).read_bytes(),self.ini)


if __name__=='__main__':unittest.main()
