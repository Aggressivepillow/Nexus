import json
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

from sc_copilot import mfd_layouts as m
from sc_copilot.copilot_voice import wake_command


@dataclass(frozen=True)
class Action:
    name:str
    category:str=''
    holdable:bool=False


GROUPS=[('Vehicle mfd',[('Mfd soft select cast left short',['Joystick 2: Button 69']),('Mfd cycle page forward short',['Joystick 2: Button 18'])]),
        ('Lights',[('Lights',['Keyboard: L'])])]


class Recognition(unittest.TestCase):
    def test_kinds(self):
        cases={'switch the left MFD to shields':'change','Nexus, put shields on the right screen':'change','show power on my left mfd':'change',
               'change my MFDs':'change','can you set the M.F.D. to radar':'change','save MFD layout left shields right power':'save',
               'set my mfd setup to top left weapons, top right radar':'save','remember my mfd layout left shields':'save',
               "what's my MFD layout?":'query','mfd layout for the gladius':'query','clear my mfd layout':'clear','/mfd':'list'}
        for text,kind in cases.items():
            with self.subTest(text=text):self.assertEqual(m.kind(text),kind)

    def test_other_text_is_not_mfd(self):
        for text in ('switch the display to dark mode','turn on the lights','what is my shield level','',None,'x'*300,'save\x00mfd layout left shields'):
            with self.subTest(text=text):self.assertIsNone(m.kind(text))

    def test_spec(self):
        self.assertEqual(m.parse_spec('left shields, right power and centre radar'),{'left':'Shields','right':'Power','centre':'Radar'})
        self.assertEqual(m.parse_spec('the top left mfd weapons, center comms'),{'upper left':'Weapons','centre':'Comms'})
        self.assertEqual(m.parse_spec('left mining laser'),{'left':'Mining laser'})
        for bad in ('shields','black left shields','left shields left power','left ','left '+'x'*40):
            with self.subTest(spec=bad):self.assertEqual(m.parse_spec(bad),{})

    def test_ship_matching(self):
        layouts={'cutlass black':{'label':'Cutlass Black','screens':{'left':'Shields'}},'aegs gladius':{'label':'Gladius','screens':{'left':'Power'}}}
        self.assertEqual(m.find(layouts,'DRAK_Cutlass_Black')[0],'cutlass black')
        self.assertEqual(m.find(layouts,'cutlass')[0],'cutlass black')
        self.assertEqual(m.find(layouts,'Gladius')[0],'aegs gladius')
        self.assertEqual(m.find(layouts,'RSI_Aurora_MR'),(None,None))
        self.assertEqual(m.find(layouts,''),(None,None))
        self.assertEqual(m.friendly('AEGS_Gladius'),'Gladius');self.assertEqual(m.friendly('Cutlass Black'),'Cutlass Black')


class Requests(unittest.TestCase):
    def test_change_is_answered_honestly_with_keybinds(self):
        reply,changed=m.request('switch the left MFD to shields',ship='DRAK_Cutlass_Black',layouts={},groups=GROUPS)
        self.assertIsNone(changed)
        self.assertIn("can't switch MFD pages",reply);self.assertIn('never press keys',reply)
        self.assertIn('Mfd cycle page forward short: Joystick 2: Button 18',reply);self.assertNotIn('Keyboard: L',reply)
        self.assertIn('save MFD layout left shields',reply)

    def test_change_without_keybinds_points_to_options(self):
        reply,_=m.request('change my mfds',layouts={},groups=None)
        self.assertIn('Options > Keybindings > MFD',reply)

    def test_change_mentions_saved_layout(self):
        layouts={'cutlass black':{'label':'Cutlass Black','screens':{'right':'Shields'}}}
        reply,_=m.request('switch the left mfd to shields',ship='DRAK_Cutlass_Black',layouts=layouts)
        self.assertIn('has Shields on the right MFD',reply)

    def test_game_mfd_actions_take_over(self):
        self.assertIsNone(m.request('switch the left mfd to shields',layouts={},catalog=(Action('v_mfd_left_shields'),)))
        self.assertIsNotNone(m.request('switch the left mfd to shields',layouts={},catalog=(Action('v_lights_on'),)))

    def test_save_query_clear_cycle(self):
        reply,layouts=m.request('save MFD layout left self status, right power',ship='AEGS_Gladius',layouts={})
        self.assertIn('Gladius: left Self status, right Power',reply)
        reply,more=m.request('save mfd layout for the cutlass black: left shields and right radar',layouts=layouts)
        self.assertEqual(more['cutlass black']['screens'],{'left':'Shields','right':'Radar'})
        self.assertEqual(m.request("what's my mfd layout",ship='DRAK_Cutlass_Black',layouts=more)[0],'MFD layout for the Cutlass Black: left Shields, right Radar.')
        self.assertIn('No MFD layout saved for the Aurora MR',m.request("what's my mfd layout",ship='RSI_Aurora_MR',layouts=more)[0])
        listing=m.request('/mfd',layouts=more)[0]
        self.assertIn('Gladius: left Self status, right Power',listing);self.assertIn('Cutlass Black',listing)
        reply,after=m.request('clear mfd layout for the gladius',layouts=more)
        self.assertEqual(set(after),{'cutlass black'})
        # Saving again replaces the layout for the same ship instead of adding a second one.
        _,again=m.request('save mfd layout left power',ship='DRAK_Cutlass_Black',layouts=after)
        self.assertEqual(again,{'cutlass black':{'label':'Cutlass Black','screens':{'left':'Power'}}})

    def test_save_needs_a_ship_and_screens(self):
        reply,changed=m.request('save mfd layout left shields',ship='',layouts={})
        self.assertIsNone(changed);self.assertIn('Which ship',reply)
        reply,changed=m.request('save mfd layout left',ship='AEGS_Gladius',layouts={})
        self.assertIsNone(changed);self.assertIn("didn't catch",reply)

    def test_ship_limit(self):
        full={f'ship {i}':{'label':f'Ship {i}','screens':{'left':'Power'}} for i in range(m.MAX_SHIPS)}
        reply,changed=m.request('save mfd layout left power',ship='AEGS_Gladius',layouts=full)
        self.assertIsNone(changed);self.assertIn('Clear one first',reply)

    def test_boarding_reminder_once_per_boarding(self):
        layouts={'cutlass black':{'label':'Cutlass Black','screens':{'left':'Shields','right':'Power'}}}
        self.assertEqual(m.boarding('','DRAK_Cutlass_Black',layouts),'Your MFD layout for the Cutlass Black: left Shields, right Power.')
        self.assertEqual(m.boarding('DRAK_Cutlass_Black','DRAK_Cutlass_Black',layouts),'')
        self.assertEqual(m.boarding('','AEGS_Gladius',layouts),'')
        self.assertEqual(m.boarding('DRAK_Cutlass_Black','',layouts),'')


