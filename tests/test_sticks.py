import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from sc_copilot import sticks as st, keybinds as kb

R=' VKBsim Gladiator EVO R    {0200231D-0000-0000-0000-504944564944}'
L=' VKBsim Gladiator EVO L SEM   {0205231D-0000-0000-0000-504944564944}'


def layout(first,second,name='mine',js1='button3',js2='x'):
    return f'''<ActionMaps version="1" optionsVersion="2" rebindVersion="2" profileName="{name}">
 <CustomisationUIHeader label="{name}" description="" image=""><devices><keyboard instance="1"/><joystick instance="1"/><joystick instance="2"/></devices></CustomisationUIHeader>
 <deviceoptions name="{second}"><option input="x" saturation="0.8"/></deviceoptions>
 <options type="keyboard" instance="1" Product="Keyboard  {{6F1D2B61-D5A0-11CF-BFC7-444553540000}}"/>
 <options type="joystick" instance="1" Product="{first}"><flight_move_pitch invert="1"/></options>
 <options type="joystick" instance="2" Product="{second}"/>
 <modifiers><mod input="js2_button5"/></modifiers>
 <actionmap name="spaceship_weapons"><action name="v_attack1_group1"><rebind input="js1_{js1}"/></action></actionmap>
 <actionmap name="spaceship_movement"><action name="v_strafe_lateral"><rebind input="js2_{js2}"/></action>
  <action name="v_strafe_up"><rebind input="js2_button2"/></action><action name="v_roll"><rebind input="kb1_q"/></action></actionmap>
</ActionMaps>'''.encode()


def stick(n,name,vid='231D',pid='0001',side=''):return st.Stick(n,name,vid,pid,side)


class Identity(unittest.TestCase):
    def test_product_guid_and_side(self):
        self.assertEqual(st.parse_product(R),('VKBsim Gladiator EVO R','231D','0200'))
        self.assertEqual(st.parse_product('vJoy Device'),('vJoy Device','',''))
        self.assertEqual(st.parse_product(None),('','',''))
        for name,side in (('VKBsim Gladiator EVO L SEM','left'),('VKBsim Gladiator EVO R','right'),('VKB-Sim Space Gunfighter LH','left'),
                          ('VKB-Sim Space Gunfighter',''),('T.16000M Left','left'),('VKB-Sim','') ,('Stick L R','')):
            self.assertEqual(st.side_of(name),side,name)

    def test_joysticks_from_layout(self):
        js=st.joysticks(layout(R,L))
        self.assertEqual([(s.instance,s.name,s.pid,s.side) for s in js],[(1,'VKBsim Gladiator EVO R','0200','right'),(2,'VKBsim Gladiator EVO L SEM','0205','left')])
        self.assertIn('VKB VID 231D PID 0200',js[0].label())
        self.assertEqual(st.bind_counts(layout(R,L)),{'js1':1,'js2':2})

    def test_untrusted_input_bounded(self):
        with self.assertRaisesRegex(ValueError,'DTD'):st.joysticks(b'<!DOCTYPE a><ActionMaps/>')
        many=b'<ActionMaps>'+b''.join(b'<options type="joystick" instance="%d" Product="s%d"/>'%(i,i) for i in range(1,20))+b'</ActionMaps>'
        self.assertEqual(len(st.joysticks(many)),st.MAX_STICKS)
        odd=b'<ActionMaps><options type="joystick" instance="x"/><options type="joystick" instance="99"/><options type="joystick" instance="1" Product="a"/><options type="joystick" instance="1" Product="b"/></ActionMaps>'
        self.assertEqual([s.name for s in st.joysticks(odd)],['a'])

    def test_utf16_file(self):
        raw=layout(R,L).decode().replace('<ActionMaps','<?xml version="1.0" encoding="utf-16"?>\n<ActionMaps',1).encode('utf-16')
        self.assertEqual(len(st.joysticks(raw)),2)
        self.assertEqual(st.bind_counts(raw),{'js1':1,'js2':2})
        out=st.swap_layout(raw)
        self.assertEqual(out[:2],raw[:2]);self.assertIn('encoding="utf-16"',out.decode('utf-16'))
        self.assertEqual(st.joysticks(out)[0].name,'VKBsim Gladiator EVO L SEM')


