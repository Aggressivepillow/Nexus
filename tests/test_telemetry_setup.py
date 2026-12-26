"""The one-switch telemetry setup: only its three lines change, and a copy is kept. A made-up game folder."""
import tempfile
import unittest
from pathlib import Path

from sc_copilot import telemetry_setup as ts


class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.live=Path(tmp.name)/'LIVE';self.live.mkdir();self.data=Path(tmp.name)/'data';self.cfg=self.live/'user.cfg'

    def test_on_adds_the_lines_and_keeps_the_rest(self):
        self.cfg.write_bytes(b'g_language = english\r\n')
        phrase=ts.apply(self.live,self.data,True)
        text=self.cfg.read_bytes().decode()
        self.assertTrue(text.startswith('g_language = english\r\n'))
        for name in (ts.ENABLED,ts.ACTIONS):self.assertEqual(ts.value(text,name),'1')
        self.assertEqual(ts.value(text,ts.PASSPHRASE),phrase);self.assertTrue(ts.is_on(self.live))
        self.assertEqual(len(list((self.data/'telemetry-backups').glob('*.cfg'))),1)

    def test_an_existing_passphrase_is_kept_and_a_stored_one_is_used(self):
        self.cfg.write_text(ts.PASSPHRASE+' = mine\n')
        self.assertEqual(ts.apply(self.live,self.data,True,'stored'),'mine')
        self.cfg.unlink();self.assertEqual(ts.apply(self.live,self.data,True,'stored'),'stored')

    def test_off_only_switches_what_is_there(self):
        ts.apply(self.live,self.data,True);ts.apply(self.live,self.data,False)
        self.assertFalse(ts.is_on(self.live));self.assertEqual(ts.value(self.cfg.read_text(),ts.ACTIONS),'0')
        self.assertEqual(ts.changed('a = 1\n',False),('a = 1\n',None))

    def test_no_game_folder(self):
        with self.assertRaises(ValueError):ts.apply(self.live/'missing',self.data,True)


if __name__=='__main__':unittest.main()
