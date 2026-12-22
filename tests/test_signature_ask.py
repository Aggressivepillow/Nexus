import importlib.util,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.copilot_voice import route,wake_command
from sc_copilot.core import Knowledge
from sc_copilot.immersion import in_universe
from sc_copilot.signature_ask import parse,reply,figures,live


def ship(name,cls,ir,em,groups,cross,cut=1,version='4.10.3-LIVE.1',**more):
    return {'name':name,'class_name':cls,'version':version,'is_spaceship':True,'size_class':2,'signature':{'ir_shields':ir,'em_shields':em,'em_groups_shields':groups,'em_groups_quantum':{'QuantumDrive':4500}},
            'cross_section':dict(zip(('length','width','height'),cross)),'armor':{'signal_multiplier':{'infrared':cut,'electromagnetic':cut,'cross_section':cut}},**more}

# The Raven's numbers are the Wiki record of 2026-12-10 (4.10.3).
RAVEN={'Radar':1080,'Cooler':1788,'Shield':300,'WeaponGun':779,'PowerPlant':8460,'LifeSupportGenerator':188}
SHIPS=[ship('Sabre Raven','AEGS_Sabre_Raven',3774,12595,RAVEN,(5495,1882,7528),.6),
       ship('Sabre Raven','AEGS_Sabre_Raven',1,1,{'Radar':1},(1,1,1),.6,version='4.9.0-LIVE.1')]
SHIPS+=[ship(f'Noisy {n}',f'TEST_Noisy_{n}',9000,30000,{'PowerPlant':29000},(9000,3000,12000)) for n in 'ABCDEF']
SHIPS+=[{'name':'Blank','class_name':'TEST_Blank','version':'4.10.3-LIVE.1'}]


class SignatureAskTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        path=Path(tmp.name)/'kb.json';path.write_text(json.dumps({'ships':SHIPS}));self.kb=Knowledge(Path(tmp.name)/'kb.sqlite3');self.kb.ingest(path)
    def ask(self,text,values=None,**kw):return reply(self.kb,parse(text),values,**kw)

    def test_parse(self):
        for text in ('how do I stay hidden?','how do I stay hidden in a fight','how stealthy is the Sabre Raven','what is EM signature','what does infrared mean','explain cross-section',
                     'how do I lower my signature','Nexus, what is giving me away?','am I easy to detect','how does stealth work','stealth tips','how can I sneak past them'):
            self.assertIsNotNone(parse(text),text);self.assertEqual(route(text)[0],'signature',text);self.assertEqual(wake_command(text),'shortcut',text)
        for text in ('stealth mode','stealth power','go dark','best stealth fighter','use the signature voice','what is the signature voice','what is the scan signature of quantanium','what rock has signature 4300',
                     'Show signatures for Gladius','how do I stay hidden from bunker guards','is stealth armor worth it','how much is a Sabre Raven','how do I get them','I am hidden','/ship-signatures Gladius','',None):
            self.assertIsNone(parse(text),text)
        self.assertEqual([parse(t)['channel'] for t in ('what is EM signature','what is infrared','what is my cross section','explain signatures')],['em','ir','cs',None])

    def test_hiding_in_a_fight_is_not_a_dogfighting_question(self):
        from sc_copilot.combat_coach import topic
        self.assertIsNone(topic('how do I stay hidden in a fight'));self.assertIsNone(parse('how do I escape a fight'))

    def test_explains_each_signature_in_plain_words(self):
        for text,word in (('what is infrared signature','heat your ship gives off'),('what is EM signature','electrical noise'),('what is cross-section','how big you look')):
            for spoken in (True,False):self.assertIn(word,self.ask(text,spoken=spoken))
        self.assertEqual(sum(w in self.ask('explain signatures') for w in ('Infrared','Electromagnetic','Cross-section')),3)

    def test_raven(self):
        text=self.ask('how stealthy is the Sabre Raven?')
        for part in ('quiet for its size','cuts all three signatures by 40%','Infrared 3,774, lower than 6 of 6','the power plants make 67% of it','nose 1,882','keep your nose toward them and avoid showing your top or belly','quantum drive adds about 4,500','4.10.3','factory loadout',"can't see your live signatures"):
            self.assertIn(part,text)
        said=self.ask('how do I stay hidden',{'ship_class':'AEGS_Sabre_Raven','power_weapons':True},spoken=True)
        self.assertIn('Sabre Raven',said);self.assertIn('Right now your weapons are powered.',said);self.assertLess(len(said.split()),80)

    def test_live_states_are_never_guessed(self):
        self.assertEqual(live({}),'');self.assertEqual(live({'power_weapons':False,'power_sensors':None}),'')
        self.assertEqual(live({'power_sensors':True}),'Right now your radar is powered.')
        # Switches of the ship being flown say nothing about another ship.
        self.assertNotIn('Right now',self.ask('how stealthy is the Sabre Raven',{'ship_class':'TEST_Noisy_A','power_weapons':True}))

    def test_missing_or_odd_records(self):
        self.assertIn('no signature numbers',self.ask('how stealthy is the Blank'))
        self.assertIn('Name your ship',self.ask('how do I stay hidden'));self.assertNotIn('Sabre',self.ask('how do I stay hidden',spoken=True))
        self.assertIn('one ship at a time',self.ask('is the Sabre Raven stealthy or the Blank'))
        self.assertIsNone(figures({'signature':{'em_shields':100,'em_groups_shields':{'PowerPlant':10}}})['loudest'])   # parts that don't add up give no share
        for row in ({},{'signature':[],'cross_section':3,'armor':None},{'signature':{'ir_shields':'9','em_shields':True}}):self.assertIsNone(figures(row)['em'])

    def test_no_detection_distance_and_in_universe(self):
        for text in ('how do I stay hidden','how stealthy is the Sabre Raven','explain signatures'):
            for spoken in (True,False):
                shown=in_universe(self.ask(text,{'ship_class':'AEGS_Sabre_Raven'},spoken=spoken))
                self.assertNotIn('the game',shown.casefold());self.assertNotRegex(shown,r'\d (?:km|kilomet|met)')


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class SignatureWindowTests(unittest.TestCase):
    def test_window_answers_and_sends_nothing(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp,patch.object(desktop,'DATA',Path(tmp)),patch('sc_copilot.official_telemetry.trigger') as trigger:
            window=desktop.Window()
            try:
                for origin in ('voice','typed'):
                    kind,text=window.copilot_route('how do I stay hidden',origin)
                    self.assertEqual(kind,'reply');self.assertIn('weapons first',text)
                trigger.assert_not_called()
            finally:window.close();app.processEvents()


if __name__=='__main__':unittest.main()