class Checks(unittest.TestCase):
    def test_same_order_is_ok(self):
        c=st.check(st.joysticks(layout(R,L)),st.joysticks(layout(R,L)))
        self.assertEqual(c.status,'ok');self.assertFalse(c.swapped)

    def test_swapped_against_layout(self):
        c=st.check(st.joysticks(layout(L,R)),st.joysticks(layout(R,L)))
        self.assertEqual((c.status,c.swap),('swapped',(1,2)))
        self.assertIn('was js1, now js2',c.reason)
        text=st.summary(c)
        self.assertIn('pp_resortdevices joystick 1 2',text);self.assertIn('Read-only',text)

    def test_three_sticks_one_pair_moved(self):
        t=' Throttle {01230001-0000-0000-0000-504944564944}'
        a=b'<ActionMaps>'+b''.join(b'<options type="joystick" instance="%d" Product="%s"/>'%(i,p.encode()) for i,p in ((1,R),(2,t),(3,L)))+b'</ActionMaps>'
        l=b'<ActionMaps>'+b''.join(b'<options type="joystick" instance="%d" Product="%s"/>'%(i,p.encode()) for i,p in ((1,R),(2,L),(3,t)))+b'</ActionMaps>'
        c=st.check(st.joysticks(a),st.joysticks(l))
        self.assertEqual((c.status,c.swap),('swapped',(2,3)));self.assertEqual(st.console_fix(c.swap),'pp_resortdevices joystick 2 3')
        rot=b'<ActionMaps>'+b''.join(b'<options type="joystick" instance="%d" Product="%s"/>'%(i,p.encode()) for i,p in ((1,t),(2,R),(3,L)))+b'</ActionMaps>'
        c=st.check(st.joysticks(rot),st.joysticks(l))
        self.assertEqual((c.status,c.swap),('swapped',()))   # not a single swap: console fix falls back to 1 2

    def test_left_choice_without_layout(self):
        active=st.joysticks(layout(R,L))
        c=st.check(active);self.assertEqual(c.status,'unknown');self.assertIn('is js2',c.reason)   # no layout, no wanted number
        self.assertEqual(st.check(active,left_js=2).status,'ok')
        c=st.check(active,left_js=1);self.assertEqual((c.status,c.swap),('swapped',(1,2)))
        c=st.check(active,left_key=active[0].key,left_js=2);self.assertEqual((c.status,c.swap),('swapped',(1,2)))

    def test_preference_beats_matching_layout(self):
        js=st.joysticks(layout(R,L))
        self.assertEqual(st.check(js,js,left_key=js[1].key,left_js=2).status,'ok')
        c=st.check(js,js,left_key=js[1].key,left_js=1)
        self.assertEqual((c.status,c.swap),('swapped',(1,2)));self.assertIn('you want it as js1',c.reason)

    def test_identical_sticks_and_unknown(self):
        same=[stick(1,'VKB'),stick(2,'VKB')]
        c=st.check(same,same);self.assertEqual(c.status,'same');self.assertIn('VKBDevCfg',c.reason)
        self.assertEqual(st.check([]).status,'none')
        self.assertEqual(st.check([stick(1,'a'),stick(2,'b')]).status,'unknown')
        self.assertEqual(st.check([stick(1,'a',side='left')]).status,'unknown')
        self.assertEqual(st.check([stick(1,'a'),stick(2,'b')],left_key='missing').status,'unknown')

    def test_names_for_cheat_sheet(self):
        js=st.joysticks(layout(R,L))
        self.assertEqual(st.names_for(js),{'js1':'Right stick','js2':'Left stick'})
        self.assertEqual(st.names_for(js,js[0].key),{'js1':'Left stick','js2':'Right stick'})
        self.assertEqual(st.names_for([stick(1,'a L',side='left'),stick(2,'b L',side='left')]),{})
        self.assertEqual(st.names_for([stick(1,'a'),stick(2,'b')]),{})


