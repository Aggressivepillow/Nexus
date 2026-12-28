import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot import keybinds as kb

EXPORT=b'''<?xml version="1.0"?>
<ActionMaps version="1" optionsVersion="2" rebindVersion="2" profileName="mine">
 <CustomisationUIHeader label="mine" description="" image=""><devices><keyboard instance="1"/><mouse instance="1"/></devices></CustomisationUIHeader>
 <actionmap name="spaceship_general">
  <action name="v_flightready"><rebind input="kb1_r"/></action>
  <action name="v_self_destruct"><rebind input="kb1_lalt+backspace" activationMode="delayed_press"/></action>
 </actionmap>
 <actionmap name="spaceship_movement">
  <action name="v_ifcs_toggle_vector_decoupling"><rebind input="kb1_lalt+c"/><rebind input="js1_button5"/></action>
  <action name="v_strafe_up"><rebind input="kb1_ "/></action>
 </actionmap>
 <actionmap name="spaceship_mining"><action name="v_toggle_mining_mode"><rebind input="kb1_m" multiTap="2"/></action></actionmap>
 <actionmap name="player"><action name="crouch"><rebind input="kb1_lctrl"/></action></actionmap>
 <actionmap name="bad name!"><action name="x"><rebind input="kb1_x"/></action></actionmap>
 <actionmap name="lights_controller"><action name="v_lights"><rebind input="kb1_np_5"/><rebind input="bogus"/></action></actionmap>
</ActionMaps>'''

DEFAULTS=b'''<profile version="1">
 <actionmap name="spaceship_general">
  <action name="v_flightready" activationMode="press" keyboard="r" UILabel="@ui_CIFlightReady"/>
  <action name="v_toggle_landing_system" keyboard="n" UILabel="@ui_CILandingSystem"/>
 </actionmap>
 <actionmap name="spaceship_movement">
  <action name="v_strafe_up" keyboard="space"><joystick input="button2"/></action>
 </actionmap>
</profile>'''


