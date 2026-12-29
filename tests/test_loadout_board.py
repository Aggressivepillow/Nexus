import json,os,tempfile,unittest
from importlib.util import find_spec
from pathlib import Path
from sc_copilot import loadout_board as board
from sc_copilot.core import Knowledge

V='4.0.0-LIVE.1'


def part(uid,name,kind,size,version=V,**more):
    return {'uuid':uid,'name':name,'class_name':'TEST_'+uid,'type':kind,'size':size,'version':version,**more}


def gun(uid,name,dps,size=2,**more):
    return part(uid,name,'WeaponGun',size,vehicle_weapon={'damage':{'burst':dps,'sustained_60s':dps/2,'alpha_total':dps/10},'range':1000},**more)


def port(name,kind,size,equipped=None,editable=True,**more):
    fitted={k:equipped[k] for k in ('uuid','name','type','size')} if equipped else None
    return {'name':name,'editable':editable,'sizes':{'min':size,'max':size},'compatible_types':[{'type':kind,'sub_types':[]}],
            'equipped_item':fitted,**more}


SMALL=gun('g1','Small Repeater',100)
BIG=gun('g2','Big Cannon',300)
TAGGED=gun('g3','Only For Others',900,required_tags=['OTHER_Ship'])
HUGE=gun('g4','Too Big',900,size=4)
DRIVE=part('q1','Slow Drive','QuantumDrive',1,sub_type='UNDEFINED',quantum_drive={'quantum_fuel_requirement':.04,'standard_jump':{'drive_speed':100000,'spool_up_time':5}})
FAST=part('q2','Thirsty Drive','QuantumDrive',1,quantum_drive={'quantum_fuel_requirement':.08,'standard_jump':{'drive_speed':200000,'spool_up_time':4}})
NOFIGURE=part('s2','Mystery Shield','Shield',1)
SHIELD=part('s1','Plain Shield','Shield',1,shield={'max_health':1000,'regen_rate':100})
MOUNT=part('m1','Test Gimbal','Turret',3,ports=[{'name':'gun','editable':True,'sizes':{'min':2,'max':2},'compatible_types':[{'type':'WeaponGun'}]}])


def ship(version=V,**more):
    drive=port('hardpoint_quantum_drive','QuantumDrive',1,DRIVE)
    drive['compatible_types']=[{'type':'QuantumDrive','sub_types':['QDrive']}]
    mount=port('hardpoint_gun_nose','Turret',3,MOUNT,ports=[port('gun','WeaponGun',2,SMALL)])
    turret=port('hardpoint_turret_top','TurretBase',5,editable=False,ports=[port('hardpoint_class_2','WeaponGun',2,SMALL)])
    return {'uuid':'ship1','name':'Testbird','class_name':'TEST_Bird','version':version,'health':5000,'quantum':{'quantum_range':8e9},
            'ports':[mount,turret,port('hardpoint_shield_generator','Shield',1,SHIELD),drive],**more}


def records(**more):
    return {'ships':[ship()],'items_WeaponGun':[SMALL,BIG,TAGGED,HUGE],'items_Turret':[MOUNT],'items_Shield':[SHIELD,NOFIGURE],
            'items_QuantumDrive':[DRIVE,FAST],**more}


def base(folder,data):
    kb=Knowledge(Path(folder)/'kb.sqlite3');path=Path(folder)/'sc_absolute_complete_kb.json'
    path.write_text(json.dumps(data),'utf-8');kb.ingest(path);return kb


def figures(cards):
    return {line['name']:line for _,lines in cards for line in lines}


