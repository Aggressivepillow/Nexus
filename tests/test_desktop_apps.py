"""Which words open an app, a folder, a file search or a song search, and that ship words are left alone."""
import tempfile
import unittest
from pathlib import Path

from sc_copilot import desktop_apps as da


class Tests(unittest.TestCase):
    def test_words(self):
        self.assertEqual(da.parse('open Spotify'),('app','Spotify'))
        self.assertEqual(da.parse('Nexus, launch the Elite app please'),('app','Elite'))
        self.assertEqual(da.parse('open my screenshots folder'),('folder','screenshots'))
        self.assertEqual(da.parse('find the file called keybinds'),('find','keybinds'))
        self.assertEqual(da.parse('play Daft Punk on tidal'),('song',('tidal','Daft Punk')))
        self.assertEqual(da.parse('search Spotify for lo-fi beats'),('song',('spotify','lo-fi beats')))

    def test_ship_words_and_shells_are_left_alone(self):
        for said in ('open the doors','launch countermeasures','launch missile','start the engines','open the powershell app','open cargo doors','play music'):
            self.assertIsNone(da.parse(said),said)

    def test_links_are_encoded(self):
        self.assertEqual(da.link('spotify','a b&c'),'spotify:search:a%20b%26c')
        self.assertTrue(da.link('tidal','x?y').endswith('q=x%3Fy'))

    def test_find(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/'Documents'/'sub').mkdir(parents=True);(Path(tmp)/'Documents'/'sub'/'My Keybinds.xml').write_text('x')
            self.assertEqual([p.name for p in da.find('keybinds',tmp)],['My Keybinds.xml'])
            self.assertEqual(da.find('nothing',tmp),[])


if __name__=='__main__':unittest.main()
