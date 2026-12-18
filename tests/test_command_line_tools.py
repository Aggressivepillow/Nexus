"""Entry points with no prior automated coverage: terminal companion, offline update builder, global hotkey."""
import contextlib, hashlib, io, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import Mock, patch

from sc_copilot import cli, hotkey, update_builder


class TerminalCompanionTests(unittest.TestCase):
    def run_cli(self,lines,answer=None):
        out=io.StringIO(); kb=Mock()
        with patch.object(cli,'Knowledge',return_value=kb), patch.object(cli,'preferences',return_value={'performance':'balanced'}), \
             patch.object(cli,'Ollama') as ollama, patch.object(cli,'answer',answer or Mock(return_value='Reply')) as reply, \
             patch('builtins.input',side_effect=lines), contextlib.redirect_stdout(out):
            cli.main()
        return out.getvalue(),reply,ollama

    def test_answers_questions_skips_blank_and_quits(self):
        text,reply,ollama=self.run_cli(['  ','/ship Gladius','/quit','never read'])
        self.assertEqual(reply.call_count,1); self.assertEqual(reply.call_args.args[0],'/ship Gladius')
        ollama.assert_called_with(performance='balanced'); self.assertIn('Reply',text); self.assertIn('No game inputs',text)

    def test_eof_and_ctrl_c_exit_cleanly(self):
        for stop in (EOFError,KeyboardInterrupt):
            with self.subTest(stop=stop.__name__):
                _,reply,_=self.run_cli(stop()); reply.assert_not_called()

    def test_provider_errors_report_only_type(self):
        text,_,_=self.run_cli(['secret question','/quit'],Mock(side_effect=OSError('C:\\Users\\me\\token=abc')))
        self.assertIn('Request failed: OSError',text); self.assertNotIn('token',text); self.assertNotIn('Users',text)


class UpdateBuilderTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.dir=Path(tmp.name)
    def snapshot(self,name,ships):
        path=self.dir/name; path.write_text(json.dumps({'ships':ships,'locations':[{'name':'Area18'}]}))
        return str(path),hashlib.sha256(path.read_bytes()).hexdigest()
    def run_builder(self,*argv):
        out=io.StringIO()
        with contextlib.redirect_stdout(out): code=update_builder.main([str(a) for a in argv])
        return code,json.loads(out.getvalue())

    def test_exports_delta_for_changed_category(self):
        base=self.snapshot('base.json',[{'name':'Gladius','version':'4.0','mass':1}])
        new=self.snapshot('new.json',[{'name':'Gladius','version':'4.0','mass':2},{'name':'Arrow','version':'4.0'}])
        code,result=self.run_builder(*base,*new,self.dir/'out.json')
        self.assertEqual(code,0); self.assertTrue((self.dir/'out.json').is_file()); self.assertNotEqual(result,{'status':'no changes'})

    def test_identical_snapshots_report_no_changes(self):
        base=self.snapshot('base.json',[{'name':'Gladius','version':'4.0'}])
        code,result=self.run_builder(*base,*base,self.dir/'out.json')
        self.assertEqual((code,result),(0,{'status':'no changes'}))

    def test_refuses_overwrite_wrong_digest_and_input_replacement(self):
        base=self.snapshot('base.json',[{'name':'Gladius','version':'4.0'}])
        (self.dir/'exists.json').write_text('{}')
        for output in (self.dir/'exists.json',base[0]):
            with self.subTest(output=Path(output).name), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                update_builder.main([*base,*base,str(output)])
        with self.assertRaisesRegex(ValueError,'mismatch'):
            update_builder.main([base[0],'0'*64,*base,str(self.dir/'new-out.json')])
        self.assertFalse((self.dir/'new-out.json').exists())


class FakeUser32:
    def __init__(self,ok=1):
        self.RegisterHotKey=Mock(return_value=ok); self.UnregisterHotKey=Mock(return_value=ok); self.GetAsyncKeyState=Mock(return_value=-32768)


class HotkeyTests(unittest.TestCase):
    def windows(self,user32):
        stack=contextlib.ExitStack(); stack.enter_context(patch.object(sys,'platform','win32'))
        stack.enter_context(patch.object(hotkey.ctypes,'windll',Mock(user32=user32),create=True)); return stack

    def test_unavailable_off_windows(self):
        with patch.object(sys,'platform','linux'):
            with self.assertRaises(OSError): hotkey.GlobalVoiceHotkey().enable(1)
            self.assertFalse(hotkey.hold_key_down())

    def test_registers_alt_ctrl_f9_without_repeat_and_matches_only_its_message(self):
        user32=FakeUser32(); key=hotkey.GlobalVoiceHotkey()
        self.assertFalse(key.matches(hotkey.WM_HOTKEY,hotkey.HOTKEY_ID))
        with self.windows(user32):
            key.enable(42); key.enable(42)
            self.assertEqual(user32.RegisterHotKey.call_count,1)
            self.assertEqual(user32.RegisterHotKey.call_args.args,(42,hotkey.HOTKEY_ID,0x0001|0x0002|0x4000,0x78))
            self.assertTrue(key.matches(hotkey.WM_HOTKEY,hotkey.HOTKEY_ID))
            self.assertFalse(key.matches(hotkey.WM_HOTKEY,hotkey.HOTKEY_ID+1)); self.assertFalse(key.matches(0x100,hotkey.HOTKEY_ID))
            self.assertTrue(hotkey.hold_key_down()); user32.GetAsyncKeyState.assert_called_with(0x78)
            key.disable(); key.disable()
            self.assertEqual(user32.UnregisterHotKey.call_count,1); self.assertIsNone(key.hwnd)

    def test_registration_and_unregistration_failures_raise(self):
        with self.windows(FakeUser32(ok=0)):
            key=hotkey.GlobalVoiceHotkey()
            with self.assertRaisesRegex(OSError,'already registered'): key.enable(7)
            self.assertIsNone(key.hwnd)
            key.hwnd=7
            with self.assertRaisesRegex(OSError,'unregister'): key.disable()


if __name__=='__main__': unittest.main()
