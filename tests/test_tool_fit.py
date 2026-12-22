import json
import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.tool_fit import Catalog,Fits,beam_color,clean,describe,gadget_text,modifier_text,mounts,number,part,resolve

ARBOR={'name':'Arbor MH1 Mining Laser','type':'WeaponMining','size':1,'mining_laser':{'laser_power':{'min':117,'max':2340},
       'optimal_range':60,'maximum_range':180,'extraction_throughput':1850,'module_slots':1,
       'modifier_map':{'resistance':25,'laser_instability':-35,'optimal_charge_window_size':40,'inert_materials':-30}}}
HELIX={'name':'Helix I Mining Laser','type':'WeaponMining','size':1,'mining_laser':{'laser_power':{'min':300,'max':3150},
       'optimal_range':30,'maximum_range':90,'module_slots':2,'modifier_map':{'resistance':-30,'laser_instability':10}}}
SURGE={'name':'Surge Module','type':'MiningModifier','mining_modifier':{'type':'Active','charges':7,'duration':15,'power_modifier':0.5,
       'modifier_map':{'resistance':-15.5,'laser_instability':10}}}
FOCUS={'name':'Focus III Module','type':'MiningModifier','mining_modifier':{'type':'Passive','charges':1,'power_modifier':-0.05,
       'modifier_map':{'optimal_charge_window_size':40}}}
BALER={'name':'Baler Salvage Head','type':'SalvageHead','size':2,'vehicle_weapon':{'range':150}}
CINCH={'name':'Cinch Scraper Module','type':'SalvageModifier','weapon_modifier':{'salvage':{'salvage_speed_multiplier':0.6,'radius_multiplier':1.5,'extraction_efficiency':1}}}
ABRADE={'name':'Abrade Scraper Module','type':'SalvageModifier','weapon_modifier':{'salvage':{'salvage_speed_multiplier':0.15,'radius_multiplier':3.5,'extraction_efficiency':0.9}}}
BOREMAX={'name':'BoreMax','type':'Gadget','classification':'Mining.Gadget','size':2,'mining_modifier':{'type':'Passive','item_type':'Gadget',
         'modifier_map':{'resistance':10,'laser_instability':-70,'cluster_factor':30}}}
OPTIMAX={'name':'OptiMax','type':'Gadget','classification':'Mining.Gadget','mining_modifier':{'type':'Passive','item_type':'Gadget',
         'modifier_map':{'resistance':-25,'optimal_charge_window_size':-30,'cluster_factor':60}}}
PAWN={'name':'Origin White Pawn','type':'Gadget','classification':None}   # The Wiki's Gadget type also holds chess pieces.
DURUS={'name':'Durus Tractor Beam','type':'TractorBeam','size':1,'tractor_beam':{'range':{'max':75,'full_strength_distance':45},'force':{'max':500000}}}

def slot(name,kind,equipped=None):
    return {'name':name,'type':'','compatible_types':[{'type':kind}],'equipped_item':equipped}

PROSPECTOR={'name':'Prospector','class_name':'MISC_Prospector','ports':[
    {'name':'hardpoint_mining_arm','type':'ToolArm','ports':[{'name':'hardpoint_mining_laser','type':'UtilityTurret','ports':[
        {'name':'hardpoint_mining_laser','type':'WeaponMining','sizes':{'min':1,'max':1},'equipped_item':{'name':'Arbor MH1 Mining Laser','type':'WeaponMining'},
         'ports':[slot('BONE_ItemPort_Consumable_1','MiningModifier')]}]}]},
    {'name':'hardpoint_tractor','type':'','compatible_types':[{'type':'TractorBeam'}],'sizes':{'max':1},'equipped_item':DURUS},
    {'name':'hardpoint_shield_generator','type':'Shield','equipped_item':{'name':'Bulwark','type':'Shield'}}]}
VULTURE={'name':'Vulture','class_name':'DRAK_Vulture','ports':[
    {'name':'hardpoint_salvage_arm_'+side,'type':'ToolArm','ports':[{'name':'hardpoint_salvage_laser','type':'SalvageHead','sizes':{'max':2},
      'equipped_item':{'name':'Baler Salvage Head','type':'SalvageHead'},
      'ports':[slot('hardpoint_salvage_subItem01','SalvageModifier',CINCH),slot('hardpoint_salvage_subItem02','SalvageModifier',ABRADE)]}]}
    for side in ('left','right')]}


def knowledge(root):
    kb=Knowledge(Path(root)/'kb.sqlite')
    with kb.connect() as db:
        for row in (PROSPECTOR,VULTURE):db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships',row['name'],json.dumps(row),'fixture','v1'))
        for row in (ARBOR,HELIX,SURGE,FOCUS,BALER,CINCH,ABRADE,DURUS,BOREMAX,OPTIMAX,PAWN,{'name':'BoreMax','type':'Gadget'},{'name':'Arbor MH1 Mining Laser','type':'WeaponMining'}):
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('items_'+row['type'],row['name'],json.dumps(row),'fixture','v1'))
        db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('items_WeaponMining','bad','not json','fixture','v1'))
    return kb


