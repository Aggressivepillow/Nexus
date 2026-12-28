import importlib.util,json,os,random,tempfile,unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.core import Knowledge
from sc_copilot.game_log import Event,notice
from sc_copilot.ship_remarks import CALM,SETTLE,WAIT,Boarding,facts,find,remark,sentences

CORSAIR={'name':'Corsair','game_name':'Drake Corsair','class_name':'DRAK_Corsair','manufacturer':{'name':'Drake Interplanetary'},'role':'Expedition',
         'speed':{'scm':202,'max':1100},'cargo_capacity':72,'crew':{'min':1,'max':4},'shield_hp':20000,
         'description':{'en_EN':'Built for explorers who like to find trouble first. Its long wings give the Corsair a lopsided silhouette.','de_DE':'Nein.'}}


class First:
    def choice(self,items):return items[0]


class LogTests(unittest.TestCase):
    def test_boarding_and_leaving_keep_the_ship_and_never_the_owner(self):
        event=notice("You have joined channel 'Drake Corsair : Some_Pilot'.: ")
        self.assertEqual(event,Event('boarded','Drake Corsair'));self.assertNotIn('Some_Pilot',repr(event))
        self.assertEqual(notice("You have left the channel 'Drake Corsair : Some_Pilot'."),Event('ship-left','Drake Corsair'))
        self.assertEqual(notice("You have joined channel 'San'tok.yai : Some_Pilot'.").name,"San'tok.yai")
        self.assertIsNone(notice("You have joined channel 'Stanton'."))


class RemarkTests(unittest.TestCase):
    def test_every_fact_comes_from_the_record(self):
        found=facts(CORSAIR)
        self.assertIn('She does 202 metres a second in combat flight and 1,100 flat out.',found)
        self.assertIn('She has room for 72 SCU of cargo.',found)
        self.assertIn('She takes a crew of up to 4.',found)
        self.assertIn('Its long wings give the Corsair a lopsided silhouette.',found)
        self.assertIn('Built for explorers who like to find trouble first.',found)
        self.assertNotIn('Nein',' '.join(found))

    def test_a_missing_fact_is_left_out(self):
        self.assertEqual(facts({'name':'X','cargo_capacity':0,'description':'Short.'}),[])
        self.assertEqual(remark({'name':'X'}),'')
        self.assertFalse(any('looks' in f for f in facts({'description':'A dependable hauler for long and lonely routes.'})))
        self.assertEqual(remark({'name':'X','role':'Light Freight'},First()),'Welcome aboard the X. She has missed you. Her area of expertise is light cargo runs.')
        self.assertEqual(remark({'name':'X','role':'Racing'},warm=False),'Welcome aboard the X. Her area of expertise is racing.')

    def test_specialties_and_variety(self):
        row={'name':'Apollo Medivac','game_name':'RSI Apollo Medivac','role':'Medical','description':'A rescue ship for difficult conditions.'}
        first=remark(row,First())
        self.assertEqual(first,'Welcome aboard the RSI Apollo Medivac. She has missed you. Her area of expertise is medical rescue. A rescue ship for difficult conditions.')
        second=remark(row,First(),previous=first)
        self.assertNotIn('She has missed you.',second)
        self.assertIn('She specializes in medical rescue.',second)
        self.assertIn('light cargo runs and medium fighter combat',remark(dict(row,role='Light Freight / Medium Fighter')))
        self.assertGreater(len({remark(row,random.Random(seed)) for seed in range(100)}),25)

    def test_markup_and_header_lines_are_not_read_out(self):
        row={'game_description':{'en_EN':'Manufacturer: Aegis\nFocus: Interceptor\n\nA sturdy patrol craft with a long and storied career.'}}
        self.assertEqual(sentences(row),['A sturdy patrol craft with a long and storied career.'])

    def test_find_by_the_visor_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            kb=Knowledge(Path(tmp)/'kb.sqlite')
            with kb.connect() as db:
                for ident,row in (('1',dict(CORSAIR,class_name='DRAK_Corsair_Display')),('2',CORSAIR)):
                    db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships',row['name']+ident,json.dumps(row),'fixture','Unknown'))
            self.assertEqual(find(kb,'Drake  Corsair')['class_name'],'DRAK_Corsair')
            self.assertIsNone(find(kb,'Drake Cutter'));self.assertIsNone(find(kb,''))


class BoardingTests(unittest.TestCase):
    def setUp(self):self.b=Boarding(random.Random(1))
    def test_said_once_after_a_moment(self):
        self.b.board(CORSAIR,100);self.assertEqual(self.b.due(100),'')
        self.assertTrue(self.b.due(100+SETTLE).startswith('Welcome aboard the Drake Corsair. '));self.assertIn('long-range exploration.',self.b.waiting[1])
        self.b.done();self.b.board(CORSAIR,500);self.assertEqual(self.b.due(500+SETTLE),'');self.assertTrue(self.b.covered)
    def test_a_fight_drops_it_and_a_later_boarding_says_it(self):
        self.b.board(CORSAIR,100);self.assertEqual(self.b.due(105,fighting=True),'')
        self.b.board(CORSAIR,110);self.assertEqual(self.b.due(110+SETTLE),'')
        self.b.board(CORSAIR,110+CALM);self.assertTrue(self.b.due(110+CALM+SETTLE))
    def test_stale_left_or_unknown_is_dropped(self):
        self.b.board(CORSAIR,0);self.assertEqual(self.b.due(WAIT+1),'')
        self.b.board(CORSAIR,500);self.b.left('drake corsair');self.assertEqual(self.b.due(500+SETTLE),'')
        self.b.board(None,600);self.assertFalse(self.b.covered)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class DesktopTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop,reactions_qt
        self.app=QApplication.instance() or QApplication([])
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        p=patch.object(desktop,'DATA',Path(self.tmp.name));p.start();self.addCleanup(p.stop)
        self.w=desktop.Window();self.addCleanup(self.w.close);self.feed=self.w.reactions;self.spoken=[]
        self.w.speak=lambda text,**kw:self.spoken.append(text);self.w.can_speak_notice=lambda urgent=False:True
        with self.w.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','Corsair',json.dumps(CORSAIR),'fixture','Unknown'))
        self.found=[];self.feed.events=lambda now:[self.found.pop(0)] if self.found else []
        self.clock=1000.0
        p=patch.object(reactions_qt.time,'monotonic',lambda:self.clock);p.start();self.addCleanup(p.stop)

    def board(self,*before):
        for event in (*before,Event('boarded','Drake Corsair')):self.found=[event];self.feed.tick()
        self.clock+=SETTLE+1;self.feed.tick()
        return [t for t in self.spoken if 'Drake Corsair' in t]

    def test_spoken_once_even_with_reactions_off(self):
        self.feed.enabled.setChecked(False)
        self.assertEqual(len(self.board()),1);self.assertEqual(len(self.board()),1)
        self.assertIn('Nexus: Welcome aboard the Drake Corsair. ',self.w.output.toPlainText())

    def test_quiet_after_trouble_in_the_log(self):
        self.feed.enabled.setChecked(False);self.assertEqual(self.board(Event('injury','head',1,'minor')),[])

    def test_quiet_after_a_danger_callout(self):
        self.w.combat_speaker.last=self.clock;self.assertEqual(self.board(),[])

    def test_the_switch_is_remembered(self):
        from sc_copilot.settings import load
        self.assertTrue(self.feed.ships.isChecked());self.feed.ships.setChecked(False)
        self.assertEqual(self.board(),[]);self.assertIs(load(self.w.settings_path)['ship_remarks'],False)


if __name__=='__main__':unittest.main()
