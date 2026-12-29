"""Single-key countermeasure requests. No real Windows input in any test."""
import ctypes
import unittest
from unittest.mock import Mock,patch

from sc_copilot import countermeasure_keys as cm


class Keys(unittest.TestCase):
    def setUp(self):
        self.keys=cm.Controls()
        self.owner=Mock(closing=False,action_worker=None)
        self.owner.crew.denied.return_value=None
        self.owner.action_confirm.currentData.return_value='risky'
        self.owner.action_gate.pending=None
        self.owner.live_stop.is_set.return_value=False
        self.owner.live_state.snapshot.return_value=('Receiving frames',{'ship_class':'Test'},True)
        self.owner.background_authorized.return_value=True
        guard=patch.object(cm,'send',return_value='')
        self.send=guard.start();self.addCleanup(guard.stop)

    def test_persistent_consent_requires_valid_keys_and_explicit_boolean(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as data:
            path=Path(data)/cm.FILE
            mapping={'noise':'J','decoy':'H'}
            for stale in (mapping,dict(mapping,enable_at_startup='true'),
                          {'noise':'J','decoy':'J','enable_at_startup':True},{'enable_at_startup':True}):
                path.write_text(json.dumps(stale))
                self.assertEqual(cm.Controls(data).keys,{})
            path.write_text('{"noise":"J",')
            self.assertEqual(cm.Controls(data).keys,{})
            cm.save_preferences(data,mapping,True)
            restored=cm.Controls(data)
            self.assertEqual(restored.keys,mapping)
            restored.handle(self.owner,'deploy chaff','wake',False)
            self.send.assert_called_once_with('J')
            cm.save_preferences(data,mapping,False)
            self.assertEqual(cm.Controls(data).keys,{})
            self.assertEqual(cm.preferences(data),(mapping,False))

    def test_new_profile_defaults_and_preserves_opt_out(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as data:
            cm.initialize_new_profile(data)
            self.assertEqual(cm.Controls(data).keys,{'decoy':'H','noise':'J'})
            self.send.assert_not_called()
            cm.save_preferences(data,{'decoy':'H','noise':'J'},False)
            cm.initialize_new_profile(data)
            self.assertEqual(cm.Controls(data).keys,{})
        for marker in ('desktop-settings.json','setup-seen'):
            with TemporaryDirectory() as data:
                (Path(data)/marker).touch()
                cm.initialize_new_profile(data)
                self.assertFalse((Path(data)/cm.FILE).exists())
                self.assertEqual(cm.Controls(data).keys,{})

    def test_exact_commands_only(self):
        for text in ('deploy 3decoys','deploy 3 decoys','deploy two flares','deploy noise twice','release shaft',
                     'do not deploy chaff','release chaff?','release noise and deploy flare','what is chaff','/action v_attack1'):
            self.assertIsNone(cm.request(text),text)
        for name,words in [('noise',('noise','chaff')),('decoy',('decoys','flare','decoy','flares'))]:
            for verb in ('fire','deploy','release'):
                for word in words:self.assertEqual(cm.request(verb+' '+word),('launch',name))
        self.assertEqual(cm.request('Nexus, countermeasure fire.'),('launch','either'))

    def test_opt_in_and_selection(self):
        def hear(text):return self.keys.handle(self.owner,text,'wake',False)
        self.assertIsNone(hear('release chaff'))
        self.keys.keys={'noise':'J','decoy':'H','either':'F6'}
        hear('switch to chaff');self.send.assert_not_called()
        hear('deploy countermeasure');self.send.assert_called_once_with('J')
        hear('deploy noise');self.send.assert_called_once()
        hear('deploy flares');self.assertEqual(self.send.call_args.args,('H',))
        hear('switch to countermeasures');hear('fire countermeasure')
        self.assertEqual(self.send.call_args.args,('F6',))
        self.assertEqual(self.send.call_count,3)

    def test_focus_and_confidence_guards(self):
        self.keys.keys={'noise':'J'}
        for origin,unsure in [('typed',False),('followup',False),('wake',True),('unsure',False)]:
            self.keys.handle(self.owner,'deploy noise',origin,unsure)
        self.owner.action_confirm.currentData.return_value='all'
        self.keys.handle(self.owner,'release chaff','wake',False)
        self.owner.action_confirm.currentData.return_value='risky'
        self.owner.live_state.snapshot.return_value=('old',{},False)
        self.keys.handle(self.owner,'release chaff','wake',False)
        self.send.assert_not_called()

    def test_no_sequences_or_shared_keys(self):
        self.assertTrue(cm.valid({'decoy':'H','noise':'J'}))
        for data in ({'noise':'H','decoy':'H'},{'noise':'CTRL+H'},{'noise':'HJ'},{'other':'H'},{'noise':'ENTER'},{}):
            self.assertFalse(cm.valid(data))

    def test_one_scan_code_down_and_up(self):
        user=Mock();kernel=Mock()
        user.GetAsyncKeyState.return_value=0;user.MapVirtualKeyW.return_value=35
        user.GetForegroundWindow.return_value=42;user.SendInput.return_value=2
        with patch.object(cm,'foreground',return_value=42):
            self.assertEqual(cm.tap(user,kernel,72),'')
            self.assertEqual(user.SendInput.call_count,1)
            count,pair,size=user.SendInput.call_args.args
            self.assertEqual(count,2)
            self.assertEqual(size,40 if ctypes.sizeof(ctypes.c_void_p)==8 else 28)
            self.assertEqual([(e.type,e.data.key.scan,e.data.key.flags) for e in pair],[(1,35,8),(1,35,10)])
            user.GetAsyncKeyState.return_value=0x8000
            self.assertTrue(cm.tap(user,kernel,72))
            user.GetAsyncKeyState.return_value=0;user.GetForegroundWindow.return_value=43
            self.assertTrue(cm.tap(user,kernel,72))
        with patch.object(cm,'foreground',return_value=None):self.assertTrue(cm.tap(user,kernel,72))
        user.SendInput.assert_called_once()
