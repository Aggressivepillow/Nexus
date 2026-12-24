"""The answer check on a small made-up database, so a change that breaks a common question fails CI without a model."""
import hashlib
import importlib.util
import json
import os
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from sc_copilot import answer_check as ac
from sc_copilot.core import Knowledge

PATCH='4.10.3-LIVE.1'


def shop(price,name='New Deal',place='Lorville'):
    return {'purchase':[{'price_buy':price,'price_sell':0,'price_rent':0,'terminal_id':1,'terminal_name':name,'game_version':PATCH,'date_modified':'2026-12-01T00:00:00Z',
                         'starmap_location':{'name':place,'star_system_name':'Stanton'}}]}


def ship(name,role,cargo,crew,msrp,*,maker='Test Yards',top=1000,dps=500,length=20,**extra):
    return {'name':name,'class_name':name.replace(' ','_'),'version':PATCH,'role':role,'cargo_capacity':cargo,'crew':{'min':crew,'max':crew+(crew>1)*3},'msrp':msrp,
            'manufacturer':{'name':maker},'is_spaceship':True,'production_status':{'en_EN':'flight-ready'},'health':10000,'shield_hp':5000,'speed':{'scm':211,'max':top},
            'sizes':{'length':length,'beam':10,'height':5},'quantum':{'quantum_range':1e11,'quantum_spool_time':5},'weaponry':{'pilot_sustained_dps':dps},
            'uex_prices':shop(1234560),**extra}


SHIPS=[ship('Avenger Titan','Starter / Light Freight',8,1,60),ship('Nomad','Starter / Light Freight',24,1,80),ship('Aurora Mk I MR','Starter',3,1,30),
       ship('Gladius','Light Fighter',0,1,90,top=1193,dps=1186),ship('Arrow','Light Fighter',0,1,75,dps=557),ship('Vanguard Warden','Heavy Fighter',0,1,260,dps=1500),
       ship('MISC Prospector','Light Mining',0,1,175,ore_capacity=32),ship('MOLE','Medium Mining',0,2,315,ore_capacity=96),ship('Vulture','Light Salvage',12,1,175),
       ship('Reclaimer','Heavy Salvage',420,4,400,length=158),ship('Cutlass Black','Medium Freight / Gunship',46,2,110,maker='Drake Interplanetary'),
       ship('C2 Hercules Starlifter','Heavy Freight',696,2,400),ship('MISC Hull C','Heavy Freight',4608,2,500),ship('Carrack','Expedition',456,6,600),
       ship('Liberator','Light Carrier',400,2,575,production_status={'en_EN':'in-concept'}),ship('Vanduul Scythe','Medium Fighter',0,1,300)]


def place(name,parent='Stanton',kind='Manmade',description=''):
    return {'name':name,'system':'Stanton System','parent':{'name':parent},'type':{'name':kind},'description':description,'version':PATCH}


def item(name,size,**extra):return {'name':name,'size':size,'grade':'A','class':'Military','version':PATCH,**extra}


def article(title,text):return {'title':title,'version':'Unknown','detail':{'title':title,'translations':{'en_EN':text}}}


def gang(title,tag):
    row=article(title,f'{title} is a criminal organization.');row['detail'].update(categories=[{'name':'Organizations'}],tags=[{'name':tag}]);return row


SHOP={'purchase':[{'terminal_name':'Cubby Blast Area18','price_buy':1200,'game_version':PATCH,'date_updated':'2026-12-01T00:00:00+00:00',
                   'starmap_location':{'name':'Area18','star_system_name':'Stanton'}}]}
def armor(name,weight,cut,price):
    return item(name,1,uex_prices=json.loads(json.dumps(SHOP).replace('1200',str(price))),description_data=[{'name':'Item Type','value':f'{weight} Armor'},{'name':'Damage Reduction','value':f'{cut}%'}])


def world(name,parent,number,kind='Planet',mines=''):
    return {**place(name,parent,kind,f'{name} is here.'+mines),'designation':number}


