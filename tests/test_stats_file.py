import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.stats_file import load,merged
from sc_copilot.ship_facts import facts
from sc_copilot.ship_pick import hull_of,newest_of,toughness

OLD,NEW='4.0.0-LIVE.1','5.0.0-LIVE.2'

def gun(version,damage,**more):
    return {'uuid':'g1','name':'Test Repeater','class_name':'TEST_Gun_S1','type':'WeaponGun','version':version,'size':1,
            'vehicle_weapon':{'class':'Gun','damage_per_shot':damage,'rpm':600,'range':1000,'damage':{'burst':damage*10,'sustained_60s':damage*8,'alpha_total':damage}},**more}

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
        self.assertEqual(guns[NEW]['vehicle_weapon']['damage'],{'burst':200,'sustained_60s':160,'alpha_total':20});self.assertEqual(guns[NEW]['vehicle_weapon']['class'],'Gun')
        self.assertEqual(guns[NEW]['shops'],[{'name':'Shop'}]);self.assertNotIn('temperature',guns[NEW])
        new=self.rows('ships')[NEW]
        self.assertEqual(self.rows('ships')[OLD],OLD_SHIP)
        self.assertNotIn('health',new);self.assertEqual(new['older'],{'version':OLD,'health':5000})
        self.assertEqual(new['weaponry'],{'pilot_dps':200,'pilot_sustained_dps':160})   # missiles unknown, so left out
        self.assertEqual(new['shield'],{'face_type':'Bubble','hp':1200,'regeneration':130})
        self.assertEqual((new['speed']['zero_to_scm'],new['emission'],new['cargo_capacity']),(2,{'ir':10},4))

    def test_one_record_is_found_by_name_afterwards(self):
        from sc_copilot.editor import names
        from sc_copilot.gameplay import named,records
        from sc_copilot.ship_catalog import ships
        load(self.kb,self.file([gun(NEW,20)],[NEW_SHIP]))
        self.assertEqual(named(self.kb,'ships','Testbird')['version'],NEW)
        from sc_copilot.gameplay import ship_summary
        self.assertIn('Hull HP: 5000 (from version 4.0.0)',ship_summary(named(self.kb,'ships','Testbird')))
        self.assertEqual(named(self.kb,'items_WeaponGun','Test Repeater')['version'],NEW)
        self.assertEqual([r['version'] for r in records(self.kb,'items_WeaponGun')],[NEW])
        self.assertEqual([r['version'] for r in ships(self.kb)],[NEW])
        self.assertIn('Testbird',names(self.kb)[0])

    def test_answers_after_loading_keep_the_older_hull(self):
        from sc_copilot.gameplay import named
        from sc_copilot.ship_catalog import live_line
        from sc_copilot.ship_pick import figure
        load(self.kb,self.file([gun(NEW,20)],[NEW_SHIP]))
        row=named(self.kb,'ships','Testbird')
        self.assertIn('hull about 2,500 of 5,000 HP',live_line(self.kb,{'ship_class':'TEST_Bird','hull_pct':50}))
        self.assertIn('6,200 hull and shields (hull figure from 4.0.0)',figure(row,'fight'))

    def test_signature_cut_reads_the_way_a_stats_file_states_it(self):
        from sc_copilot.signature_ask import figures,hull
        row={'armor':{'signal_infrared':.6,'signal_electromagnetic':.6,'signal_cross_section':.6}}
        self.assertEqual(hull(figures(row)['cut']),'its stealth hull cuts all three signatures by 40%')

    def test_an_unarmed_ship_has_no_damage_figure(self):
        from sc_copilot.stat_ask import answer
        row={'name':'Testbuggy','armor':{'damage_physical':.6},'shield':{'max_damage_rate':100}}
        self.assertEqual(answer(row,True,'damage',False),'My records give no damage figure for the Testbuggy.')

    def test_who_makes_a_ship_is_answered_from_the_record(self):
        from sc_copilot.ship_ask import parse,reply
        self.assertEqual(parse('what company makes the Testbird'),('made','testbird'))
        self.assertEqual(parse('who is the Testbird made by'),('made','testbird'))
        self.assertEqual(parse('what does Drake make')[0],'maker')
        with self.kb.connect() as db:
            db.execute('UPDATE records SET body=? WHERE category=?',(json.dumps({**OLD_SHIP,'manufacturer':{'name':'Test Works'}}),'ships'))
        self.assertEqual(reply(self.kb,'who makes the Testbird?'),'Test Works makes the Testbird.')
        self.assertIsNone(reply(self.kb,'who makes the best shields'))

    def test_loading_twice_is_the_same(self):
        path=self.file([gun(NEW,20)],[NEW_SHIP]);load(self.kb,path);before=self.rows('ships');load(self.kb,path)
        self.assertEqual(self.rows('ships'),before)

    def test_wiki_rows_of_that_version_win(self):
        load(self.kb,self.file([],[NEW_SHIP]))
        with self.kb.connect() as db:
            db.execute('DELETE FROM records');row=ship('5.0.0-LIVE.1',health=7)   # an earlier build of the same patch
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','Testbird',json.dumps(row),'Wiki',row['version']))
        self.assertIn('already here',load(self.kb,self.file([],[NEW_SHIP])));self.assertEqual(self.rows('ships'),{row['version']:row})

    def test_other_guns_leave_totals_out(self):
        by={'other':dict.fromkeys(('dps','sustained_dps','alpha'),2)}
        self.assertEqual(merged({**NEW_SHIP,'factory':{'guns':['other']}},OLD_SHIP,True,by)['weaponry'],{})
        self.assertEqual(merged(NEW_SHIP,OLD_SHIP,True,{})['weaponry'],{})

    def test_pilot_and_turret_guns_are_added_up_separately(self):
        part=lambda name:{'equipped_item':{'type':'WeaponGun','class_name':name}}
        gun=lambda name,dps:{'class_name':name,'dps':dps,'sustained_dps':None,'alpha':1}
        turret=lambda slave,name,dps:{'hardpoint_name':name,'is_pilot_slaveable':slave,'dps_total':dps,'weapons':[gun(name,dps)]}
        old=ship(OLD,ports=[part(n) for n in 'abc'],turrets={'remote':[turret(True,'b',20)],'manned':[turret(False,'c',5)]},
                 weaponry={'pilot_dps':30,'pilot_alpha':9,'turret_dps':5,'fixed_weapons':{'weapons':[gun('a',10)]}})
        new=ship(NEW,factory={'guns':['a','b','c'],'missiles':[]})
        by=lambda **kinds:{k:{'dps':v,'alpha':v} for k,v in kinds.items()}
        row=merged(new,old,True,by(a=2,b=3,c=4))
        # the alpha total does not match the guns listed, so it is not used
        self.assertEqual(row['weaponry'],{'pilot_dps':80,'turret_dps':20})
        self.assertEqual([row['turrets'][k][0]['dps_total'] for k in ('remote','manned')],[60,20])
        self.assertEqual(old['turrets']['remote'][0]['dps_total'],20)   # the older record stays as it is
        # one gun without a new figure: only its side is left out, and no old number stays behind
        row=merged(new,old,True,by(a=2,b=3))
        self.assertEqual(row['weaponry'],{'pilot_dps':80});self.assertNotIn('dps_total',row['turrets']['manned'][0])

    def test_unverified_fire_rate_is_said(self):
        from sc_copilot.part_pick import PARTS,line
        from sc_copilot.text_stats import _gun_dps
        index=next(i for i,p in enumerate(PARTS) if p[2]=='WeaponGun');row=gun(NEW,20)
        self.assertNotIn('not verified',line(index,1,row))
        row['vehicle_weapon']['rate_note']='The files state two rates; this is the one the Wiki uses. Not verified in the game.'
        self.assertIn('fire rate not verified',line(index,1,row));self.assertEqual(_gun_dps(row),'200')

    def test_changed_flight_drops_derived(self):
        new=merged({**NEW_SHIP,'speed':{'scm':250,'max':1000}},OLD_SHIP,True)
        self.assertEqual(new['speed'],{'scm':250,'max':1000});self.assertNotIn('emission',new)

    def test_gear_has_its_own_list(self):
        self.assertIn('Loaded stats for 1 ',load(self.kb,self.file(gear=[gun(NEW,12)])))
        self.assertEqual(set(self.rows('items_WeaponGun')),{OLD,NEW})
        for bad in ('no',[{**gun(NEW,1),'type':'a b'}]):
            with self.assertRaises(ValueError):load(self.kb,self.file(gear=bad))

    def test_refuses_other_files(self):
        for bad in ({'format':'x'},{'version':'5.0'},{'ships':[ship(OLD)]},{'items':[{**gun(NEW,1),'type':'a b'}]},{'items':'no'}):
            with self.subTest(bad),self.assertRaises(ValueError):load(self.kb,self.file(**{'items':[],'ships':[],**bad}))

    def test_hull_says_where_it_is_from(self):
        load(self.kb,self.file([],[NEW_SHIP]));row=newest_of(list(self.rows('ships').values()))[0]
        self.assertEqual((row['version'],hull_of(row),toughness(row)),(NEW,(5000,'4.0.0'),6200))
        self.assertIn('Hull 5,000 HP (figure from 4.0.0), shields 1,200 HP',facts(row,'how tough is it?'))
        self.assertEqual(hull_of(OLD_SHIP),(5000,''))


if __name__=='__main__':unittest.main()