class Copy(unittest.TestCase):
    def test_swap_layout_keeps_everything_else(self):
        raw=layout(R,L);out=st.swap_layout(raw)
        text=out.decode()
        self.assertIn('input="js2_button3"',text);self.assertIn('input="js1_x"',text);self.assertIn('<mod input="js1_button5"/>',text)
        self.assertIn('input="kb1_q"',text);self.assertIn(f'<deviceoptions name="{L}">',text)
        self.assertIn(f'<options type="joystick" instance="2" Product="{R}"><flight_move_pitch invert="1"/>',text)
        self.assertIn('profileName="mine (sticks swapped)"',text);self.assertIn('label="mine (sticks swapped)"',text)
        self.assertEqual(st.check(st.joysticks(out),st.joysticks(raw)).status,'swapped')
        self.assertEqual(st.swap_layout(out),raw)   # swapping back restores the original byte for byte

    def test_swap_layout_refuses(self):
        with self.assertRaises(ValueError):st.swap_layout(layout(R,L),1,1)
        with self.assertRaises(ValueError):st.swap_layout(layout(R,L),0,2)
        with self.assertRaisesRegex(ValueError,'not a Star Citizen'):st.swap_layout(b'<a input="js1_x"/>')
        self.assertIn(b'js3_',st.swap_layout(layout(R,L).replace(b'js1_button3',b'js3_button3'),1,2))   # other sticks untouched

    def test_copy_name_and_save(self):
        self.assertEqual(st.copy_name('C:/x/layout_mine_exported.xml'),'layout_mine_swapped_exported.xml')
        self.assertEqual(st.copy_name('layout_mine_swapped_exported.xml'),'layout_mine_exported.xml')
        self.assertEqual(st.copy_name('weird name!.xml'),'layout_weird_name__swapped_exported.xml')
        with tempfile.TemporaryDirectory() as d:
            p=st.save_copy(b'<ActionMaps/>',Path(d)/'layout_a_exported.xml');self.assertEqual(p.read_bytes(),b'<ActionMaps/>')
            with self.assertRaises(FileExistsError):st.save_copy(b'x',p)
            self.assertEqual(p.read_bytes(),b'<ActionMaps/>')
            with self.assertRaisesRegex(ValueError,'actionmaps'):st.save_copy(b'x',Path(d)/'ActionMaps.xml')
            with self.assertRaisesRegex(ValueError,'.xml'):st.save_copy(b'x',Path(d)/'a.txt')


def game(root,active=None,exported=None):
    live=Path(root)/'StarCitizen'/'LIVE'
    if active is not None:
        p=live/'USER'/'Client'/'0'/'Profiles'/'default';p.mkdir(parents=True);(p/'actionmaps.xml').write_bytes(active)
    if exported is not None:
        p=live/'USER'/'Client'/'0'/'Controls'/'Mappings';p.mkdir(parents=True);(p/'layout_mine_exported.xml').write_bytes(exported)
    return live


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.data=Path(self.tmp.name)/'data';self.data.mkdir()
        kb._CACHE.clear()

    def tearDown(self):self.tmp.cleanup()

    def test_build_reads_both_files(self):
        live=game(self.tmp.name,layout(L,R),layout(R,L))
        r=st.build(self.data,live)
        self.assertEqual(r.check.status,'swapped');self.assertEqual(r.layout_path.name,'layout_mine_exported.xml')
        self.assertEqual(r.active_path.name,'actionmaps.xml');self.assertEqual(r.counts,{'js1':1,'js2':2})
        text=st.render(r);self.assertIn('layout_mine_exported.xml',text);self.assertNotIn(self.tmp.name,text)
        self.assertEqual(st.mappings_dir(live).name,'Mappings')

    def test_build_without_game_and_bad_file(self):
        with patch.object(kb,'game_dir',return_value=None):
            r=st.build(self.data,None)
        self.assertEqual(r.check.status,'none');self.assertIn('not found',st.render(r))
        live=game(self.tmp.name,b'<!DOCTYPE x><ActionMaps/>')
        r=st.build(self.data,live);self.assertIn('actionmaps.xml not read',st.render(r))

    def test_state_validated(self):
        self.assertEqual(st.load_state(self.data),{})
        st.save_state(self.data,left_key='231D:0205:vkb',left_js=1,notify=False)
        self.assertEqual(st.load_state(self.data),{'left_key':'231D:0205:vkb','left_js':1,'notify':False})
        with self.assertRaises(ValueError):st.save_state(self.data,other=1)
        (self.data/st.STATE_NAME).write_text('{"left_js": 99, "left_key": 5, "notify": "yes"}')
        self.assertEqual(st.load_state(self.data),{})
        (self.data/st.STATE_NAME).write_text('[1]');self.assertEqual(st.load_state(self.data),{})

    def test_cheat_sheet_names_sticks(self):
        live=game(self.tmp.name,exported=layout(R,L))
        sheet=kb.build(self.data,live=live)
        text=kb.render(sheet)
        self.assertIn('Right stick: button 3',text);self.assertIn('Left stick: X',text)

    def test_command_and_chat(self):
        with patch('sc_copilot.core.DATA',self.data),patch('sc_copilot.keybinds.game_dir',return_value=None):
            self.assertIn('No joysticks',st.command(None,'/sticks',[]))
            with self.assertRaises(ValueError):st.command(None,'/sticks',['x'])
            self.assertIsNone(st.command(None,'/other',[]))
            from sc_copilot.core import Knowledge
            from sc_copilot.gameplay import command
            from sc_copilot.intelligence import route_question
            k=Knowledge(self.data/'kb.sqlite')
            self.assertIn('/sticks',command(k,'/help'))
            for q in ('are my sticks swapped?','check my joysticks','which stick is js1?','my sticks are swapped'):
                self.assertIn('No joysticks',route_question(k,q,{}) or '',q)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'PySide6 not installed')
