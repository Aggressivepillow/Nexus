import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.stats_file import load,merged
from sc_copilot.ship_facts import facts
from sc_copilot.ship_pick import hull_of,newest_of,toughness

OLD,NEW='4.0.0-LIVE.1','5.0.0-LIVE.2'

def gun(version,damage,**more):
    return {'uuid':'g1','name':'Test Repeater','class_name':'TEST_Gun_S1','type':'WeaponGun','version':version,'size':1,
            'vehicle_weapon':{'class':'Gun','damage_per_shot':damage,'rpm':600,'range':1000},**more}

def ship(version,**more):
    return {'uuid':'s1','name':'Testbird','class_name':'TEST_Bird','version':version,**more}

OLD_SHIP=ship(OLD,health=5000,shield_hp=1000,shield={'hp':1000,'regeneration':100,'face_type':'Bubble'},speed={'scm':200,'max':1000,'zero_to_scm':2},
              emission={'ir':10},cargo_capacity=4,ports=[{'equipped_item':{'type':'Turret','class_name':'x','ports':[{'equipped_item':{'type':'WeaponGun','class_name':'TEST_Gun_S1'}}]}}],
              weaponry={'pilot_dps':100,'pilot_sustained_dps':80,'fixed_weapons':{'dps_total':100,'weapons':[{'class_name':'TEST_Gun_S1','dps':100,'sustained_dps':80}]},'missiles':{'count':2,'damage':{'total':9}},'total_missile_damage':9})
NEW_SHIP=ship(NEW,shield_hp=1200,shield={'hp':1200,'regeneration':130},speed={'scm':200,'max':1000},factory={'guns':['test_gun_s1'],'missiles':[]})


class StatsFile(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        self.kb=Knowledge(Path(self.folder.name)/'kb.sqlite3')
        snapshot=Path(self.folder.name)/'sc_absolute_complete_kb.json'
        snapshot.write_text(json.dumps({'ships':[OLD_SHIP],'items_WeaponGun':[gun(OLD,10,shops=[{'name':'Shop'}],temperature={'max':5})]}),'utf-8')
        self.kb.ingest(snapshot)

    def file(self,items=(),ships=(),**more):
        path=Path(self.folder.name)/'stats.json'
        path.write_text(json.dumps({'format':'nexus-game-stats-v1','version':NEW,'items':list(items),'ships':list(ships),**more}),'utf-8')
        return path

    def rows(self,category):
        with self.kb.connect() as db:
            return {r['version']:r for (b,) in db.execute('SELECT body FROM records WHERE category=?',(category,)) for r in (json.loads(b),)}

    def test_adds_new_version_and_keeps_old(self):
        text=load(self.kb,self.file([gun(NEW,20),{**gun(NEW,5),'uuid':'unknown'}],[NEW_SHIP]))
        self.assertIn('2 ships and parts',text);self.assertIn('1 entries without',text)
        guns=self.rows('items_WeaponGun');self.assertEqual(guns[OLD]['vehicle_weapon']['damage_per_shot'],10)
        self.assertEqual(guns[NEW]['vehicle_weapon'],{'class':'Gun','damage_per_shot':20,'rpm':600,'range':1000})
        self.assertEqual(guns[NEW]['shops'],[{'name':'Shop'}]);self.assertNotIn('temperature',guns[NEW])
        new=self.rows('ships')[NEW]
        self.assertEqual(self.rows('ships')[OLD],OLD_SHIP)
        self.assertNotIn('health',new);self.assertEqual(new['older'],{'version':OLD,'health':5000})
        self.assertEqual(new['weaponry'],{'pilot_dps':200,'pilot_sustained_dps':160})   # missiles unknown, so left out
        self.assertEqual(new['shield'],{'face_type':'Bubble','hp':1200,'regeneration':130})
        self.assertEqual((new['speed']['zero_to_scm'],new['emission'],new['cargo_capacity']),(2,{'ir':10},4))

    def test_loading_twice_is_the_same(self):
        path=self.file([gun(NEW,20)],[NEW_SHIP]);load(self.kb,path);before=self.rows('ships');load(self.kb,path)
        self.assertEqual(self.rows('ships'),before)

    def test_wiki_rows_of_that_version_win(self):
        load(self.kb,self.file([],[NEW_SHIP]))
        with self.kb.connect() as db:
            db.execute('DELETE FROM records');row=ship('5.0.0-LIVE.1',health=7)   # an earlier build of the same patch
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','Testbird',json.dumps(row),'Wiki',row['version']))
        self.assertIn('already here',load(self.kb,self.file([],[NEW_SHIP])));self.assertEqual(self.rows('ships'),{row['version']:row})

    def test_other_guns_or_uneven_change_leave_totals_out(self):
        self.assertNotIn('pilot_dps',merged({**NEW_SHIP,'factory':{'guns':['other']}},OLD_SHIP,True,{'other':2})['weaponry'])
        self.assertEqual(merged(NEW_SHIP,OLD_SHIP,True,{})['weaponry'],{})

    def test_turret_guns_must_change_alike(self):
        part=lambda name:{'equipped_item':{'type':'WeaponGun','class_name':name}}
        old=ship(OLD,ports=[part('a'),part('b')],weaponry={'turret_dps':50,'turret_alpha':5})
        new=ship(NEW,factory={'guns':['a','b'],'missiles':[]})
        self.assertEqual(merged(new,old,True,{'a':2,'b':2})['weaponry'],{'turret_dps':100,'turret_alpha':10})
        self.assertEqual(merged(new,old,True,{'a':2,'b':3})['weaponry'],{})

    def test_mixed_pilot_guns_are_added_up_one_by_one(self):
        part=lambda name:{'equipped_item':{'type':'WeaponGun','class_name':name}}
        guns=[{'class_name':'a','dps':10,'alpha':1},{'class_name':'b','dps':20,'alpha':2}]
        old=ship(OLD,ports=[part('a'),part('b'),part('c')],weaponry={'pilot_dps':30,'pilot_alpha':9,'turret_dps':5,'fixed_weapons':{'weapons':guns}})
        new=ship(NEW,factory={'guns':['a','b','c'],'missiles':[]})
        # the alpha total does not match the guns listed, so it is not used
        self.assertEqual(merged(new,old,True,{'a':2,'b':3,'c':4})['weaponry'],{'pilot_dps':80,'turret_dps':20})

    def test_changed_flight_drops_derived(self):
        new=merged({**NEW_SHIP,'speed':{'scm':250,'max':1000}},OLD_SHIP,True)
        self.assertEqual(new['speed'],{'scm':250,'max':1000});self.assertNotIn('emission',new)

    def test_refuses_other_files(self):
        for bad in ({'format':'x'},{'version':'5.0'},{'ships':[ship(OLD)]},{'items':[{**gun(NEW,1),'type':'a b'}]},{'items':'no'}):
            with self.subTest(bad),self.assertRaises(ValueError):load(self.kb,self.file(**{'items':[],'ships':[],**bad}))

    def test_hull_says_where_it_is_from(self):
        load(self.kb,self.file([],[NEW_SHIP]));row=newest_of(list(self.rows('ships').values()))[0]
        self.assertEqual((row['version'],hull_of(row),toughness(row)),(NEW,(5000,'4.0.0'),6200))
        self.assertIn('Hull 5,000 HP (figure from 4.0.0), shields 1,200 HP',facts(row,'how tough is it?'))
        self.assertEqual(hull_of(OLD_SHIP),(5000,''))


if __name__=='__main__':unittest.main()
