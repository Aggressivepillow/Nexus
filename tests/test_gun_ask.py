import json,tempfile,unittest
from pathlib import Path
from sc_copilot.copilot_voice import route
from sc_copilot.core import Knowledge
from sc_copilot.gun_ask import named_reply,parse,reply


def gun(name,kind,dps,shot,rounds=30,**extra):
    return {'name':name,'type':'WeaponPersonal','is_base_variant':True,'version':'4.10.3-LIVE.1','description_data':[{'name':'Effective Range','value':'50 m'}],
            'personal_weapon':{'type':kind,'class':'Ballistic','magazine_size':rounds,'damage':{'dps_total':dps,'alpha_total':shot}},**extra}


SHOP={'purchase':[{'price_buy':4000,'game_version':'4.10.3-LIVE.1','terminal_name':'Guns Checkmate','starmap_location':{'name':'Checkmate','star_system_name':'Pyro'}}]}
GUNS=[gun('Quick Rifle','Assault Rifle',300,20,uex_prices=SHOP),gun('Old Rifle','Rifle',150,45,is_craftable=True),gun('Quick Rifle "Gold"','Assault Rifle',999,20,is_base_variant=False),
      gun('Heavy Sniper','Sniper Rifle',80,165,8),gun('Burst Sniper','Sniper Rifle',450,45),gun('Buzz SMG','SMG',200,10),gun('Boom','Launcher',341833,41020,1),
      gun('Quick Rifle','Assault Rifle',9999,20,version='4.9.0-LIVE.1'),{'name':'Broken','personal_weapon':[],'version':'4.10.3-LIVE.1'},gun('Toy','Pistol',0,0)]


class GunTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.dir=Path(tmp.name)
        path=self.dir/'kb.json';path.write_text(json.dumps({'items_WeaponPersonal':GUNS}));self.kb=Knowledge(self.dir/'kb.sqlite3');self.kb.ingest(path)
    def ask(self,text,**kw):return reply(self.kb,parse(text),**kw)

    def test_parse(self):
        for text,kind in (('best sniper rifle','sniper rifles'),('what SMG should I use?','SMGs'),('Nexus, what is the best shotgun','shotguns'),('strongest assault rifle','rifles'),
                          ('best pistol','pistols'),('good sidearm to keep on me','pistols'),('best rocket launcher','launchers'),('best FPS weapon','weapons')):self.assertEqual(parse(text),{'type':kind},text)
        for text in ('best ship weapon','best size 3 cannon','where can I buy a rifle','best scope for a rifle','what is a rifle','best fighter','reload my rifle','/rank weapon','',None):
            self.assertIsNone(parse(text),text)
        self.assertEqual(route('best sniper rifle'),('gun',{'type':'sniper rifles'}))

    def test_ranking(self):
        text=self.ask('best rifle')
        self.assertIn('1. Quick Rifle: 20 per shot, 300 damage per second, 30 rounds, range 50 m, ballistic, from 4,000 aUEC at',text);self.assertIn('2. Old Rifle',text);self.assertIn('craftable',text)
        for word in ('Gold','9,999','Sniper','Broken'):self.assertNotIn(word,text)
        self.assertIn('not ranked',text)
        sniper=self.ask('best sniper rifle');self.assertIn('by damage per shot',sniper);self.assertLess(sniper.index('Heavy Sniper'),sniper.index('Burst Sniper'))
        rocket=self.ask('best rocket launcher');self.assertIn('41,020 per shot, 1 round,',rocket);self.assertNotIn('per second,',rocket)
        self.assertIn('no pistols with damage numbers',self.ask('best pistol'))

    def test_a_knife_has_no_gun_figures(self):
        path=self.dir/'knife.json';path.write_text(json.dumps({'items_WeaponPersonal':[{'name':'Myondo Knife','type':'WeaponPersonal','is_base_variant':True,'version':'4.10.3-LIVE.1'}]}))
        kb=Knowledge(self.dir/'knife.sqlite3');kb.ingest(path)
        self.assertIn('no damage figure',str(named_reply(kb,'what is the damage of the Myondo Knife') or 'no damage figure'))

    def test_overview_spoken_and_empty(self):
        text=self.ask('best fps weapon');self.assertIn('- Rifle: Quick Rifle',text);self.assertIn('- SMG: Buzz SMG',text)
        spoken=self.ask('best smg',spoken=True);self.assertIn('By damage per second, the Buzz SMG',spoken);self.assertNotIn('\n',spoken)
        self.assertIn('rifle, Quick Rifle; SMG, Buzz SMG',self.ask('best fps weapon',spoken=True))
        self.assertIn('no FPS weapon records',reply(Knowledge(self.dir/'e.sqlite3'),{'type':'rifles'}))


if __name__=='__main__':unittest.main()
