import math,os,tempfile,unittest
from importlib.util import find_spec
from pathlib import Path

from sc_copilot import hud

COPIED='Coordinates: x:{:.6f} y:{:.6f} z:{:.6f}'


def beside(name,dx=0.0,dy=0.0,dz=0.0):
    x,y,z,r=hud.SPACE[name];return (x+dx*r,y+dy*r,z+dz*r)


class Positions(unittest.TestCase):
    def test_reads_only_the_games_own_line(self):
        self.assertEqual(hud.parse(COPIED.format(-18930539.54,-2610158.765,0)),(-18930539.54,-2610158.765,0.0))
        for other in ('','hello',None,'Coordinates: x:1 y:2','x'*500,'say Coordinates: x:1 y:2 z:3 now'):self.assertIsNone(hud.parse(other))

    def test_figures_are_in_meters(self):
        # The game's own line for Hurston's middle.
        self.assertEqual(hud.nearest(hud.parse('Coordinates: x:12850457093 y:0 z:0')),('Hurston',0.0))

    def test_spot_turns_with_its_body_and_comes_back(self):
        pos=beside('Daymar',0.6,0.8);spot=hud.spot(pos,1000)
        self.assertEqual(spot['body'],'Daymar')
        for a,b in zip(hud.place(spot,1000),pos):self.assertAlmostEqual(a,b,delta=1)
        half=1.24*3600   # half of Daymar's day: the same ground is on the far side
        self.assertAlmostEqual(hud.place(spot,1000+half)[0],beside('Daymar',-0.6)[0],delta=2000)

    def test_course_over_the_ground(self):
        here=hud.spot(beside('Daymar',dy=1.0),0);north=hud.spot(beside('Daymar',dz=1.0),0)
        meters,bearing=hud.course(here,north,0)
        self.assertAlmostEqual(meters,math.pi/2*295000,delta=5);self.assertAlmostEqual(bearing,0,places=3)
        east=hud.spot(beside('Daymar',dx=-1.0),0)
        self.assertAlmostEqual(hud.course(here,east,0)[1],90,places=3)

    def test_space_and_names(self):
        spot=hud.spot((0.0,5e9,0.0),0);self.assertEqual(spot['body'],'')
        self.assertIsNone(hud.course(spot,spot,0)[1])
        self.assertEqual(hud.nearest(beside('Yela',dx=2.0))[0],'Yela')
        self.assertEqual(hud.named(('Stanton','Crusader','Daymar')),'Daymar');self.assertIsNone(hud.named(None))


class Markers(unittest.TestCase):
    def test_save_replace_and_refuse_bad_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            file=hud.path(folder);where=hud.spot(beside('Yela',1.0),0)
            rows=hud.add([],'  Wreck\n site ',where);rows=hud.add(rows,'wreck site',where);self.assertEqual([r['name'] for r in rows],['wreck site'])
            hud.save(file,rows);self.assertEqual(hud.load(file),rows)
            hud.save(file,rows+[{'name':'x','body':'Nowhere','x':1,'y':1,'z':1},{'name':'y','body':'','x':'1','y':1,'z':1}])
            self.assertEqual(hud.load(file),rows)
            with self.assertRaises(ValueError):hud.add([{'name':str(i),**where} for i in range(hud.MAX)],'new',where)


class Words(unittest.TestCase):
    def test_missile_light(self):
        self.assertEqual(hud.missile({'warning_missile':'ANNUNCIATOR_STATE_MAJOR_FLASHING'}),'major')
        self.assertEqual(hud.missile({'warning_missile':'ANNUNCIATOR_STATE_MINOR_ON'}),'minor')
        self.assertIsNone(hud.missile({'warning_missile':'ANNUNCIATOR_STATE_NOMINAL'}));self.assertIsNone(hud.missile({}))

    def test_contracts(self):
        values={'contract_title':'Clear the nest','contract_done':1,'contract_total':3,'contract_ends_ms':600_000}
        rows=hud.contracts(values,[{'name':'Clear the nest'},{'name':'Haul'}],now=0)
        self.assertEqual(rows,[('Clear the nest','1/3 done  ·  10 min left'),('Haul','open')])
        self.assertEqual(hud.contracts({},[]),[])


@unittest.skipUnless(find_spec('PySide6'),'PySide6 is not installed')
class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def build(self,folder,values):
        from sc_copilot.hud_qt import HudWindow
        from sc_copilot.live_telemetry import LiveState
        self.now=100.0;state=LiveState();state.update(values,self.now);self.copied=['nothing']
        class Flat:
            def ready(self,_):return False
        window=HudWindow(lambda:state,data=Path(folder),clock=lambda:self.now,hologram=Flat(),clipboard=lambda:self.copied[0])
        window.tick();return window,state

    def test_pages_follow_and_draw(self):
        with tempfile.TemporaryDirectory() as folder:
            window,state=self.build(folder,{'actor_locomotion':'ACTOR_LOCOMOTION_STATE_ON_FOOT','actor_health_current':40,'actor_health_max':100})
            self.assertEqual(window.page(),'foot');self.assertFalse(window.grab().isNull())
            ship={'ship_class':'AEGS_Gladius','speed_raw':200,'hull_pct':80,'shield_pct':50,'decoy_amount':12}
            for self.now in (101.0,104.0,108.0):state.update(ship,self.now)   # the scene changes once it holds
            window.tick();self.assertEqual(window.page(),'flight');self.assertFalse(window.grab().isNull())
            window.show_page('map');window.tick();self.assertEqual(window.page(),'map')
            state.update({**ship,'warning_missile':'ANNUNCIATOR_STATE_MAJOR_ON'},self.now);window.tick();self.assertEqual(window.page(),'flight')
            self.assertFalse(window.grab().isNull())

    def test_marking_reads_the_clipboard_only_when_pressed(self):
        with tempfile.TemporaryDirectory() as folder:
            window,_=self.build(folder,{});page=window.pages['map'];window.show_page('map')
            page.mark();self.assertEqual(page.chart.markers,[])
            self.copied[0]=COPIED.format(*beside('Daymar',dy=1.0));page.name.setText('Camp');page.mark()
            self.assertEqual([m['name'] for m in hud.load(hud.path(folder))],['Camp']);self.assertEqual(page.list.count(),1)
            for i in range(page.view.count()):
                page.view.setCurrentIndex(i);self.assertFalse(page.chart.grab().isNull())
            page.list.setCurrentRow(0);page.remove();self.assertEqual(hud.load(hud.path(folder)),[])


if __name__=='__main__':unittest.main()