MINES='\n\nPotential Ship Mineables:\nQuantainium\nIron\n\nPotential Hand Mineables:\nHadanite\nJanalite (Caves only)\n\nPotential Creatures\nMarok'
DATA={'ships':SHIPS,
      'locations':[world('Hurston','Stanton','Stanton I'),world('Crusader','Stanton','Stanton II'),world('ArcCorp','Stanton','Stanton III'),
                   world('Green','Stanton','Stanton IV'),world('microTech','Stanton','Stanton IV',mines=MINES),
                   *(world(n,'Hurston','Stanton I'+l,'Moon') for n,l in (('Arial','a'),('Aberdeen','b'),('Magda','c'),('Ita','d'))),world('Daymar','Crusader','Stanton IIb','Moon',MINES),
                   place('Lorville','Hurston','LandingZone','The main city of Hurston.'),
                   place('Everus Harbor','Hurston',description='Services include: Refueling, Repair, Restocking, a Clinic, and Habs.')],
      'items_Shield':[item('Alpha Wall',1,shield={'max_health':3000},uex_prices=SHOP),item('Beta Wall',1,shield={'max_health':2500})],
      'items_Char_Armor_Torso':[armor('Test Core','Light',20,1200),armor('Mid Core','Medium',30,2400),armor('Big Core','Heavy',40,4800)],'items_WeaponGun':[item('Test Cannon',1,uex_prices=SHOP)],
      'items_QuantumDrive':[item('Longstride',1,quantum_drive={'standard_jump':{'drive_speed':2.5e8}})],
      'items_TractorBeam':[item('Test Tractor Beam',1,uex_prices=SHOP)],
      'items_WeaponPersonal':[{'name':'P4-AR Rifle','type':'WeaponPersonal','is_base_variant':True,'version':PATCH,'description_data':[],
                               'personal_weapon':{'type':'Assault Rifle','class':'Ballistic','magazine_size':40,'damage':{'dps_total':162,'alpha_total':12}}},{'name':'Test Rifle','type':'WeaponPersonal','is_base_variant':True,'version':PATCH,'description_data':[],
                               'personal_weapon':{'type':'Assault Rifle','class':'Ballistic','magazine_size':30,'damage':{'dps_total':300,'alpha_total':20}}}],
      'galactapedia_details':[article('Stanton System','The Stanton system has four planets, each sold to a megacorporation.'),article('Vanduul','A hostile species that raids Human worlds.'),
                              article('United Empire of Earth','The Empire governs most Human worlds.'),article('Pyro System','The Pyro system orbits an unstable flare star.'),
                              article('Lorville','Lorville is a city on Hurston.'),gang('Headhunters','pyro outlaw faction'),gang('Nine Tails','stanton outlaw factions')],
      # Decoys that plain word search used to hand to the model.
      'missions':[{'title':'Starter cargo ship needed to haul cargo','debug_name':'Haul','released':True,'version':PATCH,'star_systems':['Stanton']},
                  {'title':'Wanted outlaw','debug_name':'Bounty_One','reward_scope':'Bounty Hunting','released':True,'not_for_release':False,'work_in_progress':False,'illegal':False,
                   'reward_min':25000,'star_systems':['Stanton'],'version':PATCH,'uuid':'b1'}],
      'items_Paints':[item('Best Fighter Quantum Travel Livery',1)]}


class Base(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);self.dir=Path(folder.name)
        source=self.dir/'kb.json';source.write_text(json.dumps(DATA));self.kb=Knowledge(self.dir/'kb.sqlite3');self.kb.ingest(source)
    # A ship question put to the model: none of CASES is one any more (they come from the records), longer ones still are.
    PICK=ac.Case('model-pick','Choosing a ship',('good starter ship for cargo that I can fly on my own on quiet evenings and still sell later when I want something bigger',),'model',ship=ac.solo_hauler,never=ac.LIBERATOR)
    def model_case(self,ident):      # the same case put to the model: the records now answer it directly
        return replace(self.case(ident),route='model')
    def case(self,name):return next(c for c in (*ac.CASES,self.PICK) if c.id==name)
    def grade(self,name,reply,evidence=None,prompt=''):
        case=self.case(name);evidence=evidence or tuple(('ships',n) for n in case.evidence)
        return ac.check_reply(self.kb,case,case.asks[-1],ac.Trace('model',reply,prompt,evidence))