class Storage(unittest.TestCase):
    def test_round_trip_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'mfd-layouts.json'
            self.assertEqual(m.load(path),{})
            m.save({'Cutlass Black':{'label':'Cutlass Black','screens':{'left':'Shields','center':'Radar','bogus':'Power'}}},path)
            self.assertEqual(m.load(path),{'cutlass black':{'label':'Cutlass Black','screens':{'left':'Shields','centre':'Radar'}}})
            path.write_text(json.dumps({'format':'other','ships':{'x':{'screens':{'left':'Power'}}}}),encoding='utf-8')
            self.assertEqual(m.load(path),{})
            path.write_text('{not json',encoding='utf-8');self.assertEqual(m.load(path),{})
            path.write_bytes(b' '*(m.MAX_FILE+10));self.assertEqual(m.load(path),{})
            path.write_text(json.dumps({'format':m.FORMAT,'ships':{'a':'nope','b':{'screens':{'left':1}},'c':{'screens':{'left':'Power'},'label':5}}}),encoding='utf-8')
            self.assertEqual(m.load(path),{'c':{'label':'c','screens':{'left':'Power'}}})


class Wake(unittest.TestCase):
    def test_wake_phrases_pass_and_saves_need_clear_speech(self):
        self.assertEqual(wake_command("what's my MFD layout"),'mfd_help')
        self.assertEqual(wake_command('switch the left MFD to shields',('low confidence',)),'mfd_help')
        self.assertEqual(wake_command('remember my mfd layout left shields'),'mfd')
        self.assertIsNone(wake_command('save mfd layout left shields',('low confidence',)))





import importlib.util
from types import SimpleNamespace
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class DesktopHooks(unittest.TestCase):
    def window(self,values):
        lines=[];spoken=[]
        w=SimpleNamespace(live_state=SimpleNamespace(snapshot=lambda:('ok',values,True)),action_catalog=(),
                          output=SimpleNamespace(appendPlainText=lines.append),action_gate=SimpleNamespace(pending=None),
                          can_speak_notice=lambda:True,speak=spoken.append)
        return w,lines,spoken

    def test_command_saves_for_current_ship_and_boarding_reminds_once(self):
        from sc_copilot import desktop
        with tempfile.TemporaryDirectory() as tmp,patch.object(m,'layouts_path',return_value=Path(tmp)/'mfd-layouts.json'):
            w,lines,spoken=self.window({'ship_class':'DRAK_Cutlass_Black'})
            self.assertIn('Saved',desktop.Window.mfd_command(w,'save mfd layout left shields right power'))
            self.assertEqual(m.load(),{'drak cutlass black':{'label':'Cutlass Black','screens':{'left':'Shields','right':'Power'}}})
            with patch('sc_copilot.keybinds.build',return_value=SimpleNamespace(groups=GROUPS)):
                self.assertIn('Button 18',desktop.Window.mfd_command(w,'switch the left mfd to radar'))
            self.assertIsNone(desktop.Window.mfd_command(w,'turn on the lights'))
            desktop.Window.mfd_boarding(w,{'ship_class':'DRAK_Cutlass_Black'})
            desktop.Window.mfd_boarding(w,{'ship_class':'DRAK_Cutlass_Black'})
            self.assertEqual(spoken,['Your MFD layout for the Cutlass Black: left Shields, right Power.'])
            desktop.Window.mfd_boarding(w,{});desktop.Window.mfd_boarding(w,{'ship_class':'DRAK_Cutlass_Black'})
            self.assertEqual(len(spoken),2);self.assertEqual(sum(l.startswith('MFD reminder') for l in lines),2)

if __name__=='__main__':unittest.main()