class Window(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        self.app=QApplication.instance() or QApplication([])
        self.tmp=tempfile.TemporaryDirectory();self.data=Path(self.tmp.name)/'data';self.data.mkdir();kb._CACHE.clear()
        self.live=game(self.tmp.name,layout(L,R),layout(R,L))

    def tearDown(self):self.tmp.cleanup()

    def test_window_shows_swap_and_saves_copy(self):
        from PySide6.QtWidgets import QApplication,QWidget
        from sc_copilot import sticks_qt
        parent=QWidget()
        with patch.object(sticks_qt,'DATA',self.data),patch('sc_copilot.keybinds.game_dir',return_value=self.live):
            w=sticks_qt.open_sticks(parent)
            self.assertIn('swapped',w.headline.text());self.assertTrue(w.button_copy.isEnabled())
            w.copy_fix();self.assertEqual(QApplication.clipboard().text(),'pp_resortdevices joystick 1 2')
            target=Path(self.tmp.name)/'layout_mine_swapped_exported.xml'
            with patch.object(sticks_qt.QFileDialog,'getSaveFileName',return_value=(str(target),'')) as dlg:
                w.save_copy()
            self.assertIn('Mappings',dlg.call_args[0][2])
            self.assertIn('Saved',w.status.text());self.assertIn(b'js2_button3',target.read_bytes())
            with patch.object(sticks_qt.QFileDialog,'getSaveFileName',return_value=(str(target),'')):w.save_copy()
            self.assertIn('never overwrites',w.status.text())
            w.left.setCurrentIndex(w.left.findData(st.joysticks(layout(R,L))[1].key));w.left_js.setCurrentIndex(2);w.save_choice()
            self.assertEqual(st.load_state(self.data)['left_js'],2)
            w.notify.setChecked(False);self.assertFalse(st.load_state(self.data)['notify'])
            self.assertIs(sticks_qt.open_sticks(parent),w);w.close()

    def test_launch_notice_once_per_change(self):
        from sc_copilot import desktop
        spoken=[];lines=[]
        fake=SimpleNamespace(closing=False,sticks_seen=None,output=SimpleNamespace(appendPlainText=lines.append),
                             can_speak_notice=lambda:True,speak=spoken.append)
        with patch.object(desktop,'DATA',self.data),patch('sc_copilot.core.DATA',self.data),patch('sc_copilot.keybinds.game_dir',return_value=self.live):
            r=desktop.Window.sticks_tick(fake)
            self.assertTrue(r.check.swapped);self.assertIn('pp_resortdevices joystick 1 2',lines[0]);self.assertEqual(len(spoken),1)
            self.assertIsNone(desktop.Window.sticks_tick(fake));self.assertEqual(len(lines),1)   # unchanged file: silent
            st.save_state(self.data,notify=False);fake.sticks_seen=None
            self.assertIsNone(desktop.Window.sticks_tick(fake));self.assertEqual(len(lines),1)


if __name__=='__main__':unittest.main()