class SourceTests(Base):
    def test_every_common_question_gets_the_right_records(self):
        results=ac.check_sources(self.kb.path)
        self.assertEqual(len(results),len(ac.CASES))
        self.assertEqual([ac.line(r) for r in results if r['status']!=ac.GOOD],[])

    def test_question_set_is_well_formed(self):
        self.assertGreaterEqual(len(ac.CASES),40);self.assertEqual(len({c.id for c in ac.CASES}),len(ac.CASES))
        for case in ac.CASES:
            self.assertGreaterEqual(len(case.asks),2,case.id)
            self.assertTrue(case.says or case.ship or case.evidence or case.route in ('work','events'),case.id)

    def test_wrong_records_are_reported(self):
        with patch('sc_copilot.ship_pick.reply',return_value='Ships, most cargo first:\nLiberator: 400 SCU, 1 aUEC.'):
            row=ac.check_sources(self.kb.path,cases=[self.case('starter-cargo')])[0]
        self.assertEqual(row['status'],ac.BAD);self.assertIn('offers the Liberator',' '.join(row['problems']))
        with patch('sc_copilot.ship_pick.reply',return_value='Get something with 8 SCU for some aUEC.'):
            row=ac.check_sources(self.kb.path,cases=[self.case('starter-cargo')])[0]
        self.assertIn('names no ship',' '.join(row['problems']))

        with patch('sc_copilot.ship_facts.picks',return_value=([('ships','C2 Hercules Starlifter','Role Heavy Freight.','fixture',PATCH)],'')), \
             patch('sc_copilot.stat_ask.reply',return_value=None):
            row=ac.check_sources(self.kb.path,cases=[self.model_case('c2-cargo')])[0]
        self.assertEqual(row['status'],ac.BAD);self.assertIn('696',' '.join(row['problems']))

    def test_ignored_speech_is_reported(self):
        with patch.object(ac,'heard',return_value=False):row=ac.check_sources(self.kb.path,cases=[self.case('lore-stanton')])[0]
        self.assertIn('is ignored',row['problems'][0])

    def test_missing_records_are_skipped_not_failed(self):
        empty=Knowledge(self.dir/'empty.sqlite3')
        self.assertEqual({r['status'] for r in ac.check_sources(empty.path)},{ac.SKIP})

    def test_nothing_is_written(self):
        from sc_copilot.intelligence import preferences
        preferences(self.kb,'verbosity','low');self.kb.remember('my own question','my own answer')
        def rows():
            with self.kb.connect() as db:return hashlib.sha256('\n'.join(l for l in db.iterdump() if l.startswith('INSERT') and 'sqlite_master' not in l).encode()).hexdigest()
        before=rows()
        ac.check_sources(self.kb.path)
        ac.check_model(self.kb.path,'any',provider=ac.Listener('any','light',False))
        self.assertEqual(rows(),before)
        import sqlite3
        for change in ('DELETE FROM records',"INSERT INTO records VALUES ('a','b','c','d','e')",'DROP TABLE main.history'):
            with self.assertRaises(sqlite3.DatabaseError),ac.Quiet(self.kb.path).connect() as db:db.execute(change)
        self.assertEqual(self.kb.history(),[('my own question','my own answer')])

    def test_player_history_is_never_in_the_prompt(self):
        self.kb.remember('where is my secret stash','under the bunk');listener=ac.Listener('any','light',False)
        ac.trace(ac.Quiet(self.kb.path),'who are the Vanduul',listener)
        self.assertTrue(listener.prompts);self.assertNotIn('stash',listener.prompts[-1])