class Parse(unittest.TestCase):
    def test_rebinds_validated_and_grouped(self):
        b=kb.parse_rebinds(EXPORT)
        self.assertEqual(b[('spaceship_general','v_self_destruct')]['kb1'],('lalt+backspace','hold'))
        self.assertEqual(b[('spaceship_movement','v_ifcs_toggle_vector_decoupling')]['js1'],('button5',''))
        self.assertEqual(b[('spaceship_movement','v_strafe_up')]['kb1'],('',''))   # explicitly cleared
        self.assertEqual(b[('spaceship_mining','v_toggle_mining_mode')]['kb1'],('m','double tap'))
        self.assertNotIn(('bad name!','x'),b)
        self.assertEqual(list(b[('lights_controller','v_lights')]),['kb1'])

    def test_refuses_dtd_binary_and_oversize(self):
        with self.assertRaisesRegex(ValueError,'DTD'):kb.parse_rebinds(b'<!DOCTYPE x [<!ENTITY a "b">]><ActionMaps/>')
        with self.assertRaisesRegex(ValueError,'binary'):kb.parse_rebinds(b'CryXmlB\x00\x00')
        with self.assertRaisesRegex(ValueError,'8 MB'):kb.parse_rebinds(b' '*(kb.MAX_XML+1))
        with self.assertRaises(ValueError):kb.parse_rebinds('<a/>')

    def test_action_cap(self):
        many=b'<ActionMaps><actionmap name="spaceship_general">'+b''.join(b'<action name="a%d"/>'%i for i in range(kb.MAX_ACTIONS+1))+b'</actionmap></ActionMaps>'
        with self.assertRaisesRegex(ValueError,'too many'):kb.parse_rebinds(many)

    def test_defaults_merge_and_clear(self):
        d,labels=kb.parse_defaults(DEFAULTS)
        self.assertEqual(d[('spaceship_movement','v_strafe_up')],{'kb1':('space',''),'js1':('button2','')})
        self.assertEqual(labels[('spaceship_general','v_flightready')],'ui_CIFlightReady')
        merged=kb.merge(d,kb.parse_rebinds(EXPORT))
        self.assertEqual(merged[('spaceship_movement','v_strafe_up')]['kb1'],('',''))   # rebind cleared the default
        self.assertEqual(merged[('spaceship_movement','v_strafe_up')]['js1'],('button2',''))
        self.assertEqual(merged[('spaceship_general','v_toggle_landing_system')]['kb1'],('n',''))

    def test_labels_from_global_ini(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini=Path(tmp)/'global.ini';ini.write_text('\ufeffui_CIFlightReady=Flight Ready\nother=x\nui_cilandingsystem=Landing \x07Gear\n',encoding='utf-8')
            self.assertEqual(kb.load_labels(ini,{'ui_CIFlightReady','ui_CILandingSystem'}),{'ui_ciflightready':'Flight Ready','ui_cilandingsystem':'Landing Gear'})
            self.assertEqual(kb.load_labels(Path(tmp)/'missing.ini',{'a'}),{})


class Format(unittest.TestCase):
    def test_inputs(self):
        self.assertEqual(kb.input_label('kb1','lalt+n','double tap'),'Left Alt + N (double tap)')
        self.assertEqual(kb.input_label('js2','button12'),'Joystick 2: button 12')
        self.assertEqual(kb.input_label('mo1','mouse4'),'Mouse 4')
        self.assertEqual(kb.input_label('kb1','np_5'),'Numpad 5')
        self.assertEqual(kb.input_label('kb1','f11'),'F11')
        self.assertEqual(kb.input_label('gp1','shoulderl'),'Gamepad: shoulderl')
        self.assertEqual(kb.input_label('kb1',''),'cleared')

    def test_action_names(self):
        self.assertEqual(kb.action_label('v_ifcs_toggle_vector_decoupling'),'Toggle vector decoupling')
        self.assertEqual(kb.action_label('v_toggle_qdrive_engagement'),'Toggle quantum drive engagement')
        self.assertEqual(kb.action_label('x',{('m','x'):'Nice'},('m','x')),'Nice')

    def test_roles(self):
        self.assertEqual(kb.ship_roles('MISC Prospector'),{'mining'})
        self.assertEqual(kb.ship_roles('Drake Vulture'),{'salvage'})
        self.assertEqual(kb.ship_roles('Aegis Gladius'),set())
        self.assertEqual(kb.ship_roles('Foo',{'foci':['Light Mining']}),{'mining'})


class Render(unittest.TestCase):
    def test_sections_hide_other_roles_and_on_foot(self):
        groups,hidden=kb.sections(kb.parse_rebinds(EXPORT),'Aegis Gladius',set())
        titles=[t for t,_ in groups]
        self.assertEqual(titles,['Ship systems','Flight movement','Lights'])
        self.assertEqual(hidden,['Mining'])
        rows=dict(groups[1][1])
        self.assertEqual(rows['Toggle vector decoupling'],['Joystick 1: button 5','Left Alt + C'])
        self.assertNotIn('Strafe up',rows)   # cleared binding is not shown
        groups,hidden=kb.sections(kb.parse_rebinds(EXPORT),'MISC Prospector',{'mining'})
        self.assertIn('Mining',[t for t,_ in groups]);self.assertEqual(hidden,[])
        groups,hidden=kb.sections(kb.parse_rebinds(EXPORT),'')   # unknown ship: show everything
        self.assertIn('Mining',[t for t,_ in groups])

    def test_text_and_html(self):
        s=kb.sheet(kb.parse_rebinds(EXPORT),'Aegis Gladius',set(),source='layout_mine_exported.xml',manual=(('Lights','<L>'),))
        text=kb.render(s)
        self.assertIn('Ship controls - Aegis Gladius (layout_mine_exported.xml)',text)
        self.assertIn('  Flightready: R',text);self.assertIn('Self destruct: Left Alt + Backspace (hold)',text)
        self.assertIn('Shows your rebinds only',text);self.assertIn('Hidden for this ship: Mining.',text)
        self.assertIn('YOUR NOTES',text)
        page=kb.render_html(s,2)
        self.assertIn('&lt;L&gt;',page);self.assertNotIn('<L>',page);self.assertEqual(page.count('<h3>'),4)
        self.assertIn('No ship bindings found',kb.render(kb.sheet({})))
        self.assertIn('No ship bindings found',kb.render_html(kb.sheet({}),9))


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.live=Path(self.tmp.name)/'LIVE';self.data=Path(self.tmp.name)/'data'
        self.maps=self.live/'USER'/'Client'/'0'/'Controls'/'Mappings';self.maps.mkdir(parents=True)
        kb._CACHE.clear()

    def test_countermeasure_hint_never_guesses_another_control(self):
        path=self.maps/'layout_defense.xml'
        path.write_text('<ActionMaps><actionmap name="spaceship_defensive">'
                        '<action name="v_weapon_countermeasure_noise_launch"><rebind input="kb1_x"/></action>'
                        '<action name="v_weapon_countermeasure_decoy_launch_panic"><rebind input="kb1_y"/></action>'
                        '</actionmap></ActionMaps>')
        kb.set_option(self.data,'file',str(path))
        self.assertIn('binding is X.',kb.launch_hint(self.data,'noise'))
        self.assertIn('Keybindings',kb.launch_hint(self.data,'decoy'))
        self.assertIn('Keybindings',kb.launch_hint(self.data,'either'))

    def test_finds_newest_source_case_insensitively(self):
        old=self.maps/'layout_old_exported.xml';old.write_bytes(EXPORT)
        new=self.maps/'layout_new_exported.XML';new.write_bytes(EXPORT.replace(b'kb1_r"',b'kb1_t"'))
        os.utime(old,(time.time()-100,time.time()-100))
        (self.maps/'notes.txt').write_text('x')
        active=self.live/'USER'/'Client'/'0'/'Profiles'/'default';active.mkdir(parents=True);(active/'actionmaps.xml').write_bytes(EXPORT)
        os.utime(active/'actionmaps.xml',(time.time()-50,time.time()-50))
        self.assertEqual([p.name for p in kb.find_sources(self.live)],['layout_new_exported.XML','actionmaps.xml','layout_old_exported.xml'])
        self.assertEqual(kb.find_sources(None),[]);self.assertEqual(kb.find_sources(Path(self.tmp.name)/'nope'),[])
        s=kb.build(self.data,'Aegis Gladius',live=self.live)
        self.assertEqual(s.source,'layout_new_exported.XML');self.assertIn('Flightready: T',kb.render(s))
        self.assertNotIn(self.tmp.name,kb.render(s))   # never shows full paths

    def test_chosen_file_defaults_labels_and_bad_files(self):
        (self.maps/'layout_a_exported.xml').write_bytes(EXPORT)
        chosen=Path(self.tmp.name)/'mine.xml';chosen.write_bytes(EXPORT.replace(b'kb1_r"',b'kb1_y"'))
        defaults=Path(self.tmp.name)/'defaultProfile.xml';defaults.write_bytes(DEFAULTS)
        ini=self.live/'data'/'Localization'/'english';ini.mkdir(parents=True);(ini/'global.ini').write_text('ui_CILandingSystem=Landing Gear\n',encoding='utf-8')
        kb.set_option(self.data,'file',chosen);kb.set_option(self.data,'defaults',defaults)
        text=kb.render(kb.build(self.data,'',live=self.live))
        self.assertIn('(mine.xml)',text);self.assertIn('Landing Gear: N',text);self.assertNotIn('Shows your rebinds only',text)
        self.assertIn('Flightready: Y',text)   # label key not in global.ini -> readable id
        with self.assertRaises(ValueError):kb.set_option(self.data,'file',ini/'global.ini')
        with self.assertRaises(ValueError):kb.set_option(self.data,'other','x')
        chosen.write_bytes(b'<!DOCTYPE a><x/>')
        text=kb.render(kb.build(self.data,'',live=self.live))
        self.assertIn('Keybind file not read: Keybind file contains a DTD',text)
        kb.set_option(self.data,'file','');chosen.unlink()
        self.assertEqual(kb.build(self.data,'',live=self.live).source,'layout_a_exported.xml')
        (self.data/kb.STATE_NAME).write_text('[1]');self.assertEqual(kb.load_state(self.data),{})

    def test_cache_rereads_changed_file(self):
        f=self.maps/'layout_a_exported.xml';f.write_bytes(EXPORT)
        self.assertIn('Flightready: R',kb.render(kb.build(self.data,'',live=self.live)))
        f.write_bytes(EXPORT.replace(b'kb1_r"',b'kb1_u"'));os.utime(f,(time.time()+5,time.time()+5))
        self.assertIn('Flightready: U',kb.render(kb.build(self.data,'',live=self.live)))


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        from sc_copilot.core import Knowledge
        self.k=Knowledge(Path(self.tmp.name)/'kb.sqlite3')

    def test_command_uses_declared_ship_and_notes(self):
        from sc_copilot.intelligence import preferences
        from sc_copilot.player_tools import player_records
        preferences(self.k,'ship','MISC Prospector');player_records(self.k,'keybind','Lights','L')
        with patch.object(kb,'game_dir',return_value=None),patch('sc_copilot.core.DATA',Path(self.tmp.name)):
            out=kb.command(self.k,'/keybind-sheet',[])
            self.assertIn('Ship controls - MISC Prospector (no keybind file)',out);self.assertIn('Lights: L',out)
            self.assertIn('Aegis Gladius',kb.command(self.k,'/keybind-sheet',['Aegis Gladius']))
            with self.assertRaises(ValueError):kb.command(self.k,'/keybind-sheet',['a','b'])
        self.assertIsNone(kb.command(self.k,'/other',[]))

    def test_routed_from_chat(self):
        from sc_copilot.gameplay import command
        with patch.object(kb,'game_dir',return_value=None),patch('sc_copilot.core.DATA',Path(self.tmp.name)):
            self.assertIn('Ship controls',command(self.k,'/keybind-sheet'))
        self.assertIn('/keybind-sheet',command(self.k,'/help'))


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'PySide6 not installed')
class Window(unittest.TestCase):
    def test_window_follows_live_ship(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication,QWidget
        from sc_copilot import keybinds_qt
        app=QApplication.instance() or QApplication([])
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        from sc_copilot.core import Knowledge
        class State:
            values={'ship_class':'AEGS_Gladius'}
            def snapshot(self):return 'ok',self.values,True
        host=QWidget();host.kb=Knowledge(Path(tmp.name)/'kb.sqlite3');host.live_state=State()
        with patch.object(keybinds_qt,'DATA',Path(tmp.name)),patch.object(kb,'game_dir',return_value=None):
            w=keybinds_qt.open_sheet(host)
            self.assertIs(keybinds_qt.open_sheet(host),w)
            self.assertIn('AEGS_Gladius (from live telemetry)',w.status.text())
            w.ship.setText('Drake Vulture');w.refresh(True)
            self.assertIn('Drake Vulture (typed here)',w.status.text());self.assertIn('Drake Vulture',w.view.toPlainText())
            w.ship.clear();w.follow.setChecked(False);w.refresh(True)
            self.assertIn('no ship known',w.status.text())
            w.set_option('file',str(Path(tmp.name)/'missing.xml'));self.assertIn('Choose an .xml',w.status.text())
            w.close()
        app.processEvents()


if __name__=='__main__':unittest.main()