class Board(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        self.kb=base(self.folder.name,records())
        self.parts=board.Parts(self.kb);self.ship=board.fleet(self.kb)['Testbird']

    def slot(self,found,path):
        return next(s for s in found if s['path']==path)

    def test_hardpoints_are_grouped_and_labelled(self):
        found=board.slots(self.parts,self.ship)
        self.assertEqual([(s['group'],s['label'],s['name']) for s in found],[
            ('Weapons','Gun nose','Test Gimbal'),('Weapons','Gun','Small Repeater'),('Turrets','Turret top',''),('Turrets','Gun','Small Repeater'),
            ('Shields','Shield generator','Plain Shield'),('Quantum drive','Quantum drive','Slow Drive')])
        # the turret itself is fixed, the gun in it can still be swapped
        self.assertEqual([self.slot(found,p)['editable'] for p in ('hardpoint_turret_top','hardpoint_turret_top/hardpoint_class_2')],[False,True])

    def test_only_parts_that_fit_are_offered(self):
        found=board.slots(self.parts,self.ship)
        names=lambda path:[r['name'] for r in board.choices(self.parts,self.slot(found,path)['port'],self.ship)]
        self.assertEqual(names('hardpoint_gun_nose/gun'),['Big Cannon','Small Repeater'])
        self.assertEqual(names('hardpoint_quantum_drive'),['Thirsty Drive','Slow Drive'])   # fastest first

    def test_figures_follow_the_chosen_parts(self):
        stock=board.slots(self.parts,self.ship)
        fitted=board.slots(self.parts,self.ship,{'hardpoint_gun_nose/gun':'g2','hardpoint_quantum_drive':'q2','hardpoint_shield_generator':'s2'})
        seen=figures(board.sheet(self.ship,stock,fitted))
        self.assertEqual((seen['Pilot damage per second']['value'],seen['Pilot damage per second']['was'],seen['Pilot damage per second']['good']),('300','100',True))
        self.assertEqual((seen['Turret damage per second']['value'],seen['Turret damage per second']['was']),('100',''))
        self.assertEqual((seen['Quantum range (million km)']['value'],seen['Quantum range (million km)']['was']),('4','8'))
        self.assertEqual(seen['Shield HP, all generators']['value'],'—')   # no figure is not the same as zero
        self.assertIn('no figure',seen['Shield HP, all generators']['note'])

    def test_an_empty_hardpoint_and_a_part_that_does_not_fit(self):
        fitted=board.slots(self.parts,self.ship,{'hardpoint_gun_nose/gun':'','hardpoint_turret_top/hardpoint_class_2':'g4'})
        self.assertEqual(self.slot(fitted,'hardpoint_gun_nose/gun')['name'],'')
        self.assertEqual(self.slot(fitted,'hardpoint_turret_top/hardpoint_class_2')['name'],'Small Repeater')

    def test_a_removed_mount_takes_its_guns_along(self):
        fitted=board.slots(self.parts,self.ship,{'hardpoint_gun_nose':''})
        self.assertNotIn('hardpoint_gun_nose/gun',[s['path'] for s in fitted])

    def test_newer_figures_win_and_older_ones_are_said(self):
        new='5.0.0-LIVE.2'
        kb=base(self.folder.name,records(ships=[ship(),{**ship(new),'stats_file':True,'health':None,'older':{'version':V,'health':5000}}],
                                        items_WeaponGun=[SMALL,{**gun('g1','Small Repeater',150),'version':new,'stats_file':True},BIG]))
        parts=board.Parts(kb);found=board.fleet(kb)['Testbird'];fitted=board.slots(parts,found)
        self.assertEqual(board.at(self.slot(fitted,'hardpoint_gun_nose/gun')['part'],'vehicle_weapon','damage','burst'),150)
        self.assertIn('older figures',board.note(found,fitted))
        self.assertIn('4.0.0',figures(board.sheet(found,fitted,fitted))['Hull HP']['note'])

    def test_shopping_list_prices_what_was_changed(self):
        def sold(row,price,shop):
            return {**row,'uex_prices':{'purchase':[{'price_buy':price,'terminal_name':shop,'starmap_location':{'star_system_name':'Stanton'},
                                                     'game_version':'4.0.0','date_modified':'2026-12-01T00:00:00'}]}}
        parts=base(self.folder.name,records(items_WeaponGun=[SMALL,sold(BIG,500,'Gun Shop')]));ships=board.fleet(parts)['Testbird'];parts=board.Parts(parts)
        picks={'hardpoint_gun_nose/gun':'g2','hardpoint_turret_top/hardpoint_class_2':'g2','hardpoint_quantum_drive':'q2','hardpoint_shield_generator':''}
        found=board.shopping(board.slots(parts,ships,picks))
        self.assertEqual((found['total'],found['parts'],found['unpriced']),(1000,3,[('Thirsty Drive',1)]))
        self.assertEqual([line for line in board.shopping_lines(found)],[
            ('Gun Shop (Stanton)',''),('','2 x Big Cannon, 500 aUEC each'),('No shop price recorded',''),('','Thirsty Drive'),
            ('','Total 1,000 aUEC for the parts with a price')])
        self.assertIn('patch 4.0.0',found['source'])
        self.assertEqual(board.shopping_lines(board.shopping(board.slots(parts,ships))),[])

    def test_saved_loadouts(self):
        data={'last':'Testbird','ships':{'Testbird':{'hardpoint_gun_nose':''}}}
        board.write(self.folder.name,data);self.assertEqual(board.read(self.folder.name),data)
        (Path(self.folder.name)/board.SHIPS_FILE).write_text('not json','utf-8')
        self.assertEqual(board.read(self.folder.name),{'last':'','ships':{}})


@unittest.skipUnless(find_spec('PySide6'),'PySide6 unavailable')
class Page(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        self.app=QApplication.instance() or QApplication([])
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        self.private=False
        class Box:
            def isChecked(_):return self.private
        class Owner:
            kb=base(self.folder.name,records());private_conversation=Box()
        self.owner=Owner()

    def page(self):
        from sc_copilot.loadout_board_qt import LoadoutPage
        page=LoadoutPage(self.owner,self.folder.name);self.addCleanup(page.deleteLater);page.refresh();return page

    def pick(self,page,path,ident):
        box=page.combos[path];box.setCurrentIndex(box.findData(ident));box.activated.emit(box.currentIndex());self.app.processEvents()

    def test_hangar_reuses_saved_build_and_undo_respects_private_mode(self):
        from sc_copilot.hangar_qt import Fit
        page=Fit(self.owner,self.folder.name);self.addCleanup(page.deleteLater);page.refresh()
        key='hardpoint_gun_nose/gun'
        self.pick(page,key,'g2')
        self.assertEqual(board.read(self.folder.name)['ships']['Testbird'][key],'g2')
        page.group.setCurrentText('Changed only')
        self.assertEqual(list(page.combos),[key])
        page.undo.click()
        self.assertFalse(board.read(self.folder.name)['ships'])
        page.group.setCurrentIndex(0);self.private=True
        self.pick(page,key,'g2')
        self.assertFalse(board.read(self.folder.name)['ships'])

    def test_shopping_list_appears_once_something_changes_and_copies(self):
        from PySide6.QtWidgets import QApplication,QLabel,QPushButton
        page=self.page()
        shown=lambda:[w.text() for w in page.right.widget().findChildren(QLabel)]
        copy=lambda:[b for b in page.right.widget().findChildren(QPushButton) if b.text()=='Copy list']
        self.assertNotIn('Shopping list',shown());self.assertEqual(copy(),[])
        self.pick(page,'hardpoint_gun_nose/gun','g2')
        self.assertIn('Shopping list',shown())
        copy()[0].click()
        self.assertEqual(QApplication.clipboard().text(),'Shopping list for the Testbird\nNo shop price recorded\n  Big Cannon')

    def test_a_choice_is_kept_and_can_be_undone(self):
        page=self.page();self.assertFalse(page.reset.isEnabled())
        self.pick(page,'hardpoint_gun_nose/gun','g2')
        self.assertEqual(board.read(self.folder.name)['ships']['Testbird'],{'hardpoint_gun_nose/gun':'g2'})
        self.assertEqual(self.page().combos['hardpoint_gun_nose/gun'].currentData(),'g2')
        page.reset.click();self.assertEqual(board.read(self.folder.name)['ships'],{})

    def test_private_mode_saves_nothing(self):
        self.private=True;page=self.page();self.pick(page,'hardpoint_gun_nose/gun','g2')
        self.assertFalse((Path(self.folder.name)/board.SHIPS_FILE).exists())
        self.assertEqual(page.combos['hardpoint_gun_nose/gun'].currentData(),'g2')

    def test_no_records(self):
        self.owner.kb=Knowledge(Path(self.folder.name)/'empty.sqlite3')
        self.assertIn('No ship records',self.page().about.text())