class ReplyTests(Base):
    def test_good_answer_passes(self):
        self.assertEqual(self.grade('c2-cargo','The C2 Hercules holds 696 SCU of cargo.',prompt='696')['status'],ac.GOOD)
    def test_liberator_answer_fails(self):
        row=self.grade('model-pick','The Liberator is a great starter for cargo.',(('ships','Nomad'),),'Nomad')
        self.assertEqual(row['status'],ac.BAD);text=' '.join(row['problems']);self.assertIn('Wrong answer: names Liberator',text);self.assertIn('none of the ships',text)
    def test_invented_ship_fails(self):
        row=self.grade('model-pick','Take the Nomad, or the Carrack later.',(('ships','Nomad'),),'Nomad')
        self.assertEqual(row['problems'],['Names the Carrack, which is not in the records it was given.'])
    def test_wrong_number_fails(self):
        self.assertIn('Missing the known good answer: 696',self.grade('c2-cargo','The C2 Hercules holds 1,696 SCU.')['problems'][0])
    def test_wording(self):
        self.assertIn('filler',self.grade('c2-cargo','Sure, the C2 Hercules holds 696 SCU.',prompt='696')['problems'][0])
        self.assertEqual(ac.wording('Ships in the game are fast.'),['Says "the game".'])
        self.assertEqual(ac.wording('Turn on telemetry in the game options.'),[])   # setup help stays literal
        self.assertEqual(ac.wording('Great care is needed when landing.'),[])
        self.assertEqual(ac.wording(''),['The answer is empty.'])
    def test_problems_from_the_owners_first_report(self):
        """Replies of qwen2.5:14b on 0.9.19 (2026-12-22) that the check used to pass."""
        for name,reply,problem in (
                ('titan-starter','The Avenger Titan is not a recommended starter ship; it is more suited for light freight.','does count as a starter'),
                ('quantum',"Enter NAV mode by holding B. Don't forget to turn off your shields and weapons while in NAV mode.",'by itself'),
                ('gladius-speed',"The top speed of the Gladius is 1,193 m/s. That's its maximum velocity in space combat mode.",'NAV mode speed'),
                ('beds','A tier 1 med bed heals all injuries. Range for a tier 1 bed is about 50 km.','tier 3'),
                ('lore-uee','The Empire governs most Human worlds. [1]','citation marks'),
                ('landing','Call Landing Services and set down on the pad. Smooth sailing, Captain.','stock phrase'),
                ('c2-cargo','The C2 holds 696 SCU. Not bad for a workhorse of the skies.','stock phrase'),
                ('cutlass-maker',"Drake makes it. Not much has changed since version 4.10.3.",'about its records'),
                ('lorville','Lorville is on Hurston.\n\nContext budget omitted 1 optional evidence/history section(s).','about its records')):
            with self.subTest(name=name):
                row=self.grade(name,reply,prompt=reply);self.assertEqual(row['status'],ac.BAD);self.assertIn(problem,' '.join(row['problems']))
    def test_problems_from_the_owners_second_report(self):
        """Replies of qwen2.5:14b on 0.9.27 (2026-12-23) that passed although they were wrong or ended in a stock phrase."""
        for name,reply,problem in (
                ('light-fighter','The Gladius is the best light fighter by your measure.','about its records'),
                ('most-cargo','The Hull C has the most cargo space. This is based on stock-loadout data, not tested measurements.','about its records'),
                ('c2-cargo','The C2 Hercules carries 696 SCU. Not bad for medium freight, but upgrades could boost that number.','no upgrade'),
                ('gladius-speed','The top speed of the Gladius is 1,193 m/s in NAV mode. Smooth as a gliding blade, indeed.','stock phrase'),
                ('c2-cargo','The C2 holds 696 SCU. The records show it can carry up to 696 SCU.','about its records'),
                ('claim','Head to an ASOP terminal to pick up your ship, then go to the named hangar to claim it.','at the terminal'),
                ('mine','Scan by tapping Tab in system mode and switch on your mining laser.','SCM mode'),
                ('beds','A tier 1 med bed heals all injuries. You wake up at your chosen regeneration point after using it.','after dying'),
                ('to-pyro','Quantum travel to the gateway station of your choice, then fly into the jump point.','only Pyro Gateway'),
                ('emp',"An EMP knocks out your ship's systems. It works best when your shields are down.",'ships around you'),
                ('beds','A tier 1 med bed heals all injuries and can revive you if you die within its range.','regeneration'),
                ('interdicted','Interdiction stops other ships from jumping out of the system.','leaving the system'),
                ('send-money','Open the MO.Trader app. In CommLink you can share resources.','Wallet app'),
                ('c2-cargo','The C2 Hercules holds 696 SCU. No more details available.','about its records'),
                ('c2-cargo','The C2 Hercules holds 696 SCU according to the records.','about its records'),
                ('exec-hangar','Executive hangars are special storage units where you can keep a ship permanently. You need seven compboards.','ship to win')):
            with self.subTest(name=name):
                row=self.grade(name,reply,prompt=reply);self.assertEqual(row['status'],ac.BAD);self.assertIn(problem,' '.join(row['problems']))
        for name,reply in (('lore-uee','The UEE grew out of the United Planets of Earth and is led by an elected Imperator.'),('send-money','Open the Wallet app in your mobiGlas and send the credits.'),
                           ('emp',"An EMP knocks out parts of nearby ships once their shields are down."),('to-pyro','Quantum travel to Pyro Gateway, then fly into the jump point.')):
            with self.subTest(right=name):self.assertEqual(self.grade(name,reply,prompt=reply)['problems'],[])
    def test_tier_one_bed_does_not_set_a_whole_system_respawn(self):
        """qwen2.5:14b on 0.9.36 (2026-12-24) said this and passed."""
        reply='A tier 1 med bed heals all injuries and sets your regeneration point to the entire system.'
        row=self.grade('beds',reply,prompt=reply);self.assertEqual(row['status'],ac.BAD);self.assertIn('one bed or hospital',' '.join(row['problems']))
        reply='A tier 1 bed heals all injuries. Set it as your regeneration point and it brings you back if you die within 750 million km.'
        self.assertEqual(self.grade('beds',reply,prompt=reply)['problems'],[])
    def test_the_first_note_or_article_is_never_cut_short(self):
        """At the smallest context records are shortened to 440 characters; the end of a how-to note was lost and made up."""
        from sc_copilot.field_notes import NOTES
        for name,note in (('mine','Mining'),('landing','Taking off and landing')):
            text=next(n[2] for n in NOTES if n[0]==note);prompt=ac.trace(ac.Quiet(self.kb.path,performance='light'),self.case(name).asks[-1],ac.Listener('any','light',False),spoken=True).prompt
            self.assertGreater(len(text),440);self.assertIn(json.dumps(text)[-60:-1],prompt,name)
        self.assertLessEqual(max(len(n[2]) for n in NOTES),900)
    def test_a_bed_does_not_move_the_respawn_point(self):
        """Both said by the 14B model on 0.9.39 and marked right."""
        for name,reply in (('beds','A tier 1 med bed heals all injuries and sets your regeneration point.'),
                           ('bed-logout','Logging out in a ship bed sets that bed as your respawn point.')):
            with self.subTest(name=name):self.assertIn('does not move',' '.join(self.grade(name,reply,prompt=reply)['problems']))
    def test_right_answers_with_similar_words_pass(self):
        for name,reply in (('titan-starter','Yes, the Avenger Titan is a good starter ship.'),('quantum','Hold B for NAV mode. Your shields and weapons switch off by themselves.'),
                           ('gladius-speed','The Gladius tops out at 1,193 m/s in NAV mode, and 211 m/s in combat mode.'),('beds','A tier 1 bed heals all injuries. Make it your regeneration point first. The 50 km range is for tier 3.')):
            with self.subTest(name=name):self.assertEqual(self.grade(name,reply,prompt=reply)['problems'],[])
    def test_every_prompt_is_one_the_provider_accepts(self):
        """The stand-in never sends anything, so check the size rule the real request goes through."""
        from sc_copilot import core
        seen=[]
        class Sender(ac.Listener):
            def _chat(self,messages,cancel=None,progress=None,on_text=None):
                seen.append(messages);core.bounded_prompt(messages,*self.performance[:2]);return 'ok'
        for case in (c for c in ac.CASES if c.route=='model'):
            reply=ac.trace(ac.Quiet(self.kb.path,performance='light'),case.asks[-1],Sender('any','light',False),spoken=True).reply
            self.assertTrue(reply.startswith('ok'),(case.id,reply[:120]))
        self.assertGreaterEqual(len(seen),18)
    def test_records_that_do_not_fit_are_reported(self):
        with patch('sc_copilot.core.pack_sections',side_effect=lambda system,required,sections,ctx,predict:(required+'\n'+sections[0][1],[sections[0][0]])):
            row=ac.check_sources(self.kb.path,cases=[self.case('model-pick')])[0]
        self.assertIn('did not fit in the prompt',' '.join(row['problems']))
    def test_unsupported_number_is_only_flagged(self):
        row=self.grade('gladius-speed','The Gladius tops out at 1,193 m/s and pulls 4,321 m/s in a dive.',prompt='Gladius 1,193 211')
        self.assertEqual(row['status'],ac.LOOK);self.assertIn('4,321',row['problems'][0])
        self.assertEqual(ac.loose_numbers('about 1,200 m/s and 99 more','1,193'),[])
    def test_footer_and_notices_are_not_graded(self):
        self.assertEqual(ac.shown('Resource guard: a → b.\nThe answer.\n\nRetrieved sources:\n[1] the game'),'The answer.')