class PartTests(unittest.TestCase):
    def test_parts(self):
        laser=part('WeaponMining',ARBOR)
        self.assertEqual((laser.stats['power_max'],laser.stats['optimal_range'],laser.stats['slots'],laser.modifiers['resistance']),(2340,60,1,25))
        surge=part('MiningModifier',SURGE);self.assertTrue(surge.active);self.assertEqual((surge.stats['charges'],surge.stats['power_modifier']),(7,0.5))
        focus=part('MiningModifier',FOCUS);self.assertFalse(focus.active);self.assertNotIn('charges',focus.stats)
        self.assertEqual(part('SalvageHead',BALER).stats,{'range':150})
        self.assertEqual(part('SalvageModifier',ABRADE).stats,{'speed':0.15,'radius':3.5,'efficiency':0.9})
        self.assertEqual(part('TractorBeam',DURUS).stats,{'range':75,'full_strength':45,'force_max':500000})
        self.assertIsNone(part('Shield',{'name':'x'}));self.assertIsNone(part('WeaponMining',{'name':'bad\x07'}))
        self.assertEqual(part('MiningModifier',{'name':'Odd','mining_modifier':{'modifier_map':[]}}).modifiers,{})
        self.assertEqual(part('MiningModifier',{'name':'Pct','mining_modifier':{'modifier_map':{'resistance':'+15%','x y':3,'shatter_damage':float('nan')}}}).modifiers,{'resistance':15.0})
        self.assertIsNone(number('abc'));self.assertEqual(number(' -3% '),-3.0)

    def test_mounts(self):
        found=mounts(PROSPECTOR)
        self.assertEqual([(m.kind,m.size,len(m.slots)) for m in found],[('WeaponMining',1,1),('TractorBeam',1,0)])
        self.assertEqual(found[0].path,'hardpoint_mining_arm/hardpoint_mining_laser/hardpoint_mining_laser')
        self.assertEqual([m.label for m in mounts(VULTURE)],['Salvage head (left)','Salvage head (right)'])
        self.assertEqual(mounts(None),[]);self.assertEqual(mounts({'ports':'x'}),[])

    def test_text_helpers(self):
        self.assertEqual(modifier_text('resistance',-15.5),'Resistance -15.5%');self.assertEqual(modifier_text('new_thing',3),'New thing +3%')
        self.assertEqual(beam_color('Arbor MH1 Mining Laser'),beam_color('Arbor MH1 Mining Laser'))
        self.assertNotEqual(beam_color('Arbor MH1 Mining Laser'),beam_color('Helix I Mining Laser'));self.assertEqual(len(beam_color(None)),3)


class ResolveTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory();self.kb=knowledge(self.dir.name);self.catalog=Catalog(self.kb)
    def tearDown(self):self.dir.cleanup()

    def test_stock(self):
        fitted=resolve(self.catalog,PROSPECTOR)
        laser,tractor=fitted
        self.assertEqual((laser.source,laser.tool.name,laser.tool.stats['power_max'],laser.modules),('stock','Arbor MH1 Mining Laser',2340,(None,)))
        self.assertEqual(tractor.tool.stats['range'],75)
        salvage=resolve(self.catalog,VULTURE)[0]
        self.assertEqual([m.name for m in salvage.modules],['Cinch Scraper Module','Abrade Scraper Module'])
        self.assertEqual(salvage.combined(),{'modifiers':{}})   # Scraper modes are never combined.
        self.assertIn('  module: Cinch Scraper Module',describe([salvage]))

    def test_yours_and_game(self):
        path=mounts(PROSPECTOR)[0].path
        laser=resolve(self.catalog,PROSPECTOR,{path:{'item':'Helix I Mining Laser','modules':['Surge Module']}})[0]
        self.assertEqual((laser.source,laser.tool.name,laser.modules[0].name),('yours','Helix I Mining Laser','Surge Module'))
        combo=laser.combined();self.assertEqual(combo['power_max'],4725);self.assertEqual(combo['modifiers'],{'resistance':-45.5,'laser_instability':20})
        mods_only=resolve(self.catalog,PROSPECTOR,{path:{'modules':['Focus III Module']}})[0]
        self.assertEqual((mods_only.source,mods_only.tool.name,mods_only.modules[0].name),('yours','Arbor MH1 Mining Laser','Focus III Module'))
        emptied=resolve(self.catalog,VULTURE,{'hardpoint_salvage_arm_left/hardpoint_salvage_laser':{'modules':[None,'Cinch Scraper Module']}})[0]
        self.assertEqual([m and m.name for m in emptied.modules],[None,'Cinch Scraper Module'])
        game=resolve(self.catalog,PROSPECTOR,{path:{'item':'Helix I Mining Laser'}},('CF-117 Bulldog Repeater','Arbor MH1 Mining Laser'))[0]
        self.assertEqual((game.source,game.tool.name),('game','Arbor MH1 Mining Laser'))
        unknown=resolve(self.catalog,PROSPECTOR,{path:{'item':'Nope Laser'}})[0];self.assertEqual(unknown.source,'stock')
        self.assertEqual(Catalog(None).items('WeaponMining'),[]);self.assertIsNone(self.catalog.find('WeaponMining',''))
        self.assertIn('Helix I Mining Laser',self.catalog.choices('WeaponMining',1));self.assertEqual(self.catalog.choices('WeaponMining',3),['Arbor MH1 Mining Laser'])

    def test_fits_store(self):
        path=os.path.join(self.dir.name,'sub','tool_fits.json');fits=Fits(path)
        self.assertEqual(fits.get('MISC_Prospector'),{})
        fits.set('MISC_Prospector',{'a/b':{'item':'Helix I Mining Laser','modules':['Surge Module',None,'bad\x07']}})
        again=Fits(path);self.assertEqual(again.get('MISC_Prospector'),{'a/b':{'item':'Helix I Mining Laser','modules':['Surge Module',None,None]}})
        fits.set('MISC_Prospector',{});self.assertEqual(Fits(path).get('MISC_Prospector'),{})
        with self.assertRaises(ValueError):fits.set('bad class!',{})
        self.assertEqual(clean({'X':{'p q':{'item':'Y'}},'Y':'no',3:{}}),{})
        with open(path,'w') as f:f.write('{broken')
        self.assertEqual(Fits(path).data,{})
        self.assertEqual(Fits(os.path.join(self.dir.name,'missing.json')).get(None),{})


@unittest.skipUnless(find_spec('PySide6'),'PySide6 not installed')
class GadgetTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory();self.kb=knowledge(self.dir.name);self.catalog=Catalog(self.kb)
    def tearDown(self):self.dir.cleanup()

    def test_catalog_lists_only_mining_gadgets(self):
        gadgets=self.catalog.gadgets()
        self.assertEqual([g.name for g in gadgets],['BoreMax','OptiMax'])   # chess piece dropped, thin duplicate merged
        self.assertEqual(gadgets[0].modifiers,{'resistance':10,'laser_instability':-70,'cluster_factor':30})
        self.assertIsNone(part('Gadget',PAWN));self.assertEqual(Catalog(None).gadgets(),[])
        self.assertEqual(gadget_text(gadgets[0]),'BoreMax: Clustering +30%, Instability -70%, Resistance +10%')

    def test_gadget_adds_to_mining_laser_only(self):
        laser,tractor=resolve(self.catalog,PROSPECTOR);bore=self.catalog.gadgets()[0]
        self.assertEqual(laser.combined(bore)['modifiers'],{'resistance':35,'laser_instability':-105,'optimal_charge_window_size':40,'inert_materials':-30,'cluster_factor':30})
        self.assertEqual(laser.combined(bore)['power_max'],laser.combined()['power_max'])   # gadgets do not change laser power
        self.assertNotIn('cluster_factor',laser.combined()['modifiers'])
        self.assertEqual(tractor.combined(bore),tractor.combined())
        self.assertEqual(resolve(self.catalog,VULTURE)[0].combined(bore),{'modifiers':{}})
        self.assertEqual(describe([laser],bore)[-1],'Gadget on the rock: '+gadget_text(bore))


class QtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.dir=tempfile.TemporaryDirectory();self.kb=knowledge(self.dir.name);self.fits=Fits(os.path.join(self.dir.name,'tool_fits.json'))
    def tearDown(self):self.dir.cleanup()

    def window(self,values):
        from sc_copilot.live_displays_qt import LiveDisplaysWindow
        from sc_copilot.live_telemetry import LiveState
        state=LiveState();state.update(values,100.0)
        w=LiveDisplaysWindow(state,clock=lambda:100.5,kb=self.kb,fits=self.fits);w.resize(900,620);return w

    def test_frames_do_not_look_the_ship_up_again(self):
        from unittest.mock import patch
        from sc_copilot.tool_fit_qt import ToolsView
        view=ToolsView(self.kb,self.fits);values={'ship_class':'NOT_Known'}
        with patch('sc_copilot.tool_fit_qt.ship_record',return_value=None) as lookup:
            for _ in range(5):view.refresh(values)
        self.assertEqual(lookup.call_count,1)

    def test_tools_tab_paints_and_follows_activity(self):
        for values in ({'ship_class':'MISC_Prospector','operator_mode':'mining','speed_raw':1.0},
                       {'ship_class':'DRAK_Vulture','operator_mode':'salvage','speed_raw':1.0},
                       {'ship_class':'MISC_Prospector','speed_raw':1.0},{'ship_class':'AEGS_Gladius','speed_raw':1.0},
                       {'speed_raw':1.0,'heading_raw':10.0}):
            w=self.window(values);view=w.tick()
            if values.get('operator_mode'):self.assertEqual(w.tabs.currentIndex(),4)
            w.tabs.setCurrentIndex(4);w.tick();self.assertFalse(w.views['tools'].grab().toImage().isNull())
            w.tabs.setCurrentIndex(0);w.tick();w.views['ship'].grab();w.close()
        w=self.window({'ship_class':'MISC_Prospector','operator_mode':'mining'});w.tick()
        self.assertIsNotNone(w.views['tools'].beam());self.assertEqual(w.views['ship'].beam,None)   # Set on the next frame.
        w.tick();self.assertIsNotNone(w.views['ship'].beam)

    def test_gadget_picker(self):
        w=self.window({'ship_class':'MISC_Prospector','operator_mode':'mining','speed_raw':1.0});w.tick();tools=w.views['tools']
        w.tabs.setCurrentIndex(4);w.tick();tools.grab()
        box=tools.gadget_box;self.assertEqual([box.itemText(i) for i in range(box.count())],['No gadget','BoreMax','OptiMax'])
        self.assertTrue(tools.mining());box.setCurrentIndex(box.findData('OptiMax'));self.assertEqual(tools.gadget.name,'OptiMax')
        self.assertFalse(tools.grab().toImage().isNull())
        tools.refresh({'ship_class':'MISC_Prospector'},force=True);self.assertEqual(tools.gadget.name,'OptiMax')   # pick survives a refresh
        box.setCurrentIndex(0);self.assertIsNone(tools.gadget);w.close()
        w=self.window({'ship_class':'DRAK_Vulture','operator_mode':'salvage','speed_raw':1.0});w.tick();w.tabs.setCurrentIndex(4);w.tick()
        w.views['tools'].grab();self.assertFalse(w.views['tools'].mining());self.assertTrue(w.views['tools'].gadget_box.isHidden());w.close()

    def test_ship_without_tools_and_no_kb(self):
        from sc_copilot.tool_fit_qt import ToolsView,ship_record
        with self.kb.connect() as db:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships','Bare',json.dumps({'name':'Bare','class_name':'X_Bare','ports':[]}),'f','v1'))
        w=self.window({'ship_class':'X_Bare','speed_raw':1.0});w.tabs.setCurrentIndex(4);w.tick();w.views['tools'].grab()
        self.assertIsNone(ship_record(None,'X'));v=ToolsView();self.assertIsNone(v.open_editor())

    def test_fit_dialog_saves(self):
        from sc_copilot.tool_fit_qt import FitDialog,EMPTY
        from sc_copilot.ship_catalog import by_class
        from sc_copilot.tool_fit import Catalog
        ship=by_class(self.kb,'MISC_Prospector');dialog=FitDialog(Catalog(self.kb),ship,self.fits)
        mount,tool,mods=dialog.rows[0]
        tool.setCurrentIndex(tool.findData('Helix I Mining Laser'));mods[0].setCurrentIndex(mods[0].findData('Surge Module'))
        dialog.save();self.assertEqual(self.fits.get('MISC_Prospector')[mount.path],{'item':'Helix I Mining Laser','modules':['Surge Module']})
        again=FitDialog(Catalog(self.kb),ship,self.fits);self.assertEqual(again.rows[0][1].currentData(),'Helix I Mining Laser')
        again.rows[0][2][0].setCurrentIndex(again.rows[0][2][0].findData(EMPTY));again.rows[0][1].setCurrentIndex(0)
        self.assertEqual(again.fit(),{mount.path:{'modules':[None]}})
        vulture=FitDialog(Catalog(self.kb),by_class(self.kb,'DRAK_Vulture'),self.fits);m,_,boxes=vulture.rows[0]
        boxes[1].setCurrentIndex(boxes[1].findData(EMPTY))
        self.assertEqual(vulture.fit(),{m.path:{'modules':['Cinch Scraper Module',None]}})   # Untouched slot keeps stock.

    def test_editor_from_tab(self):
        from unittest import mock
        from PySide6.QtWidgets import QDialog
        w=self.window({'ship_class':'MISC_Prospector','operator_mode':'mining'});w.tick()
        with mock.patch('sc_copilot.tool_fit_qt.FitDialog.exec',return_value=QDialog.DialogCode.Accepted):
            self.assertIsNotNone(w.views['tools'].open_editor())


if __name__=='__main__':
    unittest.main()
