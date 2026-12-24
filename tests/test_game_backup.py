"""Backup and restore of the player's controls, settings and characters."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from sc_copilot import game_backup as b


class BackupTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name)
        self.live=root/'LIVE';self.store=root/'store'
        self.binds=self.put('USER/Client/0/Profiles/default/actionmaps.xml','mine')
        self.put('USER/Client/0/Controls/Mappings/layout_x_exported.xml','layout');self.put('USER/Client/0/CustomCharacters/me.chf','face')
        self.put('user.cfg','r_VSync=0');self.put('USER/Client/0/Profiles/default/other.bin','no');self.put('Data.p4k','no')

    def put(self,name,text):
        path=self.live/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text);return path

    def test_copies_only_the_named_files_and_puts_them_back(self):
        folder,count=b.backup(self.live,self.store,now=1000);self.assertEqual(count,4)
        self.binds.write_text('wiped by a patch')
        count,safety=b.restore(folder,self.live,self.store,now=2000)
        self.assertEqual(count,4);self.assertEqual(self.binds.read_text(),'mine')
        self.assertEqual((safety/'files/user/client/0/Profiles/default/actionmaps.xml').read_text(),'wiped by a patch')
        self.assertEqual(b.listing(self.store),[safety,folder]);self.assertFalse((self.live/'user').exists() and os.name!='nt')

    def test_refused_while_the_game_runs_or_when_tampered_with(self):
        folder,_=b.backup(self.live,self.store,now=1000)
        log=self.put('Game.log','x');os.utime(log,(5000,5000))
        with self.assertRaisesRegex(ValueError,'Close Star Citizen'):b.restore(folder,self.live,self.store,now=5010)
        for bad in (['..','x.cfg'],['Data.p4k'],['user','client','0','Profiles','default','..'],['C:\\x','user.cfg']):
            (folder/'manifest.json').write_text(json.dumps({'files':[bad]}))
            with self.assertRaisesRegex(ValueError,'damaged',msg=bad):b.restore(folder,self.live,self.store,now=9000)

    def test_nothing_to_copy(self):
        with tempfile.TemporaryDirectory() as empty:
            with self.assertRaises(ValueError):b.backup(empty,self.store)

    def test_wordings(self):
        self.assertEqual(b.asked('Nexus, back up my keybinds'),'backup');self.assertEqual(b.asked('restore my controls backup'),'restore')
        for text in ('back up','restore the ship','how do I back up my controls'):self.assertIsNone(b.asked(text),text)


if __name__=='__main__':unittest.main()