class ModelRunTests(Base):
    class Model(ac.Listener):
        def __init__(self,reply):super().__init__('any','light',False);self.reply=reply
        def _chat(self,messages,cancel=None,progress=None,on_text=None):
            super()._chat(messages)
            if isinstance(self.reply,Exception):raise self.reply
            return self.reply
    def test_asks_only_model_questions_and_reports_progress(self):
        seen=[];rows=ac.check_model(self.kb.path,'any',provider=self.Model('Lovely! The Liberator, in the game.'),progress=seen.append)
        self.assertEqual(len(rows),sum(c.route=='model' for c in ac.CASES));self.assertEqual(len(seen),len(rows));self.assertEqual({r['status'] for r in rows},{ac.BAD})
    def test_stops_when_ollama_is_not_running(self):
        import urllib.error
        rows=ac.check_model(self.kb.path,'any',provider=self.Model(urllib.error.URLError(ConnectionRefusedError())))
        self.assertEqual([r['status'] for r in rows],[ac.SKIP]);self.assertIn('Ollama is not running',rows[0]['problems'][0])
    def test_cancel(self):
        cancel=threading.Event();cancel.set()
        self.assertEqual(ac.check_model(self.kb.path,'any',cancel=cancel),[]);self.assertEqual(ac.check_sources(self.kb.path,cancel=cancel),[])
    def test_new_wordings(self):
        picks={'juice':{'use':'my_ship','details':{'about':'fuel'}},'how rich':{'use':'refuel'}}
        class Picker(ac.Listener):
            def _chat(self,messages,cancel=None,progress=None,on_text=None):
                super()._chat(messages);return next((json.dumps(v) for k,v in picks.items() if k in messages[1]['content']),'no idea')
        seen=[];rows={r['id']:r for r in ac.check_sayings(self.kb.path,'any',provider=Picker('any','light',False),progress=seen.append)}
        self.assertEqual(len(rows),len(ac.SAYINGS));self.assertEqual(len(seen),len(rows))
        self.assertEqual((rows['say-fuel']['status'],rows['follow-ship']['status']),(ac.GOOD,ac.GOOD))
        self.assertIn('Taken for "where can I refuel", expected "what is my balance"',rows['say-rich']['problems'][0]);self.assertIn('Not understood',rows['say-wanted']['problems'][0])
        self.assertIn('New wordings your AI model understood: ',ac.summary(list(rows.values())))
        cancel=threading.Event();cancel.set();self.assertEqual(ac.check_sayings(self.kb.path,'any',cancel=cancel),[])
    def test_there_can_mean_either_place(self):
        saying=next(s for s in ac.SAYINGS if s.id=='follow-there')
        for place,status in (('Hurston',ac.GOOD),('Everus Harbor',ac.GOOD),('Crusader',ac.BAD)):
            with patch('sc_copilot.understand.pick',return_value='where is the nearest clinic to '+place),self.subTest(place=place):
                self.assertEqual(ac.check_sayings(self.kb.path,'any',provider=ac.Listener('any','light',False),sayings=(saying,))[0]['status'],status)
    def test_the_model_is_not_asked_what_a_ship_question_means(self):
        # "best ship for salvage" was taken for "best mining laser" (0.9.27).
        class Guess(self.Model):
            def _chat(self,messages,cancel=None,progress=None,on_text=None):
                if '"use"' in messages[0]['content']:raise AssertionError('asked')
                return super()._chat(messages,cancel,progress,on_text)
        from sc_copilot.understand import resolve
        kb=ac.Quiet(self.kb.path)
        for q in ("what's the best ship for salvage",'which ship is best for someone who wants to salvage wrecks and also haul a bit of cargo now and then'):
            self.assertIsNone(resolve(Guess('x'),kb,q,{}),q)
    def test_a_common_question_taken_for_another_is_wrong(self):
        with patch('sc_copilot.understand.resolve',return_value=('where can I refuel',True)):
            row=ac.check_model(self.kb.path,'any',provider=self.Model('x'),cases=[self.model_case('c2-cargo')])[0]
        self.assertEqual(row['status'],ac.BAD);self.assertIn('Was understood as "where can I refuel"',row['problems'][0])
    def test_report_is_scrubbed(self):
        rows=[ac.result(self.case('c2-cargo'),'model',ac.BAD,['x'],'q','Saved in C:\\Users\\Somebody\\kb for Zephyrine.')]
        body=ac.render(ac.report(rows,model='m',secrets=('Zephyrine',)),('Zephyrine',))
        self.assertNotIn('Somebody',body);self.assertNotIn('Zephyrine',body)
        with self.assertRaises(ValueError):ac.render({'a':'Zephyrine'},('Zephyrine',))
        self.assertIn('0 right, 1 wrong',ac.summary(rows))


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class GlueTests(Base):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])
    def test_work_saves_report(self):
        from sc_copilot import answer_check_qt
        desk=self.dir/'Desktop';desk.mkdir();seen=[]
        with patch.object(ac,'check_model',return_value=[]):
            text=answer_check_qt.work(self.kb.path,'any',self.dir,seen.append,threading.Event(),desktop=str(desk))
        self.assertIn(f'{len(ac.CASES)} right, 0 wrong',text);self.assertIn('Copy on your Desktop:',text)
        saved=list((self.dir/'reports').glob('Nexus-answer-check-*.json'));self.assertEqual(json.loads(saved[0].read_text())['kind'],'nexus-answer-check')
        self.assertEqual(len(list(desk.glob('*.json'))),1)
    def test_button_starts_then_stops(self):
        from PySide6.QtWidgets import QLineEdit,QPlainTextEdit,QPushButton
        from sc_copilot import answer_check_qt
        w=SimpleNamespace(kb=self.kb,closing=False,self_test_worker=None,model=QLineEdit('any'),diagnostics=QPlainTextEdit(),self_test_button=QPushButton())
        def work(path,model,data,progress,cancel,**kw):return 'stopped' if cancel.wait(5) else 'ran out'
        with patch.object(answer_check_qt,'work',work):
            self.assertTrue(answer_check_qt.start(w));self.assertFalse(w.self_test_button.isEnabled())
            worker=w.self_test_worker;self.assertFalse(answer_check_qt.start(w));self.assertTrue(worker.wait(6000))
            for _ in range(20):self.app.processEvents()
        self.assertIsNone(w.self_test_worker);self.assertTrue(w.self_test_button.isEnabled());self.assertIn('stopped',w.diagnostics.toPlainText())
        w.self_test_worker=object();self.assertFalse(answer_check_qt.start(w));self.assertIn('self-test is running',w.diagnostics.toPlainText())


if __name__=='__main__':unittest.main()
