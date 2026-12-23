import importlib.util,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.copilot_voice import route,wake_command
from sc_copilot.core import Knowledge
from sc_copilot.fight_ask import carries,figures,find,odds,ordinary,parse,reply,turret_guns
from sc_copilot.immersion import in_universe

PATCH='4.10.3-LIVE.1'


def ship(name,cls,role,size,crew,scm,turn,shield,hull,pilot,*,turret=None,turrets=None,missiles=None,face='Bubble',fitted=(),mounts=(),version=PATCH,space=True):
    ports=[{'name':k,'type':k,'equipped_item':{'name':k,'type':k}} for k in fitted]+[{'name':k,'type':'','compatible_types':[{'type':k}],'equipped_item':None} for k in mounts]
    return {'name':name,'class_name':cls,'version':version,'role':role,'is_spaceship':space,'size_class':size,'crew':{'min':1,'max':crew},'speed':{'scm':scm,'max':1100},
            'agility':{'pitch':turn[0],'yaw':turn[1]},'shield_hp':shield,'health':hull,'shield_face_type':face,'turrets':turrets or {'manned':[],'remote':[],'pdc':[]},
            'weaponry':{'pilot_sustained_dps':pilot,**({'turret_sustained_dps':turret} if turret else {}),'missiles':{'count':missiles}},'ports':ports}

# Numbers are from the Wiki records of 2026-12-22 (4.10.3).
RAVEN='AEGS_Sabre_Raven'
SHIPS=[ship('Gladius','AEGS_Gladius','Light Fighter',2,1,226,(68,52),6336,6110,1186.9,missiles=6),
       ship('Gladius','AEGS_Gladius','Light Fighter',2,1,1,(1,1),1,1,1,version='4.9.0-LIVE.1'),
       ship('Sabre Raven',RAVEN,'Interdiction',2,1,240,(52,43),4488,12516,544.2,fitted=('EMP',)),
       ship('Arrow','ANVL_Arrow','Light Fighter',2,1,229,(75,57),3168,7130,557.8,turret=338.4,turrets={'remote':[{}]},missiles=6),
       ship('Mantis','RSI_Mantis','Interdiction',2,1,236,(50,42),6336,32500,344.2,missiles=8,fitted=('QuantumInterdictionGenerator',)),
       ship('Cutlass Black','DRAK_Cutlass_Black','Light Freight / Medium Fighter',3,3,217,(39,35),7200,29760,1816,turret=557.8,turrets={'manned':[{}]},missiles=16,mounts=('QuantumInterdictionGenerator',)),
       ship('Cutlass Red','DRAK_Cutlass_Red','Medical',3,2,212,(37,32),7200,34520,1816),
       ship('Cutlass Black PYAM Exec','DRAK_Cutlass_Black_Exec','Medium Fighter',3,3,217,(39,35),10560,29760,1733),
       ship('Hammerhead','AEGS_Hammerhead','Heavy Gunship',5,8,160,(20,20),211200,403400,None,turret=9948,turrets={'manned':[{}]*6},missiles=32,face='Quadrant'),
       ship('F7A Hornet Mk II','ANVL_Hornet_F7A','Medium Fighter',2,1,220,(50,40),6336,13453,1749.8),
       ship('F7C Hornet Mk II','ANVL_Hornet_F7C','Medium Fighter',2,1,220,(52,43),6336,13153,1749.8),
       ship('Eclipse','AEGS_Eclipse','Stealth Bomber',2,1,210,(38,31),4488,27044,334.6,missiles=3),
       ship('SRV','ARGO_SRV','Recovery',3,1,200,(30,30),10000,34500,None),
       ship('Storm','TMBL_Storm','Combat',2,1,30,(1,1),1,1,1,space=False),
       {'name':'Blank','class_name':'TEST_Blank','version':PATCH,'is_spaceship':True}]
LIVE={'ship_class':RAVEN}


class FightAskTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        path=Path(tmp.name)/'kb.json';path.write_text(json.dumps({'ships':SHIPS}));self.kb=Knowledge(Path(tmp.name)/'kb.sqlite3');self.kb.ingest(path)
    def ask(self,text,values=None,**kw):return reply(self.kb,parse(text),values,**kw)

    def test_questions_that_count(self):
        for text in ('how do I fight a Gladius?','How do I beat a Gladius','how to kill a Gladius','Nexus, how can I take down a Gladius?',"what's the best way to beat a Gladius",'any tips for fighting a Gladius',
                     'what do I do against a Gladius','what are the weaknesses of the Gladius',"what is the Gladius's weakness",'whats the weak spot on a Gladius','is the Gladius dangerous','should I fight a Gladius',
                     "I'm fighting a Gladius, what do I do?","a Gladius is attacking me, help",'can my Sabre Raven beat a Gladius','how do I escape a Gladius','can I outrun a Gladius','how do I win a fight against a Gladius'):
            asked=parse(text);self.assertIsNotNone(asked,text);self.assertEqual(find(['Gladius','Sabre Raven'],asked['foe']),['Gladius'],text)
            self.assertEqual(route(text)[0],'fight',text);self.assertEqual(wake_command(text),'shortcut',text);self.assertIn('boost',self.ask(text,spoken=True),text)

    def test_other_talk_is_left_alone(self):
        for text in ("I'm fighting a Gladius",'I love the Gladius','a Gladius is attacking me','how do I destroy my Gladius','how do I fight with a Gladius','how do I beat it','how fast is the Gladius',
                     'compare the Gladius and the Arrow','how do I dodge missiles','how do I match their vector','fight the Gladius','/dogfight','',None,'how do I fight a Gladius\nnow'):
            self.assertIsNone(parse(text),text)
        for text in ('how do I fight better','how do I beat the heat','how do I fight a cold','how do I kill time','how do I fight a fighter','how do I fight a pirate','how do I beat the Gladius mission','how do I take down a Gladius poster',
                     'how do I fight a storm','how do I take on a contract','how do I fight two Gladiuses','how do I escape a missile'):
            asked=parse(text);self.assertTrue(asked is None or reply(self.kb,asked) is None,text)

    def test_never_an_action(self):
        from test_destructive_actions import CATALOG
        from sc_copilot.action_intent import instruction,match
        from sc_copilot.game_actions import parse as action
        for text in ('how do I fight a Gladius','how do I shoot down a Gladius','how do I destroy a Gladius',"I'm fighting a Gladius, what do I do",'should I engage a Hammerhead','can I attack an Arrow'):
            self.assertIsNone(action(text,CATALOG,{}),text);self.assertIsNone(instruction(text),text);self.assertIsNone(match(text,CATALOG),text)

    def test_names(self):
        names=[s['name'] for s in SHIPS]
        self.assertEqual(find(names,'cutlass')[0],'Cutlass Black');self.assertEqual(find(names,'cutty')[0],'Cutlass Black')
        self.assertEqual(find(names,'cutlass red'),['Cutlass Red']);self.assertEqual(find(names,'arrows'),['Arrow']);self.assertEqual(find(names,'gladiuses'),['Gladius'])
        self.assertEqual(find(names,'hornet')[0],'F7C Hornet Mk II');self.assertEqual(find(names,'f7a hornet')[0],'F7A Hornet Mk II')
        self.assertIn("That's for the Cutlass Black",self.ask('how do I fight a cutlass',spoken=True));self.assertNotIn("That's for",self.ask('how do I fight a Cutlass Black',spoken=True))

    def test_compares_with_the_ship_being_flown(self):
        said=self.ask('how do I fight a Gladius',LIVE,spoken=True)
        for part in ('your Sabre Raven','turns faster than you',"Don't chase it in circles"):self.assertIn(part,said)
        said=self.ask('how do I fight an Eclipse',LIVE,spoken=True);self.assertIn('turns slower than you. Get behind it',said);self.assertIn("You're faster",said)
        self.assertIn('your Gladius',self.ask('how do I fight a Mantis in my Gladius',LIVE,spoken=True))
        self.assertIn('your Gladius',self.ask('can my Gladius beat a Mantis',LIVE,spoken=True))
        from sc_copilot.intelligence import control
        control(self.kb,'/profile-set ship | Gladius')
        self.assertIn('your Gladius',self.ask('how do I fight a Mantis',spoken=True))

    def test_without_a_known_ship_nothing_is_claimed_about_the_player(self):
        said=self.ask('how do I fight a Mantis',spoken=True)
        self.assertIn('an ordinary fighter',said);self.assertNotRegex(said,r"\b(?:than|with) you\b|You're faster|\byour (?:ship|Sabre)")
        self.assertIn('say which ship you fly',self.ask('how do I fight a Mantis'))

    def test_turrets_and_big_ships(self):
        said=self.ask('how do I fight a Cutlass Black',LIVE,spoken=True)
        self.assertIn('even from behind',said);self.assertNotIn('Get behind',said);self.assertIn('16 missiles',self.ask('how do I fight a Cutlass Black',LIVE))
        self.assertEqual(turret_guns(next(s for s in SHIPS if s['name']=='Arrow')),0)   # the pilot's own gun
        said=self.ask('how do I beat a Hammerhead',LIVE,spoken=True);self.assertTrue(said.startswith("Don't take the Hammerhead alone."));self.assertIn('separate sides',self.ask('how do I beat a Hammerhead'))

    def test_uses_what_the_players_own_ship_can_do(self):
        self.assertIn('Use your EMP',self.ask('how do I fight a Gladius',LIVE,spoken=True))
        self.assertNotIn('Use your EMP',self.ask('how do I beat a Hammerhead',LIVE))   # too big to count on it
        self.assertIn('You can carry 6 missiles',self.ask('how do I fight a Mantis in my Gladius',spoken=True))
        full=self.ask('can my Cutlass Black beat a Gladius');self.assertIn('someone in your turrets',full);self.assertNotIn('block their jump',full)
        self.assertIn('block their jump',self.ask('can my Mantis beat a Gladius'));self.assertNotIn("EMP",self.ask("how do I fight a Gladius"))

    def test_current_state_of_the_ship_being_flown(self):
        say=lambda text='how do I fight a Gladius',**state:self.ask(text,{**LIVE,**state},spoken=True)
        self.assertTrue(say(hull_pct=40.0).startswith('Your hull is at 40 percent'));self.assertIn('shields are at 10 percent',say(shield_pct=10.0))
        self.assertIn('Your weapons and shields are switched off',say(power_weapons=False,power_shield_generators=False,shield_pct=0.0))
        self.assertIn('Switch to SCM first',say(master_mode='VEHICLE_MASTER_MODE_NAVIGATION',shield_pct=0.0))
        for state in ({},{'hull_pct':100.0,'shield_pct':100.0,'power_weapons':True},{'landed':True,'power_weapons':False,'shield_pct':0.0},{'hull_pct':'x','shield_pct':None}):
            self.assertTrue(say(**state).startswith('An even match'),state)
        self.assertIn('should win a straight trade of fire with your Sabre Raven',say(hull_pct=30.0,shield_pct=20.0))   # damage counts in the odds
        self.assertIn('counted as they are now',self.ask('how do I fight a Gladius',{**LIVE,'hull_pct':70.0}))
        # Another ship than the one being flown is judged on its record alone.
        self.assertNotIn('40 percent',say('how do I fight a Mantis in my Gladius',hull_pct=40.0))

    def test_short_answer_in_the_middle_of_a_fight(self):
        ask=lambda foe='Gladius',**state:self.ask(f"I'm fighting a {foe}, what do I do?",{**LIVE,**state},spoken=True)
        for name in [s['name'] for s in SHIPS if s['name'] not in ('Storm','Blank')]:
            for state in ({},{'hull_pct':30.0},{'master_mode':'VEHICLE_MASTER_MODE_NAVIGATION'}):
                said=ask(name,**state);self.assertLessEqual(len(said.split()),75,said);self.assertNotIn('None',said)
        self.assertIn('25 percent',ask());self.assertNotIn('straight trade',ask());self.assertTrue(ask(shield_pct=10.0).startswith("You're too damaged"))
        self.assertIn('Keep running',ask(master_mode='VEHICLE_MASTER_MODE_NAVIGATION',shield_pct=0.0));self.assertTrue(ask('Hammerhead').startswith("Don't fight the Hammerhead alone"))
        self.assertIn('- Where to be:',self.ask("I'm fighting a Gladius, what do I do?",LIVE))   # typed: the full answer

    def test_special_gear_only_when_fitted(self):
        self.assertIn('EMP',self.ask('how do I fight a Sabre Raven',spoken=True));self.assertIn('block your jump',self.ask('how do I escape a Mantis',spoken=True))
        black=next(s for s in SHIPS if s['name']=='Cutlass Black');self.assertFalse(carries(black,'QuantumInterdictionGenerator'));self.assertNotIn('block your jump',self.ask('how do I fight a Cutlass Black'))

    def test_odds(self):
        side=lambda guns,staying:{'guns':guns,'staying':staying}
        self.assertEqual([odds(side(g,100),side(100,100)) for g in (300,100,20,1)],['edge','even','behind','avoid'])
        self.assertEqual(odds(side(1,1),side(None,1)),'gunless');self.assertIsNone(odds(side(1,None),side(1,1)))
        self.assertIn('no guns on record for your SRV',self.ask('can my SRV beat a Gladius',spoken=True));self.assertIn('no guns on record for the SRV',self.ask('how do I fight an SRV',spoken=True))
        # Turrets on the player's own crewed ship need someone in them.
        self.assertIn('no guns on record',self.ask('can my Hammerhead beat a Gladius',spoken=True))

    def test_missing_or_odd_records(self):
        self.assertIn('no combat numbers',self.ask('how do I fight a Blank'))
        for row in ({},{'speed':3,'agility':[],'weaponry':None,'crew':'x','turrets':[]},{'health':True,'speed':{'scm':'9'}}):self.assertEqual(set(figures(row).values()),{None});self.assertEqual(turret_guns(row),0)
        self.assertEqual(set(ordinary([]).values()),{None});self.assertIsNone(figures({'speed':{'scm':900}})['speed'])
        for own in ({'ship_class':'TEST_Blank'},{'ship_class':'TMBL_Storm'},{'ship_class':'nope'},{'ship_class':None}):self.assertIn('Gladius',self.ask('how do I fight a Gladius',own))

    def test_wording(self):
        for name in [s['name'] for s in SHIPS if s['name'] not in ('Storm','Blank')]:
            for mode in ('fight','escape'):
                for values in ({},LIVE):
                    said=self.ask(f'how do I {mode} a {name}',values,spoken=True);full=in_universe(self.ask(f'how do I {mode} a {name}',values))
                    self.assertLessEqual(len(said.split()),110);self.assertNotIn('the game',full.casefold());self.assertNotIn('None',said+full);self.assertNotIn('  ',said+full)
        full=self.ask('how do I fight a Gladius',LIVE)
        for part in ('4.10.3','factory equipment',"can't see enemy ships",'not tested in a real fight','226 m/s to 240'):self.assertIn(part,full)

    def test_dogfight_command(self):
        from sc_copilot.gameplay import command
        self.assertIn('Gladius',command(self.kb,'/dogfight Gladius'));self.assertIn('same direction',command(self.kb,'/dogfight vector'))
        self.assertIn('topic or ship',command(self.kb,'/dogfight nonsense'))


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class FightWindowTests(unittest.TestCase):
    def test_window_answers_sends_nothing_and_passes_other_questions_on(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp,patch.object(desktop,'DATA',Path(tmp)),patch('sc_copilot.official_telemetry.trigger') as trigger:
            path=Path(tmp)/'kb.json';path.write_text(json.dumps({'ships':SHIPS}));window=desktop.Window()
            try:
                window.kb.ingest(path)
                for origin in ('voice','typed'):
                    kind,text=window.copilot_route('how do I fight a Gladius',origin)
                    self.assertEqual(kind,'reply');self.assertIn('Gladius',text);self.assertIsNone(window.copilot_route('how do I beat the heat',origin))
                trigger.assert_not_called()
            finally:window.close();app.processEvents()


if __name__=='__main__':unittest.main()
